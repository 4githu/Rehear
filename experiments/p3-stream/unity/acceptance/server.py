"""Loopback EVC with deterministic providers and lost WebSocket responses."""
import base64
from contextlib import asynccontextmanager
from importlib import import_module
from hashlib import sha256
import json
import os
from time import perf_counter
from unittest.mock import patch
from uuid import UUID

from fastapi import FastAPI, Header, HTTPException
import uvicorn

from odi.EVC import audio_stream, pipeline
from odi.EVC.pipeline import create_pipeline_session
from odi.EVC.question_generation import OpenAIQuestionGenerationProvider
from odi.EVC.schema import GeneratedQuestionSet, SpeechTextResult
from odi.EVC.session_store import session_store
from starlette.concurrency import iterate_in_threadpool
from odi.EVC.tests.test_command_pipeline_api import EvaluationProvider, STTProvider

evc = import_module("odi.EVC.router")
TRANSCRIPT = "이번 발표는 야간 버스의 좌석 배정을 개선하는 방법에 관한 내용입니다. 조사 결과를 바탕으로 실제 데이터에서 비교 분석을 수행했습니다. 마지막 문장에서 주말의 운행 간격을 줄이는 방안을 제안합니다."
WIRE_PATH = "/audio-stream"


def record(stage, **fields):
    print(json.dumps(dict(stage=stage, **fields), ensure_ascii=False), flush=True)


class Faults:
    """Drop replies after the real EVC router accepted frame and commit writes."""
    def __init__(self, app):
        self.app = app
        self.sessions = {}

    async def __call__(self, scope, receive, send):
        if scope["type"] != "websocket" or not scope["path"].endswith(WIRE_PATH):
            await self.app(scope, receive, send)
            return

        session = scope["path"].split("/")[-2]
        seen = self.sessions.setdefault(session, set())
        closed = False
        current = {}

        async def receive_message():
            nonlocal current
            if closed:
                return {"type": "websocket.disconnect", "code": 1011}
            incoming = await receive()
            if incoming.get("text"):
                current = json.loads(incoming["text"])
                sequence = current.get("seq", current.get("last_seq"))
                details = {}
                if "pcm" in current:
                    pcm = base64.b64decode(current["pcm"])
                    details = dict(sample_start=current["sample_start"], samples=len(pcm) // 2, pcm_sha256=sha256(pcm).hexdigest())
                record("wire-request", session=session, message=current["type"], sequence=sequence, **details)
            return incoming

        async def send_message(outgoing):
            nonlocal closed
            if outgoing["type"] == "websocket.send":
                reply = json.loads(outgoing["text"])
                kind = reply["type"]
                record("wire-response", session=session, message=kind,
                       **{key: value for key, value in reply.items() if key != "type"})
                if kind in {"ack", "committed"} and kind not in seen:
                    seen.add(kind)
                    closed = True
                    record("injected-drop", session=session, message=kind)
                    await send({"type": "websocket.close", "code": 1011})
                    return
            await send(outgoing)

        await self.app(scope, receive_message, send_message)


async def transcribe(frames):
    chunks = frames if isinstance(frames, list) else [chunk async for chunk in frames]
    record("provider-window", frame_samples=[len(chunk) // 2 for chunk in chunks])
    return SpeechTextResult(transcript=TRANSCRIPT, words=[])


def generate(_, payload):
    return GeneratedQuestionSet(questions=[
        {"id": f"q{index}", "order": index, "question": f"발표에서 검토한 {index}번째 개선 방안을 설명해 주세요.",
         "intent": "발표 근거 확인", "source_steps": [payload["transcript_segments"][-1]["step"]]}
        for index in range(1, payload["question_count"] + 1)
    ])


async def speech_unavailable(_text, _voice):
    raise HTTPException(503, "Synthetic Azure Speech outage")


async def create_seeded_session(options, **kwargs):
    options.seed = 2303
    return await create_pipeline_session(options, **kwargs)


@asynccontextmanager
async def fake_providers(_app):
    class Providers(STTProvider, EvaluationProvider):
        pass

    providers = Providers()
    with (
        patch.object(evc, "create_pipeline_session", create_seeded_session),
        patch.object(evc, "validate_provider_configuration", lambda _: None),
        patch.object(pipeline, "provider_for_name", lambda _: providers),
        patch.object(pipeline, "default_segment_provider", lambda: providers),
        patch.object(audio_stream, "transcribe_stream", transcribe),
        patch.object(OpenAIQuestionGenerationProvider, "generate", generate),
        patch.object(evc, "synthesize", speech_unavailable),
    ):
        yield


def create_app():
    app = FastAPI(lifespan=fake_providers)
    app.include_router(evc.router, prefix="/odi")
    app.add_middleware(Faults)

    @app.middleware("http")
    async def observe(request, call_next):
        started = perf_counter()
        response = await call_next(request)
        endpoint = request.url.path
        if endpoint.startswith("/odi/"):
            fields = {}
            if any(endpoint.endswith(suffix) for suffix in ("/update", "/reactions", "/finish", "/generate")):
                chunks = [chunk async for chunk in response.body_iterator]
                response.body_iterator = iterate_in_threadpool(iter(chunks))
                result = json.loads(b"".join(chunks))
                if endpoint.endswith("/reactions"):
                    commands = result.get("commands", [])
                    if not commands:
                        return response
                    fields["commands"] = [
                        {key: command[key] for key in ("agent_id", "layer", "sync_group", "action_id")}
                        for command in commands
                    ]
                fields.update({key: result[key] for key in ("request_id", "step") if key in result})
            record("http", path=endpoint, method=request.method, status=response.status_code,
                   elapsed_ms=round((perf_counter() - started) * 1000, 2), **fields)
        return response

    @app.get("/acceptance/{session}")
    async def finalized(session: UUID, x_evc_session_token: str = Header()):
        async with session_store.locked_session(session, x_evc_session_token) as state:
            stream = state.audio_stream
            return dict(is_sealed=stream.seal is not None, step=state.step, questions=len(state.generated_questions),
                        final_samples=stream.received[stream.seal.last_seq].end,
                        last_seq=stream.seal.last_seq, status=state.presentation_status)

    return app


if __name__ == "__main__":
    os.environ.update(EVC_STT_PROVIDER="deepgram", EVC_AUDIO_STREAM_ENABLED="1", EVC_AUDIO_STREAM_EAGER="1")
    os.environ.pop("OPENAI_API_KEY", None)
    uvicorn.run(create_app(), host="127.0.0.1", port=8093, access_log=False)
