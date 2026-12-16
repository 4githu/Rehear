import asyncio
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from odi.EVC.pipeline import create_pipeline_session
from odi.EVC.question_generation import (
    QuestionGenerationProviderError,
    generate_questions,
)
from odi.EVC.question_service import (
    QuestionGenerationInProgressError,
    TranscriptTooShortError,
    generate_session_questions,
    list_session_questions,
)
from odi.EVC.router import router
from odi.EVC.schema import (
    GeneratedQuestion,
    GeneratedQuestionSet,
    SlideInfo,
    SmartStartOptions,
    SpeechTextResult,
    TranscriptSegment,
)
from odi.EVC.session_store import SessionStore, session_store
from odi.EVC.tests.test_answer_service import wav
from odi.EVC.tests.test_command_pipeline_api import EvaluationProvider


def question_set(count: int = 3) -> GeneratedQuestionSet:
    return GeneratedQuestionSet(
        questions=[
            GeneratedQuestion(
                id=f"q{index}",
                order=index,
                question=f"발표 내용에 근거한 질문 {index}은 무엇인가요?",
                intent=f"검증 의도 {index}",
                source_steps=[1],
            )
            for index in range(1, count + 1)
        ]
    )


class Provider:
    def __init__(self, result=None):
        self.result = result or question_set()
        self.calls = 0

    def generate(self, payload):
        self.calls += 1
        assert payload["question_count"] == 3
        assert payload["transcript_segments"][0]["step"] == 1
        return self.result


def test_question_provider_validates_content_and_repairs_metadata() -> None:
    async def scenario() -> None:
        payload = {
            "question_count": 3,
            "transcript_segments": [{"step": 1}],
        }
        provider = Provider()
        result = await generate_questions(payload, provider=provider, retries=0)
        assert len(result.questions) == 3

        with pytest.raises(QuestionGenerationProviderError):
            await generate_questions(
                payload,
                provider=Provider(question_set(2)),
                retries=0,
            )

        duplicate = question_set()
        duplicate.questions[1].question = duplicate.questions[0].question
        with pytest.raises(QuestionGenerationProviderError):
            await generate_questions(payload, provider=Provider(duplicate), retries=0)

        invalid_source = question_set()
        invalid_source.questions[0].id = "wrong-id"
        invalid_source.questions[0].order = 3
        invalid_source.questions[0].source_steps = [99]
        repaired = await generate_questions(
            payload,
            provider=Provider(invalid_source),
            retries=0,
        )
        assert repaired.questions[0].id == "q1"
        assert repaired.questions[0].order == 1
        assert repaired.questions[0].source_steps == [1]

        mixed_sources = question_set()
        mixed_sources.questions[0].source_steps = [1, 99, 1]
        repaired = await generate_questions(
            payload,
            provider=Provider(mixed_sources),
            retries=0,
        )
        assert repaired.questions[0].source_steps == [1]

    asyncio.run(scenario())


def test_repaired_metadata_does_not_consume_a_retry() -> None:
    async def scenario() -> None:
        payload = {
            "question_count": 3,
            "transcript_segments": [{"step": 1}, {"step": 2}],
        }
        invalid_metadata = question_set()
        invalid_metadata.questions[0].source_steps = [0, 3]
        invalid_metadata.questions[1].id = "question-two"
        invalid_metadata.questions[1].order = 1
        provider = Provider(invalid_metadata)

        repaired = await generate_questions(payload, provider=provider, retries=2)

        assert provider.calls == 1
        assert [question.id for question in repaired.questions] == ["q1", "q2", "q3"]
        assert [question.order for question in repaired.questions] == [1, 2, 3]
        assert repaired.questions[0].source_steps == [1, 2]

    asyncio.run(scenario())


def test_session_generation_is_idempotent_and_finishes_presentation() -> None:
    async def scenario() -> None:
        store = SessionStore()
        started = await create_pipeline_session(
            SmartStartOptions(presentation_title="질문 생성 테스트", seed=7),
            store=store,
        )
        record = await store.get_authorized_session(started.session_id, started.session_token)
        record.transcript_segments.append(
            TranscriptSegment(
                step=1,
                client_time_s=1.0,
                slide_index=0,
                text="발표 내용이 충분히 길다고 가정하는 테스트 전사입니다.",
                word_count=7,
            )
        )
        provider = Provider()
        request_id = uuid4()
        first = await generate_session_questions(
            session_id=started.session_id,
            token=started.session_token,
            request_id=request_id,
            question_count=3,
            provider=provider,
            store=store,
            min_transcript_chars=10,
        )
        repeated = await generate_session_questions(
            session_id=started.session_id,
            token=started.session_token,
            request_id=request_id,
            question_count=3,
            provider=provider,
            store=store,
            min_transcript_chars=10,
        )
        listed = await list_session_questions(
            session_id=started.session_id,
            token=started.session_token,
            store=store,
        )
        assert repeated == first
        assert listed.questions == first.questions
        assert provider.calls == 1
        assert record.presentation_status == "finished"
        assert record.question_generation_status == "ready"

    asyncio.run(scenario())


def test_short_transcript_and_concurrent_generation_are_rejected() -> None:
    async def scenario() -> None:
        store = SessionStore()
        started = await create_pipeline_session(
            SmartStartOptions(presentation_title="짧은 발표", seed=8),
            store=store,
        )
        with pytest.raises(TranscriptTooShortError):
            await generate_session_questions(
                session_id=started.session_id,
                token=started.session_token,
                request_id=uuid4(),
                question_count=3,
                provider=Provider(),
                store=store,
                min_transcript_chars=10,
            )
        record = await store.get_authorized_session(started.session_id, started.session_token)
        record.question_generation_status = "generating"
        with pytest.raises(QuestionGenerationInProgressError):
            await generate_session_questions(
                session_id=started.session_id,
                token=started.session_token,
                request_id=uuid4(),
                question_count=3,
                provider=Provider(),
                store=store,
                min_transcript_chars=0,
            )

    asyncio.run(scenario())


def test_question_api_generates_then_returns_stable_get(monkeypatch) -> None:
    async def fake_generate(payload, **kwargs):
        return question_set()

    monkeypatch.setattr("odi.EVC.question_service.generate_questions", fake_generate)

    async def scenario() -> None:
        started = await create_pipeline_session(
            SmartStartOptions(presentation_title="API 질문 테스트", seed=9),
            store=session_store,
        )
        record = await session_store.get_authorized_session(
            started.session_id, started.session_token
        )
        record.transcript_segments.append(
            TranscriptSegment(
                step=1,
                client_time_s=1.0,
                slide_index=0,
                text="질문 생성을 위한 충분한 발표 전사입니다. " * 5,
                word_count=30,
            )
        )
        app = FastAPI()
        app.include_router(router, prefix="/odi")
        headers = {"X-EVC-Session-Token": started.session_token}
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as client:
            generated = await client.post(
                f"/odi/xreal_rehear/evc/sessions/{started.session_id}/questions/generate",
                headers=headers,
                json={"request_id": str(uuid4()), "question_count": 3},
            )
            assert generated.status_code == 200, generated.text
            fetched = await client.get(
                f"/odi/xreal_rehear/evc/sessions/{started.session_id}/questions",
                headers=headers,
            )
            assert fetched.status_code == 200, fetched.text
            assert fetched.json()["questions"] == generated.json()["questions"]
            assert fetched.json()["total"] == 3
        await session_store.delete_session(started.session_id, started.session_token)

    asyncio.run(scenario())


def test_question_api_grounds_first_question_in_the_final_update(monkeypatch) -> None:
    opening = "저희는 발표 연습이 전달력에 미치는 효과를 알아보기 위해 여러 그룹을 비교했습니다. " * 3
    closing = "마지막으로 발표 경험이 없는 참가자에게서 가장 큰 개선 효과가 나타났습니다."
    answer = "발표 전후 결과를 비교했습니다."

    async def scenario() -> None:
        final_update_in_stt = asyncio.Event()
        finish_stt = asyncio.Event()
        transcripts = iter([opening.strip(), closing])

        async def transcribe(*args, **kwargs):
            transcript = next(transcripts)
            if transcript == closing:
                final_update_in_stt.set()
                await finish_stt.wait()
            return SpeechTextResult(transcript=transcript, words=[])

        class Provider:
            initial_calls = 0
            followup_calls = 0

            def generate(self, payload):
                final_segment = payload["transcript_segments"][-1]
                assert (final_segment["step"], final_segment["client_time_s"],
                        final_segment["slide_index"], final_segment["text"]) == (2, 12, 1, closing)
                if payload.get("mode") == "adaptive_next_question":
                    self.followup_calls += 1
                    history = payload["qa_history"][-1]
                    assert history["answer"] == answer and history["source_steps"] == [2]
                    question = question_set(1).questions[0].model_copy(update={
                        "question": "발표 전후의 차이를 어떤 평가 기준으로 계산했나요?",
                        "source_steps": [2],
                    })
                    return GeneratedQuestionSet(questions=[question])
                self.initial_calls += 1
                questions = question_set(2)
                if self.initial_calls > 1:
                    questions.questions[0].source_steps = [2]
                    questions.questions[0].question = "발표 경험이 없는 참가자의 개선 폭은 어떻게 측정했나요?"
                return questions

        provider = Provider()

        async def transcribe_answer(*args, **kwargs):
            return SpeechTextResult(transcript=answer, words=[])

        monkeypatch.setattr("odi.EVC.question_generation.OpenAIQuestionGenerationProvider", lambda: provider)
        monkeypatch.setattr("odi.EVC.pipeline.transcribe_audio", transcribe)
        monkeypatch.setattr("odi.EVC.pipeline.default_segment_provider", lambda _: EvaluationProvider())
        monkeypatch.setattr("odi.EVC.speech2text.transcribe_wav_bytes", transcribe_answer)
        monkeypatch.setenv("DEEPGRAM_API_KEY", "test-key")
        started = await create_pipeline_session(
            SmartStartOptions(presentation_title="두 슬라이드 발표"),
            slides=[SlideInfo(index=0, title="연구 설계"), SlideInfo(index=1, title="연구 결과")],
        )
        app = FastAPI()
        app.include_router(router)
        base = "/xreal_rehear/evc"
        headers = {"X-EVC-Session-Token": started.session_token}
        request = {"request_id": str(uuid4()), "question_count": 2}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            async def update(index, time_s):
                return await client.post(
                    f"{base}/update", headers=headers,
                    data={"session_id": str(started.session_id), "request_id": str(uuid4()),
                          "expected_step": index, "current_slide_index": index, "client_time_s": time_s},
                    files={"audio": ("segment.wav", wav(), "audio/wav")},
                )

            first = await update(0, 5)
            assert first.status_code == 200, first.text
            final = asyncio.create_task(update(1, 12))
            await asyncio.wait_for(final_update_in_stt.wait(), timeout=2)
            questions_path = f"{base}/sessions/{started.session_id}/questions"
            generate_path = f"{questions_path}/generate"
            generation = asyncio.create_task(client.post(generate_path, headers=headers, json=request))
            await asyncio.sleep(0)
            finish_stt.set()
            assert (await final).status_code == 200
            result = await generation
            assert result.status_code == 200, result.text
            question = result.json()["questions"][0]
            assert question["source_steps"] == [2]
            assert "발표 경험이 없는 참가자" in question["question"]
            assert (await client.post(generate_path, headers=headers, json=request)).json() == result.json()
            assert provider.initial_calls == 2

            answer_headers = {**headers, "X-Request-Id": str(uuid4()), "X-Next-Audience-Id": "audience_02"}
            answer_path = f"{questions_path}/0/answer"
            recording = wav()
            saved = await client.post(answer_path, headers=answer_headers, content=recording)
            assert saved.status_code == 200, saved.text
            assert saved.json()["saved"]
            followup = saved.json()["next_question"]
            assert followup["order"] == 2 and followup["source_steps"] == [2]
            assert "평가 기준" in followup["question"]
            assert (await client.post(answer_path, headers=answer_headers, content=recording)).json() == saved.json()
            assert (await client.get(questions_path, headers=headers)).json()["questions"] == [question, followup]
            assert provider.followup_calls == 1
        await session_store.delete_session(started.session_id, started.session_token)

    asyncio.run(scenario())
