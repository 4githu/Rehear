"""Sequence accounting shared by the streaming transport and legacy consumers."""

from __future__ import annotations

import asyncio
import hashlib
from dataclasses import dataclass, field
from typing import TYPE_CHECKING
from uuid import UUID

from .schema import SpeechTextResult

if TYPE_CHECKING:
    from .audio_stream import LiveWindow
    from .semantic_reaction import StreamingCueDetector
    from .session_store import SessionRecord


SAMPLE_RATE = 16000
MAX_SEQUENCE = 120_000
MAX_SAMPLE = SAMPLE_RATE * 60 * 30
MAX_PENDING_SAMPLES = SAMPLE_RATE * 20
MAX_PENDING_FRAMES = 400
Range = tuple[int, int]


class AudioStreamConflict(RuntimeError):
    def __init__(self, code: str, missing: tuple[Range, ...] = ()) -> None:
        super().__init__(code)
        self.code = code
        self.missing = missing


@dataclass(frozen=True, slots=True)
class StreamSeal:
    seal_id: UUID
    last_seq: int
    final_step: int
    missing: tuple[Range, ...]


@dataclass(frozen=True, slots=True)
class FrameIdentity:
    start: int
    end: int
    digest: bytes


@dataclass(slots=True)
class AudioStream:
    received: dict[int, FrameIdentity] = field(default_factory=dict)
    pending: dict[int, bytes] = field(default_factory=dict)
    last_committed: int = -1
    pending_samples: int = 0
    finalized: dict[int, tuple[int, bool, int]] = field(default_factory=dict)
    missing: list[Range] = field(default_factory=list)
    retry_transcript: tuple[int, int, bool, SpeechTextResult] | None = None
    staged_key: tuple[int, int, bool] | None = None
    staged_task: asyncio.Task[dict] | None = field(default=None, repr=False)
    seal: StreamSeal | None = None
    live_window: LiveWindow | None = field(default=None, repr=False)
    semantic_detector: StreamingCueDetector | None = field(default=None, repr=False)
    commit_lock: asyncio.Lock = field(default_factory=asyncio.Lock, repr=False)

    def add_frame(self, seq: int, start: int, pcm: bytes) -> None:
        identity = FrameIdentity(start, start + len(pcm) // 2, hashlib.sha256(pcm).digest())
        prior = self.received.get(seq)
        if prior is not None:
            if identity != prior:
                raise AudioStreamConflict("frame_conflict")
            return
        if self.seal is not None or seq <= self.last_committed or (
            self.retry_transcript is not None and self.staged_key is None
        ):
            raise AudioStreamConflict("stream_finalized")
        if not pcm or len(pcm) % 2 or len(pcm) > SAMPLE_RATE * 2 or identity.end > MAX_SAMPLE:
            raise AudioStreamConflict("invalid_pcm")
        floor = self.received.get(seq - 1)
        ceiling = self.received.get(seq + 1)
        if (seq == 0 and start != 0) or (floor and start != floor.end) or (
            ceiling and identity.end != ceiling.start
        ):
            raise AudioStreamConflict("sample_discontinuity")
        if len(self.pending) >= MAX_PENDING_FRAMES or (
            self.pending_samples + len(pcm) // 2 > MAX_PENDING_SAMPLES
        ):
            raise AudioStreamConflict("stream_buffer_full")
        self.received[seq] = identity
        self.pending[seq] = pcm
        self.pending_samples += len(pcm) // 2

    def missing_through(self, last_seq: int) -> tuple[Range, ...]:
        ranges: list[Range] = []
        for seq in range(self.last_committed + 1, last_seq + 1):
            if seq not in self.received:
                if ranges and seq == ranges[-1][1] + 1:
                    ranges[-1] = (ranges[-1][0], seq)
                else:
                    ranges.append((seq, seq))
        return tuple(ranges)

    def register_commit(
        self, end: int, slide_index: int, allow_missing: bool, step: int, missing: tuple[Range, ...]
    ) -> None:
        for seq in range(self.last_committed + 1, end + 1):
            self.pending_samples -= len(self.pending.pop(seq, b"")) // 2
        self.finalized[end] = (slide_index, allow_missing, step)
        self.last_committed = end
        self.missing.extend(missing)
        self.retry_transcript = None


def require_sealed_audio(record: SessionRecord) -> None:
    if record.audio_stream is not None and record.audio_stream.seal is None:
        raise AudioStreamConflict("stream_unsealed")
