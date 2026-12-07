"""Opt-in Unity audio stream with repeatable commits and an explicit end of input."""

from __future__ import annotations

import asyncio
import base64
import binascii
from collections.abc import AsyncIterable, Callable
from dataclasses import asdict
import json
import os
from typing import Annotated, Literal
from urllib.parse import urlencode
from uuid import UUID, uuid5

from fastapi import WebSocket, WebSocketDisconnect
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError

from .config import DEEPGRAM_PRIMARY_MODEL, EVC_STT_TIMEOUT_S
from .inputs import InputValidationError, normalize_segment_context
from .pipeline import update_pipeline
from .schema import SpeechTextResult
from .semantic_reaction import StreamingCueDetector
from .session_store import SessionStoreError, session_store
from .speech2text import STTProviderError, normalize_deepgram_response
from .stream_state import (
    AudioStream,
    AudioStreamConflict,
    MAX_SAMPLE,
    MAX_SEQUENCE,
    SAMPLE_RATE,
    StreamSeal,
)

Seq = Annotated[int, Field(strict=True, ge=0, le=MAX_SEQUENCE)]


class AudioFrame(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["audio"]
    seq: Seq
    sample_start: Annotated[int, Field(strict=True, ge=0, le=MAX_SAMPLE)]
    pcm: str = Field(min_length=4, max_length=42668)
    slide_index: Annotated[int, Field(strict=True, ge=0)] | None = None


class CommitAudio(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["commit", "stage"]
    last_seq: Seq
    slide_index: Annotated[int, Field(strict=True, ge=0)] = 0
    allow_missing: bool = False


class SealAudio(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal["seal"]
    last_seq: Annotated[int, Field(strict=True, ge=-1, le=MAX_SEQUENCE)]
    allow_missing: bool = False


MESSAGE = TypeAdapter(Annotated[AudioFrame | CommitAudio | SealAudio, Field(discriminator="type")])


TranscriptObserver = Callable[[SpeechTextResult, bool], None]


async def transcribe_stream(
    frames: list[bytes] | AsyncIterable[bytes], *, observe: TranscriptObserver | None = None,
) -> SpeechTextResult:
    """Use one bounded Deepgram live connection for each committed window."""
    from websockets.asyncio.client import connect
    from websockets.exceptions import WebSocketException

    key = os.getenv("DEEPGRAM_API_KEY", "").strip()
    if not key:
        raise STTProviderError("Deepgram stream credentials are unavailable")
    query = urlencode({
        "model": DEEPGRAM_PRIMARY_MODEL,
        "language": "ko",
        "encoding": "linear16",
        "sample_rate": SAMPLE_RATE,
        "channels": 1,
        "smart_format": "true",
        "interim_results": "true" if observe else "false",
    })
    try:
        async with asyncio.timeout(EVC_STT_TIMEOUT_S):
            async with connect(
                f"wss://api.deepgram.com/v1/listen?{query}",
                additional_headers={"Authorization": f"Token {key}"},
                close_timeout=2,
            ) as provider:
                async def send_audio() -> None:
                    if isinstance(frames, list):
                        for frame in frames:
                            await provider.send(frame)
                    else:
                        async for frame in frames:
                            await provider.send(frame)
                    await provider.send('{"type":"CloseStream"}')

                async def receive_finals() -> SpeechTextResult:
                    windows = {}
                    terminal_metadata = False
                    async for raw in provider:
                        message = json.loads(raw)
                        if message.get("type") == "Metadata":
                            terminal_metadata = True
                        if message.get("type") != "Results":
                            continue
                        final = bool(message.get("is_final"))
                        if not final and observe is None:
                            continue
                        normalized = normalize_deepgram_response(
                            {"results": {"channels": [message["channel"]]}}
                        )
                        if final:
                            windows[float(message.get("start", 0))] = normalized
                        if observe is not None:
                            observe(normalized, final)
                    if not terminal_metadata:
                        raise STTProviderError("Deepgram did not finish the stream")
                    return SpeechTextResult(
                        transcript=" ".join(result.transcript for _, result in sorted(windows.items())).strip(),
                        words=[word for _, result in sorted(windows.items()) for word in result.words],
                    )

                async with asyncio.TaskGroup() as tasks:
                    tasks.create_task(send_audio())
                    received = tasks.create_task(receive_finals())
                return received.result()
    except (TimeoutError, OSError, WebSocketException, ExceptionGroup) as exc:
        raise STTProviderError("Deepgram live transcription failed") from exc


def _seal_payload(seal: StreamSeal) -> dict:
    return {**asdict(seal), "seal_id": str(seal.seal_id)}


class LiveWindow:
    """Feed an ordered commit window as frames arrive and keep PCM for recovery."""

    def __init__(self, first_seq: int, observe: TranscriptObserver | None = None):
        self.first_seq = first_seq
        self.next_seq = first_seq
        self.frames: asyncio.Queue[bytes | None] = asyncio.Queue()
        transcription = (transcribe_stream(self.iter_frames(), observe=observe) if observe is not None
                         else transcribe_stream(self.iter_frames()))
        self.task = asyncio.create_task(transcription)

    async def iter_frames(self):
        while (frame := await self.frames.get()) is not None:
            yield frame

    def enqueue(self, pending: dict[int, bytes]) -> None:
        while self.next_seq in pending:
            self.frames.put_nowait(pending[self.next_seq])
            self.next_seq += 1

    def abandon(self) -> None:
        self.task.cancel()
        self.task.add_done_callback(_observe_task)

    async def finish(self) -> SpeechTextResult:
        self.frames.put_nowait(None)
        return await self.task


def _feed_live(record, state: AudioStream) -> None:
    if os.getenv("EVC_AUDIO_STREAM_EAGER") != "1" or state.seal is not None or (
        state.retry_transcript is not None and state.staged_key is None
    ):
        return
    if state.live_window is None:
        first = (state.staged_key[0] if state.staged_key is not None else state.last_committed) + 1
        if first not in state.pending:
            return
        detector = state.semantic_detector
        scheduler = record.reaction_scheduler
        observe = None
        if detector is not None and scheduler is not None:
            offset = state.received[first].start / SAMPLE_RATE

            def observe(result: SpeechTextResult, final: bool) -> None:
                if record.presentation_status != "running" or state.seal is not None:
                    return
                decided = scheduler.last_time
                if scheduler.last_poll_monotonic is not None:
                    decided += max(0., scheduler.monotonic_clock() - scheduler.last_poll_monotonic)
                cue = detector.observe(result, final=final, offset=offset, decided=decided)
                if cue is not None:
                    scheduler.publish_semantic(cue)

        state.live_window = LiveWindow(first, observe)
    state.live_window.enqueue(state.pending)


async def _final_transcript(
    state: AudioStream, seqs: list[int], end: int, missing, window: LiveWindow | None,
) -> SpeechTextResult:
    if window is not None:
        if not missing and window.first_seq == seqs[0] and window.next_seq == end + 1:
            try:
                return await window.finish()
            except STTProviderError:
                pass
        else:
            window.abandon()
    return await transcribe_stream([state.pending[seq] for seq in seqs])


def _commit_context(record, slide_index: int, last_sample: int):
    return normalize_segment_context(
        slides=record.slides,
        current_slide_index=slide_index,
        utterance_position="utterance_boundary",
        language="ko-KR",
        gaze_delivery_score=None,
        slide_reference=False,
        event_signals=None,
        client_time_s=last_sample / SAMPLE_RATE,
    )


async def _commit(record, token: str, message: CommitAudio, *, window: LiveWindow | None = None) -> dict:
    state = record.audio_stream
    end = message.last_seq
    key = (end, message.slide_index, message.allow_missing)
    previous = state.finalized.get(end)
    if previous is not None:
        if previous[:2] != key[1:]:
            raise AudioStreamConflict("commit_conflict")
        return {"type": "committed", "last_seq": end, "final_step": previous[2]}
    if state.seal is not None or end <= state.last_committed:
        raise AudioStreamConflict("stream_finalized")
    missing = state.missing_through(end)
    if missing and not message.allow_missing:
        raise AudioStreamConflict("missing_frames", missing)
    seqs = sorted(seq for seq in state.pending if seq <= end)
    if seqs:
        context = _commit_context(record, message.slide_index, state.received[seqs[-1]].end)
        cached = state.retry_transcript
        if cached is not None and cached[:3] != key:
            raise AudioStreamConflict("commit_conflict")
        if cached is None:
            if message.type == "commit":
                window, state.live_window = state.live_window, None
            final = await _final_transcript(state, seqs, end, missing, window)
            state.retry_transcript = (*key, final)
        else:
            final = cached[3]
        result = await update_pipeline(
            session_id=record.session_id,
            token=token,
            request_id=uuid5(record.session_id, f"audio-stream:{end}"),
            expected_step=record.step,
            context=context,
            audio_path=None,
            finalized_speech=final,
        )
        step = result.step
    else:
        step = record.step
    state.register_commit(end, message.slide_index, message.allow_missing, step, missing)
    if state.pending:
        _feed_live(record, state)
    return {"type": "committed", "last_seq": end, "final_step": step}


def _observe_task(task: asyncio.Task) -> None:
    if not task.cancelled():
        task.exception()


async def _await_stage(record, token: str) -> None:
    state = record.audio_stream
    task = state.staged_task
    if task is None:
        return
    try:
        await asyncio.shield(task)
    except Exception:
        # The staged acknowledgement only promises receipt. Retry evaluation
        # before moving past it, reusing any normalized transcript already saved.
        seq, slide, allow_missing = state.staged_key
        retry = CommitAudio(type="stage", last_seq=seq, slide_index=slide, allow_missing=allow_missing)
        state.staged_task = asyncio.create_task(_commit(record, token, retry))
        state.staged_task.add_done_callback(_observe_task)
        await asyncio.shield(state.staged_task)


async def _stage(record, token: str, message: CommitAudio) -> dict:
    state = record.audio_stream
    if state.semantic_detector is None:
        raise AudioStreamConflict("staged_commits_not_enabled")
    end = message.last_seq
    key = (end, message.slide_index, message.allow_missing)
    ack = {"type": "staged", "last_seq": end}
    finalized = state.finalized.get(end)
    if finalized is not None:
        if finalized[:2] != key[1:]:
            raise AudioStreamConflict("commit_conflict")
        return ack
    if state.staged_key is not None:
        if end == state.staged_key[0]:
            if key != state.staged_key:
                raise AudioStreamConflict("commit_conflict")
            return ack
        if end < state.staged_key[0]:
            raise AudioStreamConflict("commit_conflict")
        await _await_stage(record, token)
    if state.seal is not None or end <= state.last_committed or end not in state.pending:
        raise AudioStreamConflict("stream_finalized")
    missing = state.missing_through(end)
    if missing and not message.allow_missing:
        raise AudioStreamConflict("missing_frames", missing)
    _commit_context(record, message.slide_index, state.received[end].end)
    window, state.live_window = state.live_window, None
    state.staged_key = key
    state.staged_task = asyncio.create_task(_commit(record, token, message, window=window))
    state.staged_task.add_done_callback(_observe_task)
    if window is not None:
        state.staged_task.add_done_callback(lambda task: window.abandon() if task.cancelled() else None)
    if state.pending:
        _feed_live(record, state)
    return ack


def _seal(record, message: SealAudio) -> dict:
    state = record.audio_stream
    if state.seal is not None:
        if state.seal.last_seq != message.last_seq:
            raise AudioStreamConflict("seal_conflict")
        return {"type": "sealed", **_seal_payload(state.seal)}
    if state.last_committed > message.last_seq or any(seq > message.last_seq for seq in state.pending):
        raise AudioStreamConflict("seal_conflict")
    missing = (*state.missing, *state.missing_through(message.last_seq))
    if missing and not message.allow_missing:
        raise AudioStreamConflict("missing_frames", missing)
    if state.pending:
        raise AudioStreamConflict("uncommitted_audio")
    state.seal = StreamSeal(
        uuid5(record.session_id, f"audio-seal:{message.last_seq}:{record.step}"),
        message.last_seq, record.step, missing,
    )
    return {"type": "sealed", **_seal_payload(state.seal)}


async def serve_audio_stream(socket: WebSocket, session_id: UUID) -> None:
    if os.getenv("EVC_AUDIO_STREAM_ENABLED") != "1":
        await socket.close(code=1008)
        return
    token = socket.headers.get("x-evc-session-token", "")
    try:
        async with session_store.locked_session(session_id, token) as record:
            if record.stt_provider_name != "deepgram" or (
                record.audio_stream is None and (record.request_cache or record.presentation_status != "running")
            ):
                await socket.close(code=1008)
                return
            if record.audio_stream is None:
                record.audio_stream = AudioStream()
                if record.reaction_scheduler is not None and os.getenv("EVC_SEMANTIC_REACTIONS") == "1":
                    record.audio_stream.semantic_detector = StreamingCueDetector()
            state = record.audio_stream
    except SessionStoreError:
        await socket.close(code=1008)
        return
    await socket.accept()
    async with state.commit_lock:
        await socket.send_json({
            "type": "ready",
            "committed_seq": state.last_committed,
            "received_seqs": sorted(state.pending),
            "sealed": None if state.seal is None else _seal_payload(state.seal),
        })
    try:
        while True:
            incoming = await socket.receive()
            if incoming["type"] == "websocket.disconnect":
                return
            raw = incoming.get("text")
            if raw is None:
                await socket.close(code=1003)
                return
            try:
                if len(raw) > 43000:
                    raise AudioStreamConflict("message_too_large")
                message = MESSAGE.validate_json(raw)
                await session_store.get_authorized_session(session_id, token)
                async with state.commit_lock:
                    if isinstance(message, AudioFrame):
                        pcm = base64.b64decode(message.pcm, validate=True)
                        is_new = message.seq not in state.received
                        state.add_frame(message.seq, message.sample_start, pcm)
                        if is_new:
                            detector = state.semantic_detector
                            if detector is not None and message.slide_index is not None:
                                if detector.update_slide(message.slide_index, message.sample_start / SAMPLE_RATE):
                                    record.reaction_scheduler.clear_semantic()
                            _feed_live(record, state)
                        response = {"type": "ack", "seq": message.seq}
                    elif isinstance(message, CommitAudio):
                        if message.type == "stage":
                            response = await _stage(record, token, message)
                        else:
                            if state.staged_key is not None:
                                raise AudioStreamConflict("commit_conflict")
                            response = await _commit(record, token, message)
                    else:
                        await _await_stage(record, token)
                        response = _seal(record, message)
                        if state.semantic_detector is not None:
                            record.reaction_scheduler.clear_semantic()
            except AudioStreamConflict as exc:
                response = {"type": "error", "code": exc.code, "missing": exc.missing}
            except (ValidationError, InputValidationError, binascii.Error):
                response = {"type": "error", "code": "invalid_message"}
            except SessionStoreError:
                await socket.close(code=1008)
                return
            except STTProviderError:
                response = {"type": "error", "code": "transcription_unavailable"}
            except Exception:
                response = {"type": "error", "code": "processing_unavailable"}
            await socket.send_json(response)
    except WebSocketDisconnect:
        return
