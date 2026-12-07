"""Compare causal RMS and Silero on identical, time-labeled PCM frames."""

import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import platform
from statistics import median
import time
import wave

import numpy as np

RATE = 16_000
FRAME = 512
HOLDS = {"start": 2, "pause": 8}
WINDOW_MS = {"start": (-32, 400), "pause": (-32, 800)}
THRESHOLDS = {
    "rms": [-56, -52, -48, -44, -40, -37, -34, -31, -28, -25, -22, -19],
    "silero": [.20, .30, .40, .50, .60, .70, .80],
}


def get_frames(path, case):
    if hashlib.sha256(path.read_bytes()).hexdigest() != case["sha256"]:
        raise ValueError(f"Fixture does not match its labels: {path}")
    with wave.open(str(path), "rb") as stream:
        expected = (RATE, 1, 2, case["frames"])
        actual = (stream.getframerate(), stream.getnchannels(), stream.getsampwidth(), stream.getnframes())
        if actual != expected:
            raise ValueError(f"Expected mono 16 kHz PCM16 with manifest length: {path}")
        pcm = np.frombuffer(stream.readframes(stream.getnframes()), dtype="<i2").astype(np.float32) / 32768
    return pcm[:len(pcm) // FRAME * FRAME].reshape(-1, FRAME)


def rms_scores(frames):
    return [
        20 * math.log10(max(1e-8, math.sqrt(float(np.dot(frame, frame)) / FRAME)))
        for frame in frames
    ]


class Silero:
    def __init__(self, model):
        import onnxruntime as ort

        pinned = json.loads(Path(__file__).with_name("model_pin.json").read_text())
        if hashlib.sha256(model.read_bytes()).hexdigest() != pinned["sha256"]:
            raise ValueError("ONNX model does not match the pinned Silero release")
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(model), sess_options=options, providers=["CPUExecutionProvider"])
        self.version = ort.__version__

    def __call__(self, frames):
        state = np.zeros((2, 1, 128), dtype=np.float32)
        context = np.zeros((1, 64), dtype=np.float32)
        sample_rate = np.array(RATE, dtype=np.int64)
        scores = []
        for frame in frames:
            packet = np.concatenate((context, frame[None, :]), axis=1)
            probability, state = self.session.run(None, {"input": packet, "state": state, "sr": sample_rate})
            scores.append(probability.item())
            context = packet[:, -64:]
        return scores


def detect(scores, threshold):
    speaking = False
    consecutive = 0
    events = []
    for frame, score in enumerate(scores, 1):
        contains_speech = score >= threshold
        if contains_speech == speaking:
            consecutive = 0
            continue
        consecutive += 1
        kind = "pause" if speaking else "start"
        if consecutive == HOLDS[kind]:
            events.append({"kind": kind, "sample": frame * FRAME})
            speaking = contains_speech
            consecutive = 0
    return events


def match(case, detected):
    matched = []
    missed = []
    unmatched = list(detected)
    for ref in case["events"]:
        offsets = [(prediction["sample"] - ref["sample"]) * 1000 / RATE for prediction in unmatched]
        early, late = WINDOW_MS[ref["kind"]]
        options = [
            i for i, prediction in enumerate(unmatched)
            if prediction["kind"] == ref["kind"] and early <= offsets[i] <= late
        ]
        if not options:
            missed.append(ref)
            continue
        index = min(options, key=lambda i: abs(offsets[i]))
        event = unmatched.pop(index)
        matched.append({**ref, "observed_sample": event["sample"], "latency_ms": offsets[index]})
    return {"matches": matched, "misses": missed, "false_alarms": unmatched, "detected": detected}


def counts(rows, kind=None):
    tally = {
        key: sum(sum(kind is None or event["kind"] == kind for event in row[key]) for row in rows)
        for key in ("matches", "misses", "false_alarms")
    }
    tp, fn, fp = (tally[key] for key in ("matches", "misses", "false_alarms"))
    score = 2 * tp / (2 * tp + fp + fn) if tp else 0
    return {"matched": tp, "missed": fn, "false_alarms": fp, "f1": score}


def timings(values):
    values = sorted(values)
    return ({
        "n": len(values), "p50_ms": median(values),
        "p95_ms": values[math.ceil(.95 * len(values)) - 1], "range_ms": [values[0], values[-1]],
    } if values else {"n": 0, "p50_ms": None, "p95_ms": None, "range_ms": None})


def report(cases, scores, name):
    dev = [case for case in cases if case["split"] == "calibration"]
    test = [case for case in cases if case["split"] == "evaluation"]
    if not dev or not test:
        raise ValueError("Both splits are required for threshold selection and evaluation")

    def evaluate(case, threshold):
        return match(case, detect(scores[case["wav"]], threshold))

    grid = []
    for threshold in THRESHOLDS[name]:
        stat = counts([evaluate(case, threshold) for case in dev])
        grid.append({"threshold": threshold, **stat})
    best = max(grid, key=lambda result: (result["f1"], -result["false_alarms"], result["threshold"]))
    threshold = best["threshold"]
    rows = [evaluate(case, threshold) for case in test]
    by_condition = defaultdict(list)
    for case, row in zip(test, rows, strict=True):
        by_condition[case["condition"]].append(row)
    return {
        "threshold": threshold, "calibration": grid,
        "evaluation": {
            kind: {
                **counts(rows, kind),
                "latency": timings(event["latency_ms"] for row in rows for event in row["matches"]
                                   if event["kind"] == kind),
            } for kind in HOLDS
        },
        "by_condition": {k: counts(v) for k, v in by_condition.items()},
        "cases": {case["wav"]: row for case, row in zip(test, rows, strict=True)},
    }


def run(args):
    data = json.loads(args.manifest.read_text())
    cases = data["cases"]
    frames = {case["wav"]: get_frames(args.manifest.parent / case["wav"], case) for case in cases}
    names = ("rms", "silero") if args.detector == "both" else (args.detector,)
    scores = {}
    silero = Silero(args.model) if "silero" in names else None
    methods = {"rms": rms_scores, "silero": silero}
    results = {}
    for name in names:
        scores[name] = {case["wav"]: methods[name](frames[case["wav"]]) for case in cases}
        results[name] = report(cases, scores[name], name)

    evaluation = [case for case in cases if case["split"] == "evaluation"]
    frame_count = sum(len(frames[case["wav"]]) for case in evaluation)
    cpu = defaultdict(list)
    for run_number in range(args.repeats):
        order = names if run_number % 2 == 0 else tuple(reversed(names))
        for name in order:
            start = time.process_time_ns()
            repeated = {case["wav"]: methods[name](frames[case["wav"]]) for case in evaluation}
            cpu[name].append((time.process_time_ns() - start) / 1e6 / frame_count)
            if any(values != scores[name][wav] for wav, values in repeated.items()):
                raise ValueError(f"{name} predictions changed between runs")
    for name, observations in cpu.items():
        results[name]["cpu_ms_per_32ms_frame"] = {
            "runs": len(observations), "median": median(observations), "range": [min(observations), max(observations)],
            "samples": observations, "frames_per_run": frame_count,
        }
    return {
        "platform": platform.platform(), "python": platform.python_version(),
        "numpy": np.__version__, "onnxruntime": silero.version if silero else None,
        "hold_frames": HOLDS, "frame_ms": FRAME * 1_000 / RATE, "accepted_offsets_ms": WINDOW_MS,
        "calibration_wavs": len(cases) - len(evaluation), "evaluation_wavs": len(evaluation),
        "negative_seconds": sum(case["frames"] for case in evaluation if not case["events"]) / RATE,
        "results": results,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--model", type=Path)
    parser.add_argument("--detector", choices=("both", "rms", "silero"), default="both")
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if args.detector != "rms" and args.model is None:
        parser.error("--model is required for Silero")
    if args.repeats < 1:
        parser.error("--repeats must be positive")
    print(json.dumps(run(args), indent=2, allow_nan=False))
