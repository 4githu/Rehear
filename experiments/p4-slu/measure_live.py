"""Replay a timed P4 WAV through the actual audio stream and reaction routes."""
from __future__ import annotations

import argparse
import asyncio
from base64 import b64encode
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

import httpx
import numpy as np
from websockets.asyncio.client import connect

from probe import load_audio
from replay import command_observations, score

AUDIO_RATE = 16000
PACKET_SAMPLES = 4096


async def run(port: int, fixtures: Path, case: dict, rate: int, window_packets: int, staged: bool):
    pcm = np.frombuffer(load_audio(fixtures, case), dtype="<i2")
    time_positions = np.arange(0, len(pcm), rate / AUDIO_RATE)
    audio = np.rint(np.interp(time_positions, np.arange(len(pcm)), pcm)).astype("<i2").tobytes()
    origin = f"http://127.0.0.1:{port}/odi/xreal_rehear/evc"
    async with httpx.AsyncClient(base_url=origin, timeout=45, trust_env=False) as client:
        response = await client.post("/smart-start", data={"presentation_title": "야간 버스 발표", "seed": 42,
                                                            "independent_reactions": "true"})
        response.raise_for_status()
        session = response.json()
        path = "/sessions/" + session["session_id"]
        headers = {"X-EVC-Session-Token": session["session_token"]}
        commands = []
        reaction_responses = []
        commits = []
        done = asyncio.Event()
        started = perf_counter()

        async def poll():
            while not done.is_set():
                response = await client.post(path + "/reactions", headers=headers,
                    json={"request_id": str(uuid4()), "client_time_s": perf_counter() - started})
                response.raise_for_status()
                payload = response.json()
                received_at = perf_counter() - started
                semantic = [command for command in payload["commands"] if command.get("valid_until_s") is not None]
                if semantic:
                    reaction_responses.append({**payload, "commands": semantic})
                for command in semantic:
                    expiry = command.get("valid_until_s")
                    action_at = max(received_at, command["start_time"])
                    commands.append({
                        "at_s": action_at, "scheduled_s": command["start_time"], "valid_until_s": expiry,
                        "actor": command["agent_id"], "behavior": command["selected_behavior_id"],
                        "variation": command["selected_variation_id"], "layer": command["layer"],
                        "steps": [payload["sequence"]], "expired_on_receive": action_at >= expiry,
                    })
                await asyncio.sleep(.25)

        async def stream():
            async with connect(origin.replace("http:", "ws:", 1) + path + "/audio-stream",
                               additional_headers=headers) as socket:
                assert json.loads(await socket.recv())["type"] == "ready"

                async def send(message, expected):
                    await socket.send(json.dumps(message))
                    async with asyncio.timeout(45):
                        received = json.loads(await socket.recv())
                    if received["type"] != expected:
                        raise RuntimeError(f"{message['type']}: {received.get('code', received['type'])}")
                    return received

                for seq, byte_offset in enumerate(range(0, len(audio), PACKET_SAMPLES * 2)):
                    chunk = audio[byte_offset:byte_offset + PACKET_SAMPLES * 2]
                    await asyncio.sleep(max(0., (byte_offset + len(chunk)) / 32000 - (perf_counter() - started)))
                    await send({"type": "audio", "seq": seq, "sample_start": byte_offset // 2,
                                "slide_index": 0, "pcm": b64encode(chunk).decode("ascii")}, "ack")
                    if (seq + 1) % window_packets == 0 or byte_offset + len(chunk) == len(audio):
                        before = perf_counter()
                        await send({"type": "stage" if staged else "commit", "last_seq": seq, "slide_index": 0},
                                   "staged" if staged else "committed")
                        commits.append({"last_seq": seq, "elapsed_s": round(perf_counter() - before, 4)})
                await asyncio.sleep(.35)
                sealed = await send({"type": "seal", "last_seq": seq}, "sealed")
                assert not sealed["missing"]
            done.set()
            return sealed

        try:
            async with asyncio.TaskGroup() as group:
                group.create_task(poll())
                result = group.create_task(stream())
        finally:
            (await client.delete(path, headers=headers)).raise_for_status()
        played = command_observations([item for item in commands if not item["expired_on_receive"]])
        return {
            "case_id": case["case_id"], "final_step": result.result()["final_step"],
            "commands": commands, "commits": commits, "reaction_responses": reaction_responses,
            "score": score(played, case["segments"], rate),
        }


async def main(args):
    manifest = json.loads((args.fixtures / "manifest.json").read_text())
    cases = [case for case in manifest["cases"] if not args.case or case["case_id"] == args.case]
    if not cases:
        raise ValueError("unknown fixture")
    rows = []
    for case in cases:
        row = await run(args.port, args.fixtures, case, manifest["rate_hz"], args.window_packets, args.staged)
        rows.append(row)
        print(row["case_id"], row["score"], flush=True)
        args.output.write_text(json.dumps({"window_packets": args.window_packets, "staged": args.staged, "cases": rows},
                                          ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--port", type=int, default=8104)
    parser.add_argument("--window-packets", type=int, choices=range(1, 65), default=12)
    parser.add_argument("--case")
    parser.add_argument("--staged", action="store_true")
    asyncio.run(main(parser.parse_args()))
