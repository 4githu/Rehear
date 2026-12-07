"""Compare scheduler CPU and command identities at the same virtual poll cadence."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
from statistics import median
import sys
from time import process_time
from uuid import UUID

from odi.EVC import reaction_scheduler
from odi.EVC.schema import AudienceState, SegmentContext, SmartStartOptions
from odi.EVC.semantic_reaction import make_cue
from odi.EVC.state_engine import initialize_audiences


def load_reference(path):
    spec = importlib.util.spec_from_file_location("odi.EVC.reference_scheduler", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def measure(module, ticks):
    now, step = 0., 0
    options = SmartStartOptions(presentation_title="scheduler fixture", seed=42)
    scheduler = module.AudienceReactionScheduler(initialize_audiences(options, 42), 42, .5, .5,
                                                monotonic_clock=lambda: now)
    original_snapshot = scheduler._snapshot
    snapshots = 0

    def count_snapshot():
        nonlocal snapshots
        snapshots += 1
        return original_snapshot()

    scheduler._snapshot = count_snapshot
    session_id = UUID(int=1)
    commands = []
    start = process_time()
    for i in range(ticks):
        now = i * .25
        if i % 32 == 0:
            step += 1
            scheduler.publish(module.Evidence(step, AudienceState(E=.07, V=0, C=.05),
                SegmentContext(client_time_s=now, utterance_position="utterance_boundary"),
                module.AudienceReactionScheduler.SEMANTIC_METRICS, ""))
        if i % 73 == 19:
            scheduler.publish_semantic(make_cue("confusion", now - .25, now - .15, now))
        response = scheduler.tick(session_id, module.ReactionRequest(
            request_id=UUID(int=i + 2), client_time_s=now))
        commands.extend((command.agent_id, command.action_id, command.start_time, command.valid_until_s)
                        for command in response.commands)
    elapsed_ms = (process_time() - start) * 1000
    digest = hashlib.sha256(json.dumps(commands).encode()).hexdigest()
    return {"cpu_ms": round(elapsed_ms, 3), "snapshots": snapshots,
            "command_count": len(commands), "command_digest": digest}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=Path)
    parser.add_argument("--ticks", type=int, default=480)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    arms = {"before": load_reference(args.reference), "after": reaction_scheduler}
    rows = {arm: [] for arm in arms}
    for module in arms.values():
        measure(module, args.ticks)
    order = list(arms)
    for round_index in range(args.rounds):
        for arm in order if round_index % 2 == 0 else reversed(order):
            rows[arm].append(measure(arms[arm], args.ticks))
    assert len({row["command_digest"] for group in rows.values() for row in group}) == 1
    assert all(row["command_count"] > 0 for group in rows.values() for row in group)
    summary = {arm: {"p50_cpu_ms": median(times), "range_cpu_ms": [min(times), max(times)]}
               for arm, group in rows.items() if (times := [row["cpu_ms"] for row in group])}
    result = {"ticks_per_run": args.ticks, "summary": summary, "runs": rows}
    args.output.write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
