"""Validate sanitized PlayMode evidence and summarize the paired measurements."""
import argparse
from collections import Counter
import hashlib
import json
import math
from pathlib import Path
import re
import statistics
import struct
import wave
from xml.etree import ElementTree


def read_events(directory):
    return [json.loads(line) for line in (directory / "server.log").read_text().splitlines() if line.startswith("{")]


def metrics(values):
    values = sorted(values)
    return dict(n=len(values), p50_ms=statistics.median(values),
                p95_ms=values[math.ceil(.95 * len(values)) - 1], range_ms=[values[0], values[-1]])


def motion(directory, pairs):
    events = read_events(directory)
    editor = (directory / "editor.log").read_text()
    trace = [dict(re.findall(r"([a-z0-9_]+)=([^\s]+)", line))
             for line in (directory / "motion.log").read_text().splitlines()]
    if [(int(row["pair"]), row["mode"]) for row in trace] != [
        (index, mode) for index in range(pairs) for mode in ("off", "play")
    ]:
        raise ValueError("Expected one alternating P1/P2 observation per pair")
    for row in trace:
        for field in ("onset_clock", "command_ms", "motion_ms", "motion_degrees", "projected_distance", "largest_frame_gap_ms"):
            row[field] = float(row[field])
        if row["recorded"] != "False":
            raise ValueError("Camera rendering and PNG writes must use a separate evidence run.")
        if row["motion_ms"] < row["command_ms"] - 1.0:
            raise ValueError(f"Motion unexpectedly preceded the command: {row}")
        if row["mode"] == "play":
            if row["request"] != "local" or row["layer"] != "GazeHead":
                raise ValueError(f"Expected a local gaze command: {row}")
            continue
        matches = [event for event in events
                   if event.get("request_id") == row["request"]
                   and any(item["agent_id"] == row["actor"] and item["sync_group"] == row["sync"]
                           and item["layer"] == row["layer"] for item in event.get("commands", []))]
        if len(matches) != 1 or row["session"] not in matches[0]["path"]:
            raise ValueError(f"Cannot link command playback to a backend request and sync group: {row}")
        pattern = r"\[Acceptance received\] clock=([\d.]+) request=" + row["request"]
        receipt = re.search(pattern, editor)
        if not receipt:
            raise ValueError(f"Unity transport receipt is missing: {row}")
        segment = editor.split("[Acceptance running] session=" + row["session"], 1)[1].split("[Acceptance running]", 1)[0]
        capture = re.search(r"\[Acceptance captured\] clock=([\d.]+) samples=(\d+)", segment)
        send = re.search(r"\[Acceptance send\] clock=([\d.]+) request=([\w-]+)", segment)
        if not capture or not send:
            raise ValueError(f"Unity RMS capture or upload evidence is missing: {row}")
        updates = [event for event in events if event.get("request_id") == send[2] and event["path"].endswith("/update")]
        if len(updates) != 1 or updates[0]["status"] != 200:
            raise ValueError(f"Cannot link captured audio to a successful HTTP upload: {row}")
        row["capture_ms"] = round((float(capture[1]) - row["onset_clock"]) * 1000, 2)
        row["captured_samples"] = int(capture[2])
        row["upload_request"] = send[2]
        row["send_ms"] = round((float(send[1]) - row["onset_clock"]) * 1000, 2)
        row["backend_update_http_ms"] = updates[0]["elapsed_ms"]
        row["received_ms"] = round((float(receipt[1]) - row["onset_clock"]) * 1000, 2)
        row["backend_reaction_http_ms"] = matches[0]["elapsed_ms"]
    return dict(runs=trace, summary={
        mode: {field: metrics([row[field] for row in trace if row["mode"] == mode])
               for field in ("command_ms", "motion_ms", "largest_frame_gap_ms")}
        for mode in ("off", "play")
    })


def float32(value):
    return struct.unpack("<f", struct.pack("<f", value))[0]


def wire_pcm(wav_path):
    with wave.open(str(wav_path), "rb") as source:
        pcm = source.readframes(source.getnframes())
    samples = [round(float32(sample / 32768 * 32767)) for sample, in struct.iter_unpack("<h", pcm)]
    return struct.pack(f"<{len(samples)}h", *samples)


def faults(directory):
    events = read_events(directory)
    editor = (directory / "editor.log").read_text()
    results = {}
    pcm = wire_pcm(directory / "boundary.wav")
    expected_final_samples = len(pcm) // 2
    for case, expected_questions in (("skip", 0), ("speech", 1)):
        match = re.search(rf"\[Acceptance {case}\] session=([\w-]+)", editor)
        if match is None:
            raise ValueError(f"Unity case {case!r} did not finish.")
        session = match[1]
        wire = [event for event in events if event.get("session") == session]
        drops = [event["message"] for event in wire if event["stage"] == "injected-drop"]
        if drops != ["ack", "committed"]:
            raise ValueError(f"Expected successful audio and commit replies to be dropped: {drops}")
        openings = [event for event in wire if event["stage"] == "wire-response" and event["message"] == "ready"]
        if len(openings) != 3 or openings[1]["received_seqs"] != [0] or openings[2]["committed_seq"] != 11:
            raise ValueError(f"Client did not reconnect onto the existing accepted state: {openings}")
        requests = [event for event in wire if event["stage"] == "wire-request"]
        audio = [event for event in requests if event["message"] == "audio"]
        committing = [event["sequence"] for event in requests if event["message"] == "commit"]
        if Counter(event["sequence"] for event in audio) != {0: 2, **dict.fromkeys(range(1, 38), 1)}:
            raise ValueError("Unexpected audio retransmission or missing packet.")
        if committing != [11, 11, 23, 35, 37]:
            raise ValueError("Unexpected commit boundary or commit retransmission.")
        for packet in audio:
            first, count = packet["sample_start"], packet["samples"]
            expected = pcm[2 * first:2 * (first + count)]
            if len(expected) != 2 * count or hashlib.sha256(expected).hexdigest() != packet["pcm_sha256"]:
                raise ValueError(f"PCM mismatch in packet {packet['sequence']}.")
        seal, = [event for event in wire if event["stage"] == "wire-response" and event["message"] == "sealed"]
        if seal["missing"] or seal["last_seq"] != 37 or seal["final_step"] != 4:
            raise ValueError(f"Unexpected final range: {seal}")
        http = [event for event in events if f"/{session}/" in event.get("path", "")]
        calls = {suffix: [item["status"] for item in http if item["path"].endswith(suffix)]
                 for suffix in ("/generate", "/speech", "/finish")}
        expected = {"/generate": [200], "/speech": [503, 503], "/finish": []} if expected_questions else {
            "/generate": [], "/speech": [], "/finish": [200]}
        if calls != expected:
            raise ValueError(f"Unexpected Q&A or report route activity: {calls}")
        results[case] = dict(session=session, reconnects=2, retransmitted_audio_sequence=0, retransmitted_commit_sequence=11,
                             final_samples=expected_final_samples, final_packet_samples=audio[-1]["samples"],
                             final_step=seal["final_step"], questions=expected_questions, http=calls)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--motion-pairs", type=int)
    parser.add_argument("--faults", action="store_true")
    args = parser.parse_args()
    result = ElementTree.parse(args.directory / "playmode.xml").getroot()
    if result.attrib["failed"] != "0":
        raise ValueError("PlayMode included a failing test")
    summary = {"playmode_passed": int(result.attrib["passed"])}
    if args.motion_pairs:
        summary["motion"] = motion(args.directory, args.motion_pairs)
    if args.faults:
        summary["fault_cases"] = faults(args.directory)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
