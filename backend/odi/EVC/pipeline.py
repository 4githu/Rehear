from __future__ import annotations

import hashlib
import random
from pathlib import Path
import time
from datetime import datetime, timedelta, timezone
from collections import OrderedDict
from uuid import UUID

from .behavior_engine import (
    build_candidate_set,
    commit_selection,
    limit_synchronized_core_choice,
    limit_synchronized_action_choice,
    select_behaviors,
    update_engagement_counters,
)
from .clip_pool import load_clip_pool
from .audience_config import bind_audience_catalog
from .command_builder import build_unity_commands, commit_command_times
from .config import EVC_INCLUDE_DIAGNOSTICS, PRODUCT_STT_PROVIDER
from .evaluation import (
    SegmentEvaluationProvider,
    default_segment_provider,
    empty_evaluation,
    evaluate_presentation_segment,
)
from .observability import record_update
from .playback_policy import TimingTrace
from .schema import (
    AudienceDecision,
    AudienceSnapshot,
    AudienceState,
    BehaviorCommand,
    EVCUpdateResponseV2,
    PendingAudioRecovery,
    SessionResponseV2,
    SegmentContext,
    SlideInfo,
    SpeechMetrics,
    SmartStartOptions,
    SmartStartResponseV2,
    StateDeltaBreakdown,
    StateSensitivity,
    TranscriptSegment,
)
from .session_store import PendingAudioRecoveryError, SessionStore, session_store
from .report_schema import ReportSegmentRecord
from .config import EVC_TRANSCRIPT_RETENTION_DAYS
from odi.db import odidb
from .speech2text import (SpeechToTextProvider, STTProviderError, STTTimeoutError, STTUnverifiedEmptyTranscriptError, provider_for_name, transcribe_audio)
from .state_engine import aggregate_state, compute_state_delta, update_audience_state
from .reaction_scheduler import AudienceReactionScheduler, Evidence


class StepConflictError(RuntimeError):
    pass


class ClientTimeRegressionError(RuntimeError):
    pass


class PresentationFinishedError(RuntimeError):
    pass


async def create_pipeline_session(
    options: SmartStartOptions,
    slides: list[SlideInfo] | None = None,
    slide_file_path: str | None = None,
    owner_user_id: str | None = None,
    template_id: str | None = None,
    pre_session_pin: str | None = None,
    stt_provider_name: str = PRODUCT_STT_PROVIDER,
    evaluation_provider_name: str | None = None,
    presentation_language: str | None = None,
    store: SessionStore = session_store,
) -> SmartStartResponseV2:
    from .presentation_language import language_tag
    if options.speech_language is None and presentation_language is not None:
        options = options.model_copy(update={"speech_language": language_tag(presentation_language)})
    record, raw_token = await store.create_session(
        options=options,
        slides=slides,
        slide_file_path=slide_file_path,
        owner_user_id=owner_user_id,
        template_id=template_id,
        pre_session_pin=pre_session_pin,
        stt_provider_name=stt_provider_name,
        evaluation_provider_name=evaluation_provider_name,
    )
    try:
        snapshots = [
            AudienceSnapshot(
                agent_id=agent.agent_id,
                profile=agent.profile,
                state=agent.state,
            )
            for agent in record.audiences
        ]
        if options.independent_reactions:
            record.reaction_scheduler = AudienceReactionScheduler(
                record.audiences, record.seed, record.topic_interest, record.prior_knowledge)
        return SmartStartResponseV2(
            independent_reactions=record.reaction_scheduler is not None,
            session_id=record.session_id,
            session_token=raw_token,
            seed=record.seed,
            presentation_title=record.presentation_title,
            initial_evc_state=aggregate_state(record.audiences),
            topic_interest=record.topic_interest,
            prior_knowledge=record.prior_knowledge,
            audiences=snapshots,
            expires_in_s=store.expires_in_s(record),
            slide_count=len(record.slides),
            slides=record.slides,
            stt_provider=record.stt_provider_name,
            planned_seconds=record.planned_seconds,
            qa_requested_count=record.question_requested_count,
            speech_language=record.speech_language,
        )
    except BaseException:
        await store.delete_session(record.session_id, raw_token)
        raise


async def read_pipeline_session(
    session_id,
    token: str,
    store: SessionStore = session_store,
) -> SessionResponseV2:
    record = await store.get_authorized_session(session_id, token)
    snapshots = [
        AudienceSnapshot(
            agent_id=agent.agent_id,
            profile=agent.profile,
            state=agent.state,
        )
        for agent in record.audiences
    ]
    return SessionResponseV2(
        independent_reactions=record.reaction_scheduler is not None,
        session_id=record.session_id,
        presentation_title=record.presentation_title,
        evc_state=aggregate_state(record.audiences),
        audiences=snapshots,
        step=record.step,
        created_at=record.created_at,
        updated_at=record.updated_at,
        expires_in_s=store.expires_in_s(record),
        topic_interest=record.topic_interest,
        prior_knowledge=record.prior_knowledge,
        segment_notes=record.segment_notes,
        slide_count=len(record.slides),
        slides=record.slides,
        warnings=record.warnings,
        presentation_status=record.presentation_status,
        question_generation_status=record.question_generation_status,
        report_generation_status=record.report_generation_status,
        stt_provider=record.stt_provider_name,
        pending_audio_recovery=record.pending_audio_recovery,
    )


def _audio_digest(audio_path):
    try:
        return hashlib.sha256(Path(audio_path).read_bytes()).hexdigest()
    except (OSError, TypeError):
        return None


async def update_pipeline(
    *,
    session_id: UUID,
    token: str,
    request_id: UUID,
    expected_step: int,
    context: SegmentContext,
    audio_path,
    stt_provider: SpeechToTextProvider | None = None,
    evaluation_provider: SegmentEvaluationProvider | None = None,
    store: SessionStore = session_store,
    monotonic_clock=time.monotonic,
) -> EVCUpdateResponseV2:
    trace = TimingTrace(monotonic_clock(), context.client_time_s)
    authorized = await store.get_authorized_session(session_id, token)
    cached = authorized.request_cache.get(request_id)
    if cached is not None:
        return cached
    catalog = load_clip_pool()
    async with store.locked_update(session_id, token) as record:
        trace.lock_acquired_monotonic = monotonic_clock()
        catalog = bind_audience_catalog(catalog, record.audiences)
        cached = record.request_cache.get(request_id)
        if cached is not None:
            return cached
        if record.presentation_status != "running":
            raise PresentationFinishedError("presentation is already finishing or finished")
        if expected_step != record.step:
            raise StepConflictError(
                f"expected_step={expected_step} does not match current step={record.step}"
            )
        if context.client_time_s < record.accepted_client_time_s - 0.25:
            raise ClientTimeRegressionError("client_time_s regressed by more than 0.25 seconds")
        accepted_time = max(context.client_time_s, record.accepted_client_time_s)
        if record.reaction_scheduler is not None:
            record.reaction_scheduler.ensure_evidence_capacity()

        pending = record.pending_audio_recovery
        if pending is not None and (
            context.client_time_s != pending.client_time_s
            or expected_step != pending.expected_step
            or _audio_digest(audio_path) != pending.audio_sha256
        ):
            raise PendingAudioRecoveryError("Retry the unresolved audio segment before proceeding")

        selected_stt_provider = stt_provider or provider_for_name(record.stt_provider_name)
        try:
            stt_result = await transcribe_audio(
                audio_path,
                record.speech_language or context.language,
                provider=selected_stt_provider,
                verify_empty_audio=True,
            )
            if record.speech_language is None and context.language.lower().split("-")[0] == "en":
                record.speech_language = "en-US"
        except STTProviderError as exc:
            error_code = "stt_provider_error"
            if isinstance(exc, STTUnverifiedEmptyTranscriptError):
                error_code = "stt_unverified_empty_transcript"
            elif isinstance(exc, STTTimeoutError):
                error_code = "stt_timeout"
            record.pending_audio_recovery = PendingAudioRecovery(
                request_id=request_id, expected_step=expected_step,
                client_time_s=context.client_time_s, audio_sha256=_audio_digest(audio_path),
                error_code=error_code,
            )
            if record.pre_session_pin:
                odidb.save_pending_audio_recovery(
                    evc_session_id=str(record.session_id), owner_user_id=record.owner_user_id,
                    pre_session_pin=record.pre_session_pin,
                    recovery=record.pending_audio_recovery.model_dump(mode="json"),
                    expires_at=(datetime.now(timezone.utc) + timedelta(days=EVC_TRANSCRIPT_RETENTION_DAYS)).isoformat().replace("+00:00", "Z"),
                )
            raise
        trace.stt_finished_monotonic = monotonic_clock()
        evaluation_provider = evaluation_provider or default_segment_provider(record.evaluation_provider_name)
        evaluation, speech_metrics, warnings = await evaluate_presentation_segment(
            presentation_title=record.presentation_title,
            slides=record.slides,
            segment_notes=record.segment_notes,
            stt_result=stt_result,
            context=context,
            provider=evaluation_provider,
        )
        trace.evaluation_finished_monotonic = monotonic_clock()
        if not stt_result.transcript.strip():
            response = _empty_update_response(
                record=record,
                request_id=request_id,
                context=context,
                accepted_time=accepted_time,
                speech_metrics=speech_metrics,
                evaluation=evaluation,
            )
            if record.pending_audio_recovery is not None and record.pre_session_pin:
                odidb.clear_pending_audio_recovery(str(record.session_id))
            record.pending_audio_recovery = None
            record.accepted_client_time_s = accepted_time
            _cache_response(record.request_cache, request_id, response)
            _record_timing(record, request_id, trace, monotonic_clock)
            record_update(
                response,
                latency_ms=trace.processing_s * 1000,
                stt_provider=type(selected_stt_provider).__name__,
                evaluation_provider="skipped_empty_transcript",
                timing=trace,
            )
            return response

        delta = compute_state_delta(evaluation)
        working_agents = [agent.model_copy(deep=True) for agent in record.audiences]
        working_rngs: dict[str, random.Random] = {}
        for agent_id, source_rng in record.rngs.items():
            cloned = random.Random()
            cloned.setstate(source_rng.getstate())
            working_rngs[agent_id] = cloned

        decisions: list[AudienceDecision] = []
        commands = []
        diagnostics: dict[str, object] = {}
        core_variation_counts: dict[str, int] = {}
        action_variation_counts: dict[str, int] = {}
        current_slide_text = (
            record.slides[context.current_slide_index].text if record.slides else ""
        )
        # Rotate who gets first choice so sparse candidate sets do not permanently
        # suppress the same seats. Keep the persisted audience list in canonical order.
        offset = record.step % len(working_agents) if working_agents else 0
        selection_order = working_agents[offset:] + working_agents[:offset]
        for agent in selection_order:
            previous_state = agent.state.model_copy()
            next_state, sensitivity = update_audience_state(
                agent,
                delta.common,
                record.topic_interest,
                record.prior_knowledge,
            )
            agent.state = next_state
            update_engagement_counters(agent)
            if record.reaction_scheduler is not None:
                # Full analytical snapshots remain available to questions/reports.
                # Actual listener evaluation and motion run on the reaction clock.
                decisions.append(AudienceDecision(
                    agent_id=agent.agent_id, previous_state=previous_state,
                    sensitivity=sensitivity, state=agent.state,
                    dominant_axis=None, direction=None, core_behavior=None,
                    action_overlay=None, no_op_reason="independent_reaction_clock"))
                continue
            candidate_set = build_candidate_set(
                agent=agent,
                context=context,
                catalog=catalog,
                speech_metrics=speech_metrics,
                current_slide_text=current_slide_text,
                delta=delta.common,
                now_s=accepted_time,
            )
            selection = select_behaviors(agent, candidate_set, working_rngs[agent.agent_id])
            selection.diagnostics["state_update"] = {
                "common_delta": delta.common.model_dump(),
                "applied_delta": {
                    axis: getattr(agent.state, axis) - getattr(previous_state, axis)
                    for axis in ("E", "V", "C")
                },
                "candidate_count": len(candidate_set.core),
                "used_baseline_fallback": candidate_set.used_baseline_fallback,
            }
            selection = limit_synchronized_core_choice(
                selection,
                candidate_set,
                core_variation_counts,
                rng=working_rngs[agent.agent_id],
            )
            selection = limit_synchronized_action_choice(
                selection, candidate_set, action_variation_counts, working_rngs[agent.agent_id])
            agent_commands = build_unity_commands(
                agent=agent,
                core=selection.core,
                action=selection.action,
                catalog=catalog,
                context=context,
                accepted_time_s=accepted_time,
            )
            commit_selection(agent, selection, accepted_time)
            commit_command_times(agent, agent_commands)
            commands.extend(agent_commands)
            decisions.append(
                AudienceDecision(
                    agent_id=agent.agent_id,
                    previous_state=previous_state,
                    sensitivity=sensitivity,
                    state=agent.state,
                    dominant_axis=selection.dominant_axis,
                    direction=selection.direction,
                    core_behavior=selection.core,
                    action_overlay=selection.action,
                    no_op_reason=selection.no_op_reason,
                )
            )
            diagnostics[agent.agent_id] = selection.diagnostics

        decision_order = {agent.agent_id: i for i, agent in enumerate(working_agents)}
        decisions.sort(key=lambda decision: decision_order[decision.agent_id])
        aggregate = aggregate_state(working_agents)
        behavior = _legacy_behavior(decisions, commands, catalog)
        next_step = record.step + 1
        response = EVCUpdateResponseV2(
            independent_reactions=record.reaction_scheduler is not None,
            request_id=request_id,
            session_id=record.session_id,
            step=next_step,
            accepted_client_time_s=accepted_time,
            latest_speech=stt_result.transcript,
            current_slide_index=context.current_slide_index,
            speech_metrics=speech_metrics,
            evaluation=evaluation,
            delta=delta,
            evc_state=aggregate,
            behavior=behavior,
            audiences=decisions,
            commands=commands,
            warnings=warnings,
            diagnostics=diagnostics if EVC_INCLUDE_DIAGNOSTICS else None,
        )

        report_segment = ReportSegmentRecord(
                step=next_step,
                client_time_s=accepted_time,
                slide_index=context.current_slide_index,
                transcript=stt_result.transcript,
                evaluation=evaluation,
                speech_metrics=speech_metrics,
                evc_state=aggregate,
                context=context,
                delta=delta,
                audiences=decisions,
                commands=commands,
                warnings=warnings,
            )
        if record.pre_session_pin:
            expires_at = (
                datetime.now(timezone.utc) + timedelta(days=EVC_TRANSCRIPT_RETENTION_DAYS)
            ).replace(microsecond=0).isoformat().replace("+00:00", "Z")
            odidb.upsert_presentation_segment(
                evc_session_id=str(record.session_id),
                step=next_step,
                segment=report_segment.model_dump(mode="json"),
                owner_user_id=record.owner_user_id,
                pre_session_pin=record.pre_session_pin,
                analysis_origin="evc_live",
                expires_at=expires_at,
            )
        record.audiences = working_agents
        record.rngs = working_rngs
        record.step = next_step
        record.accepted_client_time_s = accepted_time
        if evaluation.segment_note.strip():
            record.segment_notes.append(evaluation.segment_note.strip())
        record.warnings = warnings
        record.transcript_segments.append(
            TranscriptSegment(
                step=next_step,
                client_time_s=accepted_time,
                slide_index=context.current_slide_index,
                text=stt_result.transcript,
                word_count=speech_metrics.word_count,
            )
        )
        record.report_segments.append(report_segment)
        record.pending_audio_recovery = None
        if record.reaction_scheduler is not None:
            record.reaction_scheduler.publish(Evidence(next_step, delta.common.model_copy(),
                context.model_copy(deep=True), speech_metrics.model_copy(), current_slide_text))
        _cache_response(record.request_cache, request_id, response)
        _record_timing(record, request_id, trace, monotonic_clock)
        record_update(
            response,
            latency_ms=trace.processing_s * 1000,
            stt_provider=type(selected_stt_provider).__name__,
            evaluation_provider=(
                type(evaluation_provider).__name__ if evaluation_provider else "OpenAI"
            ),
            timing=trace,
        )
        return response


def _record_timing(record, request_id, trace, clock):
    trace.commit_finished_monotonic = clock()
    scheduler = record.reaction_scheduler
    if scheduler is not None and scheduler.last_poll_monotonic is not None:
        trace.playback_clock_source = "client_poll_unverified"
        trace.observed_poll_clock_s = scheduler.last_time
        age = scheduler.last_time - trace.evidence_client_time_s
        trace.evidence_age_s = age if age >= 0 else None
    trace.response_ready_monotonic = clock()
    record.timing_traces[request_id] = trace
    while len(record.timing_traces) > 32:
        record.timing_traces.popitem(last=False)


def _empty_update_response(
    *,
    record,
    request_id: UUID,
    context: SegmentContext,
    accepted_time: float,
    speech_metrics: SpeechMetrics,
    evaluation,
) -> EVCUpdateResponseV2:
    zero = AudienceState(E=0.0, V=0.0, C=0.0)
    decisions = [
        AudienceDecision(
            agent_id=agent.agent_id,
            previous_state=agent.state,
            sensitivity=StateSensitivity(E=1.0, V=1.0, C=1.0),
            state=agent.state,
            dominant_axis=agent.previous_dominant_axis,
            direction=None,
            core_behavior=None,
            action_overlay=None,
            no_op_reason="empty_transcript",
        )
        for agent in record.audiences
    ]
    return EVCUpdateResponseV2(
        independent_reactions=record.reaction_scheduler is not None,
        request_id=request_id,
        session_id=record.session_id,
        step=record.step,
        accepted_client_time_s=accepted_time,
        latest_speech="",
        current_slide_index=context.current_slide_index,
        speech_metrics=speech_metrics,
        evaluation=evaluation,
        delta=StateDeltaBreakdown(content=zero, delivery=zero, common=zero),
        evc_state=aggregate_state(record.audiences),
        behavior=None,
        audiences=decisions,
        commands=[],
        warnings=["verified_quiet_audio"],
        no_op_reason="empty_transcript",
    )


def _legacy_behavior(decisions, commands, catalog) -> BehaviorCommand | None:
    first = decisions[0]
    if first.core_behavior is None:
        return None
    clip = next(
        clip for clip in catalog.core if clip.variation_id == first.core_behavior.variation_id
    )
    gaze = next(
        (
            command.action_id
            for command in commands
            if command.agent_id == first.agent_id and command.layer == "GazeHead"
        ),
        None,
    )
    return BehaviorCommand(
        selected_behavior_id=first.core_behavior.behavior_id,
        group=clip.parent_group,
        action_overlay=(
            first.action_overlay.variation_id if first.action_overlay is not None else None
        ),
        gaze_head_adjustment=gaze,
        intensity=next(
            (
                command.intensity
                for command in commands
                if command.agent_id == first.agent_id
            ),
            0.0,
        ),
    )


def _cache_response(
    cache: OrderedDict[UUID, object],
    request_id: UUID,
    response: EVCUpdateResponseV2,
) -> None:
    cache[request_id] = response
    cache.move_to_end(request_id)
    while len(cache) > 32:
        cache.popitem(last=False)
