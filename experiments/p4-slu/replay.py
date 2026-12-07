"""Replay recorded provider events through the same EVC policy in a virtual clock."""
from __future__ import annotations

import argparse
from collections import Counter
import json
from math import ceil
from pathlib import Path
from statistics import median
from time import process_time
from uuid import UUID

from odi.EVC.reaction_scheduler import AudienceReactionScheduler, Evidence, ReactionRequest
from odi.EVC.schema import AudienceState, EventSignals, SegmentContext, SmartStartOptions, SpeechMetrics
from odi.EVC.session_store import SessionCapacityError
from odi.EVC.state_engine import initialize_audiences
from odi.EVC.semantic_reaction import CUE_TTL_S, SemanticCue as Cue, ReactionKind, classify_sentence, make_cue

CUE_TTL = CUE_TTL_S
CAUSAL_TOLERANCE = .25
POLL_INTERVAL = .25
CONFUSION = {"CT_05", "CT_06", "CT_07", "CT_08"}
EMPHASIS = {"EM_01", "ACT_01"}
DELTA = {
    "confusion": AudienceState(E=.10, V=-.22, C=-.50),
    "emphasis": AudienceState(E=.55, V=.47, C=.15),
}
MINIMAL_METRICS = SpeechMetrics(duration_s=1, word_count=0, speech_rate_wps=0,
    pause_count=0, pause_total_s=0, filler_count=0, repeated_word_count=0, avg_confidence=0, vocal_delivery_score=0)


def candidate_events(arm: str, rows: list[dict]) -> tuple[list[dict], list[Cue], Counter]:
    detections, cues, rejected = [], [], Counter()
    history: dict[str, str] = {}
    emitted: set[tuple[float, str]] = set()
    last_native_kind = None
    for row in rows:
        decided = row["received_s"]
        if arm == "stream_text":
            kind = classify_sentence(row["transcript"], history)
            first = row["start_s"]
            observed = max(first, min(row["word_end_s"] or row["observed_s"], decided))
            key = (first, kind)
            if kind and key in emitted:
                rejected["duplicate"] += 1
                continue
            emitted.add(key)
        else:
            if row["status"] != "completed" or row["kind"] is None:
                rejected["invalid_model_response"] += 1
                continue
            kind = row["kind"]
            first, observed = row["evidence_start_s"], row["observed_s"]
            if kind != "keep" and kind == last_native_kind:
                rejected["duplicate"] += 1
                continue
            last_native_kind = kind
        if kind is None or kind == "keep":
            continue
        detections.append({"kind": kind, "at_s": decided, "observed_s": observed})
        cue = make_cue(kind, first, observed, decided)
        if cue is None:
            rejected["expired_before_dispatch"] += 1
        else:
            cues.append(cue)
    return detections, cues, rejected


def meaning(behavior: str) -> ReactionKind | None:
    if behavior in CONFUSION:
        return "confusion"
    if behavior in EMPHASIS:
        return "emphasis"
    return None


def replay_commands(cues: list[Cue], *, seed: int = 42, max_pending: int = 4, deadline_aware: bool = False):
    if max_pending < 1:
        raise ValueError("cue queue must be bounded")
    now = 0.
    options = SmartStartOptions(presentation_title="야간 버스 발표", seed=seed)
    scheduler = AudienceReactionScheduler(initialize_audiences(options, seed), seed, .5, .5,
                                         monotonic_clock=lambda: now)
    pending = []
    rejections = Counter()
    cue_by_step = {}
    commands = []
    session = UUID(int=1)
    following = iter(sorted(cues, key=lambda event: event.decided_at_s))
    upcoming = next(following, None)
    stop_at = max((cue.valid_until_s for cue in cues), default=0.)
    for tick in range(ceil(stop_at / POLL_INTERVAL) + 1):
        now = tick * POLL_INTERVAL
        while upcoming is not None and upcoming.decided_at_s <= now:
            if len(pending) >= max_pending:
                rejections["overflow"] += 1
            else:
                pending.append(upcoming)
            upcoming = next(following, None)
        for cue in pending[:]:
            if cue.preferred_start_s > now:
                continue
            pending.remove(cue)
            if cue.valid_until_s <= now:
                rejections["expired_before_poll"] += 1
                continue
            if deadline_aware:
                if not scheduler.publish_semantic(cue):
                    rejections["not_queued"] += 1
                continue
            step = len(cue_by_step) + 1
            signals = EventSignals(information_dense=1) if cue.kind == "emphasis" else EventSignals()
            context = SegmentContext(client_time_s=cue.observed_s, utterance_position="utterance_boundary",
                                     event_signals=signals)
            try:
                scheduler.publish(Evidence(step, DELTA[cue.kind], context, MINIMAL_METRICS, ""))
            except SessionCapacityError:
                rejections["evc_capacity"] += 1
                continue
            cue_by_step[step] = cue
        response = scheduler.tick(session, ReactionRequest(request_id=UUID(int=tick + 2), client_time_s=now))
        if deadline_aware:
            # Poll sequence identifies commands that originate from the same cue.
            commands.extend({
                "at_s": command.start_time, "actor": command.agent_id,
                "behavior": command.selected_behavior_id, "variation": command.selected_variation_id,
                "layer": command.layer, "steps": [response.sequence],
                "valid_until_s": command.valid_until_s,
            } for command in response.commands)
            continue
        if not response.source_steps:
            continue
        for command in response.commands:
            cue = cue_by_step[response.source_steps[-1]]
            # A future start time outside the window is still late.
            if command.start_time >= cue.valid_until_s:
                rejections["expired_before_play"] += 1
            else:
                commands.append({
                    "at_s": command.start_time, "actor": command.agent_id,
                    "behavior": command.selected_behavior_id, "variation": command.selected_variation_id,
                    "layer": command.layer, "steps": response.source_steps,
                })
    return commands, rejections


def command_observations(rows: list[dict]) -> list[dict]:
    grouped = {}
    for row in sorted(rows, key=lambda item: item["at_s"]):
        kind = meaning(row["behavior"])
        if kind:
            grouped.setdefault((tuple(row["steps"]), kind), {"at_s": row["at_s"], "kind": kind})
    return list(grouped.values())


def score(events: list[dict], segments: list[dict], rate: int) -> dict:
    targets = [(segment["expected"], segment["end"] / rate)
               for segment in segments if segment["expected"] != "keep"]
    status = Counter()
    delays = []
    matched = set()
    for event in sorted(events, key=lambda item: item["at_s"]):
        target = next(((index, expected_end)
                       for index, (kind, expected_end) in enumerate(targets)
                       if kind == event["kind"] and index not in matched), None)
        if target is None:
            status["false_positive"] += 1
            continue
        index, expected_end = target
        delay = event["at_s"] - expected_end
        if delay < -CAUSAL_TOLERANCE:
            status["early"] += 1
        elif delay > CUE_TTL:
            status["late"] += 1
        else:
            status["in_window"] += 1
            delays.append(round(delay, 4))
            matched.add(index)
    status["missed"] = len(targets) - len(matched)
    return {"counts": dict(status), "in_window_delays_s": delays, "targets": len(targets)}


def aggregate(rows: list[dict]) -> dict:
    totals = Counter()
    delays = []
    targets = 0
    for row in rows:
        totals.update(row["counts"])
        delays.extend(row["in_window_delays_s"])
        targets += row["targets"]
    delays.sort()
    return {"targets": targets, "counts": dict(totals),
            "matched_p50_s": median(delays) if delays else None,
            "matched_p95_s": delays[ceil(.95 * len(delays)) - 1] if delays else None}


def run(manifest, recording, *, deadline_aware=False):
    source = {row["case_id"]: row for row in manifest["cases"]}
    details = {arm: [] for arm in ("batch", "stream_text", "native_audio")}
    for result in recording["runs"]:
        case_id = result["case_id"]
        case = source[case_id]
        if case["wav_sha256"] != result["wav_sha256"]:
            raise ValueError(f"WAV hash mismatch: {case_id}")
        for arm, results in details.items():
            recording_arm = result[arm]
            started = process_time()
            if recording_arm["status"] != "ok":
                results.append({"case_id": case_id, "status": recording_arm["status"]})
                continue
            if arm == "batch":
                commands, dropped = recording_arm["commands"], Counter()
                detections = []
            else:
                detections, cues, dropped = candidate_events(arm, recording_arm["events"])
                commands, policy_drops = replay_commands(cues, deadline_aware=deadline_aware)
                dropped.update(policy_drops)
            result_row = {"case_id": case_id, "status": "ok", "replay_cpu_s": round(process_time() - started, 5),
                          "detector_events": detections, "command_count": len(commands),
                          "actors": sorted({command["actor"] for command in commands}),
                          "dropped": dict(dropped)}
            if arm != "batch":
                result_row["detection"] = score(detections, case["segments"], manifest["rate_hz"])
            outputs = command_observations(commands)
            result_row["semantic_commands"] = outputs
            result_row["playback"] = score(outputs, case["segments"], manifest["rate_hz"])
            results.append(result_row)
    summary = {
        arm: {key: aggregate([row[key] for row in rows if key in row])
              for key in ("detection", "playback") if any(key in row for row in rows)}
        for arm, rows in details.items()
    }
    return {"criteria": {"early_tolerance_s": CAUSAL_TOLERANCE, "late_s": CUE_TTL},
            "summary": summary, "cases": details}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("manifest", type=Path)
    parser.add_argument("recording", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--deadline-aware", action="store_true")
    args = parser.parse_args()
    output = run(json.loads(args.manifest.read_text()), json.loads(args.recording.read_text()),
                 deadline_aware=args.deadline_aware)
    args.output.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(output["summary"], ensure_ascii=False, indent=2))
