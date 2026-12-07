from __future__ import annotations

import asyncio
import os
import time
from datetime import datetime, timezone
from uuid import UUID

from odi.db import odidb

from .coaching import CoachingProvider, generate_coaching
from .report_aggregation import aggregate_report
from .report_generation import (
    ReportInsightProvider,
    ReportInsightProviderError,
    build_report_insight_payload,
    generate_report_insight,
)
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
from ..session_store import SessionStore, session_store
from ..stream_state import require_sealed_audio
from ..observability import record_report_generation


class ReportGenerationError(RuntimeError):
    pass


class ReportGenerationInProgressError(ReportGenerationError):
    pass


class ReportNotGeneratedError(ReportGenerationError):
    pass


class ReportSourceMissingError(ReportGenerationError):
    pass


def _provisional_scores(segments: list[ReportSegmentRecord]) -> ProvisionalScores | None:
    if not segments:
        return None
    report = aggregate_report(segments=segments)
    return ProvisionalScores(
        source_segment_count=len(segments), overall_score=report.score.overall_score,
        **report.score_card.scores.model_dump(),
    )


def _build_qa_feedback(
    history: list[QuestionAnswerEvidence],
    presentation_seconds: int,
) -> QASessionFeedback | None:
    if not history:
        return None
    elapsed = float(presentation_seconds)
    questions: list[QuestionFeedback] = []
    for item in history:
        duration = item.answer_duration_sec
        questions.append(QuestionFeedback(
            question_index=item.question_index,
            question=item.question,
            intent=item.intent,
            time_sec=elapsed,
            answer=item.answer,
            answer_duration_sec=duration,
        ))
        elapsed += duration or 0.0
    durations = [item.answer_duration_sec for item in history if item.answer_duration_sec is not None]
    average = sum(durations) / len(durations) if durations else None
    return QASessionFeedback(
        summary="질문과 답변 기록을 확인할 수 있습니다. 문항별 점수는 평가 근거가 있는 경우에만 표시됩니다.",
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


def _persist_report(record, feedback: dict) -> str | None:
    if record.pre_session_pin:
        if not record.owner_user_id or not record.template_id:
            raise ReportSourceMissingError("linked EVC session is missing ownership metadata")
        return odidb.finish_linked_pre_session(
            pin_code=record.pre_session_pin,
            user_id=record.owner_user_id,
            template_id=record.template_id,
            feedback=feedback,
        )
    return None


async def finish_session_with_report(
    *,
    session_id: UUID,
    token: str,
    payload: ReportFinishRequest,
    provider: ReportInsightProvider | None = None,
    coaching_provider: CoachingProvider | None = None,
    store: SessionStore = session_store,
) -> ReportFinishResponse:
    started_at = time.perf_counter()
    async with store.locked_session(session_id, token) as record:
        require_sealed_audio(record)
        cached = record.report_response_cache.get(payload.request_id)
        if cached is not None:
            return cached
        if record.report_generation_status == "ready" and record.report_feedback:
            response = ReportFinishResponse(
                session_id=record.session_id,
                generated_at=record.report_generated_at or record.updated_at,
                persistent_session_id=record.persistent_session_id,
                provisional_scores=record.provisional_scores,
                report=record.report_feedback,
            )
            _cache_response(record, payload.request_id, response)
            return response
        if record.report_generation_status == "generating":
            raise ReportGenerationInProgressError("report is already being generated")
        if record.qa_lock.locked() or any(not v.get("response") for v in record.qa_answers.values()):
            raise ReportGenerationInProgressError("Q&A answer processing is not complete")
        if not record.report_segments:
            raise ReportSourceMissingError("no analyzed presentation segments are available")
        if [item.step for item in record.report_segments] != list(range(1, record.step + 1)):
            record.provisional_scores = None
            raise ReportSourceMissingError("incomplete analyzed presentation segments")

        qa_history = [QuestionAnswerEvidence(
                          question_index=k,
                          question=v["question"],
                          intent=v.get("intent"),
                          answer=v["transcript"],
                          answer_duration_sec=v.get("answer_duration_s"),
                      )
                      for k, v in sorted(record.qa_answers.items()) if v.get("response")]
        title = record.presentation_title
        slides = list(record.slides)
        segments = [item.model_copy(deep=True) for item in record.report_segments]
        # Freeze scores under the same lock as the source snapshot, before any
        # provider call. Never persist these as a completed report.
        record.provisional_scores = None
        try:
            source = segments
            if record.pre_session_pin:
                if not record.owner_user_id:
                    raise ValueError("missing segment owner")
                source = [ReportSegmentRecord.model_validate(item) for item in
                    odidb.list_owned_presentation_segments(str(record.session_id),
                        record.owner_user_id, record.pre_session_pin)]
                # Do not score a partial, stale or foreign persistence snapshot.
                if source != segments:
                    raise ValueError("segment snapshot mismatch")
            record.provisional_scores = _provisional_scores(source)
        except Exception:
            # Provisional scores are optional and must not block final generation.
            record.provisional_scores = None
        reactions = [item.model_copy(deep=True) for item in record.report_reactions]
        stream = getattr(record, "audio_stream", None)
        seal = stream.seal if stream is not None else None
        source_version = str(seal.seal_id) if seal is not None else f"report-snapshot.v1:{segments[-1].step}"
        missing_ranges = tuple({"first_seq": first, "last_seq": last} for first, last in seal.missing) if seal is not None else ()
        persistence_record = record
        if record.pre_session_pin:
            job = odidb.start_report_job(
                evc_session_id=str(record.session_id),
                request_id=str(payload.request_id),
            )
            if job.get("status") == "ready":
                stored = odidb.get_presentation_report(str(record.session_id))
                if stored:
                    report = ReportFeedback.model_validate(stored["feedback"])
                    # The completed report may have been generated by another
                    # worker from a different snapshot; do not attach ours.
                    record.provisional_scores = None
                    record.report_feedback = report
                    record.presentation_status = "finished"
                    record.report_generation_status = "ready"
                    record.persistent_session_id = stored.get("odi_session_id")
                    record.report_generated_at = report.generation.generated_at
                    response = ReportFinishResponse(
                        session_id=record.session_id,
                        generated_at=report.generation.generated_at,
                        persistent_session_id=record.persistent_session_id,
                        provisional_scores=record.provisional_scores,
                        report=report,
                    )
                    _cache_response(record, payload.request_id, response)
                    return response
        record.presentation_status = "finishing"
        record.report_generation_status = "generating"
        record.report_generation_request_id = payload.request_id
        record.report_generation_error = None

    warnings: list[str] = []
    generator = "deterministic-v2"

    async def generate_narrative():
        if provider is None and not os.getenv("OPENAI_API_KEY"):
            return None
        try:
            return await generate_report_insight(
                {**build_report_insight_payload(title, slides, segments, reactions),
                 "qa_history": [v.model_dump() for v in qa_history]},
                provider=provider,
            )
        except ReportInsightProviderError:
            warnings.append("ai_insight_fallback")
            return None

    try:
        coaching = None
        if payload.coaching_rubric:
            async with asyncio.TaskGroup() as tasks:
                narrative_task = tasks.create_task(generate_narrative())
                coaching_task = tasks.create_task(generate_coaching(
                    segments, slides, qa_history, source_version=source_version,
                    missing_ranges=missing_ranges, provider=coaching_provider,
                ))
            narrative, coaching = narrative_task.result(), coaching_task.result()
        else:
            narrative = await generate_narrative()
        if narrative is not None:
            generator = "deterministic-v2+openai-insight"
        report = aggregate_report(
            segments=segments,
            planned_seconds=payload.planned_seconds,
            qa_seconds=payload.qa_seconds,
            insight=_resolve_ai_insight(narrative),
            generator=generator,
            extra_warnings=warnings,
            reactions=reactions,
        )
        if isinstance(narrative, ReportNarrativeOutput):
            _apply_metric_narratives(report, narrative)
        report.qa_history = qa_history
        report.qa_feedback = _build_qa_feedback(qa_history, report.duration.actual_seconds)
        report.generation.stt_provider = persistence_record.stt_provider_name
        if coaching is not None:
            report.coaching = coaching
        feedback_json = report.model_dump(mode="json")
        async with store.locked_session(session_id, token) as record:
            persistent_session_id = None
            if record.pre_session_pin:
                persistent_session_id = odidb.finish_linked_pre_session(
                    pin_code=record.pre_session_pin,
                    user_id=record.owner_user_id,
                    template_id=record.template_id,
                    feedback=feedback_json,
                    evc_session_id=str(record.session_id),
                    report_request_id=str(payload.request_id),
                )
            else:
                persistent_session_id = _persist_report(record, feedback_json)
            generated_at = report.generation.generated_at
            record.presentation_status = "finished"
            record.report_generation_status = "ready"
            record.report_generation_error = None
            record.report_feedback = report
            record.report_generated_at = generated_at
            record.persistent_session_id = persistent_session_id
            response = ReportFinishResponse(
                session_id=record.session_id,
                generated_at=generated_at,
                persistent_session_id=persistent_session_id,
                provisional_scores=record.provisional_scores,
                report=report,
            )
            _cache_response(record, payload.request_id, response)
    except (Exception, asyncio.CancelledError) as exc:
        if persistence_record.pre_session_pin:
            try:
                odidb.fail_report_job(str(payload.request_id), type(exc).__name__)
            except Exception:
                pass  # Preserve the original error and update in-memory status.
        async with store.locked_session(session_id, token) as record:
            record.presentation_status = "finished"
            record.report_generation_status = "failed"
            record.report_generation_error = type(exc).__name__
        record_report_generation(
            session_id=str(session_id),
            request_id=str(payload.request_id),
            status="failed",
            latency_ms=(time.perf_counter() - started_at) * 1000,
            segment_count=len(segments),
            word_count=sum(item.speech_metrics.word_count for item in segments),
            generator=generator,
            persistent=bool(persistence_record.pre_session_pin),
            warning_codes=warnings,
            error_code=type(exc).__name__,
        )
        raise

    record_report_generation(
        session_id=str(session_id),
        request_id=str(payload.request_id),
        status="ready",
        latency_ms=(time.perf_counter() - started_at) * 1000,
        segment_count=len(segments),
        word_count=report.generation.transcript_word_count,
        generator=report.generation.generator,
        persistent=bool(persistent_session_id),
        warning_codes=report.generation.warnings,
    )
    return response


async def get_session_report_status(
    *, session_id: UUID, token: str, store: SessionStore = session_store
) -> ReportStatusResponse:
    async with store.locked_session(session_id, token) as record:
        return ReportStatusResponse(
            session_id=record.session_id,
            status=record.report_generation_status,
            persistent_session_id=record.persistent_session_id,
            error=record.report_generation_error,
            provisional_scores=record.provisional_scores,
            report=record.report_feedback,
        )


def _cache_response(record, request_id: UUID, response: ReportFinishResponse) -> None:
    record.report_response_cache[request_id] = response
    record.report_response_cache.move_to_end(request_id)
    while len(record.report_response_cache) > 32:
        record.report_response_cache.popitem(last=False)


async def recover_pre_session_report(
    *,
    pin_code: str,
    owner_user_id: str,
    request_id: UUID,
    planned_seconds: int = 0,
    qa_seconds: int = 0,
    provider: ReportInsightProvider | None = None,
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
    segments = [
        ReportSegmentRecord.model_validate(item)
        for item in odidb.list_presentation_segments(evc_session_id)
    ]
    reactions = [
        ReportReactionRecord.model_validate(item)
        for item in odidb.list_presentation_reactions(evc_session_id)
    ]
    if not segments:
        raise ReportSourceMissingError("persisted presentation segments do not exist")
    if [item.step for item in segments] != list(range(1, len(segments) + 1)):
        raise ReportSourceMissingError("incomplete persisted presentation segments")
    qa_state = odidb.get_presentation_qa(evc_session_id, owner_user_id=owner_user_id, pre_session_pin=pin_code)
    answers = (qa_state or {}).get("answers", {})
    if any(not answer.get("response") for answer in answers.values()):
        raise ReportGenerationInProgressError("persisted Q&A answer processing is not complete")
    qa_history = [QuestionAnswerEvidence(question_index=int(k), question=v["question"],
        intent=v.get("intent"), answer=v["transcript"], answer_duration_sec=v.get("answer_duration_s"))
        for k, v in sorted(answers.items(), key=lambda item: int(item[0]))]
    environment = (pre_session.get("template_snapshot") or template_record.get("template") or {}).get("environment") or {}
    title = str(environment.get("title") or "발표")
    odidb.start_report_job(evc_session_id=evc_session_id, request_id=str(request_id))
    narrative = None
    warnings = ["recovered_from_persistent_segments"]
    if qa_state is None:
        warnings.append("qa_history_unavailable")
    generator = "deterministic-v2-recovery"
    if provider is not None or os.getenv("OPENAI_API_KEY"):
        try:
            narrative = await generate_report_insight(
                {**build_report_insight_payload(title, [], segments, reactions),
                 "qa_history": [q.model_dump() for q in qa_history]}, provider=provider
            )
            generator += "+openai-insight"
        except ReportInsightProviderError:
            warnings.append("ai_insight_fallback")
    try:
        report = aggregate_report(
            segments=segments,
            planned_seconds=planned_seconds,
            qa_seconds=qa_seconds,
            insight=_resolve_ai_insight(narrative),
            generator=generator,
            extra_warnings=warnings,
            reactions=reactions,
        )
        if isinstance(narrative, ReportNarrativeOutput):
            _apply_metric_narratives(report, narrative)
        report.qa_history = qa_history
        report.qa_feedback = _build_qa_feedback(qa_history, report.duration.actual_seconds)
        persistent_session_id = odidb.finish_linked_pre_session(
            pin_code=pin_code,
            user_id=owner_user_id,
            template_id=pre_session["template_id"],
            feedback=report.model_dump(mode="json"),
            evc_session_id=evc_session_id,
            report_request_id=str(request_id),
        )
    except Exception as exc:
        odidb.fail_report_job(str(request_id), type(exc).__name__)
        raise
    return ReportFinishResponse(
        session_id=UUID(evc_session_id),
        generated_at=report.generation.generated_at,
        persistent_session_id=persistent_session_id,
        report=report,
    )
