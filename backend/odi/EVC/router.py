from __future__ import annotations

import asyncio
import logging
import json

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, File, Form, Header, HTTPException, UploadFile, Request
from pydantic import TypeAdapter, ValidationError
from fastapi.responses import Response
from .answer_service import submit_answer, checked_question
from .schema import QuestionAnswerTiming
from .audience_config import resolve_product_audience_count, validate_product_audience_count, validate_audience_placements
from .azure_speech import synthesize, MAX_WAV_BYTES
from .question_speech import synthesize_question, resolve_azure_question_voice

from .config import EVC_TRANSCRIPT_RETENTION_DAYS, EVC_UPLOAD_DIR, PRODUCT_STT_PROVIDER
from odi.operator_secrets import provider_setting
from .reaction_scheduler import ReactionRequest, ReactionResponse
from .playback_policy import PlaybackClockError
from .presentation_settings import read_presentation_timing, normalize_presentation_language
from .provider_execution import ProviderCapacityError
from .observability import record_reaction_tick
from .report_schema import ReportReactionRecord
from odi.db import odidb
from .evaluation import EvaluationProviderError, EvaluationProviderConfigurationError
from .inputs import (
    InputValidationError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
    extract_slides,
    normalize_contract_setting,
    normalize_segment_context,
    save_slide_upload,
    temporary_audio_file,
)
from .pipeline import (
    ClientTimeRegressionError,
    PresentationFinishedError,
    StepConflictError,
    create_pipeline_session,
    read_pipeline_session,
    update_pipeline,
)
from .schema import (
    AudiencePlacement,
    EVCUpdateResponseV2,
    SessionResponseV2,
    SmartStartOptions,
    SmartStartResponseV2,
    QuestionGenerationRequest,
    QuestionGenerationResponse,
    QuestionListResponse,
    UtterancePosition,
)
from .session_store import (
    InvalidSessionTokenError,
    PendingAudioRecoveryError,
    SessionCapacityError,
    SessionNotFoundError,
    session_store,
)
from .speech2text import (
    STTProviderConfigurationError,
    STTProviderError,
    STTTimeoutError,
    STTUnverifiedEmptyTranscriptError,
    validate_provider_configuration,
)
from .question_generation import QuestionGenerationProviderError
from .question_service import (
    QuestionGenerationInProgressError,
    QuestionsNotGeneratedError,
    TranscriptTooShortError,
    generate_session_questions,
    list_session_questions,
)
from .report_schema import ReportFinishRequest, ReportFinishResponse, ReportStatusResponse
from .report_service import (
    ReportGenerationInProgressError,
    ReportNotGeneratedError,
    ReportSourceMissingError,
    finish_session_with_report,
    get_session_report_status,
)
from odi.db import odidb


_report_tasks: set[asyncio.Task] = set()
_logger = logging.getLogger(__name__)


def _report_task_finished(task: asyncio.Task) -> None:
    _report_tasks.discard(task)
    if not task.cancelled():
        error = task.exception()
        if error is not None:
            _logger.warning("Report generation task failed: %s", type(error).__name__)


router = APIRouter(
    prefix="/xreal_rehear/evc",
    tags=["xreal-rehear-evc"],
)


@router.post("/smart-start", response_model=SmartStartResponseV2)
async def smart_start(
    presentation_title: str = Form(...),
    topic_interest: str = Form("middle"),
    prior_knowledge: str = Form("middle"),
    slide_file: UploadFile | None = File(None),
    seed: int | None = Form(None),
    pre_session_pin: str | None = Form(None),
    independent_reactions: bool = Form(False),
    audience_count: str | None = Form(None),
    audience_layout: str | None = Form(None),
    expected_slide_count: int | None = Form(None, ge=1),
    file_bundle_id: str | None = Form(None),
    planned_seconds: int | None = Form(None, ge=1, le=86400),
    qa_requested_count: int | None = Form(None, ge=0, le=5),
    speech_language: str | None = Form(None),
):
    stored_slide: Path | None = None
    try:
        explicit_count = None
        if audience_count is not None:
            if not audience_count.isascii() or not audience_count.isdecimal():
                raise ValueError("audience_count must be an integer")
            explicit_count = validate_product_audience_count(int(audience_count))
        options = SmartStartOptions(
            independent_reactions=independent_reactions,
            audience_count=explicit_count if explicit_count is not None else 6,
            presentation_title=presentation_title,
            topic_interest=normalize_contract_setting(topic_interest),
            prior_knowledge=normalize_contract_setting(prior_knowledge),
            seed=seed,
            speech_language=normalize_presentation_language(speech_language) if speech_language is not None else None,
        )
        slides = []
        if slide_file is not None:
            stored_slide = await save_slide_upload(slide_file, EVC_UPLOAD_DIR)
            slides = extract_slides(stored_slide)
        owner_user_id = None
        template_id = None
        selected_stt_provider = PRODUCT_STT_PROVIDER
        selected_evaluation_provider = provider_setting("EVC_EVALUATION_PROVIDER", "gpt").strip().lower()
        environment = {}
        normalized_pin = pre_session_pin.strip() if pre_session_pin else None
        if normalized_pin:
            if len(normalized_pin) != 4 or not normalized_pin.isdigit():
                raise HTTPException(422, detail={"code": "invalid_pre_session_pin", "message": "pre-session PIN must contain four digits"})
            pre_session = odidb.get_pre_session_by_pin(normalized_pin)
            if pre_session is None:
                raise HTTPException(404, detail={"code": "pre_session_not_found", "message": "pre-session does not exist"})
            if pre_session["state"] != "waiting" or pre_session.get("session_id"):
                raise HTTPException(409, detail={"code": "pre_session_unavailable", "message": "pre-session is not available"})
            template_record = odidb.get_template(pre_session["template_id"])
            if template_record is None:
                raise HTTPException(404, detail={"code": "template_not_found", "message": "pre-session template does not exist"})
            owner_user_id = str(template_record["owner_id"])
            template_id = str(pre_session["template_id"])
            snapshot = pre_session.get("template_snapshot")
            options.audience_count = resolve_product_audience_count(snapshot)
            if explicit_count is not None and explicit_count != options.audience_count:
                raise ValueError("Unity audience_count does not match the PIN snapshot")
            # Preserve legacy title/material/trait fallback; count above comes
            # exclusively from the PIN-bound snapshot, even when it is absent.
            snapshot = snapshot or template_record["template"]
            if snapshot.get("type") == "interview":
                raise HTTPException(422, "면접 VR 연습은 준비 중입니다.")
            options.planned_seconds, options.qa_requested_count = read_presentation_timing(snapshot)
            environment = snapshot.get("environment") or {}
            if environment.get("place") not in (None, "세미나실", "회의실"):
                raise ValueError("지원되는 발표 환경인 세미나실을 선택해 주세요.")
            pin_language = normalize_presentation_language(environment.get("speech_language") or environment.get("language"))
            if options.speech_language is not None and options.speech_language != pin_language:
                raise ValueError("Unity speech language does not match the PIN snapshot")
            options.speech_language = pin_language
            audience = snapshot.get("audience") or {}
            options.presentation_title = str(environment.get("title") or environment.get("company_name") or presentation_title)
            options.topic_interest = normalize_contract_setting(audience.get("interest_level") or topic_interest)
            options.prior_knowledge = normalize_contract_setting(audience.get("expertise_level") or prior_knowledge)
            if file_bundle_id is not None and file_bundle_id != snapshot.get("file_bundle_id"):
                raise ValueError("Unity file bundle does not match the PIN snapshot")
            if planned_seconds is not None and planned_seconds != options.planned_seconds:
                raise ValueError("Unity presentation duration does not match the PIN snapshot")
            if qa_requested_count is not None and qa_requested_count != options.qa_requested_count:
                raise ValueError("Unity question count does not match the PIN snapshot")
            if file_bundle_id is not None and (presentation_title != options.presentation_title or
                    normalize_contract_setting(topic_interest) != options.topic_interest or
                    normalize_contract_setting(prior_knowledge) != options.prior_knowledge):
                raise ValueError("Unity presentation settings do not match the PIN snapshot")
            slide_path = ((snapshot.get("files") or {}).get("slide") or {}).get("storage_path")
            if slide_path:
                from odi.files.service import path_from_storage_path
                import shutil
                from uuid import uuid4
                source = path_from_storage_path(slide_path)
                if not source.is_file():
                    raise HTTPException(422, '저장된 발표 자료가 만료되었습니다. 다시 업로드해 주세요.')
                if stored_slide is not None:
                    stored_slide.unlink(missing_ok=True)
                EVC_UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
                stored_slide = EVC_UPLOAD_DIR / f"{uuid4()}.pdf"
                shutil.copy2(source, stored_slide)
                slides = extract_slides(stored_slide)
            owner = odidb.get_user(owner_user_id)
            preferences = (owner or {}).get("config", {}).get("preferences", {})
            selected_evaluation_provider = preferences.get("evaluation_provider") or selected_evaluation_provider
            if selected_evaluation_provider == "default":
                selected_evaluation_provider = provider_setting("EVC_EVALUATION_PROVIDER", "gpt").strip().lower()
        if audience_layout is not None:
            if len(audience_layout) > 10000:
                raise ValueError("Audience layout is too large")
            placements = TypeAdapter(list[AudiencePlacement]).validate_json(audience_layout)
            options.audience_layout = validate_audience_placements(placements, options.audience_count)
        if expected_slide_count is not None and len(slides) != expected_slide_count:
            raise ValueError("Unity slide count does not match the PIN PDF")
        if selected_evaluation_provider not in ("gpt", "openai", "jev"):
            raise HTTPException(422, "지원하지 않는 평가 방식입니다.")
        if selected_evaluation_provider == "jev" and not provider_setting("TYPESAFE_API_KEY").strip():
            raise HTTPException(503, "Jev 평가가 아직 준비되지 않았습니다. 다른 평가 방식을 선택해 주세요.")
        validate_provider_configuration(selected_stt_provider)
        if normalized_pin:
            try:
                odidb.claim_pre_session(normalized_pin)
            except ValueError as exc:
                raise HTTPException(409, detail={"code": "pre_session_unavailable", "message": str(exc)}) from exc
        created = None
        try:
            created = await create_pipeline_session(
                options,
                slides=slides,
                slide_file_path=str(stored_slide) if stored_slide is not None else None,
                owner_user_id=owner_user_id,
                template_id=template_id,
                pre_session_pin=normalized_pin,
                stt_provider_name=selected_stt_provider,
                evaluation_provider_name=selected_evaluation_provider,
            )
            if normalized_pin:
                odidb.bind_pre_session_evc(normalized_pin, str(created.session_id))
            return created
        except BaseException:
            try:
                if created is not None:
                    await session_store.delete_session(created.session_id, created.session_token)
            finally:
                if normalized_pin:
                    odidb.release_pre_session_claim(normalized_pin)
            raise
    except BaseException as exc:
        if stored_slide is not None:
            stored_slide.unlink(missing_ok=True)
        if not isinstance(exc, Exception):
            raise
        raise _http_error(exc) from exc


@router.get("/sessions/{session_id}", response_model=SessionResponseV2)
async def read_session(
    session_id: UUID,
    x_evc_session_token: str | None = Header(None, alias="X-EVC-Session-Token"),
):
    try:
        return await read_pipeline_session(
            session_id,
            _required_token(x_evc_session_token),
        )
    except Exception as exc:
        raise _http_error(exc) from exc


@router.post("/sessions/{session_id}/reactions", response_model=ReactionResponse)
async def poll_reactions(
    session_id: UUID,
    body: ReactionRequest,
    x_evc_session_token: str | None = Header(None, alias="X-EVC-Session-Token"),
):
    try:
        record = await session_store.get_authorized_session(session_id, _required_token(x_evc_session_token))
        scheduler = record.reaction_scheduler
        if scheduler is None:
            raise HTTPException(409, detail={"code": "independent_reactions_not_enabled"})
        cached = body.request_id in scheduler.cache
        if record.presentation_status != "running" and not cached:
            return ReactionResponse(session_id=session_id, request_id=body.request_id,
                                    sequence=scheduler.sequence)
        # No await/mutation of analysis state: a slow provider cannot freeze the
        # reaction clock, and a retry gets the exact cached decision/command IDs.
        response = scheduler.tick(session_id, body)
        if not cached:
            record_reaction_tick(session_id, body.request_id, response.sequence, scheduler.last_tick_metadata)
        if response.audiences or response.commands:
            reaction = ReportReactionRecord(
                sequence=response.sequence,
                client_time_s=body.client_time_s,
                source_steps=response.source_steps,
                audiences=response.audiences,
                commands=response.commands,
            )
            if not any(item.sequence == reaction.sequence for item in record.report_reactions):
                record.report_reactions.append(reaction)
                if record.pre_session_pin:
                    expires_at = (
                        datetime.now(timezone.utc) + timedelta(days=EVC_TRANSCRIPT_RETENTION_DAYS)
                    ).replace(microsecond=0).isoformat().replace("+00:00", "Z")
                    odidb.upsert_presentation_reaction(
                        evc_session_id=str(record.session_id),
                        sequence=reaction.sequence,
                        reaction=reaction.model_dump(mode="json"),
                        owner_user_id=record.owner_user_id,
                        pre_session_pin=record.pre_session_pin,
                        expires_at=expires_at,
                    )
        return response
    except Exception as exc:
        raise _http_error(exc) from exc


@router.delete("/sessions/{session_id}", status_code=204)
async def delete_session(
    session_id: UUID,
    x_evc_session_token: str | None = Header(None, alias="X-EVC-Session-Token"),
):
    try:
        await session_store.delete_session(
            session_id,
            _required_token(x_evc_session_token),
        )
        return None
    except Exception as exc:
        raise _http_error(exc) from exc


@router.post("/update", response_model=EVCUpdateResponseV2)
async def update_evc(
    session_id: UUID = Form(...),
    request_id: UUID = Form(...),
    expected_step: int = Form(...),
    client_time_s: float = Form(...),
    audio: UploadFile = File(...),
    current_slide_index: int = Form(0),
    utterance_position: UtterancePosition = Form("during_speech"),
    language: str = Form("ko-KR"),
    gaze_delivery_score: float | None = Form(None),
    audience_gaze_ratio: float | None = Form(None),
    slide_reference: bool = Form(False),
    event_signals: str | None = Form(None),
    x_evc_session_token: str | None = Header(None, alias="X-EVC-Session-Token"),
):
    try:
        token = _required_token(x_evc_session_token)
        record = await session_store.get_authorized_session(session_id, token)
        if record.speech_language is not None and normalize_presentation_language(language) != record.speech_language:
            raise ValueError("Speech language does not match the session setting")
        context = normalize_segment_context(
            slides=record.slides,
            current_slide_index=current_slide_index,
            utterance_position=utterance_position,
            language=record.speech_language or language,
            gaze_delivery_score=gaze_delivery_score,
            audience_gaze_ratio=audience_gaze_ratio,
            slide_reference=slide_reference,
            event_signals=event_signals,
            client_time_s=client_time_s,
        )
        async with temporary_audio_file(audio) as audio_path:
            return await update_pipeline(
                session_id=session_id,
                token=token,
                request_id=request_id,
                expected_step=expected_step,
                context=context,
                audio_path=audio_path,
            )
    except Exception as exc:
        raise _http_error(exc) from exc


@router.post(
    "/sessions/{session_id}/questions/generate",
    response_model=QuestionGenerationResponse,
)
async def generate_questions_for_session(
    session_id: UUID,
    payload: QuestionGenerationRequest,
    x_evc_session_token: str | None = Header(None, alias="X-EVC-Session-Token"),
):
    try:
        return await generate_session_questions(
            session_id=session_id,
            token=_required_token(x_evc_session_token),
            request_id=payload.request_id,
            question_count=payload.question_count,
        )
    except Exception as exc:
        raise _http_error(exc) from exc


@router.get(
    "/sessions/{session_id}/questions",
    response_model=QuestionListResponse,
)
async def get_questions_for_session(
    session_id: UUID,
    x_evc_session_token: str | None = Header(None, alias="X-EVC-Session-Token"),
):
    try:
        return await list_session_questions(
            session_id=session_id,
            token=_required_token(x_evc_session_token),
        )
    except Exception as exc:
        raise _http_error(exc) from exc


@router.post(
    "/sessions/{session_id}/finish",
    response_model=ReportFinishResponse,
)
async def finish_presentation_session(
    session_id: UUID,
    payload: ReportFinishRequest,
    x_evc_session_token: str | None = Header(None, alias="X-EVC-Session-Token"),
):
    try:
        token = _required_token(x_evc_session_token)
        # Preserve the existing response contract for Unity, while allowing the
        # accepted server-side work to continue if the client disconnects.
        task = asyncio.create_task(finish_session_with_report(
            session_id=session_id,
            token=token,
            payload=payload,
        ))
        _report_tasks.add(task)
        task.add_done_callback(_report_task_finished)
        return await asyncio.shield(task)
    except Exception as exc:
        raise _http_error(exc) from exc


@router.get(
    "/sessions/{session_id}/report",
    response_model=ReportStatusResponse,
)
async def get_presentation_report(
    session_id: UUID,
    x_evc_session_token: str | None = Header(None, alias="X-EVC-Session-Token"),
):
    try:
        return await get_session_report_status(
            session_id=session_id,
            token=_required_token(x_evc_session_token),
        )
    except Exception as exc:
        raise _http_error(exc) from exc


def _required_token(token: str | None) -> str:
    if token is None or not token.strip():
        raise InvalidSessionTokenError("X-EVC-Session-Token is required")
    return token


def _http_error(exc: Exception) -> HTTPException:
    if isinstance(exc, HTTPException):
        return exc
    if isinstance(exc, InvalidSessionTokenError):
        return HTTPException(401, detail={"code": "invalid_session_token", "message": str(exc)})
    if isinstance(exc, SessionNotFoundError):
        return HTTPException(404, detail={"code": "session_not_found", "message": str(exc)})
    if isinstance(exc, StepConflictError):
        return HTTPException(409, detail={"code": "step_conflict", "message": str(exc)})
    if isinstance(exc, ClientTimeRegressionError):
        return HTTPException(409, detail={"code": "client_time_regression", "message": str(exc)})
    if isinstance(exc, PendingAudioRecoveryError):
        return HTTPException(409, detail={"code": "pending_audio_recovery", "message": str(exc)})
    if isinstance(exc, PresentationFinishedError):
        return HTTPException(409, detail={"code": "presentation_finished", "message": str(exc)})
    if isinstance(exc, QuestionGenerationInProgressError):
        return HTTPException(409, detail={"code": "questions_generating", "message": str(exc)})
    if isinstance(exc, QuestionsNotGeneratedError):
        return HTTPException(404, detail={"code": "questions_not_generated", "message": str(exc)})
    if isinstance(exc, TranscriptTooShortError):
        return HTTPException(422, detail={"code": "transcript_too_short", "message": str(exc)})
    if isinstance(exc, PayloadTooLargeError):
        return HTTPException(413, detail={"code": "payload_too_large", "message": str(exc)})
    if isinstance(exc, UnsupportedMediaTypeError):
        return HTTPException(415, detail={"code": "unsupported_media_type", "message": str(exc)})
    if isinstance(exc, PlaybackClockError):
        return HTTPException(409, detail={"code": "playback_clock_discontinuity", "message": str(exc)})
    if isinstance(exc, ProviderCapacityError):
        return HTTPException(429, detail={"code": "provider_capacity_exceeded", "message": str(exc)})
    if isinstance(exc, SessionCapacityError):
        return HTTPException(429, detail={"code": "session_capacity_exceeded", "message": str(exc)})
    if isinstance(exc, STTProviderConfigurationError):
        return HTTPException(
            503,
            detail={
                "code": "stt_provider_unavailable",
                "message": str(exc),
            },
        )
    if isinstance(exc, STTUnverifiedEmptyTranscriptError):
        return HTTPException(502, detail={"code": "stt_unverified_empty_transcript", "message": "Retry audio that could not be verified silent"})
    if isinstance(exc, STTTimeoutError):
        return HTTPException(504, detail={"code": "stt_timeout", "message": "STT provider timed out; retry the same audio"})
    if isinstance(exc, STTProviderError):
        return HTTPException(
            502,
            detail={"code": "stt_provider_error", "message": "STT provider failed"},
        )
    if isinstance(exc, EvaluationProviderConfigurationError):
        return HTTPException(503, detail={"code": "evaluation_provider_configuration_error", "message": "Configured evaluation model is unavailable"})
    if isinstance(exc, EvaluationProviderError):
        return HTTPException(
            502,
            detail={
                "code": "evaluation_provider_error",
                "message": "Evaluation provider failed",
            },
        )
    if isinstance(exc, QuestionGenerationProviderError):
        return HTTPException(
            502,
            detail={
                "code": "question_generation_provider_error",
                "message": "Question generation provider failed",
            },
        )
    if isinstance(exc, ReportGenerationInProgressError):
        return HTTPException(409, detail={"code": "report_generating", "message": str(exc)})
    if isinstance(exc, ReportNotGeneratedError):
        return HTTPException(404, detail={"code": "report_not_generated", "message": str(exc)})
    if isinstance(exc, ReportSourceMissingError):
        return HTTPException(422, detail={"code": "report_source_missing", "message": str(exc)})
    if isinstance(exc, (InputValidationError, ValidationError, ValueError)):
        return HTTPException(422, detail={"code": "validation_error", "message": str(exc)})
    return HTTPException(
        500,
        detail={"code": "internal_pipeline_error", "message": "EVC pipeline failed"},
    )


@router.post("/sessions/{session_id}/questions/{index}/speech")
async def question_speech(session_id: UUID, index: int,
                          x_evc_session_token: str = Header(default=""),
                          x_speech_voice: str = Header(default=""), x_audience_id: str = Header(default="")):
    try:
        token = _required_token(x_evc_session_token)
        record = await session_store.get_authorized_session(session_id, token)
        request_id = uuid4().hex
        async with record.qa_speech_lock:
            async with session_store.locked_session(session_id, token) as record:
                question = checked_question(record, index)
                audience = next((a for a in record.audiences if a.agent_id == x_audience_id), None)
                if resolve_azure_question_voice(x_speech_voice) is None or audience is None:
                    raise HTTPException(422, "Valid audience and voice profile required")
                if audience.profile.actor_code and x_speech_voice != audience.profile.actor_code:
                    raise HTTPException(422, "Voice profile must match the assigned audience character")
                if audience.profile.actor_code:
                    bound_actor = record.qa_audience_bindings.get(index) or record.qa_answers.get(index - 1, {}).get("next_audience_id")
                    if bound_actor and bound_actor != x_audience_id:
                        raise HTTPException(422, "Audience must match the current question assignment")
                if index != sum(bool(v.get("response")) for v in record.qa_answers.values()):
                    raise HTTPException(409, "Question is not the current turn")
                key = (question.id, question.question, x_speech_voice, x_audience_id)
                cached = record.qa_speech_cache.get(index)
                if cached and cached[0] == key:
                    _, audio, provider = cached
                    _logger.info(json.dumps({"event": "evc_question_speech", "request_id": request_id,
                        "session_id": str(session_id), "question_index": index, "provider": provider, "cache": True}))
                    return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store", "X-Rehear-Speech-Provider": provider, "X-Rehear-Speech-Request-Id": request_id})
                from .qa_persistence import bind_question_audience
                bind_question_audience(record, index, x_audience_id)
                if record.qa_typecast_voice_ids is None:
                    from .voice_profiles import parse_typecast_voice_ids
                    try:
                        record.qa_typecast_voice_ids = parse_typecast_voice_ids(provider_setting("TYPECAST_VOICE_IDS"))
                    except ValueError:
                        record.qa_typecast_voice_ids = {}
            _logger.info(json.dumps({"event": "evc_question_speech_started", "request_id": request_id,
                "session_id": str(session_id), "question_index": index}))
            audio, provider = await synthesize_question(question.question, x_speech_voice, request_id=request_id, azure_provider=synthesize,
                                                        language=record.speech_language or "ko-KR", voice_ids=record.qa_typecast_voice_ids)
            async with session_store.locked_session(session_id, token) as record:
                current = checked_question(record, index)
                if current.id != question.id or current.question != question.question or index != sum(bool(v.get("response")) for v in record.qa_answers.values()):
                    raise HTTPException(409, "Question is not the current turn")
                record.qa_speech_cache[index] = (key, audio, provider)
            _logger.info(json.dumps({"event": "evc_question_speech", "request_id": request_id,
                "session_id": str(session_id), "question_index": index, "provider": provider, "cache": False}))
            return Response(audio, media_type="audio/wav", headers={"Cache-Control": "no-store", "X-Rehear-Speech-Provider": provider, "X-Rehear-Speech-Request-Id": request_id})
    except Exception as exc:
        raise _http_error(exc) from exc


@router.post("/sessions/{session_id}/questions/{index}/answer")
async def question_answer(session_id: UUID, index: int, request: Request,
                          x_evc_session_token: str = Header(default=""),
                          x_request_id: UUID = Header(...), x_next_audience_id: str = Header(default=""),
                          x_qa_followup_limit: Literal["1"] | None = Header(default=None),
                          x_qa_timing: str | None = Header(default=None)):
    try:
        token = _required_token(x_evc_session_token)
        await session_store.get_authorized_session(session_id, token)
        data = bytearray()
        async for chunk in request.stream():
            if len(data) + len(chunk) > MAX_WAV_BYTES:
                raise HTTPException(413, "Answer too large")
            data.extend(chunk)
        timing = QuestionAnswerTiming.model_validate_json(x_qa_timing) if x_qa_timing else None
        return await submit_answer(session_id=session_id, token=token, index=index,
                                   request_id=x_request_id, audio=bytes(data), next_audience_id=x_next_audience_id,
                                   limit_followup=x_qa_followup_limit == "1", timing=timing)
    except Exception as exc:
        raise _http_error(exc) from exc
