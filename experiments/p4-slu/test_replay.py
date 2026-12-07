"""Keep P4 timing and queue semantics checkable without provider calls."""
import json
from pathlib import Path

import pytest

from replay import Cue, candidate_events, classify_sentence, make_cue, replay_commands, run, score


def test_deadline_scheduler_replays_recent_candidates_without_change_to_recorded_detections():
    directory = Path(__file__).resolve().parent
    manifest = json.loads((directory / "manifest.json").read_text())
    recording = json.loads((directory / "realtime-2.1-mini-128.json").read_text())
    legacy = run(manifest, recording)
    revised = run(manifest, recording, deadline_aware=True)
    before = legacy["summary"]["stream_text"]
    after = revised["summary"]["stream_text"]
    assert before["detection"] == after["detection"]
    assert before["playback"]["counts"] == {"missed": 4}
    assert after["playback"]["counts"] == {"in_window": 4, "missed": 0}
    assert after["playback"]["matched_p95_s"] <= 1.5


def test_expired_semantic_cue_does_not_replay():
    near_deadline = make_cue("confusion", 0, .1, 1.55)
    commands, _ = replay_commands([near_deadline], deadline_aware=True)
    assert commands == []


def test_same_confusion_cue_chooses_one_listener_from_each_seeded_profile_set():
    cue = make_cue("confusion", 0, .5, .7)
    selected = []
    for seed in (0, 1, 42):
        commands, _ = replay_commands([cue], seed=seed, deadline_aware=True)
        actors = {command["actor"] for command in commands}
        assert len(actors) == 1
        selected.extend(actors)
    assert len(set(selected)) == 3


def test_keep_and_advance_do_not_trigger_while_evidence_is_incomplete():
    history = {}
    assert classify_sentence("같은 3월의 총 참가자는 70명입니다.", history) is None
    assert classify_sentence("같은 3월의 총 참가자는 40명", history) is None
    assert classify_sentence("같은 3월의 총 참가자는 40명입니다.", history) == "confusion"
    assert classify_sentence("같은 4월의 총 참가자는 40명입니다.", history) is None
    assert classify_sentence("결론은 막차를 10분 늦추는", history) is None
    assert classify_sentence("결론은 막차를 10분 늦추는 것입니다.", history) == "emphasis"


def test_reject_backdating_late_arrivals_and_invalid_clock_values():
    with pytest.raises(ValueError):
        Cue("confusion", 0, 3, 4, 3.9, 4.5)
    with pytest.raises(ValueError):
        make_cue("emphasis", 0, 3, float("inf"))
    assert make_cue("confusion", 1, 2, 3.5) is None
    assert make_cue("confusion", 1, 2, 3.49).preferred_start_s == 3.49


def test_keeps_do_not_use_queue_capacity_and_duplicate_audio_suppresses():
    rows = [{"kind": "keep", "status": "completed", "received_s": 1.1,
             "observed_s": 1., "evidence_start_s": 0.}]
    rows += [{"kind": "confusion", "status": "completed", "received_s": i + .1,
              "observed_s": float(i), "evidence_start_s": i - 1.} for i in (2, 3)]
    seen, cues, rejected = candidate_events("native_audio", rows)
    assert len(seen) == len(cues) == 1
    assert rejected == {"duplicate": 1}


def test_overflow_and_expired_before_poll_are_counted():
    cues = [make_cue("emphasis", 0, 2, 3.49)] * 6
    commands, rejected = replay_commands(cues, max_pending=4)
    assert not commands
    assert rejected == {"overflow": 2, "expired_before_poll": 4}


def test_timing_scores_early_late_and_missed_independently():
    targets = [{"expected": "emphasis", "end": 50}]
    readings = [{"kind": "emphasis", "at_s": at} for at in (4., 6.6)]
    assert score(readings, targets, 10)["counts"] == {"early": 1, "late": 1, "missed": 1}


def test_saved_provider_replay_reproduces_expected_results():
    directory = Path(__file__).parent
    samples = [json.loads((directory / name).read_text()) for name in (
        "manifest.json", "provider-results.json", "results.json",
    )]
    regenerated = run(*samples[:2])
    assert regenerated["summary"] == samples[2]["summary"]
    for cases in regenerated["cases"].values():
        assert len(cases) == 5 and {row["status"] for row in cases} == {"ok"}
