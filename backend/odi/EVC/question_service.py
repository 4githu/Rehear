from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import UUID

from .config import EVC_MIN_TRANSCRIPT_CHARS
from .question_generation import QuestionGenerationProvider, QuestionGenerationProviderError, generate_questions
from .question_context import presentation_question_context
from .schema import GeneratedQuestionSet, QuestionGenerationResponse, QuestionListResponse
from .session_store import PendingAudioRecoveryError, SessionStore, session_store
from .qa_persistence import persist_qa_state


class QuestionGenerationError(RuntimeError):
    pass


class TranscriptTooShortError(QuestionGenerationError):
    pass


class QuestionGenerationInProgressError(QuestionGenerationError):
    pass


class QuestionsNotGeneratedError(QuestionGenerationError):
    pass


_generation_tasks: set[asyncio.Task] = set()


def _task_finished(task: asyncio.Task) -> None:
    _generation_tasks.discard(task)
    if not task.cancelled():
        task.exception()


async def generate_session_questions(
    *,
    session_id: UUID,
    token: str,
    request_id: UUID,
    question_count: int,
    provider: QuestionGenerationProvider | None = None,
    store: SessionStore = session_store,
    min_transcript_chars: int = EVC_MIN_TRANSCRIPT_CHARS,
) -> QuestionGenerationResponse:
    async with store.locked_session(session_id, token) as record:
        if record.question_requested_count is not None and record.question_requested_count != question_count:
            raise ValueError("Question count does not match the session's requested count")
        cached = record.question_response_cache.get(request_id)
        if cached is not None:
            return cached
        if record.question_generation_status == "ready":
            response = _response_for(record)
            _cache_response(record, request_id, response)
            return response
        if record.question_generation_status == "generating":
            raise QuestionGenerationInProgressError("questions are already being generated")
        if (record.question_generation_status == "failed" and record.question_generation_request_id == request_id
                and record.question_generation_pending_result is None and record.question_generated_at is not None):
            return _response_for(record)
        if record.pending_audio_recovery is not None:
            raise PendingAudioRecoveryError("Recover unfinished presentation audio before generating questions")
        segments = record.transcript_segments
        record.question_requested_count = question_count
        record.question_generation_request_id = request_id
        transcript = "\n".join(item.text for item in segments).strip()
        if not segments or len(transcript) < min_transcript_chars:
            record.question_generation_status = "failed"
            record.question_generation_error = "transcript_too_short"
            record.question_generation_retryable = False
            record.question_generated_at = datetime.now(timezone.utc)
            record.presentation_status = "finished"
            persist_qa_state(record)
            raise TranscriptTooShortError(
                f"presentation transcript must contain at least {min_transcript_chars} characters"
            )
        record.presentation_status = "finishing"
        record.question_generation_status = "generating"
        record.question_generation_error = None
        record.question_generation_retryable = False
        record.question_generated_at = None
        pending = record.question_generation_pending_result
        payload = {
            **presentation_question_context(record),
            "audience_profiles": [
                {"agent_id": item.agent_id, "profile": item.profile.model_dump()}
                for item in record.audiences
            ],
            "question_count": question_count,
            "language": record.speech_language or "ko-KR",
        }
        try:
            persist_qa_state(record)
        except Exception:
            record.question_generation_status = "failed"
            record.presentation_status = "finished"
            record.question_generation_error = "question_persistence_failed"
            record.question_generation_retryable = True
            raise
        task = asyncio.create_task(_complete_generation(
            session_id, token, request_id, payload, provider, store, pending,
        ))
        _generation_tasks.add(task)
        task.add_done_callback(_task_finished)
    # A lost HTTP response must not abandon a valid provider result or leave a generating lock.
    return await asyncio.shield(task)


async def _complete_generation(session_id, token, request_id, payload, provider, store, pending):
    try:
        generated = pending if pending is not None else await generate_questions(payload, provider=provider)
    except QuestionGenerationProviderError as error:
        generated = GeneratedQuestionSet(questions=[], failure_reason=error.reason, retryable=error.retryable)
    except asyncio.CancelledError:
        async with store.locked_session(session_id, token) as record:
            record.question_generation_status = "failed"
            record.question_generation_error = "question_generation_interrupted"
            record.question_generation_retryable = True
            record.presentation_status = "finished"
            record.question_generated_at = datetime.now(timezone.utc)
            persist_qa_state(record)
        raise
    except Exception:
        generated = GeneratedQuestionSet(questions=[], failure_reason="question_generation_failed", retryable=True)

    async with store.locked_session(session_id, token) as record:
        generated_at = datetime.now(timezone.utc)
        status = "ready" if generated.questions else "failed"
        reason = generated.failure_reason or ("question_validation_failed" if not generated.questions else None)
        record.question_generation_pending_result = generated
        try:
            persist_qa_state(record, questions=generated.questions, generated_at=generated_at, generation={
                "generation_status": status, "generation_error": reason, "generation_retryable": generated.retryable,
                "initial_count": len(generated.questions),
            })
        except Exception:
            record.question_generation_status = "failed"
            record.question_generation_error = "question_persistence_failed"
            record.question_generation_retryable = True
            record.presentation_status = "finished"
            raise
        record.question_generation_pending_result = None
        record.generated_questions = generated.questions
        record.question_initial_count = len(generated.questions)
        record.question_generated_at = generated_at
        record.presentation_status = "finished"
        record.question_generation_status = status
        record.question_generation_error = reason
        record.question_generation_retryable = generated.retryable
        response = _response_for(record)
        _cache_response(record, request_id, response)
        return response


async def list_session_questions(
    *,
    session_id: UUID,
    token: str,
    store: SessionStore = session_store,
) -> QuestionListResponse:
    async with store.locked_session(session_id, token) as record:
        if record.question_generation_status == "generating":
            raise QuestionGenerationInProgressError("questions are being generated")
        if record.question_generation_status not in ("ready", "failed") or record.question_generated_at is None:
            raise QuestionsNotGeneratedError("questions have not been generated")
        response = _response_for(record)
        return QuestionListResponse(session_id=record.session_id, total=len(response.questions),
            status=response.status, questions=response.questions, requested_count=response.requested_count,
            reason=response.reason, retryable=response.retryable)


def _response_for(record) -> QuestionGenerationResponse:
    assert record.question_generated_at is not None
    count = len(record.generated_questions)
    requested = record.question_requested_count or count
    status = "unavailable" if not count else ("partial" if count < requested else "ready")
    return QuestionGenerationResponse(
        session_id=record.session_id, generated_at=record.question_generated_at, questions=record.generated_questions,
        status=status, requested_count=requested, reason=record.question_generation_error,
        retryable=record.question_generation_retryable if not count else False,
    )


def _cache_response(record, request_id: UUID, response: QuestionGenerationResponse) -> None:
    record.question_response_cache[request_id] = response
    _cache = record.question_response_cache
    _cache.move_to_end(request_id)
    while len(_cache) > 32:
        _cache.popitem(last=False)
