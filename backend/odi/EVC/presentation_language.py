"""Language for a single presentation. Never change user evidence or scores."""
import re


def language_tag(value):
    key = str(value or "").strip().lower().replace("_", "-").split("-")[0]
    if key in {"영어", "english", "en"}:
        return "en-US"
    if key in {"한국어", "korean", "ko"}:
        return "ko-KR"
    return None


METRICS = {
    "message_clarity": ("Main message", "State your main point in one sentence before giving details."),
    "structure_flow": ("Structure and flow", "Connect each section to the next with a short transition."),
    "evidence_use": ("Supporting evidence", "Give one specific example for each key claim."),
    "claim_evidence_link": ("Reasoning", "Explain how the evidence supports the claim."),
    "vocabulary_expression": ("Word choice", "Replace technical terms with familiar words where possible."),
    "gaze": ("Eye contact", "Look at different parts of the audience between key points."),
    "speech_rate": ("Speaking pace", "Pause before key points and keep a steady pace."),
    "pronunciation": ("Pronunciation", "Practice difficult words slowly before repeating the full sentence."),
    "filler_words": ("Filler words", "Try a short pause instead of a filler word."),
    "time_management": ("Timing", "Set a time limit for each section and leave time for the conclusion."),
}


def _english(text, fallback):
    return fallback if not text or re.search("[가-힣]", text) else text


def _summary(name, score):
    if score is None:
        return f"Not enough data to assess {name.lower()}."
    if score >= 80:
        return f"{name} was a strength in this presentation."
    if score >= 65:
        return f"{name} was generally effective but could be more consistent."
    return f"Focus on {name.lower()} in your next rehearsal."


def localize_report(report):
    """Apply English defaults even when the AI provider times out."""
    report.score.grade = {"매우 우수": "Excellent", "우수": "Good", "보통": "Fair",
                          "개선 필요": "Needs improvement"}.get(report.score.grade, report.score.grade)
    card = report.score_card
    for key in ("engagement", "clarity", "credibility"):
        setattr(card.descriptions, key, _english(getattr(card.descriptions, key), _summary(key.capitalize(), getattr(card.scores, key))))
    detail = report.detail_analysis
    metrics = detail.content_metrics + detail.delivery_metrics
    for metric in metrics:
        name, tip = METRICS[metric.id]
        metric.reason = _english(metric.reason, _summary(name, metric.score))
        if metric.score is None:
            metric.reason = ("The speech recognizer did not provide pronunciation scores."
                             if metric.id == "pronunciation" else _summary(name, None))
            metric.coaching = None
        elif metric.coaching is not None:
            metric.coaching = _english(metric.coaching, tip)
    for training in report.recommended_trainings:
        name, tip = METRICS.get(training.id.removeprefix("training-"),
                                ("Presentation", "Rehearse this section again."))
        training.title = _english(training.title, name + " practice")
        training.description = _english(training.description, tip)
        training.type = _english(training.type, "VR practice")
    for event in [*report.timeline, *report.audience_analysis.events]:
        label = "Strong moment" if event.type == "positive" else "Moment to review"
        if hasattr(event, "title"):
            event.title = _english(event.title, label)
            event.description = _english(event.description, f"Review this part of slide {event.slide}." if event.slide else "Replay this segment.")
        else:
            event.label = _english(event.label, label)
    for item in report.evidence:
        item.evaluation_summary = _english(item.evaluation_summary, f"Review the transcript for slide {item.slide}.")
    if report.qa_feedback:
        assessed = sum(question.assessment_status == "evaluated" for question in report.qa_feedback.questions)
        report.qa_feedback.summary = _english(report.qa_feedback.summary, f"{assessed} of {len(report.qa_feedback.questions)} answers assessed. Scores are shown only when supported by evidence.")
    insight = report.ai_insight
    insight.title = _english(insight.title, "Presentation overview")
    insight.description = _english(insight.description, f"Overall score: {report.score.overall_score}/100. Review the highlighted segments below.")
    for items, title in [(insight.strengths, "Strongest moment for clarity"),
                         (insight.improvements, "Clarity to review")]:
        for item in items:
            item.title = _english(item.title, title)
            item.description = _english(item.description, "Compare this segment with the rest of your presentation.")
            item.action = _english(item.action, "Check how clearly the example connects to the main point.")
