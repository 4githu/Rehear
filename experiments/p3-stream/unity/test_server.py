"""Keyless loopback target for the real Unity streaming-client PlayMode test."""
from contextlib import asynccontextmanager
import os
from unittest.mock import patch

from fastapi import FastAPI
import uvicorn

from odi.EVC import audio_stream, pipeline
from odi.EVC.report_v2.coaching import CoachingDraft, OpenAICoachingProvider, RUBRIC
from odi.EVC.router import router
from odi.EVC.schema import SpeechTextResult
from odi.EVC.tests.test_command_pipeline_api import EvaluationProvider

TRANSCRIPT = "공개 발표에서 핵심 내용을 설명하고 실제 데이터를 검토했습니다. 비교 결과는 마지막에 다시 요약합니다."


async def transcribe(frames, *, observe=None):
    chunks = frames if isinstance(frames, list) else [chunk async for chunk in frames]
    assert [len(chunk) for chunk in chunks] == [8192, 608], [len(chunk) for chunk in chunks]
    print("P3 received the complete packet and the final 304 samples", flush=True)
    return SpeechTextResult(transcript=TRANSCRIPT, words=[])


async def coaching(_, _payload):
    return CoachingDraft(criteria=[
        {"criterion": criterion_id, "score": 3 if index < 2 else None,
         "reason": "전사에 공개 발표가 들어 있습니다.", "next_practice": "발표 목적을 먼저 밝히세요.",
         "citations": [{"evidence_id": "segment-1:transcript", "quote": "공개 발표"}] if index < 2 else []}
        for index, criterion_id in enumerate(RUBRIC)
    ])


@asynccontextmanager
async def lifespan(_app):
    with (
        patch.object(pipeline, "default_segment_provider", EvaluationProvider),
        patch.object(audio_stream, "transcribe_stream", transcribe),
        patch.object(OpenAICoachingProvider, "assess", coaching),
    ):
        yield


if __name__ == "__main__":
    os.environ.update(EVC_AUDIO_STREAM_ENABLED="1", EVC_AUDIO_STREAM_EAGER="1", EVC_STT_PROVIDER="deepgram",
                      DEEPGRAM_API_KEY="local-test")
    os.environ.pop("OPENAI_API_KEY", None)
    app = FastAPI(lifespan=lifespan)
    app.include_router(router, prefix="/odi")
    uvicorn.run(app, host="127.0.0.1", port=8093)
