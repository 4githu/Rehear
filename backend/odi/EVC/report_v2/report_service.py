from __future__ import annotations

import asyncio
import hashlib
import json
import time
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from odi.db import odidb
from odi.operator_secrets import provider_setting

from ..presentation_language import language_tag, localize_report
from .report_aggregation import aggregate_report
from .report_draft import QaAssessmentOutcome, ValidatedReportDraft, project_report_draft
from .report_generation import (
    ReportInsightProvider,
    ReportInsightProviderError,
    ReportPolicyMode,
    _POLICY_PROMPT_VERSION,
    build_report_insight_payload,
    current_report_policy_mode,
    generate_policy_report,
    generate_targeted_qa,
    generate_report_insight,
)
from .report_policy import ReportPolicy, load_report_policy
from .report_schema import (
    AIInsight,
    QASessionFeedback,
    QACompletion,
    QuestionFeedback,
    ReportFeedback,
    report_evaluation,
    QuestionAnswerEvidence,
    ReportFinishRequest,
    ReportFinishResponse,
    ReportStatusResponse,
    ReportReactionRecord,
    ReportSegmentRecord,
    ReportNarrativeOutput,
    ProvisionalScores,
)
from ..config import (
    EVC_LLM_TIMEOUT_S,
    EVC_PROVIDER_RETRIES,
    EVC_REPORT_MAX_EVIDENCE_SEGMENTS,
    EVC_REPORT_MAX_INPUT_CHARS,
    EVC_REPORT_POLICY_TIMEOUT_S,
    EVC_REPORT_NARRATIVE_TIMEOUT_S,
    OPENAI_EVC_MODEL,
    OPENAI_EVC_REASONING_EFFORT,
)
from ..session_store import PendingAudioRecoveryError, SessionRecord, SessionStore, session_store
from ..observability import logger, record_report_generation
from ..schema import QuestionAnswerTiming, SlideInfo


class ReportGenerationError(RuntimeError):
    pass


class ReportGenerationInProgressError(ReportGenerationError):
    pass


class ReportNotGeneratedError(ReportGenerationError):
    pass


class ReportSourceMissingError(ReportGenerationError):
    pass


class _ReportSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    snapshot_version: Literal[1] = 1
    title: str
    slides: list[SlideInfo]
    segments: list[ReportSegmentRecord]
    reactions: list[ReportReactionRecord]
    qa_history: list[QuestionAnswerEvidence]
    qa_completion: QACompletion | None = None
    speech_language: str | None = None
    planned_seconds: int
    qa_seconds: int
    stt_provider: Literal["deepgram", "azure"] | None
    warnings: list[str]
    generator: str
    policy_mode: ReportPolicyMode
    policy: ReportPolicy | None
    provider_setup_id: str


def _provider_setup_id(provider: ReportInsightProvider | None, *, mode: ReportPolicyMode) -> str:
    custom_provider = None if provider is None else {
        "class": f"{type(provider).__module__}.{type(provider).__qualname__}",
        "model": getattr(provider, "model", None),
    }
    setup = {
        "model": OPENAI_EVC_MODEL, "reasoning": OPENAI_EVC_REASONING_EFFORT,
        "provider_configured": bool(provider_setting("OPENAI_API_KEY")), "custom_provider": custom_provider,
        "legacy_prompt": "report-narrative-v2",
        "policy_prompt": "eait-report-draft-v4" if mode == "legacy" else _POLICY_PROMPT_VERSION,
        "timeout": EVC_REPORT_NARRATIVE_TIMEOUT_S, "retries": EVC_PROVIDER_RETRIES,
        "input_budget": EVC_REPORT_MAX_INPUT_CHARS, "evidence_limit": EVC_REPORT_MAX_EVIDENCE_SEGMENTS,
    }
    if mode != "legacy":
        setup["policy_timeout"] = EVC_REPORT_POLICY_TIMEOUT_S
    return hashlib.sha256(json.dumps(setup, sort_keys=True).encode("utf-8")).hexdigest()


def _new_snapshot(*, provider: ReportInsightProvider | None, **inputs) -> _ReportSnapshot:
    mode = current_report_policy_mode()
    policy = None
    if mode != "legacy":
        try:
            policy = load_report_policy()
        except (OSError, ValueError):
            logger.warning("Could not load EAIT policy for report snapshot")
            mode = "legacy"
    return _ReportSnapshot(**inputs, policy_mode=mode, policy=policy, provider_setup_id=_provider_setup_id(provider, mode=mode))


def _provisional_scores(segments: list[ReportSegmentRecord]) -> ProvisionalScores | None:
    if not segments:
        return None
    report = aggregate_report(segments=segments)
    return ProvisionalScores(
        source_segment_count=len(segments), overall_score=report.score.overall_score,
        **report.score_card.scores.model_dump(),
    )


def _transcribed_answers(answers: dict[int, dict] | dict[str, dict]) -> list[QuestionAnswerEvidence]:
    history = []
    for index, answer in sorted(answers.items(), key=lambda item: int(item[0])):
        transcript = answer.get("transcript") or ""
        if not transcript.strip():
            raise ReportGenerationInProgressError("Q&A transcription is not complete")
        history.append(QuestionAnswerEvidence(
            question_index=int(index), question_id=answer.get("question_id"), question=answer["question"],
            intent=answer.get("intent"), source_steps=answer.get("source_steps") or [], answer=transcript,
            answer_duration_sec=answer.get("answer_duration_s"),
            answer_speech_rate_sps=answer.get("answer_speech_rate_sps"),
            **(QuestionAnswerTiming.model_validate(answer["timing"]).model_dump() if answer.get("timing") else {}),
        ))
    return history


def _build_qa_feedback(
    history: list[QuestionAnswerEvidence],
    presentation_seconds: int,
    draft: ValidatedReportDraft | None,
    speech_language: str | None = None,
) -> QASessionFeedback | None:
    from ..answer_pace import answer_pace_score
    if not history:
        return None
    assessments = {item.question_index: item for item in draft.qa_assessments} if draft else {}
    elapsed = float(presentation_seconds)
    questions: list[QuestionFeedback] = []
    question_scores = []
    for item in history:
        duration = item.answer_duration_sec
        assessment = assessments.get(item.question_index)
        outcome = draft.qa_outcomes.get(item.question_index) if draft else None
        if outcome is None:
            outcome = QaAssessmentOutcome("evaluated") if assessment else QaAssessmentOutcome("failed", "evaluation_unavailable", True)
        evidence_id = f"qa-{item.question_index}" if assessment else None
        if assessment is not None:
            scores = [score for score in assessment.scores.model_dump().values() if score is not None]
            if scores:
                question_scores.append(sum(scores) / len(scores))
        questions.append(QuestionFeedback(
            question_index=item.question_index,
            question_id=item.question_id,
            source_steps=item.source_steps,
            evidence_id=evidence_id,
            evidence_ids=[evidence_id] if evidence_id else [],
            answer_quote=assessment.answer_quote if assessment else None,
            assessment_status=outcome.status,
            assessment_reason=outcome.reason,
            assessment_retryable=outcome.retryable,
            question=item.question,
            intent=item.intent,
            time_sec=item.answer_start_sec if item.answer_start_sec is not None else elapsed,
            question_start_sec=item.question_start_sec, question_end_sec=item.question_end_sec,
            answer_start_sec=item.answer_start_sec, answer_end_sec=item.answer_end_sec,
            question_audio_duration_sec=item.question_audio_duration_sec,
            answer=item.answer,
            answer_duration_sec=duration,
            answer_speech_rate_sps=item.answer_speech_rate_sps,
            scores=assessment.scores if assessment else None,
            strength=assessment.strength if assessment else None,
            improvement=assessment.improvement if assessment else None,
            suggested_answer=assessment.suggested_answer if assessment else None,
        ))
        elapsed = item.answer_end_sec if item.answer_end_sec is not None else elapsed + (duration or 0.0)
    durations = [item.answer_duration_sec for item in history if item.answer_duration_sec is not None]
    average = sum(durations) / len(durations) if durations else None
    paces = [answer_pace_score(item.answer_speech_rate_sps) for item in history if item.answer_speech_rate_sps is not None] if speech_language != "en-US" else []
    summary = (
        f"{len(question_scores)}개 문항의 답변을 평가했습니다."
        if question_scores
        else "질문과 답변 기록을 확인할 수 있습니다. 문항별 점수는 평가 근거가 있는 경우에만 표시됩니다."
    )
    return QASessionFeedback(
        score=int(sum(question_scores) / len(question_scores) + 0.5) if question_scores else None,
        summary=summary,
        average_answer_seconds=round(average, 1) if average is not None else None,
        answer_speed_score=round(sum(paces) / len(paces)) if paces else None,
        answer_speed_reason=None if paces else ("criteria_not_configured" if speech_language == "en-US" else "insufficient_timing_data"),
        answer_speed_measured_count=len(paces),
        questions=questions,
    )


def _apply_metric_narratives(report: ReportFeedback, narrative: ReportNarrativeOutput) -> None:
    allowed_evidence = {item.evidence_id for item in report.evidence}
    if any(ref not in allowed_evidence for item in narrative.metric_narratives for ref in item.evidence_ids):
        raise ReportInsightProviderError("invalid_evidence_reference")
    narratives = {item.id: item for item in narrative.metric_narratives}
    for metric in report.detail_analysis.content_metrics + report.detail_analysis.delivery_metrics:
        generated = narratives.get(metric.id)
        if generated is None or metric.score is None:
            continue
        if metric.id == "gaze" and any("gaze_delivery_score" in e.missing_inputs for e in report.evidence):
            # Keep deterministic coverage/policy wording and observed-only references.
            continue
        metric.reason = generated.reason
        metric.coaching = generated.coaching
        metric.evidence_ids = [
            evidence_id
            for evidence_id in generated.evidence_ids
            if evidence_id in allowed_evidence
        ]


def _resolve_ai_insight(narrative: ReportNarrativeOutput | AIInsight | None) -> AIInsight | None:
    if isinstance(narrative, ReportNarrativeOutput):
        return narrative.ai_insight
    return narrative


async def _generate_final_report(
    *, session_id: str, title: str, slides: list[SlideInfo], segments: list[ReportSegmentRecord],
    reactions: list[ReportReactionRecord], qa_history: list[QuestionAnswerEvidence],
    planned_seconds: int, qa_seconds: int, provider: ReportInsightProvider | None,
    warnings: list[str], generator: str, policy_mode: ReportPolicyMode | None = None,
    policy: ReportPolicy | None = None, provider_setup_matches: bool = True,
    speech_language: str | None = None,
) -> ReportFeedback:
    speech_language = speech_language or next((item.context.language for item in segments if item.context), None)
    async def legacy_narrative() -> ReportNarrativeOutput | AIInsight | None:
        if not provider_setup_matches or (provider is None and not provider_setting("OPENAI_API_KEY")):
            return None
        try:
            return await generate_report_insight(
                {**build_report_insight_payload(title, slides, segments, reactions),
                 "language": speech_language or "ko-KR", "qa_history": [item.model_dump() for item in qa_history]},
                provider=provider, session_id=session_id,
            )
        except ReportInsightProviderError:
            warnings.append("ai_insight_fallback")
            return None

    mode = (policy_mode or current_report_policy_mode()) if provider_setup_matches else "legacy"
    candidate = None
    if mode == "legacy":
        narrative = await legacy_narrative()
    else:
        narrative, candidate = await asyncio.gather(
            legacy_narrative(),
            generate_policy_report(session_id=session_id, title=title, slides=slides, segments=segments,
                                   mode=mode, policy=policy, qa_history=qa_history, speech_language=speech_language),
        )
    report = aggregate_report(
        segments=segments, planned_seconds=planned_seconds, qa_seconds=qa_seconds,
        insight=_resolve_ai_insight(narrative), generator=generator + ("+openai-insight" if narrative else ""),
        extra_warnings=warnings, reactions=reactions,
    )
    if isinstance(narrative, ReportNarrativeOutput):
        _apply_metric_narratives(report, narrative)
    if mode == "active" and candidate is not None:
        projected = project_report_draft(report, candidate)
        logger.info(json.dumps({"event": "evc_report_policy_projection", "session_id": session_id,
                                "projected": projected}, separators=(",", ":")))
    report.generation.language = speech_language or report.generation.language
    report.qa_history = qa_history
    report.qa_feedback = _build_qa_feedback(qa_history, report.duration.actual_seconds,
                                            candidate if mode == "active" else None, report.generation.language)
    if speech_language == "en-US":
        localize_report(report)
    report.evaluation = report_evaluation(report.model_dump(), narrative_status="complete" if narrative else "failed")
    return report


def _linked_identity(record: SessionRecord) -> dict[str, str] | None:
    if not record.pre_session_pin:
        return None
    if not record.owner_user_id or not record.template_id:
        raise ReportSourceMissingError("linked EVC session is missing ownership metadata")
    return {
        "pin_code": record.pre_session_pin,
        "owner_user_id": record.owner_user_id,
        "template_id": record.template_id,
        "evc_session_id": str(record.session_id),
    }


def _claim_report(identity: dict, request_id: UUID, snapshot: _ReportSnapshot | None = None) -> dict | None:
    kwargs = {}
    if snapshot is not None:
        kwargs = {
            "snapshot": snapshot.model_dump(mode="json"),
            "policy_version": snapshot.policy.policy_version if snapshot.policy else "legacy",
            "provider_setup_id": snapshot.provider_setup_id,
        }
    try:
        return odidb.claim_report_context(
            **identity, request_id=str(request_id),
            lease_seconds=max(120, (EVC_PROVIDER_RETRIES + 2) * EVC_LLM_TIMEOUT_S + 30),
            **kwargs,
        )
    except odidb.ReportLeaseError as exc:
        raise ReportGenerationInProgressError(str(exc)) from exc
    except odidb.ReportSnapshotUnavailableError as exc:
        raise ReportSourceMissingError(str(exc)) from exc


def _read_completed(state: dict) -> ReportFeedback:
    report = ReportFeedback.model_validate({key: value for key, value in state["feedback"].items() if key != "media"})
    if report.qa_feedback and not report.qa_history:
        report.qa_history = [
            QuestionAnswerEvidence(question_index=item.question_index, question_id=item.question_id, question=item.question, intent=item.intent,
                                   source_steps=item.source_steps,
                                   answer=item.answer, answer_duration_sec=item.answer_duration_sec,
                                   answer_speech_rate_sps=item.answer_speech_rate_sps,
                                   question_start_sec=item.question_start_sec, question_end_sec=item.question_end_sec,
                                   answer_start_sec=item.answer_start_sec, answer_end_sec=item.answer_end_sec,
                                   question_audio_duration_sec=item.question_audio_duration_sec)
            for item in report.qa_feedback.questions
        ]
    return report


def _set_ready(record: SessionRecord, report: ReportFeedback, saved_id: str | None) -> None:
    record.presentation_status = "finished"
    record.report_generation_status = "ready"
    record.report_generation_error = None
    record.report_feedback = report
    record.report_generated_at = report.generation.generated_at
    record.persistent_session_id = saved_id


def _finish_response(record: SessionRecord, request_id: UUID) -> ReportFinishResponse:
    response = ReportFinishResponse(
        session_id=record.session_id,
        generated_at=record.report_generated_at or record.updated_at,
        persistent_session_id=record.persistent_session_id,
        provisional_scores=record.provisional_scores,
        report=record.report_feedback,
    )
    record.report_response_cache[request_id] = response
    record.report_response_cache.move_to_end(request_id)
    while len(record.report_response_cache) > 32:
        record.report_response_cache.popitem(last=False)
    return response


def _adopt_completed(record: SessionRecord, state: dict) -> None:
    report = _read_completed(state)
    if (record.persistent_session_id != state["odi_session_id"] or record.report_feedback != report
            or record.report_generation_status != "ready"):
        record.provisional_scores = None
        record.report_response_cache.clear()
        _set_ready(record, report, state["odi_session_id"])


async def _generate_from_snapshot(
    session_id: str, snapshot: _ReportSnapshot, provider: ReportInsightProvider | None,
) -> ReportFeedback:
    provider_matches = snapshot.provider_setup_id == _provider_setup_id(provider, mode=snapshot.policy_mode)
    warnings = list(snapshot.warnings)
    if not provider_matches:
        warnings.append("ai_insight_fallback")
    report = await _generate_final_report(
        session_id=session_id, title=snapshot.title, slides=snapshot.slides, segments=snapshot.segments,
        reactions=snapshot.reactions, qa_history=snapshot.qa_history, planned_seconds=snapshot.planned_seconds,
        qa_seconds=snapshot.qa_seconds, provider=provider, warnings=warnings, generator=snapshot.generator,
        policy_mode=snapshot.policy_mode, policy=snapshot.policy, provider_setup_matches=provider_matches,
        speech_language=snapshot.speech_language,
    )
    report.generation.stt_provider = snapshot.stt_provider
    report.qa_completion = snapshot.qa_completion
    return report


def _publish_report(identity: dict, claim: dict, report: ReportFeedback) -> dict:
    try:
        odidb.finish_linked_pre_session(
            pin_code=identity["pin_code"], user_id=identity["owner_user_id"], template_id=identity["template_id"],
            evc_session_id=identity["evc_session_id"], report_request_id=claim["request_id"],
            report_lease_token=claim["lease_token"], feedback=report.model_dump(mode="json"),
        )
    except odidb.ReportLeaseError as exc:
        raise ReportGenerationInProgressError(str(exc)) from exc
    state = odidb.get_linked_report_state(**identity)
    if not state or state["status"] != "ready":
        raise ReportGenerationError("completed report is unavailable")
    return state


def _qa_completion(requested, initial_count, active_count, answered, generation_error, end_reason=None):
    if requested is None and end_reason != "not_requested":
        if not active_count and not answered:
            return None
        requested = max(active_count, answered)
    requested = requested or 0
    initial_count = max(initial_count or active_count, answered)
    if requested == 0:
        status, reason = "not_requested", None
    elif initial_count == 0:
        status, reason = "unavailable", generation_error or end_reason or "question_generation_unavailable"
    elif end_reason or answered < active_count:
        status, reason = "ended_early", end_reason or "user_skipped"
    elif active_count < initial_count:
        status, reason = "ended_early", "adaptive_end"
    elif initial_count < requested:
        status, reason = "partial", generation_error or "question_validation_failed"
    else:
        status, reason = "completed", None
    return QACompletion(status=status, requested_count=requested, generated_count=initial_count,
                        answered_count=answered, reason=reason)


async def finish_session_with_report(
    *,
    session_id: UUID,
    token: str,
    payload: ReportFinishRequest,
    provider: ReportInsightProvider | None = None,
    store: SessionStore = session_store,
) -> ReportFinishResponse:
    started_at = time.perf_counter()
    async with store.locked_session(session_id, token) as record:
        if record.pending_audio_recovery is not None:
            raise PendingAudioRecoveryError("Recover unfinished presentation audio before completing the report")
        if record.question_generation_status == "generating":
            raise ReportGenerationInProgressError("Question generation is not complete")
        identity = _linked_identity(record)
        claim = _claim_report(identity, payload.request_id) if identity else None
        if claim and claim["status"] == "ready":
            _adopt_completed(record, claim)
        cached = record.report_response_cache.get(payload.request_id)
        if cached is not None:
            return cached
        if record.report_generation_status == "ready" and record.report_feedback:
            return _finish_response(record, payload.request_id)
        if identity is None and record.report_generation_status == "generating":
            raise ReportGenerationInProgressError("report is already being generated")

        if claim:
            snapshot = _ReportSnapshot.model_validate(claim["snapshot"])
        else:
            if record.qa_lock.locked():
                raise ReportGenerationInProgressError("Q&A answer processing is not complete")
            if not record.report_segments:
                raise ReportSourceMissingError("no analyzed presentation segments are available")
            if [item.step for item in record.report_segments] != list(range(1, record.step + 1)):
                record.provisional_scores = None
                raise ReportSourceMissingError("incomplete analyzed presentation segments")
            qa_history = _transcribed_answers(record.qa_answers)
            requested = record.question_requested_count
            if requested is None and (payload.qa_requested_count or payload.qa_end_reason == "not_requested"):
                requested = payload.qa_requested_count or 0
            completion = _qa_completion(requested, record.question_initial_count,
                len(record.generated_questions), len(qa_history), record.question_generation_error, payload.qa_end_reason or None)
            snapshot = _new_snapshot(
                title=record.presentation_title, slides=[item.model_copy(deep=True) for item in record.slides],
                segments=[item.model_copy(deep=True) for item in record.report_segments],
                reactions=[item.model_copy(deep=True) for item in record.report_reactions],
                qa_history=qa_history, qa_completion=completion, speech_language=record.speech_language, planned_seconds=record.planned_seconds if record.planned_seconds is not None else payload.planned_seconds,
                qa_seconds=payload.qa_seconds,
                stt_provider=record.stt_provider_name, warnings=[], generator="deterministic-v2", provider=provider,
            )
            if identity:
                claim = _claim_report(identity, payload.request_id, snapshot)
                if claim["status"] == "ready":
                    _adopt_completed(record, claim)
                    return _finish_response(record, payload.request_id)
                snapshot = _ReportSnapshot.model_validate(claim["snapshot"])

        record.provisional_scores = None
        try:
            if identity:
                source = [ReportSegmentRecord.model_validate(item) for item in odidb.list_owned_presentation_segments(
                    identity["evc_session_id"], identity["owner_user_id"], identity["pin_code"],
                )]
            else:
                source = snapshot.segments
            if source == snapshot.segments and snapshot.segments == record.report_segments:
                record.provisional_scores = _provisional_scores(source)
        except Exception:
            pass  # Provisional scores are optional even when persisted inputs diverge.
        record.presentation_status = "finishing"
        record.report_generation_status = "generating"
        record.report_generation_request_id = payload.request_id
        record.report_generation_error = None

    try:
        report = await _generate_from_snapshot(str(session_id), snapshot, provider)
        persistent_session_id = None
        if claim:
            state = _publish_report(identity, claim, report)
            report = _read_completed(state)
            persistent_session_id = state["odi_session_id"]
    except (Exception, asyncio.CancelledError) as exc:
        owns_failure = claim is None
        if claim:
            try:
                owns_failure = odidb.fail_report_context(
                    evc_session_id=str(session_id), lease_token=claim["lease_token"], error_code=type(exc).__name__,
                )
            except Exception:
                logger.exception("Could not release report lease")
        if owns_failure:
            async with store.locked_session(session_id, token) as record:
                if record.report_generation_status != "ready":
                    record.presentation_status = "finished"
                    record.report_generation_status = "failed"
                    record.report_generation_error = type(exc).__name__
        record_report_generation(
            session_id=str(session_id), request_id=str(payload.request_id), status="failed",
            latency_ms=(time.perf_counter() - started_at) * 1000, segment_count=len(snapshot.segments),
            word_count=sum(item.speech_metrics.word_count for item in snapshot.segments),
            generator=snapshot.generator, persistent=bool(claim), warning_codes=snapshot.warnings,
            error_code=type(exc).__name__,
        )
        raise

    async with store.locked_session(session_id, token) as record:
        _set_ready(record, report, persistent_session_id)
        response = _finish_response(record, payload.request_id)
        record_report_generation(
            session_id=str(session_id), request_id=str(payload.request_id), status="ready",
            latency_ms=(time.perf_counter() - started_at) * 1000, segment_count=len(snapshot.segments),
            word_count=report.generation.transcript_word_count, generator=report.generation.generator,
            persistent=bool(persistent_session_id), warning_codes=report.generation.warnings,
        )
        return response


async def get_session_report_status(
    *, session_id: UUID, token: str, store: SessionStore = session_store
) -> ReportStatusResponse:
    async with store.locked_session(session_id, token) as record:
        identity = _linked_identity(record)
        state = odidb.get_linked_report_state(**identity) if identity else None
        status, error = record.report_generation_status, record.report_generation_error
        if state:
            if state["status"] == "ready":
                _adopt_completed(record, state)
            status, error = state["status"], state.get("error_code")
            if status == "queued":
                status = "failed"
        return ReportStatusResponse(
            session_id=record.session_id, status=status, error=error,
            persistent_session_id=record.persistent_session_id,
            provisional_scores=record.provisional_scores, report=record.report_feedback,
        )


def _needs_qa_reassessment(question: QuestionFeedback) -> bool:
    if question.assessment_status in {"evaluated", "unassessable"} or question.assessment_retryable is False:
        return False
    return not (question.scores and any(value is not None for value in question.scores.model_dump().values()))


def _merge_qa_reassessment(report: ReportFeedback, history: list[QuestionAnswerEvidence], draft: ValidatedReportDraft) -> None:
    updated = _build_qa_feedback(history, report.duration.actual_seconds, draft, report.generation.language)
    if updated is None or report.qa_feedback is None:
        return
    by_index = {item.question_index: item for item in updated.questions}
    fields = {"evidence_id", "evidence_ids", "answer_quote", "assessment_status", "assessment_reason",
              "assessment_retryable", "scores", "strength", "improvement", "suggested_answer"}
    for index, current in enumerate(report.qa_feedback.questions):
        if current.question_index in by_index and _needs_qa_reassessment(current):
            patch = by_index[current.question_index].model_dump(include=fields)
            report.qa_feedback.questions[index] = QuestionFeedback.model_validate({**current.model_dump(), **patch})
    scores = []
    for current in report.qa_feedback.questions:
        values = [value for value in current.scores.model_dump().values() if value is not None] if current.scores else []
        if values:
            scores.append(sum(values)/len(values))
    report.qa_feedback.score = int(sum(scores)/len(scores)+0.5) if scores else None
    if updated.summary and scores:
        report.qa_feedback.summary = f"{len(scores)}개 문항의 답변을 평가했습니다."


def _merge_narrative_reassessment(report: ReportFeedback, baseline: ReportFeedback,
                                  narrative: ReportNarrativeOutput | AIInsight) -> None:
    new_insight = _resolve_ai_insight(narrative)
    for field in ("title", "description", "strengths", "improvements"):
        if getattr(report.ai_insight, field) == getattr(baseline.ai_insight, field):
            setattr(report.ai_insight, field, getattr(new_insight, field))
    if isinstance(narrative, ReportNarrativeOutput):
        original = {metric.id: metric.model_copy(deep=True) for metric in baseline.detail_analysis.content_metrics + baseline.detail_analysis.delivery_metrics}
        _apply_metric_narratives(baseline, narrative)
        generated = {metric.id: metric for metric in baseline.detail_analysis.content_metrics + baseline.detail_analysis.delivery_metrics}
        for metric in report.detail_analysis.content_metrics + report.detail_analysis.delivery_metrics:
            for field in ("reason", "coaching", "evidence_ids"):
                if getattr(metric, field) == getattr(original[metric.id], field):
                    setattr(metric, field, getattr(generated[metric.id], field))


async def _reassess_completed_report(identity: dict, pre_session: dict, request_id: UUID,
                                      provider: ReportInsightProvider | None, store: SessionStore) -> ReportFinishResponse:
    request = str(request_id)
    try:
        claim = odidb.claim_report_reassessment(**identity, request_id=request, lease_seconds=120)
    except odidb.ReportLeaseError as exc:
        raise ReportGenerationInProgressError(str(exc)) from exc
    if "lease_token" not in claim:
        state = claim
    else:
        lease = claim["lease_token"]
        try:
            report = _read_completed(claim)
            evc_id = identity["evc_session_id"]
            segments = [ReportSegmentRecord.model_validate(item) for item in odidb.list_owned_presentation_segments(
                evc_id, identity["owner_user_id"], identity["pin_code"])]
            source_valid = bool(segments) and len(segments) == report.generation.source_segment_count and [s.step for s in segments] == list(range(1, len(segments)+1))
            qa_state = odidb.get_presentation_qa(evc_id, owner_user_id=identity["owner_user_id"], pre_session_pin=identity["pin_code"])
            persisted = {turn.question_index: turn for turn in _transcribed_answers((qa_state or {}).get("answers", {}))}
            history = []
            for question in report.qa_feedback.questions if report.qa_feedback else []:
                if not _needs_qa_reassessment(question):
                    continue
                turn = persisted.get(question.question_index)
                if turn and (turn.answer != question.answer or turn.question != question.question or
                             (question.question_id and turn.question_id != question.question_id)):
                    question.assessment_status = "failed"
                    question.assessment_reason = "source_mismatch"
                    question.assessment_retryable = False
                    continue
                if not source_valid:
                    question.assessment_status = "failed"
                    question.assessment_reason = "source_unavailable"
                    question.assessment_retryable = False
                    continue
                history.append(turn or QuestionAnswerEvidence(question_index=question.question_index,
                    question_id=question.question_id, question=question.question, intent=question.intent,
                    source_steps=question.source_steps,
                    answer=question.answer, answer_duration_sec=question.answer_duration_sec,
                    answer_speech_rate_sps=question.answer_speech_rate_sps,
                    question_start_sec=question.question_start_sec, question_end_sec=question.question_end_sec,
                    answer_start_sec=question.answer_start_sec, answer_end_sec=question.answer_end_sec,
                    question_audio_duration_sec=question.question_audio_duration_sec))
            status = report.evaluation.narrative_status if report.evaluation else "failed"
            reactions = [ReportReactionRecord.model_validate(item) for item in odidb.list_presentation_reactions(evc_id)] if source_valid else []
            environment = (pre_session.get("template_snapshot") or {}).get("environment") or {}
            title = str(environment.get("title") or "Presentation")
            async def narrative_reassessment():
                if status != "failed" or not source_valid:
                    return None
                try:
                    return await generate_report_insight(
                        {**build_report_insight_payload(title, [], segments, reactions),
                         "language": report.generation.language or "ko-KR", "qa_history": [item.model_dump() for item in history]},
                        provider=provider, session_id=evc_id)
                except ReportInsightProviderError:
                    return None
            async def qa_reassessment():
                if history:
                    return await generate_targeted_qa(session_id=evc_id, history=history, segments=segments)
                return None
            narrative, draft = await asyncio.gather(narrative_reassessment(), qa_reassessment())
            if draft is not None:
                _merge_qa_reassessment(report, history, draft)
            if narrative is not None:
                baseline = aggregate_report(segments=segments, reactions=reactions,
                    planned_seconds=report.duration.planned_seconds, qa_seconds=report.duration.qa_seconds)
                _merge_narrative_reassessment(report, baseline, narrative)
                report.generation.warnings = [warning for warning in report.generation.warnings if warning != "ai_insight_fallback"]
                if "+openai-insight" not in report.generation.generator:
                    report.generation.generator += "+openai-insight"
                status = "complete"
            elif not source_valid and status == "failed":
                status = "unrecoverable"
            report.evaluation = report_evaluation(report.model_dump(), narrative_status=status)
            patch = report.model_dump(mode="json", include={"qa_feedback", "generation", "ai_insight", "detail_analysis", "evaluation"})
            state = odidb.finish_report_reassessment(**identity, request_id=request, lease_token=lease, feedback=patch)
        except (Exception, asyncio.CancelledError):
            try:
                odidb.finish_report_reassessment(**identity, request_id=request, lease_token=lease, feedback=None)
            except Exception:
                logger.exception("Could not release report reassessment lease")
            raise
    report = _read_completed(state)
    session_id = UUID(identity["evc_session_id"])
    async with store.locked_session_for_binding(session_id, identity["owner_user_id"], identity["pin_code"]) as record:
        if record is not None:
            _adopt_completed(record, state)
    return ReportFinishResponse(session_id=session_id, generated_at=report.generation.generated_at,
                                persistent_session_id=state["odi_session_id"], report=report)


async def recover_pre_session_report(
    *,
    pin_code: str,
    owner_user_id: str,
    request_id: UUID,
    planned_seconds: int = 0,
    qa_seconds: int = 0,
    provider: ReportInsightProvider | None = None,
    store: SessionStore = session_store,
) -> ReportFinishResponse:
    pre_session = odidb.get_pre_session_by_pin(pin_code)
    if pre_session is None:
        raise ReportSourceMissingError("pre-session does not exist")
    template_record = odidb.get_template(pre_session["template_id"])
    if template_record is None or str(template_record["owner_id"]) != str(owner_user_id):
        raise PermissionError("pre-session is not owned by the user")
    if not pre_session.get("session_id") and pre_session["state"] != "running":
        raise ReportGenerationError("pre-session is not recoverable")
    evc_session_id = odidb.get_evc_session_id_by_pre_session_pin(pin_code)
    if not evc_session_id:
        raise ReportSourceMissingError("persisted presentation segments do not exist")
    identity = {"pin_code": pin_code, "owner_user_id": owner_user_id, "template_id": pre_session["template_id"],
                "evc_session_id": evc_session_id}
    if pre_session.get("session_id"):
        return await _reassess_completed_report(identity, pre_session, request_id, provider, store)
    session_id = UUID(evc_session_id)
    async with store.locked_session_for_binding(session_id, owner_user_id, pin_code) as record:
        if (record is not None and record.pending_audio_recovery is not None) or odidb.get_pending_audio_recovery(evc_session_id, owner_user_id, pin_code):
            raise PendingAudioRecoveryError("Unresolved presentation audio must be recovered before completing the report")
        claim = _claim_report(identity, request_id)
        if claim is None:
            if record is not None and record.qa_lock.locked():
                raise ReportGenerationInProgressError("Q&A answer processing is not complete")
            segments = [ReportSegmentRecord.model_validate(item) for item in
                        odidb.list_owned_presentation_segments(evc_session_id, owner_user_id, pin_code)]
            reactions = [ReportReactionRecord.model_validate(item)
                         for item in odidb.list_presentation_reactions(evc_session_id)]
            if not segments:
                raise ReportSourceMissingError("persisted presentation segments do not exist")
            if [item.step for item in segments] != list(range(1, len(segments) + 1)):
                raise ReportSourceMissingError("incomplete persisted presentation segments")
            qa_state = odidb.get_presentation_qa(evc_session_id, owner_user_id=owner_user_id, pre_session_pin=pin_code)
            qa_history = _transcribed_answers((qa_state or {}).get("answers", {}))
            qa_state = qa_state or {}
            template_snapshot = pre_session.get("template_snapshot") or template_record.get("template") or {}
            environment = template_snapshot.get("environment") or {}
            completion = _qa_completion(qa_state.get("requested_count", environment.get("question_count", template_snapshot.get("qa_count"))),
                qa_state.get("initial_count"), len(qa_state.get("questions", [])), len(qa_history),
                qa_state.get("generation_error"))
            environment = (pre_session.get("template_snapshot") or template_record.get("template") or {}).get("environment") or {}
            warnings = ["recovered_from_persistent_segments"]
            if not qa_state:
                warnings.append("qa_history_unavailable")
            snapshot = _new_snapshot(
                title=str(environment.get("title") or ("Presentation" if language_tag(environment.get("speech_language") or environment.get("language")) == "en-US" else "발표")), slides=[], segments=segments, reactions=reactions,
                speech_language=language_tag(environment.get("speech_language") or environment.get("language")),
                qa_history=qa_history, qa_completion=completion, planned_seconds=environment.get("duration_seconds") or planned_seconds, qa_seconds=qa_seconds, stt_provider=None,
                warnings=warnings, generator="deterministic-v2-recovery", provider=provider,
            )
            claim = _claim_report(identity, request_id, snapshot)
        if record is not None and claim["status"] != "ready":
            record.presentation_status = "finishing"
            record.report_generation_status = "generating"
            record.report_generation_request_id = request_id
            record.report_generation_error = None

    if claim["status"] == "ready":
        state = claim
    else:
        try:
            snapshot = _ReportSnapshot.model_validate(claim["snapshot"])
            report = await _generate_from_snapshot(evc_session_id, snapshot, provider)
            state = _publish_report(identity, claim, report)
        except (Exception, asyncio.CancelledError) as exc:
            async with store.locked_session_for_binding(session_id, owner_user_id, pin_code) as record:
                try:
                    owns_failure = odidb.fail_report_context(
                        evc_session_id=evc_session_id, lease_token=claim["lease_token"], error_code=type(exc).__name__,
                    )
                except Exception:
                    logger.exception("Could not release report lease")
                else:
                    if owns_failure and record is not None:
                        record.presentation_status = "finished"
                        record.report_generation_status = "failed"
                        record.report_generation_error = type(exc).__name__
            raise
    report = _read_completed(state)
    async with store.locked_session_for_binding(session_id, owner_user_id, pin_code) as record:
        if record is not None:
            _adopt_completed(record, state)
    return ReportFinishResponse(
        session_id=session_id, generated_at=report.generation.generated_at,
        persistent_session_id=state["odi_session_id"], report=report,
    )
