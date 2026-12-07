"""Replay Quest-facing EVC requests against the local router with synthetic providers."""

import argparse
import asyncio
import io
import json
import logging
import math
import os
import platform
import socket
import time
import wave
from collections import Counter
from contextlib import asynccontextmanager
from importlib import import_module
from pathlib import Path
from statistics import median
from unittest.mock import patch
from uuid import uuid4

import uvicorn
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from odi.EVC import observability, pipeline
from odi.EVC.tests.test_command_pipeline_api import EvaluationProvider, STTProvider

PREFIX = "/odi/xreal_rehear/evc"
WAV_SECONDS = 30
EVIDENCE_TIME = 30.0
UPDATE_METRICS = ("handler_setup_s", "lock_wait_s", "stt_s", "evaluation_s",
                  "audience_s", "response_and_commit_s", "processing_s")


def fixed_wav():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setparams((1, 2, 16_000, 0, "NONE", "not compressed"))
        audio.writeframes(bytes(WAV_SECONDS * 16_000 * 2))
    return buffer.getvalue()


class Events(logging.Handler):
    def __init__(self):
        super().__init__()
        self.by_request = {}

    def emit(self, record):
        event = json.loads(record.getMessage())
        self.by_request.setdefault(event["request_id"], []).append(event)

    def once(self, request_id):
        events = self.by_request[request_id]
        assert len(events) == 1, f"{request_id} produced {len(events)} events"
        return events[0]


class FixtureProviders(STTProvider, EvaluationProvider):
    def __init__(self, audio, stt_delay, evaluation_delay):
        self.audio = audio
        self.stt_delay = stt_delay
        self.evaluation_delay = evaluation_delay
        self.entered = asyncio.Event()
        self.loop = asyncio.get_running_loop()
        self.calls = Counter()

    def transcribe(self, path, language):
        assert Path(path).read_bytes() == self.audio
        self.calls["stt"] += 1
        self.loop.call_soon_threadsafe(self.entered.set)
        if self.stt_delay:
            time.sleep(self.stt_delay)
        return super().transcribe(path, language)

    def evaluate(self, payload):
        assert payload["latest_speech"]
        self.calls["evaluation"] += 1
        if self.evaluation_delay:
            time.sleep(self.evaluation_delay)
        return super().evaluate(payload)


@asynccontextmanager
async def open_client(app, transport):
    if transport == "asgi":
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://replay") as client:
            yield client
        return
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
        server = uvicorn.Server(uvicorn.Config(app, lifespan="off", log_level="error", access_log=False))
        task = asyncio.create_task(server.serve(sockets=[listener]))
        try:
            async with asyncio.timeout(5):
                while not server.started:
                    if task.done():
                        task.result()
                        raise RuntimeError("Replay server exited before accepting requests")
                    await asyncio.sleep(.01)
            async with AsyncClient(base_url=f"http://127.0.0.1:{port}", timeout=15, trust_env=False) as client:
                yield client
        finally:
            server.should_exit = True
            await task


async def post(client, path, **kwargs):
    start = time.monotonic()
    response = await client.post(PREFIX + path, **kwargs)
    elapsed_ms = (time.monotonic() - start) * 1_000
    assert response.status_code == 200, f"{path} returned HTTP {response.status_code}"
    return response.json(), elapsed_ms


async def replay(client, events, *, independent, providers, delayed=False):
    started, _ = await post(client, "/smart-start", data={
        "presentation_title": "synthetic playback", "seed": "42", "independent_reactions": str(independent),
    })
    session_id = started["session_id"]
    headers = {"X-EVC-Session-Token": started["session_token"]}
    request_id = str(uuid4())
    update = {
        "headers": headers,
        "data": {"session_id": session_id, "request_id": request_id, "expected_step": "0",
                 "client_time_s": str(EVIDENCE_TIME), "utterance_position": "utterance_boundary"},
        "files": {"audio": ("synthetic.wav", providers.audio, "audio/wav")},
    }

    async def poll(client_time, poll_id):
        return await post(client, f"/sessions/{session_id}/reactions", headers=headers,
                          json={"request_id": poll_id, "client_time_s": client_time})

    pending = None
    try:
        with (
            patch.object(pipeline, "provider_for_name", return_value=providers),
            patch.object(pipeline, "default_segment_provider", return_value=providers),
        ):
            task = asyncio.create_task(post(client, "/update", **update))
            try:
                if independent and delayed:
                    await asyncio.wait_for(providers.entered.wait(), timeout=2)
                    pending, _ = await poll(EVIDENCE_TIME, str(uuid4()))
                    assert not task.done() and not pending["source_steps"] and not pending["commands"]
                result, elapsed_ms = await task
            finally:
                if not task.done():
                    task.cancel()
                    await asyncio.gather(task, return_exceptions=True)
            retry, _ = await post(client, "/update", **update)
            assert retry == result and result["step"] == 1 and result["accepted_client_time_s"] == EVIDENCE_TIME
            assert providers.calls == {"stt": 1, "evaluation": 1}
        event = events.once(request_id)
        timing = event["timing"]
        sample = {"request_id": request_id, "update_http_ms": elapsed_ms, "timing": timing}
        assert event["step"] == 1 and event["command_count"] == len(result["commands"])
        assert timing["unity_clock_s"] is None
        assert timing["stt_s"] >= providers.stt_delay and timing["evaluation_s"] >= providers.evaluation_delay
        if "handler_setup_s" in timing:
            assert timing["handler_setup_s"] >= 0 and timing["audience_s"] >= 0
            assert timing["response_and_commit_s"] >= 0
        if independent:
            assert not result["commands"]
            poll_id = str(uuid4())
            poll_time = EVIDENCE_TIME + elapsed_ms / 1_000
            reaction, poll_ms = await poll(poll_time, poll_id)
            duplicate, _ = await poll(poll_time, poll_id)
            assert reaction == duplicate and reaction["source_steps"] == [1]
            tick = events.once(poll_id)
            if "timing" in tick:
                assert 0 <= tick["timing"]["tick_s"] <= poll_ms / 1_000
            drops = [drop["reason"] for drop in tick["playback_drops"]]
            if delayed:
                assert drops == ["event_expired"]
                stale, _ = await poll(EVIDENCE_TIME + 16.0, str(uuid4()))
                assert stale["source_steps"] == [1] and not stale["commands"]
                assert stale["audiences"][0]["no_op_reason"] == "stale_playback"
                sample["poll_during_stt"] = {
                    "source_steps": pending["source_steps"],
                    "command_count": len(pending["commands"]),
                }
                sample["stale_poll"] = {
                    "source_steps": stale["source_steps"],
                    "command_count": len(stale["commands"]),
                    "no_op_reason": stale["audiences"][0]["no_op_reason"],
                }
            else:
                assert reaction["commands"] and not drops
            sample.update(poll_request_id=poll_id, poll_http_ms=poll_ms,
                          reaction_timing=tick.get("timing"), drop_reasons=drops)
            commands = reaction["commands"]
        else:
            commands = result["commands"]
            assert commands and all(command["start_time"] == EVIDENCE_TIME + .05 for command in commands)
        sample["command_start_times_s"] = sorted({command["start_time"] for command in commands})
        sample["sync_groups"] = sorted({command["sync_group"] for command in commands})
        return sample
    finally:
        ended = await client.delete(PREFIX + f"/sessions/{session_id}", headers=headers)
        assert ended.status_code == 204


def summarize(values):
    values = sorted(values)
    return {"n": len(values), "p50_ms": median(values),
            "p95_ms": values[math.ceil(.95 * len(values)) - 1], "range_ms": [values[0], values[-1]]}


async def run(args):
    router_module = import_module("odi.EVC.router")
    app = FastAPI()
    app.include_router(router_module.router, prefix="/odi")
    audio = fixed_wav()
    modes = {"default": False, "independent": True}
    events = Events()
    with (
        patch.dict(os.environ, {"EVC_STT_PROVIDER": "deepgram"}),
        patch.object(router_module, "validate_provider_configuration"),
        patch.object(observability, "EVC_DEBUG_LOG", False),
        patch.object(observability, "logger", logging.Logger("evc.replay", logging.INFO)),
    ):
        observability.logger.addHandler(events)
        async with open_client(app, args.transport) as client:
            async def trial(mode, *, delayed=False):
                providers = FixtureProviders(audio, 2 if delayed else 0, 3 if delayed else 0)
                return await replay(client, events, independent=modes[mode], providers=providers, delayed=delayed)

            delayed = {mode: await trial(mode, delayed=True) for mode in modes}
            batches = []
            for _ in range(args.batches):
                batch = {mode: [] for mode in modes}
                for index in range(args.samples):
                    order = list(modes) if index % 2 == 0 else list(reversed(modes))
                    for mode in order:
                        batch[mode].append(await trial(mode))
                batches.append(batch)

    summaries = {}
    for mode in modes:
        samples = [sample for batch in batches for sample in batch[mode]]
        summary = {"update_http": summarize([s["update_http_ms"] for s in samples])}
        for key in UPDATE_METRICS:
            if key in samples[0]["timing"]:
                summary[key.removesuffix("_s")] = summarize([s["timing"][key] * 1_000 for s in samples])
        if modes[mode]:
            summary["poll_http"] = summarize([s["poll_http_ms"] for s in samples])
            if samples[0]["reaction_timing"]:
                summary["reaction_tick"] = summarize([s["reaction_timing"]["tick_s"] * 1_000 for s in samples])
        summary["update_http_batch_p50_ms"] = [median(s["update_http_ms"] for s in batch[mode]) for batch in batches]
        summaries[mode] = summary
    return {
        "transport": args.transport,
        "platform": platform.platform(),
        "cpu_count": os.cpu_count(),
        "python": platform.python_version(),
        "providers": "synthetic",
        "wav_bytes": len(audio),
        "delays_s": {"stt": 2, "evaluation": 3},
        "delayed_replay": delayed,
        "measured_batches": batches,
        "summary": summaries,
        "all_http_and_behavior_checks_passed": True,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transport", choices=("loopback", "asgi"), default="loopback")
    parser.add_argument("--batches", type=int, default=5)
    parser.add_argument("--samples", type=int, default=20, help="fresh sessions per mode in each batch")
    args = parser.parse_args()
    if min(args.batches, args.samples) < 1:
        parser.error("batches and samples must be positive")
    print(json.dumps(asyncio.run(run(args)), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
