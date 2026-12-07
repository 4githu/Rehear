"""Measure existing Re:hear EVC HTTP paths with synthetic Korean audio and live providers."""

import argparse
import asyncio
from collections import defaultdict
from hashlib import sha256
from importlib import import_module
import json
import logging
from math import ceil
import os
from pathlib import Path
from statistics import median
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4
from zipfile import ZipFile

from dotenv import dotenv_values
from fastapi import FastAPI
import httpx
import openai

EVC = "/odi/xreal_rehear/evc"


def load_env(args):
    secrets = dotenv_values(args.env_file, interpolate=False)
    for key in ("DEEPGRAM_API_KEY", "OPENAI_API_KEY"):
        value = secrets.get(key) or ""
        if not value.strip():
            raise ValueError(f"{key} is missing")
        os.environ[key] = value
    os.environ.update(
        EVC_STT_PROVIDER="deepgram", DEEPGRAM_PRIMARY_MODEL="nova-3",
        EVC_EVALUATION_PROVIDER="openai", OPENAI_EVC_MODEL=args.model,
        OPENAI_EVC_REASONING_EFFORT=args.reasoning, OPENAI_QUESTION_MODEL=args.question_model,
        EVC_DEBUG_LOG="false",
    )


def read_audio(archive):
    with ZipFile(archive) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        wanted = [f"evaluation-clean-{i}.wav" for i in range(4)]
        by_name = {item["wav"]: item for item in manifest["cases"]}
        clips = {}
        for name in wanted:
            content = bundle.read(name)
            assert sha256(content).hexdigest() == by_name[name]["sha256"], name
            clips[name] = (content, by_name[name]["frames"] / manifest["sample_rate"])
    return clips


class RequestFailed(RuntimeError):
    def __init__(self, route, status, code):
        super().__init__(f"{route}: HTTP {status}, {code}")


async def measure(args):
    from odi.EVC import observability
    from odi.EVC.report_v2 import report_generation
    from odi.EVC.tests.replay_playback_baseline import Events

    app = FastAPI()
    app.include_router(import_module("odi.EVC.router").router, prefix="/odi")
    clips = read_audio(args.fixtures)
    events = Events()
    log = logging.Logger("rehear.live.measure", logging.INFO)
    log.addHandler(events)
    report_attempt_errors = []
    providers = []
    sdk = openai.OpenAI
    async_sdk = openai.AsyncOpenAI
    clients = []
    rows = []
    runs = []

    def capture(response):
        response.read()
        try:
            body = response.json()
        except ValueError:
            body = {}
        raw_usage = body.get("usage") or {}
        reason = body.get("error")
        provider_status = reason.get("code") if isinstance(reason, dict) else None
        providers.append({
            "status": response.status_code, "model": body.get("model"),
            "error_code": provider_status,
            "processing_ms": response.headers.get("openai-processing-ms"),
            "usage": raw_usage,
        })

    original_generate = report_generation.OpenAIReportInsightProvider.generate
    original_validate = report_generation._validate_references

    def read_report(provider, payload):
        try:
            return original_generate(provider, payload)
        except Exception as error:
            cause = error.__cause__ or error
            report_attempt_errors.append({"stage": "structured_output", "type": type(cause).__name__})
            raise

    def validate_report(result, payload):
        try:
            return original_validate(result, payload)
        except report_generation.ReportInsightProviderError:
            report_attempt_errors.append({"stage": "evidence_references", "type": "invalid_evidence_reference"})
            raise

    def openai_client(**kwargs):
        client = sdk(base_url="https://api.openai.com/v1", **kwargs,
                     http_client=openai.DefaultHttpxClient(event_hooks={"response": [capture]}))
        clients.append(client)
        return client

    async def capture_async(response):
        await response.aread()
        capture(response)

    def async_openai_client(**kwargs):
        return async_sdk(base_url="https://api.openai.com/v1", **kwargs,
                         http_client=openai.DefaultAsyncHttpxClient(event_hooks={"response": [capture_async]}))

    async def run_session(client, serial):
        sid = None
        auth = {}
        summary = {"session": serial, "success": False}
        names = list(clips)

        async def request(stage, method, route, **kwargs):
            start = perf_counter()
            offset = len(providers)
            response = await client.request(method, EVC + route, headers=auth, **kwargs)
            row = {"session": serial, "stage": stage, "http_status": response.status_code,
                   "elapsed_ms": round(1000 * (perf_counter() - start), 3), "openai": providers[offset:]}
            rows.append(row)
            if response.status_code == 204:
                return {}, row
            body = response.json()
            if not response.is_success:
                detail = body.get("detail")
                code = detail.get("code") if isinstance(detail, dict) else "http_error"
                raise RequestFailed(stage, response.status_code, code)
            return body, row

        try:
            session, _ = await request("start", "POST", "/smart-start", data={
                "presentation_title": "야간 통학 버스 개선 발표", "independent_reactions": "true", "seed": "42"
            })
            sid = session["session_id"]
            auth = {"X-EVC-Session-Token": session["session_token"]}
            path = "/sessions/" + sid
            assert session["independent_reactions"] and session["stt_provider"] == "deepgram"
            end = 0.0
            commands = 0
            for index in range(2):
                name = names[(serial - 1 + index) % len(names)]
                clip, length = clips[name]
                end += length
                request_id = str(uuid4())
                data, row = await request("update", "POST", "/update", data={
                    "session_id": sid, "request_id": request_id, "expected_step": str(index),
                    "client_time_s": str(end), "current_slide_index": "0",
                    "language": "ko-KR", "utterance_position": "during_speech",
                }, files={"audio": (name, clip, "audio/wav")})
                assert data["step"] == index + 1 and data["latest_speech"].strip() and not data["commands"], "update_shape"
                timing = events.once(request_id)["timing"]
                row.update(wav=name, audio_seconds=length, transcript_chars=len(data["latest_speech"]),
                           stt_ms=timing["stt_s"] * 1000, evaluation_ms=timing["evaluation_s"] * 1000)
                result, poll = await request("reactions", "POST", path + "/reactions", json={
                    "request_id": str(uuid4()), "client_time_s": end + .25,
                })
                assert result["session_id"] == sid and result["sequence"] == index + 1, "reaction_sequence"
                poll["commands"] = len(result["commands"])
                commands += poll["commands"]
            assert commands and all(cmd["sync_group"] and cmd["action_id"] for cmd in result["commands"]), "reaction_empty"
            generated, row = await request("questions", "POST", path + "/questions/generate", json={
                "request_id": str(uuid4()), "question_count": 2,
            })
            questions = generated["questions"]
            assert len(questions) == 2, "question_count"
            assert all(q["source_steps"] and set(q["source_steps"]) <= {1, 2} for q in questions), "question_source"
            row["grounded_source_steps"] = [q["source_steps"] for q in questions]
            listed, _ = await request("questions_read", "GET", path + "/questions")
            assert listed["questions"] == questions, "question_readback"
            qa_seconds = 0
            for index in range(2):
                clip, length = clips[names[(serial + index + 1) % len(names)]]
                qa_seconds += length
                answer_headers = {
                    **auth, "X-Request-Id": str(uuid4()), "Content-Type": "audio/wav",
                    **({"X-Next-Audience-Id": session["audiences"][0]["agent_id"]} if index == 0 else {}),
                }
                base_auth = auth
                auth = answer_headers
                try:
                    answer, row = await request("answer_next" if index == 0 else "answer_final", "POST",
                                                 f"{path}/questions/{index}/answer", content=clip)
                finally:
                    auth = base_auth
                row["answer_audio_seconds"] = length
                assert answer["saved"] and answer["transcript"].strip(), "answer_saved"
                assert bool(answer["next_question"]) == (index == 0), "adaptive_question"
                if index == 0:
                    assert answer["next_question"]["question"] != questions[0]["question"], "duplicate_question"
            finish_request = {"request_id": str(uuid4()), "planned_seconds": round(end), "qa_seconds": round(qa_seconds)}
            if args.coaching:
                finish_request["coaching_rubric"] = True
            offset = len(report_attempt_errors)
            finished, row = await request("report", "POST", path + "/finish", json=finish_request)
            report = finished["report"]
            if args.coaching:
                coaching = report["coaching"]
                row["coaching_status"] = coaching["status"]
                row["coaching_criteria"] = [
                    {"id": criterion["criterion"], "score": criterion["score"],
                     "citations": len(criterion["citations"])}
                    for criterion in coaching["criteria"]
                ]
            row.update(generator=report["generation"]["generator"],
                       narrative_fallback="ai_insight_fallback" in report["generation"]["warnings"],
                       insight_errors=report_attempt_errors[offset:], report_version=report["version"])
            assert report["version"] == "presentation-report-v2" and finished["status"] == "ready", "report_schema"
            summary["report_with_openai_insight"] = row["generator"] == "deterministic-v2+openai-insight"
            assert len(report["qa_feedback"]["questions"]) == 2, "report_qa_coverage"
            status, _ = await request("report_read", "GET", path + "/report")
            assert status["report"] == report, "report_readback"
            repeated, repeat_row = await request("report_retry", "POST", path + "/finish", json=finish_request)
            assert repeated == finished and not repeat_row["openai"], "report_idempotency"
            summary.update(success=True, presentation_audio_s=end, answer_audio_s=qa_seconds, commands=commands)
        except (AssertionError, RequestFailed, KeyError) as exc:
            summary["failure"] = str(exc) if isinstance(exc, (AssertionError, RequestFailed)) else "missing_contract_field"
        finally:
            if sid:
                await request("delete", "DELETE", "/sessions/" + sid)
            runs.append(summary)

    try:
        with (
            patch.object(openai, "OpenAI", side_effect=openai_client),
            patch.object(openai, "AsyncOpenAI", side_effect=async_openai_client),
            patch.object(observability, "logger", log),
            patch.object(report_generation.OpenAIReportInsightProvider, "generate", read_report),
            patch.object(report_generation, "_validate_references", validate_report),
        ):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://p1.local") as client:
                for serial in range(1, args.runs + 1):
                    await run_session(client, serial)
                    print(json.dumps(runs[-1], ensure_ascii=False), flush=True)
                    args.output.write_text(json.dumps({"runs": runs, "rows": rows}, indent=2, ensure_ascii=False) + "\n")
    finally:
        for client in clients:
            client.close()
    grouped = defaultdict(list)
    for row in rows:
        if row["http_status"] == 200:
            grouped[row["stage"]].append(row["elapsed_ms"])
            for key in ("stt_ms", "evaluation_ms"):
                if key in row:
                    grouped[key].append(row[key])
    stats = {}
    for name, values in grouped.items():
        ordered = sorted(values)
        stats[name] = {"n": len(ordered), "p50_ms": round(median(ordered), 3),
                       "p95_ms": round(ordered[ceil(len(ordered) * .95) - 1], 3),
                       "min_ms": ordered[0], "max_ms": ordered[-1]}
    args.output.write_text(json.dumps({
        "configuration": {"stt": "deepgram/nova-3", "evaluation_and_report": args.model,
                          "reasoning": args.reasoning, "question_and_follow_up": args.question_model},
        "runs": runs, "rows": rows, "summary": stats,
    }, indent=2, ensure_ascii=False) + "\n")
    return all(run["success"] for run in runs)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default="gpt-6-luna")
    parser.add_argument("--reasoning", default="none")
    parser.add_argument("--question-model", default="gpt-4.1-mini")
    parser.add_argument("--coaching", action="store_true")
    parser.add_argument("--runs", type=int, choices=range(1, 6), default=5)
    args = parser.parse_args()
    load_env(args)
    raise SystemExit(0 if asyncio.run(measure(args)) else 1)
