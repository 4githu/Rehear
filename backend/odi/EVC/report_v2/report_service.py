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

from .report_aggregation import aggregate_report
from .report_draft import ValidatedReportDraft, project_report_draft
from .report_generation import (
    ReportInsightProvider,
    ReportInsightProviderError,
    ReportPolicyMode,
    _POLICY_PROMPT_VERSION,
    build_report_insight_payload,
    current_report_policy_mode,
    generate_policy_report,
    generate_report_insight,
)
from .report_policy import ReportPolicy, load_report_policy
from .report_schema import (
    AIInsight,
    QASessionFeedback,
    QuestionFeedback,
    ReportFeedback,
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
    OPENAI_EVC_MODEL,
    OPENAI_EVC_REASONING_EFFORT,
)
from ..session_store import SessionRecord, SessionStore, session_store
from ..observability import logger, record_report_generation
from ..schema import SlideInfo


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
        "timeout": EVC_LLM_TIMEOUT_S, "retries": EVC_PROVIDER_RETRIES,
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
            question_index=int(index), question=answer["question"], intent=answer.get("intent"), answer=transcript,
            answer_duration_sec=answer.get("answer_duration_s"),
        ))
    return history


def _build_qa_feedback(
    history: list[QuestionAnswerEvidence],
    presentation_seconds: int,
    draft: ValidatedReportDraft | None,
) -> QASessionFeedback | None:
    if not history:
        return None
    assessments = {item.question_index: item for item in draft.qa_assessments} if draft else {}
    elapsed = float(presentation_seconds)
    questions: list[QuestionFeedback] = []
    question_scores = []
    for item in history:
        duration = item.answer_duration_sec
        assessment = assessments.get(item.question_index)
        if assessment is not None:
            scores = [score for score in assessment.scores.model_dump().values() if score is not None]
            if scores:
                question_scores.append(sum(scores) / len(scores))
        questions.append(QuestionFeedback(
            question_index=item.question_index,
            question=item.question,
            intent=item.intent,
            time_sec=elapsed,
            answer=item.answer,
            answer_duration_sec=duration,
            scores=assessment.scores if assessment else None,
            strength=assessment.strength if assessment else None,
            improvement=assessment.improvement if assessment else None,
            suggested_answer=assessment.suggested_answer if assessment else None,
        ))
        elapsed += duration or 0.0
    durations = [item.answer_duration_sec for item in history if item.answer_duration_sec is not None]
    average = sum(durations) / len(durations) if durations else None
    summary = (
        f"{len(question_scores)}개 문항의 답변을 평가했습니다."
        if question_scores
        else "질문과 답변 기록을 확인할 수 있습니다. 문항별 점수는 평가 근거가 있는 경우에만 표시됩니다."
    )
    return QASessionFeedback(
        score=int(sum(question_scores) / len(question_scores) + 0.5) if question_scores else None,
        summary=summary,
        average_answer_seconds=round(average, 1) if average is not None else None,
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
) -> ReportFeedback:
    async def legacy_narrative() -> ReportNarrativeOutput | AIInsight | None:
        if not provider_setup_matches or (provider is None and not provider_setting("OPENAI_API_KEY")):
            return None
        try:
            return await generate_report_insight(
                {**build_report_insight_payload(title, slides, segments, reactions),
                 "qa_history": [item.model_dump() for item in qa_history]},
                provider=provider,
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
                                   mode=mode, policy=policy, qa_history=qa_history),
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
    report.qa_history = qa_history
    report.qa_feedback = _build_qa_feedback(qa_history, report.duration.actual_seconds,
                                            candidate if mode == "active" else None)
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
    report = ReportFeedback.model_validate(state["feedback"])
    if report.qa_feedback and not report.qa_history:
        report.qa_history = [
            QuestionAnswerEvidence(question_index=item.question_index, question=item.question, intent=item.intent,
                                   answer=item.answer, answer_duration_sec=item.answer_duration_sec)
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
    if (record.persistent_session_id != state["odi_session_id"] or record.report_feedback is None
            or record.report_generation_status != "ready"):
        record.provisional_scores = None
        record.report_response_cache.clear()
        _set_ready(record, _read_completed(state), state["odi_session_id"])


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
    )
    report.generation.stt_provider = snapshot.stt_provider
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
            snapshot = _new_snapshot(
                title=record.presentation_title, slides=[item.model_copy(deep=True) for item in record.slides],
                segments=[item.model_copy(deep=True) for item in record.report_segments],
                reactions=[item.model_copy(deep=True) for item in record.report_reactions],
                qa_history=_transcribed_answers(record.qa_answers), planned_seconds=payload.planned_seconds,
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
    if pre_session.get("session_id"):
        raise ReportGenerationError("pre-session already has a completed report")
    if pre_session["state"] != "running":
        raise ReportGenerationError("pre-session is not recoverable")
    evc_session_id = odidb.get_evc_session_id_by_pre_session_pin(pin_code)
    if not evc_session_id:
        raise ReportSourceMissingError("persisted presentation segments do not exist")
    identity = {"pin_code": pin_code, "owner_user_id": owner_user_id, "template_id": pre_session["template_id"],
                "evc_session_id": evc_session_id}
    session_id = UUID(evc_session_id)
    async with store.locked_session_for_binding(session_id, owner_user_id, pin_code) as record:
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
            environment = (pre_session.get("template_snapshot") or template_record.get("template") or {}).get("environment") or {}
            warnings = ["recovered_from_persistent_segments"]
            if qa_state is None:
                warnings.append("qa_history_unavailable")
            snapshot = _new_snapshot(
                title=str(environment.get("title") or "발표"), slides=[], segments=segments, reactions=reactions,
                qa_history=qa_history, planned_seconds=planned_seconds, qa_seconds=qa_seconds, stt_provider=None,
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
