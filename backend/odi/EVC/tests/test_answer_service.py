import asyncio
import io
import wave
from uuid import uuid4

import pytest
from fastapi import HTTPException

from odi.EVC.answer_service import submit_answer
from odi.EVC.question_generation import QuestionGenerationProviderError
from odi.EVC.schema import GeneratedQuestion, GeneratedQuestionSet, SmartStartOptions, TranscriptSegment
from odi.EVC.session_store import SessionStore, InvalidSessionTokenError


def wav():
    result = io.BytesIO()
    with wave.open(result, "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(16000)
        stream.writeframes(b"\0\0" * 1600)
    return result.getvalue()


async def setup(count=3):
    store = SessionStore()
    record, token = await store.create_session(SmartStartOptions(presentation_title="추천 알고리즘", seed=7))
    record.transcript_segments = [TranscriptSegment(step=1, client_time_s=1, slide_index=0,
                                                   text="추천 다양성을 대조군과 비교했습니다.", word_count=4)]
    record.generated_questions = [GeneratedQuestion(id=f"q{i+1}", order=i+1, question=f"기존 질문 {i+1}?",
                                                    intent="검증", source_steps=[1]) for i in range(count)]
    record.question_generation_status = "ready"
    return store, record, token


class Provider:
    def __init__(self):
        self.payloads = []
        self.fail = False

    def generate(self, payload):
        self.payloads.append(payload)
        if self.fail:
            raise QuestionGenerationProviderError("test failure")
        return GeneratedQuestionSet(questions=[GeneratedQuestion(id="q1", order=1,
            question=f"답변을 고려한 {payload['next_question_order']}번 질문?", intent="근거 확인", source_steps=[1])])


def test_answer_drives_next_question_without_exceeding_web_total():
    async def run():
        store, record, token = await setup()
        provider = Provider()
        calls = []
        async def stt(data):
            calls.append(data)
            return f"대조군 비교를 수행했습니다. 응답 {len(calls)}"
        for index in range(3):
            args = dict(session_id=record.session_id, token=token, index=index, request_id=uuid4(),
                        audio=wav(), store=store, provider=provider, transcriber=stt,
                        next_audience_id="audience_02" if index < 2 else "")
            first, retry = await asyncio.gather(submit_answer(**args), submit_answer(**args))
            assert first == retry
            assert first["saved"] and first["total"] == 3
            assert len(record.generated_questions) == 3
            if index < 2:
                assert first["next_question"]["order"] == index + 2
                assert record.generated_questions[index + 1].question == first["next_question"]["question"]
        assert len(calls) == 3 and len(provider.payloads) == 2
        assert len(provider.payloads[1]["qa_history"]) == 2
        assert provider.payloads[1]["qa_history"][1]["question"] == "답변을 고려한 2번 질문?"
        assert provider.payloads[0]["next_audience"]["agent_id"] == "audience_02"
        assert provider.payloads[0]["qa_history"][0]["answer"] == "대조군 비교를 수행했습니다. 응답 1"
        assert first["next_question"] is None
    asyncio.run(run())


def test_five_answer_turns_are_saved_for_general_presentation():
    async def run():
        store, record, token = await setup(5)
        provider = Provider()
        async def transcribe(_):
            return "발표와 관련된 실제 답변입니다."
        for index in range(5):
            result = await submit_answer(session_id=record.session_id, token=token, index=index,
                request_id=uuid4(), audio=wav(), store=store, provider=provider,
                transcriber=transcribe, next_audience_id="audience_02" if index < 4 else "")
            assert result['saved'] and result['total'] == 5
            assert bool(result['next_question']) == (index < 4)
        assert len(record.qa_answers) == 5
    asyncio.run(run())


def test_answer_retains_a_selected_planned_question_until_the_budget_is_spent():
    async def run():
        store, record, token = await setup(2)
        planned = record.generated_questions[1].model_copy(update={
            "question": "비교 실험에서 대조군은 어떤 기준으로 선정했나요?",
            "intent": "대조군 선정 근거 확인",
        })
        record.generated_questions[1] = planned
        presented_to_provider = []

        class KeepPlannedProvider:
            def generate(self, payload):
                presented_to_provider.append(payload["planned_question"])
                return GeneratedQuestionSet(questions=[planned.model_copy(update={
                    "id": "q1", "order": 1, "intent": "모델이 다시 쓴 의도",
                })])

        async def stt(_):
            return "추천 다양성은 대조군과 비교해 확인했습니다."

        args = dict(session_id=record.session_id, token=token, audio=wav(), store=store,
                    provider=KeepPlannedProvider(), transcriber=stt)
        request_id = uuid4()
        first = await submit_answer(**args, index=0, request_id=request_id, next_audience_id="audience_02")
        retry = await submit_answer(**args, index=0, request_id=request_id, next_audience_id="audience_02")
        final = await submit_answer(**args, index=1, request_id=uuid4())

        assert retry == first
        assert first["next_question"] == planned.model_dump()
        assert [question.id for question in record.generated_questions] == ["q1", "q2"]
        assert record.qa_answers[1]["question"] == planned.question
        assert final["total"] == 2 and final["next_question"] is None
        assert presented_to_provider == [planned.model_dump(mode="json", exclude={"source_evidence"})]

    asyncio.run(run())


@pytest.mark.parametrize("end_after_first", [False, True])
def test_limited_followup_saves_only_questions_that_were_asked(end_after_first):
    async def run():
        store, record, token = await setup(3)

        class ClosingProvider(Provider):
            def generate(self, payload):
                result = super().generate(payload)
                return GeneratedQuestionSet(questions=[]) if end_after_first else result

        provider = ClosingProvider()

        async def stt(_):
            return "대조군과 비교했고 선택 기준도 설명했습니다."

        args = dict(session_id=record.session_id, token=token, store=store, transcriber=stt,
                    audio=wav(), provider=provider, limit_followup=True)
        request_id = uuid4()
        first = await submit_answer(**args, index=0, request_id=request_id, next_audience_id="audience_02")
        assert first == await submit_answer(**args, index=0, request_id=request_id, next_audience_id="audience_02")
        assert provider.payloads[0]["allow_end"] and provider.payloads[0]["total_question_count"] == 2

        if end_after_first:
            assert first["next_question"] is None and first["total"] == 1
        else:
            assert first["next_question"]["id"] == "q2" and first["total"] == 2
            final = await submit_answer(**args, index=1, request_id=uuid4())
            assert final["next_question"] is None and final["total"] == 2
        assert len(provider.payloads) == 1
        assert list(record.qa_answers) == list(range(first["total"]))
        assert len(record.generated_questions) == first["total"]
        with pytest.raises(HTTPException) as exc:
            await submit_answer(**args, index=first["total"], request_id=uuid4())
        assert exc.value.status_code == 404

    asyncio.run(run())


def test_followup_provider_failure_saves_answer_and_keeps_planned_question():
    async def run():
        store, record, token = await setup(2)
        provider = Provider()
        provider.fail = True
        calls = []
        async def stt(data):
            calls.append(data)
            return "실제 응답"
        args = dict(session_id=record.session_id, token=token, index=0, request_id=uuid4(), audio=wav(),
                    next_audience_id="audience_02", store=store, provider=provider, transcriber=stt)
        result = await submit_answer(**args)
        assert result["saved"] and result["transcript"] == "실제 응답"
        assert result["total"] == 2
        assert result["next_question"]["id"] == "q2"
        assert result["next_question"]["order"] == 2
        assert result["next_question"]["question"] == "기존 질문 2?"
        assert await submit_answer(**args) == result
        with pytest.raises(HTTPException) as exc:
            await submit_answer(**{**args, "audio": wav()[:-1] + b"\1"})
        assert exc.value.status_code == 409
        assert len(calls) == 1
    asyncio.run(run())


@pytest.mark.parametrize("offer_later_question", [False, True])
def test_followup_preserves_remaining_questions_and_answers_for_legacy_client(monkeypatch, offer_later_question):
    from odi.EVC.report_schema import ReportFinishRequest
    from odi.EVC.report_v2 import report_service
    from odi.EVC.tests.test_report_generation import segment

    monkeypatch.setenv("EVC_REPORT_POLICY_MODE", "legacy")
    monkeypatch.setattr(report_service, "provider_setting", lambda *_: "")

    async def run():
        store, record, token = await setup(3)
        record.report_segments = [segment(1, .5, 10)]
        record.step = 1
        first_offer = "기존 질문  3?" if offer_later_question else "Can you clarify?"
        first_question = "기존 질문 2?" if offer_later_question else "Can you clarify?"

        class RepeatingProvider:
            def generate(self, payload):
                question = first_offer if payload["next_question_order"] == 2 else first_question.upper()
                return GeneratedQuestionSet(questions=[GeneratedQuestion(
                    id="q1", order=1, question=question, intent="확인", source_steps=[1],
                )])

        answers = iter(["첫 답변", "확인 답변", "마지막 답변"])

        async def stt(_):
            return next(answers)

        args = dict(session_id=record.session_id, token=token, audio=wav(), store=store,
                    provider=RepeatingProvider(), transcriber=stt)
        for index, question in enumerate([first_question, "기존 질문 3?", None]):
            result = await submit_answer(**args, index=index, request_id=uuid4(),
                                         next_audience_id="audience_02" if question else "")
            assert result["saved"] and result["total"] == 3
            if question:
                assert result["next_question"]["id"] == f"q{index + 2}"
                assert result["next_question"]["order"] == index + 2
                assert result["next_question"]["question"] == question
            else:
                assert result["next_question"] is None

        result = await report_service.finish_session_with_report(session_id=record.session_id, token=token,
            payload=ReportFinishRequest(request_id=uuid4()), store=store)
        questions = result.report.qa_feedback.questions
        assert [item.question for item in questions] == ["기존 질문 1?", first_question, "기존 질문 3?"]
        assert [item.answer for item in questions] == ["첫 답변", "확인 답변", "마지막 답변"]

    asyncio.run(run())


def test_silence_auth_and_order_do_not_advance():
    async def run():
        store, record, token = await setup(2)
        async def silence(_): return ""
        args = dict(session_id=record.session_id, token=token, index=0, request_id=uuid4(), audio=wav(),
                    next_audience_id="audience_02", store=store, provider=Provider(), transcriber=silence)
        with pytest.raises(InvalidSessionTokenError):
            await submit_answer(**{**args, "token": "wrong"})
        with pytest.raises(HTTPException) as exc:
            await submit_answer(**{**args, "index": 1})
        assert exc.value.status_code == 409
        result = await submit_answer(**args)
        assert not result["saved"] and not record.qa_answers
        # Silence permits a fresh recording/request ID.
        assert not (await submit_answer(**{**args, "request_id": uuid4()}))["saved"]
    asyncio.run(run())


def test_qa_uses_the_session_stt_provider(monkeypatch):
    from odi.EVC import speech2text
    from odi.EVC.schema import SpeechTextResult

    async def run():
        store, record, token = await setup(1)
        record.stt_provider_name = "azure"
        selected = []

        async def fake_transcribe(_audio, **kwargs):
            selected.append(kwargs["provider_name"])
            return SpeechTextResult(transcript="공통 STT 응답", words=[])

        monkeypatch.setattr(speech2text, "transcribe_wav_bytes", fake_transcribe)
        result = await submit_answer(
            session_id=record.session_id,
            token=token,
            index=0,
            request_id=uuid4(),
            audio=wav(),
            store=store,
        )
        assert result["saved"] is True
        assert selected == ["azure"]
        assert record.qa_answers[0]["answer_duration_s"] > 0

    asyncio.run(run())


def test_report_uses_and_persists_answers():
    from odi.EVC.report_schema import ReportFinishRequest, AIInsight
    from odi.EVC.report_service import finish_session_with_report
    from odi.EVC.tests.test_report_generation import segment
    async def run():
        store, record, token = await setup(1)
        record.report_segments = [segment(1, .5, 10)]
        record.step = 1
        async def stt(_): return "응답의 검증 근거"
        await submit_answer(session_id=record.session_id, token=token, index=0, request_id=uuid4(),
                            audio=wav(), store=store, transcriber=stt)
        class Insight:
            def generate(self, payload):
                assert payload["qa_history"][0]["answer"] == "응답의 검증 근거"
                return AIInsight(title="테스트", description="응답 근거 확인")
        result = await finish_session_with_report(session_id=record.session_id, token=token,
                    payload=ReportFinishRequest(request_id=uuid4()), provider=Insight(), store=store)
        assert result.report.qa_history[0].answer == "응답의 검증 근거"
        serialized = result.report.model_dump(mode="json")
        assert "qa_history" not in serialized
        assert serialized["qa_feedback"]["questions"][0]["answer"] == "응답의 검증 근거"
    asyncio.run(run())


def test_http_audio_answer_contract_and_authorization(monkeypatch):
    from fastapi import FastAPI
    from httpx import ASGITransport, AsyncClient
    from odi.EVC.router import router
    from odi.EVC import router as routes, speech2text
    from odi.EVC.schema import SpeechTextResult
    async def run():
        store, record, token = await setup(1)
        monkeypatch.setattr(routes, "session_store", store)
        original = routes.submit_answer
        async def submit(**kwargs):
            assert kwargs["limit_followup"] is True
            return await original(**kwargs, store=store)
        monkeypatch.setattr(routes, "submit_answer", submit)
        async def stt(_): return "질문에 대한 실제 인식 결과"
        async def tts(text, voice):
            assert text == "기존 질문 1?" and voice == "ko-KR-InJoonNeural"
            return wav()
        async def shared_stt(_audio, **_kwargs):
            return SpeechTextResult(transcript=await stt(_audio), words=[])
        monkeypatch.setattr(speech2text, "transcribe_wav_bytes", shared_stt)
        monkeypatch.setattr(routes, "synthesize", tts)
        app = FastAPI()
        app.include_router(router)
        base = f"/xreal_rehear/evc/sessions/{record.session_id}/questions/0"
        headers = {"X-EVC-Session-Token": token, "X-Request-Id": str(uuid4()),
                   "X-Speech-Voice": "ko-KR-InJoonNeural", "X-Audience-Id": "audience_01",
                   "X-QA-Followup-Limit": "1"}
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            assert (await client.post(base + "/speech")).status_code == 401
            speech = await client.post(base + "/speech", headers=headers)
            assert speech.status_code == 200 and speech.content.startswith(b"RIFF")
            assert (await client.post(base + "/answer", headers=headers, content=b"invalid")).status_code == 422
            answer = await client.post(base + "/answer", headers=headers, content=wav())
            assert answer.status_code == 200, answer.text
            assert answer.json()["saved"] and answer.json()["next_question"] is None
            assert answer.json()["request_id"] == headers["X-Request-Id"]
            assert (await client.post(base + "/speech", headers=headers)).status_code == 409
    asyncio.run(run())
