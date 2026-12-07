"""Compare answers to the same question with the real adaptive question provider."""
import argparse
import asyncio
import json
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from dotenv import dotenv_values

from odi.EVC.answer_service import submit_answer
from odi.EVC.question_generation import OpenAIQuestionGenerationProvider
from odi.EVC.stream_state import AudioStream, StreamSeal
from odi.EVC.tests.test_answer_service import setup, wav

QUESTION = "추천 다양성이 실제로 좋아졌는지 어떻게 검증했습니까?"
PREPARED = "이 추천 방식을 신규 사용자에게 적용한다면 어떤 점을 먼저 확인하겠습니까?"
ANSWERS = (
    "저희는 아직 비교 실험을 하지 않았고, 기존 추천기와 얼마나 다른지 기록하지 않았습니다.",
    "기존 추천기를 대조군으로 삼아 4주 동안 사용자를 무작위 배정했습니다. 한 사용자에게 노출된 서로 다른 콘텐츠 주제 수의 중앙값이 3개에서 5개로 늘었습니다.",
)


async def run(api_key: str):
    provider = OpenAIQuestionGenerationProvider(api_key=api_key, model="gpt-6-luna")
    results = []
    for text in ANSWERS:
        store, session, token = await setup(count=2)
        session.generated_questions[0].question = QUESTION
        session.generated_questions[1].question = PREPARED
        session.transcript_segments[0].text = "새 추천 방식으로 추천 콘텐츠의 다양성이 좋아졌다고 판단했습니다."
        session.audio_stream = AudioStream(seal=StreamSeal(uuid4(), 0, 1, ()))

        async def transcribe(_audio):
            return text

        start = perf_counter()
        response = await submit_answer(
            session_id=session.session_id, token=token, index=0, request_id=uuid4(),
            audio=wav(), next_audience_id="audience_02", store=store,
            transcriber=transcribe, provider=provider,
        )
        results.append({
            "answer": text, "elapsed_ms": round((perf_counter() - start) * 1000),
            "saved": response["saved"], "next_question": response["next_question"],
        })
    return {"model": provider.model, "question": QUESTION, "prepared_next_question": PREPARED,
            "answer_input": "injected transcript", "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, required=True)
    args = parser.parse_args()
    key = dotenv_values(args.env_file, interpolate=False).get("OPENAI_API_KEY")
    if not key:
        parser.error("OPENAI_API_KEY is missing")
    print(json.dumps(asyncio.run(run(key)), ensure_ascii=False, indent=2))
