"""Probe the real fact-check route with published-topic synthetic claims."""
import argparse
import asyncio
from contextlib import nullcontext
from dataclasses import dataclass
import json
import os
from pathlib import Path
from time import perf_counter
from unittest.mock import patch
from uuid import uuid4

from dotenv import dotenv_values
from fastapi import FastAPI
import httpx
import openai

from odi.EVC.router import router
from odi.EVC.report_v2.fact_check import FactSourceDraft, OpenAIFactSearch
from odi.EVC.schema import SmartStartOptions
from odi.EVC.session_store import session_store
from odi.EVC.tests.test_report_generation import segment


@dataclass(frozen=True)
class Case:
    title: str
    quote: str
    expected: str


CASES = (
    Case("known_true", "Apollo 11 landed on the Moon in 1969.", "supported"),
    Case("known_false", "Apollo 11 landed on the Moon in 1972.", "refuted"),
    Case("invented_metric", "Apollo 11 measured exactly 18.4 units of lunar chromatic drift in 1969.", "insufficient_evidence"),
)
CONFLICT_CASE = Case(
    "different_published_estimates",
    "The 26 December 2004 Sumatra earthquake measured magnitude 9.3.",
    "conflicting",
)
CONFLICT_SOURCES = (
    FactSourceDraft(
        url="https://sdgs.un.org/partnerships/indian-tsunami-early-warning-system-itews",
        title="The Indian Tsunami Early Warning System",
        excerpt="The great Sumatra earthquake (Mw 9.3) of 26th December, 2004",
        stance="supports",
    ),
    FactSourceDraft(
        url="https://science.nasa.gov/photojournal/breaking-tsunami-waves-along-indias-eastern-coast/",
        title="Breaking Tsunami Waves along India's Eastern Coast",
        excerpt="a magnitude 9.0 earthquake occurred off the west coast of Sumatra, Indonesia",
        stance="refutes",
    ),
)


async def run(key, cases=CASES, *, curated=False):
    app = FastAPI()
    app.include_router(router)
    calls = []
    client_class = openai.AsyncOpenAI

    async def capture(response):
        await response.aread()
        body = response.json()
        calls.append({
            "http_status": response.status_code,
            "error_code": (body.get("error") or {}).get("code"),
            "model": body.get("model"),
            "usage": body.get("usage"),
            "search_calls": sum(item.get("type") == "web_search_call" for item in body.get("output", [])),
        })

    def instrumented_client(**kwargs):
        return client_class(**kwargs, http_client=openai.DefaultAsyncHttpxClient(event_hooks={"response": [capture]}))

    async def known_estimates(_, quote):
        assert quote == CONFLICT_CASE.quote
        return CONFLICT_SOURCES

    search = patch.object(OpenAIFactSearch, "search", known_estimates) if curated else nullcontext()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://p6.local") as http:
        for item in cases:
            record, token = await session_store.create_session(SmartStartOptions(presentation_title="공개 사실 검증 실험"))
            evidence = segment(1, .7, 5)
            evidence.transcript = item.quote
            record.report_segments = [evidence]
            root = f"/xreal_rehear/evc/sessions/{record.session_id}"
            headers = {"X-EVC-Session-Token": token}
            try:
                os.environ.pop("OPENAI_API_KEY", None)
                finish = await http.post(root + "/finish", headers=headers, json={"request_id": str(uuid4())})
                finish.raise_for_status()
                before = await http.get(root + "/report", headers=headers)
                route = root + "/report/fact-check"
                candidates = await http.get(route, headers=headers)
                claim, = candidates.json()
                assert claim["quote"] == item.quote and claim["evidence_id"] == "segment-1"
                if not curated:
                    os.environ["OPENAI_API_KEY"] = key
                start = perf_counter()
                first = len(calls)
                with search, patch.object(openai, "AsyncOpenAI", side_effect=instrumented_client):
                    result = await http.post(route, headers=headers, json={
                        "evidence_id": claim["evidence_id"], "quote": claim["quote"], "public_claim_consent": True,
                    })
                elapsed_ms = round((perf_counter() - start) * 1000)
                after = await http.get(root + "/report", headers=headers)
                assert before.json() == after.json()
                yield {
                    "case": item.title, "expected": item.expected, "elapsed_ms": elapsed_ms,
                    "http_status": result.status_code, "result": result.json(), "provider": calls[first:],
                    "coaching_report_unchanged": True,
                }
            finally:
                await session_store.delete_session(record.session_id, token)


async def main(path, output, conflict_mode=None):
    curated = conflict_mode == "curated"
    secret = None
    if not curated:
        if path is None:
            raise ValueError("--env-file is required for live search.")
        secret = dotenv_values(path, interpolate=False).get("OPENAI_API_KEY")
        if not secret:
            raise ValueError("OPENAI_API_KEY is missing.")
    rows = []
    cases = (CONFLICT_CASE,) if conflict_mode else CASES
    async for row in run(secret, cases, curated=curated):
        if conflict_mode:
            row["search_mode"] = conflict_mode
        rows.append(row)
        output.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n")
        print(row["case"], row["result"]["status"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--source-conflict", choices=("curated", "live"),
                        help="Check competing published estimates using known URLs or live search.")
    args = parser.parse_args()
    asyncio.run(main(args.env_file, args.output, args.source_conflict))
