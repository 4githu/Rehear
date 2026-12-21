"""Build one evidence context for initial and adaptive audience questions."""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from .session_store import SessionRecord

# Separate the transcript and supplementary budgets so slides cannot displace speech.
_TRANSCRIPT_CHAR_BUDGET = 80_000
_SUPPLEMENT_CHAR_BUDGET = 24_000


def presentation_question_context(record: SessionRecord) -> dict[str, Any]:
    return {
        "presentation_title": record.presentation_title,
        "slides_outline": [
            {"index": slide.index, "title": slide.title, "summary": slide.summary, "text": slide.text}
            for slide in record.slides
        ],
        "transcript_segments": [segment.model_dump() for segment in record.transcript_segments],
        "segment_context": [
            {"step": segment.step, "note": segment.evaluation.segment_note,
             "avg_confidence": segment.speech_metrics.avg_confidence}
            for segment in record.report_segments
        ],
        "recent_segment_notes": record.segment_notes[-8:],
        "last_transcript_step": record.transcript_segments[-1].step if record.transcript_segments else None,
    }


def _spread_indices(count: int):
    if not count:
        return
    yield 0
    if count == 1:
        return
    yield count - 1
    intervals = [(0, count - 1)]
    while intervals:
        left, right = intervals.pop(0)
        if right - left < 2:
            continue
        middle = (left + right) // 2
        yield middle
        intervals.extend(((left, middle), (middle, right)))


def bounded_question_context(payload: dict[str, Any]) -> dict[str, Any]:
    segments = payload["transcript_segments"]
    required = set()
    for turn in [*payload.get("qa_history", []), payload.get("planned_question") or {}]:
        required.update(turn.get("source_steps", []))
    ordered = list(dict.fromkeys([
        *(i for i, segment in enumerate(segments) if segment["step"] in required),
        *_spread_indices(len(segments)),
    ]))
    selected = {}
    remaining = _TRANSCRIPT_CHAR_BUDGET
    for index in ordered:
        segment = segments[index]
        size = len(segment.get("text", ""))
        if size <= remaining or not selected:
            selected[index] = segment
            remaining -= size
    transcript = [selected[i] for i in sorted(selected)]
    steps = {segment["step"] for segment in transcript}
    result = {**payload, "transcript_segments": transcript}
    remaining = _SUPPLEMENT_CHAR_BUDGET
    notes = []
    for item in payload.get("segment_context", []):
        if item["step"] in steps and remaining > 0:
            note = (item.get("note") or "")[:min(400, remaining)]
            notes.append({**item, "note": note})
            remaining -= len(note)
    result["segment_context"] = notes
    slides = []
    related = {segment.get("slide_index", 0) for segment in transcript}
    for slide in payload.get("slides_outline", []):
        if remaining <= 0:
            break
        title = (slide.get("title") or "")[:min(100, remaining)]
        remaining -= len(title)
        summary = (slide.get("summary") or "")[:min(300, remaining)]
        remaining -= len(summary)
        text = (slide.get("text") or "")[:min(2500, remaining)] if slide["index"] in related else ""
        remaining -= len(text)
        slides.append({"index": slide["index"], "title": title, "summary": summary, "text": text})
    result["slides_outline"] = slides
    return result


def assessment_context(payload: dict[str, Any]) -> dict[str, Any]:
    fields = ("presentation_title", "language", "transcript_segments", "slides_outline",
              "segment_context", "recent_segment_notes", "last_transcript_step", "qa_history",
              "followup_focus", "accepted_questions", "rejected_questions")
    return {key: payload[key] for key in fields if key in payload}
