"""Serve the actual EVC router on loopback with test-only Korean question speech."""
import argparse
from contextlib import asynccontextmanager, nullcontext
from importlib import import_module
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter
from unittest.mock import patch
from uuid import UUID

from fastapi import FastAPI, Response
from starlette.concurrency import iterate_in_threadpool
import asyncio
import uvicorn

from measure import load_env

PATH = "/odi/xreal_rehear/evc"


async def local_speech(text, voice):
    with TemporaryDirectory(prefix="rehear-p1-tts-") as directory:
        source = Path(directory) / "question.txt"
        source.write_text(text, encoding="utf-8")
        for command in [
            ("/usr/bin/say", "-v", "Yuna", "-f", str(source), "-o", directory + "/question.aiff"),
            ("/usr/bin/afconvert", "-f", "WAVE", "-d", "LEI16@16000",
             directory + "/question.aiff", directory + "/question.wav"),
        ]:
            process = await asyncio.create_subprocess_exec(*command)
            if await process.wait() != 0:
                raise RuntimeError("Local question speech failed")
        return (Path(directory) / "question.wav").read_bytes()


def create_app(local_tts, log_content=True):
    evc = import_module("odi.EVC.router")
    from odi.EVC.session_store import session_store

    tokens = {}

    @asynccontextmanager
    async def lifespan(app):
        with patch.object(evc, "synthesize", local_speech) if local_tts else nullcontext():
            try:
                yield
            finally:
                for session_id, token in tokens.items():
                    await session_store.delete_session(UUID(session_id), token)
                print(json.dumps({"stage": "cleanup", "sessions": len(tokens)}), flush=True)

    app = FastAPI(lifespan=lifespan)
    app.include_router(evc.router, prefix="/odi")

    @app.middleware("http")
    async def observe(request, call_next):
        path = request.url.path
        started = perf_counter()
        response = await call_next(request)
        if not path.startswith(PATH):
            return response
        if request.method == "DELETE" and response.status_code == 204:
            tokens.pop(path.rsplit("/", 1)[-1], None)
            return response
        data = {
            "method": request.method, "path": path.removeprefix(PATH),
            "status": response.status_code, "elapsed_ms": round((perf_counter() - started) * 1000, 2),
        }
        body_iter = getattr(response, "body_iterator", None)
        if response.headers.get("content-type", "").startswith("application/json") and body_iter:
            chunks = [chunk async for chunk in body_iter]
            response.body_iterator = iterate_in_threadpool(iter(chunks))
            body = json.loads(b"".join(chunks))
            if path.endswith("/smart-start") and response.status_code == 200:
                session_id = body["session_id"]
                tokens[session_id] = body["session_token"]
                data.update(session_id=session_id, audiences=len(body["audiences"]), stt=body["stt_provider"],
                            slide_count=body["slide_count"])
            elif path.endswith("/update"):
                data.update({key: body.get(key) for key in ("request_id", "step", "latest_speech", "no_op_reason")})
            elif path.endswith("/reactions"):
                commands = body.get("commands", [])
                if not commands:
                    return response
                data.update(request_id=body.get("request_id"), sequence=body.get("sequence"), commands=[
                    {key: command.get(key) for key in ("agent_id", "sync_group", "layer", "selected_variation_id")}
                    for command in commands
                ])
            elif path.endswith("/generate"):
                data["questions"] = [
                    {key: question.get(key) for key in ("question", "source_steps")}
                    for question in body.get("questions", [])
                ]
            elif path.endswith("/answer"):
                data.update(transcript=body.get("transcript"), next_question=body.get("next_question"))
            elif path.endswith("/finish") and body.get("report"):
                report = body["report"]
                data.update(generation=report.get("generation"), qa_questions=[
                    item.get("question") for item in (report.get("qa_feedback") or {}).get("questions", [])
                ], score=report["score"]["overall_score"],
                    source_steps=sorted({item["source_step"] for item in report["timeline"] if item.get("source_step")}))
            if response.status_code >= 400:
                detail = body.get("detail")
                data["error"] = detail.get("code") if isinstance(detail, dict) else detail
        if not log_content:
            for key in ("latest_speech", "questions", "transcript", "next_question", "qa_questions"):
                data.pop(key, None)
        print(json.dumps(data, ensure_ascii=False), flush=True)
        return response

    return app


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--model", default="gpt-6-luna")
    parser.add_argument("--reasoning", default="none")
    parser.add_argument("--question-model", default="gpt-6-luna")
    parser.add_argument("--port", type=int, default=8093)
    parser.add_argument("--redact-content", action="store_true")
    args = parser.parse_args()
    load_env(args)
    from dotenv import dotenv_values

    secrets = dotenv_values(args.env_file, interpolate=False)
    local_tts = not all(secrets.get(key) for key in ("AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION"))
    if not local_tts:
        import os

        for key in ("AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION"):
            os.environ[key] = secrets[key]
    print(json.dumps({"stage": "config", "question_speech": "macOS say/Yuna" if local_tts else "Azure",
                      "model": args.model, "question_model": args.question_model}), flush=True)
    uvicorn.run(create_app(local_tts, log_content=not args.redact_content),
                host="127.0.0.1", port=args.port, access_log=False)
