"""Loopback target for the Unity coaching wait, restore and claim approval test."""

import asyncio
from contextlib import asynccontextmanager
from datetime import date
import os
from unittest.mock import patch
from uuid import UUID, uuid4

from fastapi import FastAPI, Header
import uvicorn

from measure_facts import CONFLICT_CASE, CONFLICT_SOURCES
from odi.EVC.report_v2.coaching import CoachingDraft, OpenAICoachingProvider, RUBRIC
from odi.EVC.report_v2.fact_check import FactSource, OfficialSourcePages, OpenAIFactSearch
from odi.EVC.router import router
from odi.EVC.session_store import session_store
from odi.EVC.stream_state import AudioStream, StreamSeal
from odi.EVC.tests.test_report_generation import segment

release_report = None
search_calls = 0


async def assess(_, _payload):
    await release_report.wait()
    return CoachingDraft(criteria=[
        {"criterion": criterion, "score": 3 if criterion == "claim_support" else None,
         "reason": "합성 전사의 현재 범위를 확인했습니다.", "next_practice": "측정 범위를 한 문장으로 밝히세요.",
         "citations": [{"evidence_id": "segment-1:transcript", "quote": "magnitude 9.3"}]
         if criterion == "claim_support" else []}
        for criterion in RUBRIC
    ])


async def search(_, quote):
    global search_calls
    assert quote == CONFLICT_CASE.quote
    search_calls += 1
    return CONFLICT_SOURCES


async def confirm(_, draft):
    return FactSource(**draft.model_dump(), retrieved_on=date(2026, 12, 3))


@asynccontextmanager
async def lifespan(_app):
    global release_report
    release_report = asyncio.Event()
    with (
        patch.object(OpenAICoachingProvider, "assess", assess),
        patch.object(OpenAIFactSearch, "search", search),
        patch.object(OfficialSourcePages, "confirm", confirm),
    ):
        yield


app = FastAPI(lifespan=lifespan)
app.include_router(router, prefix="/odi")


@app.post("/test/seed/{session_id}")
async def seed(session_id: UUID, token: str = Header(alias="X-EVC-Session-Token")):
    async with session_store.locked_session(session_id, token) as record:
        evidence = segment(1, .7, 5)
        evidence.transcript = CONFLICT_CASE.quote
        record.report_segments = [evidence]
        record.audio_stream = AudioStream(seal=StreamSeal(uuid4(), 2, 1, ((1, 1),)))
    return {"ok": True}


@app.post("/test/release-report")
async def release():
    release_report.set()
    return {"ok": True}


@app.get("/test/search-calls")
async def calls():
    return search_calls


if __name__ == "__main__":
    os.environ.pop("OPENAI_API_KEY", None)
    os.environ.update(EVC_STT_PROVIDER="deepgram", DEEPGRAM_API_KEY="local-test")
    uvicorn.run(app, host="127.0.0.1", port=8106, access_log=False)
