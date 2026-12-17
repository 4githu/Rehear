import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from odi.EVC.report_v2.report_context import (
    ReportContextBudgetError,
    SlideMatch,
    build_report_context,
)
from odi.EVC.report_v2.report_policy import load_report_policy
from odi.EVC.report_v2.report_schema import ReportSegmentRecord
from odi.EVC.schema import SlideInfo


_WAV_BASELINES = Path(__file__).resolve().parents[3] / ".pytest_cache" / "rehear-wav-baseline"
_WAV_TRANSCRIPT = "A00_S01_F_F_03_089_02_WA_MO.snapshot.json"
_WAV_WITH_QUALIFICATION = "A01_S01_M_F_08_139_02_WA_MO.snapshot.json"


def _read_wav_snapshot(name):
    path = _WAV_BASELINES / name
    if not path.is_file():
        pytest.skip("Run the supplied WAV baseline to generate this private fixture")
    data = json.loads(path.read_text(encoding="utf-8"))
    return [ReportSegmentRecord.model_validate(segment) for segment in data["segments"]]


@pytest.fixture
def context():
    policy = load_report_policy()

    def build(*, session_id="session-a", title="", segments=(), **kwargs):
        return build_report_context(
            session_id=session_id, title=title, segments=segments, policy=policy, **kwargs
        )

    return build


def _observation(context, criterion_id):
    return next(item for item in context.observations if item.criterion_id == criterion_id)


def _states(observation):
    return {item.name: item.state for item in observation.inputs}


def test_policy_validates_registration_and_excludes_delivery_qa_and_reactions(tmp_path):
    policy = load_report_policy()
    assert policy.policy_version == "eait-report-v1"
    assert len(policy.fingerprint) == 64
    assert len(policy.rules) == 16
    by_id = {rule.criterion_id: rule for rule in policy.rules}
    assert by_id["I3"].availability == "excluded"
    assert by_id["I4"].availability == "excluded"
    assert by_id["I2"].relations == ("support", "counter")
    assert by_id["C4"].availability == "conditional"
    assert any("A.4" in source.sections for source in by_id["S2"].sources)
    data = policy.model_dump(mode="json")
    data["rules"][0]["criterion_id"] = "C2"
    path = tmp_path / "bad-policy.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValidationError, match="exactly once"):
        load_report_policy(path)


def test_missing_inputs_are_distinguished_from_excluded_or_observed_absent(context):
    report = context()
    assert report.evidence == ()
    assert _states(_observation(report, "C2")) == {"transcript": "missing"}
    assert _observation(report, "C2").state == "unobservable"
    assert not _observation(report, "C2").absence_supported
    assert _observation(report, "I3").state == "excluded"
    assert _observation(report, "I4").state == "excluded"
    with pytest.raises(ReportContextBudgetError):
        context(max_chars=1)


def test_meaning_match_does_not_prove_display_timing_or_supply_audience_profile(context):
    segments = _read_wav_snapshot(_WAV_TRANSCRIPT)
    slide = SlideInfo(index=0, text=segments[0].transcript[:80])
    kwargs = {
        "segments": segments,
        "slides": [slide],
        "slide_matches": [SlideMatch(step=1, slide_index=0, status="matched")],
    }
    report = context(**kwargs)
    assert _observation(report, "C4").state == "assessable"
    assert _states(_observation(report, "S4"))["slide_display_times"] == "missing"
    assert _observation(report, "S4").state == "unobservable"
    assert _states(_observation(report, "I1"))["audience_profile"] == "missing"
    assert _observation(report, "I2").state == "assessable"
    assert not _observation(report, "I2").absence_supported

    # Typed source IDs on otherwise identical records still belong to one session.
    other = context(session_id="session-b", **kwargs)
    assert {ref.ref_id for ref in report.evidence}.isdisjoint(
        ref.ref_id for ref in other.evidence
    )
    c2_refs = set(_observation(report, "C2").allowed_refs)
    assert c2_refs
    assert all(ref.source_type == "transcript" for ref in report.evidence if ref.ref_id in c2_refs)
    assert all(not ref.timing_verified and ref.start_sec is None for ref in report.evidence)


def test_complete_recording_requires_independent_coverage_and_enough_transcript(context):
    segments = _read_wav_snapshot(_WAV_TRANSCRIPT)
    record = context(segments=segments)
    assert not _observation(record, "C2").absence_supported
    assert not record.coverage.complete
    verified = context(segments=segments, recording_complete=True, final_step=len(segments))
    assert verified.coverage.complete
    assert _observation(verified, "C2").absence_supported
    assert not _observation(verified, "I2").absence_supported

    short_segment = segments[0].model_copy(update={"transcript": segments[0].transcript[:4]})
    short = context(segments=[short_segment], recording_complete=True, final_step=1)
    assert _states(_observation(short, "C2")) == {"transcript": "insufficient"}
    assert not _observation(short, "C2").absence_supported

    unavailable = segments[-1].model_copy(update={
        "speech_metrics": segments[-1].speech_metrics.model_copy(update={"duration_s": 0}),
        "transcript": " ",
    })
    damaged = context(
        segments=[segments[0], unavailable],
        recording_complete=True,
        final_step=len(segments) + 1,
    )
    assert damaged.coverage.missing_step_ranges == ((2, len(segments) - 1), (len(segments) + 1,) * 2)
    assert damaged.coverage.unusable_steps == (unavailable.step,)
    assert damaged.coverage.missing_metric_steps == (unavailable.step,)
    assert not _observation(damaged, "C2").absence_supported


def test_budget_preserves_original_order_ends_and_observed_qualification(context):
    segments = _read_wav_snapshot(_WAV_WITH_QUALIFICATION)
    full = context(segments=segments, max_chars=100000)
    qualifying = {
        ref.ref_id for ref in full.evidence if ref.text and ("다만" in ref.text or "아니라" in ref.text)
    }
    assert qualifying
    chosen = context(segments=list(reversed(segments)), max_chars=11000, recording_complete=True)
    assert len(chosen.model_dump_json()) <= 11000
    assert chosen.coverage.omitted_steps or chosen.coverage.truncated_steps
    assert not _observation(chosen, "C2").absence_supported
    assert chosen.evidence[0].ref_id == full.evidence[0].ref_id
    assert chosen.evidence[-1].ref_id == full.evidence[-1].ref_id
    assert qualifying.intersection(ref.ref_id for ref in chosen.evidence)
    original = {item.step: item.transcript for item in segments}
    positions = [(ref.step, ref.start_offset) for ref in chosen.evidence]
    assert positions == sorted(positions)
    for ref in chosen.evidence:
        transcript = original[ref.step]
        assert ref.text == transcript[ref.start_offset:ref.end_offset]
        if ref.public_segment_id:
            assert ref.text in transcript[:800]
