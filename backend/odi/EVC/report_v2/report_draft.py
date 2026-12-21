from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from .report_context import EvidenceRef, ReportContext
from .report_policy import CriterionId, ReportPolicy, ReportTarget
from .report_schema import (
    AIInsight, AIInsightItem, QuestionAnswerEvidence, QuestionScoreValues, ReportFeedback, ReportSegmentRecord,
)


DraftTarget = Literal[
    "engagement_description", "credibility_description", "clarity_description",
    "overall_summary", "strength", "improvement", "message_clarity", "structure_flow",
    "evidence_use", "claim_evidence_link", "vocabulary_expression",
]
Dimension = Literal["engagement", "credibility", "clarity"]
_CARD_TARGETS = {"strength", "improvement"}
_DIMENSIONS = {
    "engagement_description": "engagement",
    "credibility_description": "credibility",
    "clarity_description": "clarity",
}
_NUMBER = re.compile(
    r"\d|[%‰℃°]|(?:[일이삼사오육칠팔구십백천만억조영]+|한|두|세|네|다섯|여섯|일곱|여덟|아홉|열)"
    r"\s*(?:번|명|회|개|초|분|시간|주일|개월|년|퍼센트|배|만원|억원|원어치)(?![가-힣])"
    r"|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|hundred|thousand|million|billion)\b",
    re.IGNORECASE,
)
_ABSENCE = re.compile(
    r"없[었습는고어음지]|부재|전혀|한\s*번도|미제시|누락|빠[졌지져]|"
    r"(?:제시|언급|설명|정리|확인|제공|연결|포함|드러나)\s*(?:가\s*)?"
    r"(?:않|하지\s*않|되지\s*않)|\b(?:never|absent|missing|omitted)\b",
    re.IGNORECASE,
)
_OTHER_SCOPE = re.compile(
    r"슬라이드|시선|눈맞춤|목소리|발음|청중.{0,8}(?:이해했|공감했|만족했|몰입했|반응했|고개를 끄덕)"
    r"|점수|백분위|시뮬레이션|\b(?:slides?|scores?|ranks?|percentile)\b",
    re.IGNORECASE,
)
_QUOTATION = re.compile(r"[\"“”‘’「」『』«»]")


class _DraftModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class DraftCitation(_DraftModel):
    ref_id: str
    quote: str | None


class DraftFinding(_DraftModel):
    criterion_id: CriterionId
    observation_state: Literal["observed", "observed_absent", "unassessable"]
    coverage_ref: str | None
    citations: list[DraftCitation]
    counter_citations: list[DraftCitation]
    title: str | None
    description: str
    action: str | None
    dimension: Dimension | None


class DraftScoreDescriptions(_DraftModel):
    engagement: DraftFinding | None
    credibility: DraftFinding | None
    clarity: DraftFinding | None


class DraftContentFeedback(_DraftModel):
    message_clarity: DraftFinding | None
    structure_flow: DraftFinding | None
    evidence_use: DraftFinding | None
    claim_evidence_link: DraftFinding | None
    vocabulary_expression: DraftFinding | None


class DraftKeyFeedback(_DraftModel):
    strengths: list[DraftFinding]
    improvements: list[DraftFinding]


class DraftQaScores(_DraftModel):
    understanding: int | None
    clarity: int | None
    evidence: int | None


class DraftQaAssessment(_DraftModel):
    question_index: int
    answer_quote_index: int | None
    scores: DraftQaScores
    strength: str | None
    improvement: str | None
    suggested_answer: str | None
    unassessable_reason: Literal["unclear_transcript", "insufficient_answer"] | None = None


class QaAssessmentDraft(_DraftModel):
    qa_assessments: list[DraftQaAssessment]


class ReportDraft(_DraftModel):
    policy_version: str
    overall_summary: DraftFinding | None
    key_feedback: DraftKeyFeedback
    score_descriptions: DraftScoreDescriptions
    content_feedback: DraftContentFeedback
    qa_assessments: list[DraftQaAssessment] = Field(default_factory=list)


@dataclass(frozen=True)
class _VerifiedFinding:
    target: DraftTarget
    title: str | None
    description: str
    action: str | None
    dimension: Dimension | None
    quotes: tuple[str, ...]
    evidence_ids: tuple[str, ...]


@dataclass(frozen=True)
class _VerifiedQaAssessment:
    question_index: int
    answer_quote: str
    scores: QuestionScoreValues
    strength: str | None
    improvement: str | None
    suggested_answer: str | None


@dataclass(frozen=True)
class QaAssessmentOutcome:
    status: Literal["evaluated", "unassessable", "failed"]
    reason: str | None = None
    retryable: bool = False


@dataclass(frozen=True)
class ValidatedReportDraft:
    findings: tuple[_VerifiedFinding, ...]
    rejected: dict[str, int]
    submitted_card_targets: frozenset[DraftTarget] = frozenset()
    qa_assessments: tuple[_VerifiedQaAssessment, ...] = ()
    qa_outcomes: dict[int, QaAssessmentOutcome] = field(default_factory=dict)


def _citation_matches(
    citation: DraftCitation, ref: EvidenceRef, original_by_step: dict[int, str]
) -> bool:
    if ref.source_type != "transcript":
        return citation.quote is None
    if ref.step is None or ref.start_offset is None or ref.end_offset is None:
        return False
    original = original_by_step.get(ref.step, "")
    quote = citation.quote
    return bool(
        ref.text and quote and 8 <= len(quote) <= 90 and quote == quote.strip()
        and 0 <= ref.start_offset < ref.end_offset <= len(original)
        and original[ref.start_offset:ref.end_offset] == ref.text
        and quote in ref.text
    )


def _copy_error(target: DraftTarget, finding: DraftFinding, title: str | None, action: str | None) -> str | None:
    fields = [("description", finding.description, 245)]
    if target in _CARD_TARGETS or target == "overall_summary":
        fields.append(("title", title, 64))
    if target not in (*_DIMENSIONS, "overall_summary"):
        fields.append(("action", action, 170))
    for name, value, limit in fields:
        if not value or not value.strip() or len(value) > limit or "\n" in value:
            return f"copy_{name}_format"
        if _NUMBER.search(value):
            return f"copy_{name}_quantity"
        if _QUOTATION.search(value):
            return f"copy_{name}_embedded_quote"
        if finding.criterion_id not in {"C4", "S4"} and _OTHER_SCOPE.search(value):
            return f"copy_{name}_scope"
        if finding.observation_state != "observed_absent" and _ABSENCE.search(value):
            return f"copy_{name}_uncovered_absence"
    return None


def _qa_copy(value: str | None, limit: int) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value or len(value) > limit:
        return None
    return value


def qa_quote_candidates(answer: str) -> list[str]:
    """Return exact, bounded excerpts from this answer for model selection."""
    candidates = []
    minimum = min(8, len(answer.strip()))
    for sentence in re.split(r"(?<=[.!?。！？])\s+|[\r\n]+", answer):
        for offset in range(0, len(sentence), 100):
            quote = sentence[offset:offset + 100].strip()
            if minimum <= len(quote) <= 120 and any(char.isalnum() for char in quote):
                candidates.append(quote)
    if not candidates:
        text = answer.strip()
        if any(char.isalnum() for char in text):
            if len(text) <= 120:
                candidates.append(text)
            else:
                first = next(index for index, char in enumerate(text) if char.isalnum())
                start = max(0, min(first, len(text) - 100))
                quote = text[start:start + 100].strip()
                if len(quote) >= minimum:
                    candidates.append(quote)
    return list(dict.fromkeys(candidates))


def validate_qa_assessments(
    assessments: list[DraftQaAssessment],
    question_answers: Sequence[QuestionAnswerEvidence],
    rejected: Counter[str],
) -> tuple[tuple[_VerifiedQaAssessment, ...], dict[int, QaAssessmentOutcome]]:
    answers = {turn.question_index: turn.answer for turn in question_answers}
    counts = Counter(item.question_index for item in assessments)
    outcomes = {index: QaAssessmentOutcome("failed", "model_omitted", True) for index in answers}
    verified = []
    for item in assessments:
        if counts[item.question_index] != 1:
            rejected["qa_duplicate"] += 1
            if item.question_index in outcomes:
                outcomes[item.question_index] = QaAssessmentOutcome("failed", "duplicate_assessment", True)
            continue
        answer = answers.get(item.question_index)
        candidates = qa_quote_candidates(answer) if answer is not None else []
        index = item.answer_quote_index
        quote = candidates[index] if index is not None and 0 <= index < len(candidates) else None
        scores = item.scores.model_dump(exclude_none=True)
        if answer is not None and not candidates and index is None and item.unassessable_reason is not None and not scores:
            outcomes[item.question_index] = QaAssessmentOutcome("unassessable", item.unassessable_reason)
            continue
        if (answer is None or not quote or not min(8, len(answer.strip())) <= len(quote) <= 120
                or quote not in answer or quote != quote.strip() or not any(c.isalnum() for c in quote)):
            rejected["qa_citation"] += 1
            if item.question_index in outcomes:
                outcomes[item.question_index] = QaAssessmentOutcome("failed", "invalid_citation", True)
            continue
        if item.unassessable_reason is not None and not scores:
            outcomes[item.question_index] = QaAssessmentOutcome("unassessable", item.unassessable_reason)
            continue
        if item.unassessable_reason is not None or not scores or any(value not in {0, 25, 50, 75, 100} for value in scores.values()):
            rejected["qa_score"] += 1
            outcomes[item.question_index] = QaAssessmentOutcome("failed", "invalid_score", True)
            continue
        outcomes[item.question_index] = QaAssessmentOutcome("evaluated")
        verified.append(_VerifiedQaAssessment(
            question_index=item.question_index,
            answer_quote=quote,
            scores=QuestionScoreValues(**scores),
            strength=_qa_copy(item.strength, 245),
            improvement=_qa_copy(item.improvement, 245),
            suggested_answer=_qa_copy(item.suggested_answer, 450),
        ))
    return tuple(verified), outcomes


def validate_report_draft(
    draft: ReportDraft, context: ReportContext, policy: ReportPolicy, segments: list[ReportSegmentRecord],
    *, question_answers: Sequence[QuestionAnswerEvidence] = (),
) -> ValidatedReportDraft:
    """Reject only the affected report finding at the provider boundary."""
    if draft.policy_version != policy.policy_version or context.policy_fingerprint != policy.fingerprint:
        return ValidatedReportDraft((), {"policy_version": 1})
    rules = {rule.criterion_id: rule for rule in policy.rules}
    observations = {item.criterion_id: item for item in context.observations}
    selected = {item.ref_id: item for item in context.evidence}
    original_by_step = {item.step: item.transcript for item in segments}
    findings = [
        ("overall_summary", draft.overall_summary),
        *(("strength", item) for item in draft.key_feedback.strengths[:3]),
        *(("improvement", item) for item in draft.key_feedback.improvements[:3]),
        *((target, getattr(draft.score_descriptions, field)) for target, field in _DIMENSIONS.items()),
        *list(draft.content_feedback),
    ]
    verified = []
    rejected: Counter[str] = Counter()
    for target, item in findings:
        if item is None:
            continue
        policy_target: ReportTarget = "key_feedback" if target in _CARD_TARGETS else target
        rule = rules[item.criterion_id]
        observation = observations[item.criterion_id]
        if item.observation_state == "unassessable":
            rejected["unassessable"] += 1
            continue
        if policy_target not in rule.targets or observation.state != "assessable":
            rejected["policy_scope"] += 1
            continue
        if item.observation_state == "observed_absent" and (
            not observation.absence_supported or item.coverage_ref != observation.coverage_ref
            or target == "strength" or "coverage" not in rule.relations
        ):
            rejected["absence_coverage"] += 1
            continue
        if item.counter_citations and "counter" not in rule.relations:
            rejected["counter_not_allowed"] += 1
            continue
        title = item.title if target in _CARD_TARGETS or target == "overall_summary" else None
        action = item.action if target not in (*_DIMENSIONS, "overall_summary") else None
        copy_error = _copy_error(target, item, title, action)
        if copy_error:
            rejected[copy_error] += 1
            continue
        citations = item.citations + item.counter_citations
        citation_ids = [citation.ref_id for citation in citations]
        if not item.citations or len(citation_ids) > 4 or len(citation_ids) != len(set(citation_ids)):
            rejected["citation_count"] += 1
            continue
        if any(
            citation.ref_id not in observation.allowed_refs or citation.ref_id not in selected
            or not _citation_matches(citation, selected[citation.ref_id], original_by_step)
            for citation in citations
        ):
            rejected["citation"] += 1
            continue
        first = next((citation for citation in item.citations if selected[citation.ref_id].public_segment_id), None)
        if first is None:
            rejected["public_evidence"] += 1
            continue
        ordered = [first, *(citation for citation in citations if citation is not first)]
        quotes = tuple(dict.fromkeys(citation.quote for citation in ordered if citation.quote))
        evidence_ids = tuple(dict.fromkeys(
            selected[citation.ref_id].public_segment_id for citation in ordered
            if selected[citation.ref_id].public_segment_id is not None
        ))
        verified.append(_VerifiedFinding(
            target, title, item.description, action,
            item.dimension if target in _CARD_TARGETS else None, quotes, evidence_ids,
        ))
    card_overflow = sum(max(0, len(items) - 3) for items in (draft.key_feedback.strengths, draft.key_feedback.improvements))
    if card_overflow:
        rejected["row_limit"] = card_overflow
    material = next((item for item in verified if item.target == "evidence_use"), None)
    if material is not None:
        for item in verified:
            if item.target == "claim_evidence_link" and (
                item.description == material.description or item.action == material.action
            ):
                verified.remove(item)
                rejected["duplicate_c3"] += 1
                break
    submitted_cards = frozenset(target for target, item in findings if target in _CARD_TARGETS and item is not None)
    qa_assessments, qa_outcomes = validate_qa_assessments(draft.qa_assessments, question_answers, rejected)
    return ValidatedReportDraft(tuple(verified), dict(rejected), submitted_cards, qa_assessments, qa_outcomes)


def project_report_draft(report: ReportFeedback, draft: ValidatedReportDraft) -> dict[str, int]:
    """Replace only the existing presentation feedback fields supported by this draft."""
    projected: Counter[str] = Counter()
    by_target = {item.target: item for item in draft.findings if item.target not in _CARD_TARGETS}
    for target, field in _DIMENSIONS.items():
        item = by_target.get(target)
        if item is not None:
            setattr(report.score_card.descriptions, field, item.description)
            projected[target] += 1
    for metric in report.detail_analysis.content_metrics:
        item = by_target.get(metric.id)
        if item is not None and metric.score is not None:
            source = " · ".join(f"‘{quote}’" for quote in item.quotes[:2])
            metric.reason = f"{item.description} 발언 근거 {source}"
            metric.coaching = item.action
            metric.evidence_ids = list(item.evidence_ids)
            projected[metric.id] += 1

    summary = by_target.get("overall_summary")
    strengths: list[AIInsightItem] = []
    improvements: list[AIInsightItem] = []
    seen_actions = set()
    for item in draft.findings:
        if item.target not in _CARD_TARGETS or item.action in seen_actions:
            continue
        card = AIInsightItem(title=item.title, description=item.description, action=item.action,
                             metric=item.dimension, evidence_ids=list(item.evidence_ids))
        (strengths if item.target == "strength" else improvements).append(card)
        seen_actions.add(item.action)
    if summary is not None or strengths or improvements:
        baseline = report.ai_insight
        displayed_improvements = improvements or (
            baseline.improvements if "improvement" in draft.submitted_card_targets else []
        )
        displayed_strengths = strengths or (
            baseline.strengths if "strength" in draft.submitted_card_targets else []
        )
        strength_limit = 2 if displayed_improvements else 3
        displayed_strengths = displayed_strengths[:strength_limit]
        improvement_limit = 3 - len(displayed_strengths)
        report.ai_insight = AIInsight(
            title=summary.title if summary else baseline.title,
            description=summary.description if summary else baseline.description,
            strengths=displayed_strengths,
            improvements=displayed_improvements[:improvement_limit],
        )
        if summary is not None:
            projected["overall_summary"] += 1
        if strengths:
            projected["strength"] += min(len(strengths), strength_limit)
        if improvements:
            projected["improvement"] += min(len(improvements), improvement_limit)
    return dict(projected)
