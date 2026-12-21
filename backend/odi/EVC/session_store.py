from __future__ import annotations

import asyncio
import hashlib
import hmac
import os
import random
import secrets
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import AsyncIterator, Literal
from uuid import UUID, uuid4

from .schema import (
    AudienceRuntimeState,
    GeneratedQuestion,
    GeneratedQuestionSet,
    PendingAudioRecovery,
    QuestionGenerationResponse,
    SlideInfo,
    SmartStartOptions,
    TranscriptSegment,
)
from .config import EVC_MAX_SESSIONS, EVC_SESSION_TTL_S, EVC_MAX_PENDING_UPDATES, PRODUCT_STT_PROVIDER
from .playback_policy import TimingTrace
from .state_engine import create_agent_rngs, initialize_audiences
from .report_schema import (
    ReportFeedback,
    ReportFinishResponse,
    ReportReactionRecord,
    ReportSegmentRecord,
    ProvisionalScores,
)


class SessionStoreError(RuntimeError):
    pass


class SessionNotFoundError(SessionStoreError):
    pass


class InvalidSessionTokenError(SessionStoreError):
    pass


class SessionCapacityError(SessionStoreError):
    pass


class PendingAudioRecoveryError(SessionStoreError):
    pass


@dataclass
class SessionRecord:
    session_id: UUID
    token_digest: bytes
    presentation_title: str
    topic_interest: float
    prior_knowledge: float
    seed: int
    audience_count: int
    audiences: list[AudienceRuntimeState]
    rngs: dict[str, random.Random]
    slides: list[SlideInfo]
    slide_file_path: str | None
    owner_user_id: str | None
    template_id: str | None
    pre_session_pin: str | None
    stt_provider_name: Literal["deepgram", "azure"]
    created_at: datetime
    updated_at: datetime
    last_access_monotonic: float
    evaluation_provider_name: str | None = None
    planned_seconds: int | None = None
    speech_language: str | None = None
    step: int = 0
    pending_updates: int = 0
    timing_traces: OrderedDict[UUID, TimingTrace] = field(default_factory=OrderedDict)
    # Presentation evidence and reaction playback have separate clocks. The report
    # keeps the full analytical state, while the scheduler consumes each fact once
    # per listener without waiting for a slow STT/LLM request's session lock.
    reaction_scheduler: object | None = field(default=None, repr=False)
    accepted_client_time_s: float = 0.0
    pending_audio_recovery: PendingAudioRecovery | None = None
    segment_notes: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    request_cache: OrderedDict[UUID, object] = field(default_factory=OrderedDict)
    transcript_segments: list[TranscriptSegment] = field(default_factory=list)
    presentation_status: Literal["running", "finishing", "finished"] = "running"
    question_generation_status: Literal[
        "not_started", "generating", "ready", "failed"
    ] = "not_started"
    generated_questions: list[GeneratedQuestion] = field(default_factory=list)
    question_generated_at: datetime | None = None
    question_generation_request_id: UUID | None = None
    question_generation_error: str | None = None
    question_generation_retryable: bool = False
    question_requested_count: int | None = None
    question_initial_count: int | None = None
    question_generation_pending_result: GeneratedQuestionSet | None = None
    question_response_cache: OrderedDict[UUID, QuestionGenerationResponse] = field(
        default_factory=OrderedDict
    )
    qa_lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)
    qa_answers: dict[int, dict] = field(default_factory=dict)
    qa_audience_bindings: dict[int, str] = field(default_factory=dict)
    qa_speech_lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)
    qa_speech_cache: dict[int, tuple[tuple[str, ...], bytes, str]] = field(default_factory=dict, repr=False)
    qa_typecast_voice_ids: dict[str, str] | None = field(default=None, repr=False)
    report_segments: list[ReportSegmentRecord] = field(default_factory=list)
    report_reactions: list[ReportReactionRecord] = field(default_factory=list)
    report_generation_status: Literal[
        "not_started", "generating", "ready", "failed"
    ] = "not_started"
    report_generation_request_id: UUID | None = None
    report_generation_error: str | None = None
    provisional_scores: ProvisionalScores | None = None
    report_feedback: ReportFeedback | None = None
    report_generated_at: datetime | None = None
    persistent_session_id: str | None = None
    report_response_cache: OrderedDict[UUID, ReportFinishResponse] = field(
        default_factory=OrderedDict
    )
    lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)


    @property
    def presentation_language(self) -> str | None:
        return self.speech_language


class SessionStore:
    def __init__(
        self,
        ttl_s: int = 7200,
        max_sessions: int = 100,
        monotonic_clock=time.monotonic,
        max_pending_updates: int = EVC_MAX_PENDING_UPDATES,
    ) -> None:
        if ttl_s <= 0:
            raise ValueError("ttl_s must be positive")
        if max_sessions <= 0:
            raise ValueError("max_sessions must be positive")
        if max_pending_updates <= 0:
            raise ValueError("max_pending_updates must be positive")
        self.max_pending_updates = max_pending_updates
        self.ttl_s = ttl_s
        self.max_sessions = max_sessions
        self._clock = monotonic_clock
        self._sessions: dict[UUID, SessionRecord] = {}
        self._store_lock = asyncio.Lock()

    async def create_session(
        self,
        options: SmartStartOptions,
        slides: list[SlideInfo] | None = None,
        slide_file_path: str | None = None,
        owner_user_id: str | None = None,
        template_id: str | None = None,
        pre_session_pin: str | None = None,
        stt_provider_name: Literal["deepgram", "azure"] = PRODUCT_STT_PROVIDER,
        evaluation_provider_name: str | None = None,
    ) -> tuple[SessionRecord, str]:
        async with self._store_lock:
            self._cleanup_expired_locked()
            if len(self._sessions) >= self.max_sessions:
                raise SessionCapacityError("maximum active EVC session count reached")

            seed = options.seed if options.seed is not None else secrets.randbits(31)
            rngs = create_agent_rngs(seed, options.audience_count)
            audiences = initialize_audiences(options, seed, rngs=rngs)
            raw_token = secrets.token_urlsafe(32)
            now = datetime.now(timezone.utc)
            record = SessionRecord(
                session_id=uuid4(),
                token_digest=_digest_token(raw_token),
                presentation_title=options.presentation_title,
                topic_interest=options.topic_interest,
                prior_knowledge=options.prior_knowledge,
                seed=seed,
                audience_count=options.audience_count,
                audiences=audiences,
                rngs=rngs,
                slides=list(slides or []),
                slide_file_path=slide_file_path,
                owner_user_id=owner_user_id,
                template_id=template_id,
                pre_session_pin=pre_session_pin,
                stt_provider_name=stt_provider_name,
                evaluation_provider_name=evaluation_provider_name,
                planned_seconds=options.planned_seconds,
                speech_language=options.speech_language,
                question_requested_count=options.qa_requested_count,
                created_at=now,
                updated_at=now,
                last_access_monotonic=self._clock(),
            )
            self._sessions[record.session_id] = record
            return record, raw_token

    async def get_authorized_session(self, session_id: UUID, token: str) -> SessionRecord:
        async with self._store_lock:
            self._cleanup_expired_locked()
            record = self._sessions.get(session_id)
            if record is None:
                raise SessionNotFoundError(f"EVC session does not exist: {session_id}")
            if not hmac.compare_digest(record.token_digest, _digest_token(token)):
                raise InvalidSessionTokenError("invalid EVC session token")
            record.last_access_monotonic = self._clock()
            record.updated_at = datetime.now(timezone.utc)
            return record

    @asynccontextmanager
    async def locked_update(self, session_id: UUID, token: str) -> AsyncIterator[SessionRecord]:
        record = await self.get_authorized_session(session_id, token)
        if record.pending_updates >= self.max_pending_updates:
            raise SessionCapacityError("pending update capacity reached; retry without advancing step")
        record.pending_updates += 1
        try:
            async with self.locked_session(session_id, token) as record:
                yield record
        finally:
            record.pending_updates -= 1

    @asynccontextmanager
    async def locked_session(
        self,
        session_id: UUID,
        token: str,
    ) -> AsyncIterator[SessionRecord]:
        record = await self.get_authorized_session(session_id, token)
        async with record.lock:
            if self._is_expired(record):
                async with self._store_lock:
                    self._remove_session_locked(session_id)
                raise SessionNotFoundError(f"EVC session expired: {session_id}")
            yield record
            record.last_access_monotonic = self._clock()
            record.updated_at = datetime.now(timezone.utc)

    @asynccontextmanager
    async def locked_session_for_binding(
        self, session_id: UUID, owner_user_id: str, pre_session_pin: str,
    ) -> AsyncIterator[SessionRecord | None]:
        async with self._store_lock:
            record = self._sessions.get(session_id)
        if record is None or record.owner_user_id != owner_user_id or record.pre_session_pin != pre_session_pin:
            yield None
            return
        async with record.lock:
            if self._sessions.get(session_id) is not record or self._is_expired(record):
                yield None
            else:
                yield record

    async def delete_session(self, session_id: UUID, token: str) -> None:
        record = await self.get_authorized_session(session_id, token)
        async with record.lock:
            async with self._store_lock:
                self._remove_session_locked(session_id)

    async def active_count(self) -> int:
        async with self._store_lock:
            self._cleanup_expired_locked()
            return len(self._sessions)

    async def frozen_scores_for_binding(
        self, session_id: UUID, owner_user_id: str, pre_session_pin: str
    ) -> ProvisionalScores | None:
        """Read only a live, explicitly bound snapshot; never wait on active work."""
        if self._store_lock.locked():
            return None
        async with self._store_lock:
            record = self._sessions.get(session_id)
            if record is None or self._is_expired(record) or record.lock.locked():
                return None
        # No await between the lock check and acquisition: do not queue behind
        # report generation or retain the store lock while taking a session lock.
        if record.lock.locked():
            return None
        async with record.lock:
            if self._store_lock.locked():
                return None
            async with self._store_lock:
                if (self._sessions.get(session_id) is not record or self._is_expired(record)
                    or record.owner_user_id != owner_user_id
                    or record.pre_session_pin != pre_session_pin
                    or record.report_generation_status != "generating"
                    or record.provisional_scores is None):
                    return None
                return record.provisional_scores.model_copy(deep=True)

    def expires_in_s(self, record: SessionRecord) -> int:
        remaining = self.ttl_s - (self._clock() - record.last_access_monotonic)
        return max(0, int(remaining))

    def _is_expired(self, record: SessionRecord) -> bool:
        return self._clock() - record.last_access_monotonic >= self.ttl_s

    def _cleanup_expired_locked(self) -> None:
        expired_ids = [
            session_id
            for session_id, record in self._sessions.items()
            if self._is_expired(record)
        ]
        for session_id in expired_ids:
            self._remove_session_locked(session_id)

    def _remove_session_locked(self, session_id: UUID) -> None:
        record = self._sessions.pop(session_id, None)
        if record is None or not record.slide_file_path:
            return
        path = Path(record.slide_file_path)
        try:
            if path.is_file():
                os.remove(path)
        except OSError:
            pass


def _digest_token(token: str) -> bytes:
    return hashlib.sha256(token.encode("utf-8")).digest()


session_store = SessionStore(ttl_s=EVC_SESSION_TTL_S, max_sessions=EVC_MAX_SESSIONS)
