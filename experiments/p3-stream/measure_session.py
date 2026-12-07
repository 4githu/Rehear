"""Run a paced fixture through the actual EVC stream, sealing, questions and report."""
import argparse
import asyncio
import base64
import io
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4
import wave
from zipfile import ZipFile

import httpx
from websockets.asyncio.client import connect


async def run(args):
    chunks = []
    with ZipFile(args.fixtures) as zip_file:
        for name in args.cases:
            with wave.open(io.BytesIO(zip_file.read(name)), "rb") as wav:
                assert (wav.getframerate(), wav.getnchannels(), wav.getsampwidth()) == (16000, 1, 2)
                chunks.append(wav.readframes(wav.getnframes()))
    pcm = b"".join(chunks)

    base = f"http://127.0.0.1:{args.port}/odi/xreal_rehear/evc"
    async with httpx.AsyncClient(base_url=base, timeout=65, trust_env=False) as http:
        response = await http.post("/smart-start", data={"presentation_title": "야간 통학 개선", "seed": 42})
        response.raise_for_status()
        session = response.json()
        path = "/sessions/" + session["session_id"]
        headers = {"X-EVC-Session-Token": session["session_token"]}
        async def post(endpoint, payload):
            started = perf_counter()
            response = await http.post(path + endpoint, headers=headers, json=payload)
            response.raise_for_status()
            return response.json(), round((perf_counter() - started) * 1000)
        windows = []
        seq = 0
        try:
            async with connect(base.replace("http:", "ws:", 1) + path + "/audio-stream",
                               additional_headers=headers) as socket:
                assert json.loads(await socket.recv())["type"] == "ready"

                async def send(message, expected):
                    await socket.send(json.dumps(message))
                    async with asyncio.timeout(65):
                        result = json.loads(await socket.recv())
                    if result["type"] != expected:
                        raise RuntimeError(result.get("code") or result["type"])
                    return result

                for start in range(0, len(pcm), 8192):
                    chunk = pcm[start:start + 8192]
                    await asyncio.sleep(len(chunk) / 32000)
                    await send({"type": "audio", "seq": seq, "sample_start": start // 2,
                                "pcm": base64.b64encode(chunk).decode("ascii")}, "ack")
                    seq += 1
                    if seq % 12 != 0 and start + len(chunk) != len(pcm):
                        continue
                    before = perf_counter()
                    record = await send({"type": "commit", "last_seq": seq - 1, "slide_index": 0}, "committed")
                    windows.append({"last_seq": seq - 1, "final_step": record["final_step"],
                                    "ack_to_committed_ms": round((perf_counter() - before) * 1000)})
                sealed = await send({"type": "seal", "last_seq": seq - 1}, "sealed")
            assert sealed["missing"] == [] and sealed["last_seq"] == seq - 1 and sealed["final_step"] > 0
            questions, question_ms = await post("/questions/generate", {"request_id": str(uuid4()), "question_count": 1})
            report, report_ms = await post("/finish", {"request_id": str(uuid4()), "coaching_rubric": True})
            assert report["report"]["generation"]["source_segment_count"] == sealed["final_step"]
            assert all(item["source_steps"] and max(item["source_steps"]) <= sealed["final_step"]
                       for item in questions["questions"])
            return {"fixtures": args.cases, "frames": seq, "audio_samples": len(pcm) // 2,
                    "final_step": sealed["final_step"], "missing": sealed["missing"],
                    "windows": windows, "question_ms": question_ms, "report_ms": report_ms,
                    "question_sources": [item["source_steps"] for item in questions["questions"]],
                    "coaching_status": report["report"]["coaching"]["status"]}
        finally:
            cleanup = await http.delete(path, headers=headers)
            cleanup.raise_for_status()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--cases", nargs="+", default=[f"evaluation-clean-{index}.wav" for index in range(4)])
    parser.add_argument("--port", type=int, default=8098)
    args = parser.parse_args()
    print(json.dumps(asyncio.run(run(args)), ensure_ascii=False, indent=2))
