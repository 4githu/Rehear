from __future__ import annotations

import re
from collections.abc import Sequence
from collections import deque
from hashlib import sha256
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from ..schema import SlideInfo
from .report_aggregation import REPORT_TRANSCRIPT_EXCERPT_CHARS, report_segment_evidence_id
from .report_policy import CriterionId, EvidenceSource, InputName, ReportPolicy
from .report_schema import ReportSegmentRecord


InputState = Literal["available", "missing", "damaged", "insufficient", "excluded"]
_DEFAULT_MAX_CHARS = 28000
_MAX_PASSAGE_CHARS = 450
_CORRECTION = re.compile(
    r"정정|바로잡|앞서.{0,20}(?:말씀|말했)|정확히 말하면|아니라|다만|"
    r"\b(?:correction|rather|instead|however|actually|to clarify)\b",
    re.IGNORECASE,
)
_BREAK = re.compile(r"[.!?。！？]+(?=\s|$)|\n+")


class _ContextModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class _TimeInterval(_ContextModel):
    start_sec: float = Field(ge=0)
    end_sec: float = Field(gt=0)

    @model_validator(mode="after")
    def validate_interval(self) -> Self:
        if self.end_sec <= self.start_sec:
            raise ValueError("Observation interval must have positive duration")
        return self


class SlideDisplay(_TimeInterval):
    """Verified display interval from the same presentation recording."""

    slide_index: int = Field(ge=0)


class UtteranceTiming(_TimeInterval):
    """Verified timing for an original span, not a client polling timestamp."""

    step: int = Field(ge=1)
    start_offset: int = Field(ge=0)
    end_offset: int = Field(gt=0)

    @model_validator(mode="after")
    def validate_offsets(self) -> Self:
        if self.end_offset <= self.start_offset:
            raise ValueError("Utterance timing must cover a nonempty text span")
        return self


class SlideMatch(_ContextModel):
    step: int = Field(ge=1)
    slide_index: int = Field(ge=0)
    status: Literal["matched", "no_match", "uncertain"]


class EvidenceRef(_ContextModel):
    ref_id: str
    source_type: EvidenceSource
    step: int | None = None
    slide_index: int | None = None
    start_offset: int | None = None
    end_offset: int | None = None
    text: str | None = None
    start_sec: float | None = None
    end_sec: float | None = None
    timing_verified: bool = False
    public_segment_id: str | None = None
    match_status: Literal["matched", "no_match", "uncertain"] | None = None


class Coverage(_ContextModel):
    coverage_ref: str
    source_segment_count: int
    recording_complete: bool
    complete: bool
    available_steps: tuple[int, ...]
    missing_step_ranges: tuple[tuple[int, int], ...]
    unusable_steps: tuple[int, ...]
    missing_metric_steps: tuple[int, ...]
    omitted_steps: tuple[int, ...]
    truncated_steps: tuple[int, ...]
    omitted_inputs: tuple[InputName, ...]


class InputObservation(_ContextModel):
    name: InputName
    state: InputState


class ObservationContext(_ContextModel):
    criterion_id: CriterionId
    observation_context_ref: str
    coverage_ref: str
    state: Literal["assessable", "unobservable", "excluded"]
    inputs: tuple[InputObservation, ...]
    allowed_refs: tuple[str, ...]
    absence_supported: bool


class ReportContext(_ContextModel):
    session_id: str
    title: str
    policy_version: str
    policy_fingerprint: str
    coverage: Coverage
    evidence: tuple[EvidenceRef, ...]
    observations: tuple[ObservationContext, ...]


class ReportContextBudgetError(ValueError):
    pass


def _passages(transcript: str):
    """Partition usable text into exact offsets without joining cut fragments."""
    boundaries = [match.end() for match in _BREAK.finditer(transcript)]
    boundaries.append(len(transcript))
    start = 0
    for boundary in boundaries:
        while start < boundary:
            end = min(start + _MAX_PASSAGE_CHARS, boundary)
            if start < REPORT_TRANSCRIPT_EXCERPT_CHARS < end:
                end = REPORT_TRANSCRIPT_EXCERPT_CHARS
            if end < boundary:
                space = transcript.rfind(" ", start + (end - start) // 2, end)
                if space != -1:
                    end = space + 1
            passage = transcript[start:end]
            if passage.strip():
                left = start + len(passage) - len(passage.lstrip())
                right = start + len(passage.rstrip())
                yield left, right
            start = end


def _selection_order(refs: Sequence[EvidenceRef]) -> tuple[EvidenceRef, ...]:
    transcript = [ref for ref in refs if ref.source_type == "transcript"]
    if not transcript:
        return tuple(refs)
    priority = [transcript[0], transcript[-1]]
    for index, ref in enumerate(transcript):
        if _CORRECTION.search(ref.text or ""):
            priority += [ref]
            if index:
                priority += [transcript[index - 1]]
    # Cover both sides of the largest remaining chronology gap early.
    ranges = deque([(0, len(transcript))])
    while ranges:
        lo, hi = ranges.popleft()
        if lo >= hi:
            continue
        mid = (lo + hi) // 2
        priority.append(transcript[mid])
        ranges += [(lo, mid), (mid + 1, hi)]
    metadata = [ref for ref in refs if ref.source_type != "transcript"]
    return tuple({ref.ref_id: ref for ref in (
        priority[:2] + metadata + priority[2:]
    )}.values())


def _missing_ranges(steps: Sequence[int], final_step: int | None) -> tuple[tuple[int, int], ...]:
    limits = [0, *steps, (final_step if final_step is not None else max(steps, default=0)) + 1]
    return tuple((left + 1, right - 1) for left, right in zip(limits, limits[1:]) if right > left + 1)


def build_report_context(
    *,
    session_id: str,
    title: str,
    segments: Sequence[ReportSegmentRecord],
    policy: ReportPolicy,
    slides: Sequence[SlideInfo] = (),
    presentation_task: str | None = None,
    verified_audience_profile: str | None = None,
    slide_matches: Sequence[SlideMatch] = (),
    slide_displays: Sequence[SlideDisplay] = (),
    utterance_timings: Sequence[UtteranceTiming] = (),
    recording_complete: bool = False,
    final_step: int | None = None,
    max_chars: int = _DEFAULT_MAX_CHARS,
) -> ReportContext:
    """Build a bounded context from records already authorized for this session.

    recording_complete requires an independent record of all observation windows.
    Consecutive report rows or a finish request alone cannot prove completeness.
    """
    if not session_id:
        raise ValueError("Report context requires a session id")
    ordered = sorted(segments, key=lambda item: item.step)
    steps = [item.step for item in ordered]
    if len(steps) != len(set(steps)):
        raise ValueError("Report context requires unique finalized segment steps")
    if final_step is not None and final_step < max(steps, default=0):
        raise ValueError("Final step precedes an observed segment")
    key = sha256(session_id.encode("utf-8")).hexdigest()[:16]
    coverage_ref = f"{key}:coverage"
    missing_ranges = _missing_ranges(steps, final_step)
    by_step = {item.step: item for item in ordered}
    timing_by_span = {
        (item.step, item.start_offset, item.end_offset): item
        for item in utterance_timings
        if item.step in by_step and item.end_offset <= len(by_step[item.step].transcript)
    }
    refs = []
    usable_steps = []
    metric_missing_steps = []
    for item in ordered:
        if item.speech_metrics.duration_s <= 0 or "latest_speech" in item.evaluation.missing_inputs:
            metric_missing_steps.append(item.step)
        if not any(char.isalnum() for char in item.transcript):
            continue
        usable_steps.append(item.step)
        for start, end in _passages(item.transcript):
            timing = timing_by_span.get((item.step, start, end))
            refs.append(EvidenceRef(
                ref_id=f"{key}:t{item.step}.{start}.{end}",
                source_type="transcript",
                step=item.step,
                start_offset=start,
                end_offset=end,
                text=item.transcript[start:end],
                start_sec=timing.start_sec if timing else None,
                end_sec=timing.end_sec if timing else None,
                timing_verified=timing is not None,
                public_segment_id=(
                    report_segment_evidence_id(item.step)
                    if end <= REPORT_TRANSCRIPT_EXCERPT_CHARS else None
                ),
            ))
    source_counts = {
        step: 0 for step in usable_steps
    }
    for ref in refs:
        source_counts[ref.step] += 1
    unusable_steps = tuple(step for step in steps if step not in source_counts)
    slides_by_index = {slide.index: slide for slide in slides}
    slide_indexes = set()
    for index, slide in sorted(slides_by_index.items()):
        if not slide.text.strip():
            continue
        slide_indexes.add(index)
        refs.append(EvidenceRef(
            ref_id=f"{key}:s{index}", source_type="slide", slide_index=index, text=slide.text
        ))
    for kind, value in (("presentation_task", presentation_task), ("audience_profile", verified_audience_profile)):
        if value and value.strip():
            refs.append(EvidenceRef(ref_id=f"{key}:{kind}", source_type=kind, text=value))
    for item in sorted(set(slide_matches), key=lambda item: (item.step, item.slide_index, item.status)):
        if item.step in source_counts and item.slide_index in slide_indexes:
            refs.append(EvidenceRef(
                ref_id=f"{key}:m{item.step}.{item.slide_index}.{item.status}",
                source_type="slide_match",
                step=item.step,
                slide_index=item.slide_index,
                match_status=item.status,
            ))
    for number, item in enumerate(sorted(
        slide_displays, key=lambda item: (item.start_sec, item.end_sec, item.slide_index)
    )):
        if item.slide_index in slide_indexes:
            refs.append(EvidenceRef(
                ref_id=f"{key}:d{number}",
                source_type="slide_display",
                slide_index=item.slide_index,
                start_sec=item.start_sec,
                end_sec=item.end_sec,
                timing_verified=True,
            ))
    ranked = _selection_order(refs)
    rule_by_id = {rule.criterion_id: rule for rule in policy.rules}
    priority = {ref.ref_id: index for index, ref in enumerate(ranked)}
    fingerprint = policy.fingerprint

    def materialize(ref_limit: int) -> ReportContext:
        selected_ids = {ref.ref_id for ref in ranked[:ref_limit]}
        evidence = tuple(ref for ref in refs if ref.ref_id in selected_ids)
        included_counts: dict[int, int] = {}
        for ref in evidence:
            if ref.source_type == "transcript":
                included_counts[ref.step] = included_counts.get(ref.step, 0) + 1
        omitted_steps = tuple(step for step in usable_steps if step not in included_counts)
        truncated_steps = tuple(
            step for step in included_counts if included_counts[step] < source_counts[step]
        )
        all_present = not (missing_ranges or unusable_steps or omitted_steps or truncated_steps)
        complete = recording_complete and bool(evidence) and bool(included_counts) and all_present
        refs_by_source = {
            source: tuple(ref for ref in evidence if ref.source_type == source)
            for source in (
                "transcript", "slide", "slide_match", "slide_display",
                "presentation_task", "audience_profile",
            )
        }
        text_quality = sum(
            char.isalnum() for ref in refs_by_source["transcript"] for char in (ref.text or "")
        )
        selected_slide_indexes = {ref.slide_index for ref in refs_by_source["slide"]}
        matches = [
            ref for ref in refs_by_source["slide_match"]
            if ref.step in included_counts and ref.slide_index in selected_slide_indexes
            and ref.match_status != "uncertain"
        ]
        visible_timed_indexes = {ref.slide_index for ref in refs_by_source["slide_display"]}
        timed_steps = {ref.step for ref in refs_by_source["transcript"] if ref.timing_verified}
        verified_alignment = any(
            ref.match_status == "matched" and ref.step in timed_steps
            and ref.slide_index in visible_timed_indexes for ref in matches
        )
        checks: dict[InputName, tuple[bool, bool, InputState]] = {
            # source present, enough selected information to use it, unavailable detail
            "transcript": (bool(ordered), text_quality >= 12,
                           "damaged" if ordered and not usable_steps else "insufficient"),
            "segment_order": (bool(ordered), bool(included_counts) and not missing_ranges, "insufficient"),
            "slide_content": (bool(slides), bool(selected_slide_indexes),
                              "damaged" if not slide_indexes else "insufficient"),
            "slide_matches": (bool(slide_matches), bool(matches), "insufficient"),
            "slide_display_times": (bool(slide_displays), verified_alignment, "insufficient"),
            "utterance_times": (bool(utterance_timings), verified_alignment, "insufficient"),
            "presentation_task": (bool(presentation_task and presentation_task.strip()),
                                  bool(refs_by_source["presentation_task"]), "insufficient"),
            "audience_profile": (bool(verified_audience_profile and verified_audience_profile.strip()),
                                 bool(refs_by_source["audience_profile"]), "insufficient"),
        }
        omitted_input_sources: dict[InputName, EvidenceSource] = {
            "slide_content": "slide", "slide_matches": "slide_match",
            "slide_display_times": "slide_display", "presentation_task": "presentation_task",
            "audience_profile": "audience_profile",
        }
        omitted_inputs = tuple(
            name for name, source in omitted_input_sources.items()
            if any(ref.source_type == source and ref.ref_id not in selected_ids for ref in refs)
        )
        observations = []
        for criterion_id, rule in rule_by_id.items():
            inputs = []
            for name in rule.required_inputs:
                if rule.availability == "excluded":
                    state: InputState = "excluded"
                else:
                    present, enough, detail = checks[name]
                    state = "available" if enough else detail if present else "missing"
                inputs.append(InputObservation(name=name, state=state))
            assessable = all(item.state == "available" for item in inputs)
            allowed = {
                ref.ref_id for ref in sorted(
                    (ref for ref in evidence if ref.source_type in rule.evidence_sources),
                    key=lambda ref: priority[ref.ref_id],
                )[:rule.max_evidence_refs]
            } if assessable else set()
            # Short excerpts can support a specific observation; they cannot prove
            # absence across a presentation or a criterion's required range.
            allows_absence = (
                assessable and complete and text_quality >= 120
                and "coverage" in rule.relations
                and criterion_id in {"C2", "C3", "S1", "S2", "S3"}
            )
            observations.append(ObservationContext(
                criterion_id=criterion_id,
                observation_context_ref=f"{key}:{criterion_id}",
                coverage_ref=coverage_ref,
                state="assessable" if assessable else (
                    "excluded" if rule.availability == "excluded" else "unobservable"
                ),
                inputs=tuple(inputs),
                allowed_refs=tuple(ref.ref_id for ref in evidence if ref.ref_id in allowed),
                absence_supported=allows_absence,
            ))
        return ReportContext(
            session_id=session_id,
            title=title,
            policy_version=policy.policy_version,
            policy_fingerprint=fingerprint,
            evidence=evidence,
            observations=tuple(observations),
            coverage=Coverage(
                coverage_ref=coverage_ref,
                source_segment_count=len(steps),
                recording_complete=recording_complete,
                complete=complete,
                available_steps=tuple(usable_steps),
                unusable_steps=unusable_steps,
                missing_step_ranges=missing_ranges,
                missing_metric_steps=tuple(metric_missing_steps),
                omitted_steps=omitted_steps,
                truncated_steps=truncated_steps,
                omitted_inputs=omitted_inputs,
            ),
        )

    context = materialize(len(ranked))
    if len(context.model_dump_json()) <= max_chars:
        return context
    best = materialize(0)
    if len(best.model_dump_json()) > max_chars:
        raise ReportContextBudgetError("Serialized report coverage exceeds the context budget")
    low, high = 1, len(ranked) - 1
    while low <= high:
        mid = (low + high) // 2
        candidate = materialize(mid)
        if len(candidate.model_dump_json()) <= max_chars:
            best, low = candidate, mid + 1
        else:
            high = mid - 1
    return best
