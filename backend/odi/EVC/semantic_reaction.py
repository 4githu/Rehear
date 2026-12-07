"""A short-lived speech cue and a narrow, opt-in Korean transcript baseline."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from math import isfinite
import re
from typing import Literal

from .schema import AudienceState, SpeechTextResult

ReactionKind = Literal["confusion", "emphasis"]
CUE_TTL_S = 1.5
BEHAVIORS = {
    "confusion": frozenset({"CT_05", "CT_06", "CT_07", "CT_08"}),
    "emphasis": frozenset({"EM_01"}),
}
STATE_DELTAS = {
    "confusion": AudienceState(E=.10, V=-.22, C=-.50),
    "emphasis": AudienceState(E=.15, V=.55, C=.15),
}
MONTH_COUNTS = re.compile(r"(\d{1,2})월[의에]총참가자는(\d+)명")
UNDEFINED_TERM = re.compile(r"(정의하지않은|설명하지않은).+(지표|개념|수치|값)")
EMPHASIS = re.compile(r"(핵심은|결론은|가장중요한것은).+(입니다|합니다|것이다|한다)$")


@dataclass(frozen=True, slots=True)
class SemanticCue:
    kind: ReactionKind
    evidence_start_s: float
    observed_s: float
    decided_at_s: float
    preferred_start_s: float
    valid_until_s: float

    def __post_init__(self):
        times = (self.evidence_start_s, self.observed_s, self.decided_at_s,
                 self.preferred_start_s, self.valid_until_s)
        if (self.kind not in BEHAVIORS or not all(map(isfinite, times))
                or not 0 <= times[0] <= times[1] <= times[2] <= times[3] < times[4]):
            raise ValueError("invalid semantic cue")


def make_cue(kind: ReactionKind, first: float, observed: float, decided: float) -> SemanticCue | None:
    if not all(map(isfinite, (first, observed, decided))) or not 0 <= first <= observed <= decided:
        raise ValueError("invalid observation clock")
    expires = observed + CUE_TTL_S
    if expires <= decided:
        return None
    return SemanticCue(kind, first, observed, decided, decided, expires)


def classify_sentence(
    text: str, number_history: dict[str, str], *, remember: bool = True,
) -> ReactionKind | None:
    cleaned = re.sub(r"[\s,.!?]", "", text)
    if not cleaned.endswith(("입니다", "합니다", "습니다", "것이다", "한다", "이다")):
        return None
    number = MONTH_COUNTS.search(cleaned)
    if number:
        month, count = number.groups()
        if not 1 <= int(month) <= 12:
            return None
        month, count = str(int(month)), str(int(count))
        old = number_history.get(month)
        if old is not None and old != count:
            return "confusion"
        if remember:
            number_history[month] = count
    if UNDEFINED_TERM.search(cleaned):
        return "confusion"
    if EMPHASIS.search(cleaned):
        return "emphasis"
    return None


@dataclass(slots=True)
class StreamingCueDetector:
    number_history: dict[str, str] = field(default_factory=dict)
    seen: deque[tuple[float, ReactionKind]] = field(default_factory=lambda: deque(maxlen=16))
    slide_index: int | None = None
    slide_started_s: float = 0.0
    last_frame_start_s: float = -1.0

    def update_slide(self, index: int, frame_start_s: float) -> bool:
        if frame_start_s <= self.last_frame_start_s:
            return False
        self.last_frame_start_s = frame_start_s
        if self.slide_index == index:
            return False
        self.slide_index = index
        self.slide_started_s = frame_start_s
        return True

    def observe(self, speech: SpeechTextResult, *, final: bool, offset: float,
                decided: float) -> SemanticCue | None:
        if not speech.words:
            return None
        first = offset + speech.words[0].start
        observed = offset + speech.words[-1].end
        if first < self.slide_started_s or observed < first:
            return None
        if sum(word.confidence for word in speech.words) / len(speech.words) < .72:
            return None
        kind = classify_sentence(speech.transcript, self.number_history, remember=final)
        if kind is None or any(previous_kind == kind and abs(previous - first) < .30
                               for previous, previous_kind in self.seen):
            return None
        cue = make_cue(kind, first, observed, max(observed, decided))
        if cue is not None:
            self.seen.append((first, kind))
        return cue
