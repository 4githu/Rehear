from __future__ import annotations

from hashlib import sha256
from pathlib import Path
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


CriterionId = Literal[
    "C1", "C2", "C3", "C4", "S1", "S2", "S3", "S4",
    "D1", "D2", "D3", "D4", "I1", "I2", "I3", "I4",
]
InputName = Literal[
    "transcript", "presentation_task", "segment_order", "slide_content",
    "slide_matches", "slide_display_times", "utterance_times", "audience_profile",
    "speech_metrics", "attributed_pauses", "attributed_fillers", "prosody", "head_direction",
    "verified_reactions", "question_answer_pairs",
]
EvidenceSource = Literal[
    "transcript", "slide", "slide_display", "slide_match", "speech_metric",
    "presentation_task", "audience_profile",
]
EvidenceRelation = Literal["support", "counter", "coverage"]
ReportTarget = Literal[
    "engagement_description", "credibility_description", "clarity_description",
    "overall_summary", "key_feedback", "message_clarity", "structure_flow",
    "evidence_use", "claim_evidence_link", "vocabulary_expression",
]
_EXPECTED_CRITERIA = tuple(
    f"{domain}{number}" for domain in "CSDI" for number in range(1, 5)
)
_MANIFEST = Path(__file__).with_name("policies") / "eait-report-v1.json"
_Hash = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]


class _PolicyModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class PolicySource(_PolicyModel):
    file: Annotated[str, Field(min_length=1)]
    sections: Annotated[tuple[str, ...], Field(min_length=1)]
    file_sha256: _Hash


class PolicyRule(_PolicyModel):
    criterion_id: CriterionId
    name: str
    scope: Literal["presentation_body", "question_and_answer"]
    availability: Literal["standard", "conditional", "excluded"]
    sources: Annotated[tuple[PolicySource, ...], Field(min_length=1)]
    required_inputs: Annotated[tuple[InputName, ...], Field(min_length=1)]
    evidence_sources: tuple[EvidenceSource, ...]
    max_evidence_refs: int = Field(ge=0, le=24)
    relations: tuple[EvidenceRelation, ...]
    targets: tuple[ReportTarget, ...]
    observation_guidance: str
    indicators: Annotated[tuple[str, str, str], Field(description="Strong, mixed, weak observations")]

    @model_validator(mode="after")
    def validate_operating_scope(self) -> Self:
        if any(len(set(items)) != len(items) for items in (
            self.required_inputs, self.evidence_sources, self.relations, self.targets
        )):
            raise ValueError(f"{self.criterion_id}: duplicate policy entry")
        product_fields = (
            self.targets, self.evidence_sources, self.relations, self.max_evidence_refs
        )
        if self.availability == "excluded":
            if any(product_fields):
                raise ValueError(f"{self.criterion_id}: excluded criterion has product fields")
        elif not all(product_fields) or "support" not in self.relations:
            raise ValueError(f"{self.criterion_id}: active criterion has incomplete product policy")
        return self


class ReportPolicy(_PolicyModel):
    policy_version: str = Field(min_length=1)
    target_mapping_version: str = Field(min_length=1)
    eait_archive_sha256: _Hash
    example_status: Literal["pending_expert_review"]
    feedback_guidance: Annotated[tuple[str, ...], Field(min_length=1)]
    rules: tuple[PolicyRule, ...]

    @model_validator(mode="after")
    def validate_registration(self) -> Self:
        if tuple(rule.criterion_id for rule in self.rules) != _EXPECTED_CRITERIA:
            raise ValueError("EAIT rules must appear exactly once in canonical order")
        for rule in self.rules:
            excluded = rule.criterion_id.startswith("D") or rule.criterion_id in {"I3", "I4"}
            if excluded != (rule.availability == "excluded"):
                raise ValueError(f"{rule.criterion_id}: invalid product scope")
            if (rule.scope == "question_and_answer") != (rule.criterion_id == "I4"):
                raise ValueError(f"{rule.criterion_id}: invalid presentation scope")
        return self

    @property
    def fingerprint(self) -> str:
        return sha256(self.model_dump_json().encode("utf-8")).hexdigest()


def load_report_policy(path: Path | None = None) -> ReportPolicy:
    """Load and validate one immutable registered policy, with no external lookups."""
    return ReportPolicy.model_validate_json((path or _MANIFEST).read_bytes())
