import asyncio
import importlib
import threading
import time
from types import SimpleNamespace
from uuid import uuid4

import pytest

from odi.EVC.pipeline import create_pipeline_session
from odi.EVC.question_generation import (
    OpenAIQuestionGenerationProvider, QuestionGenerationProviderError, generate_questions,
)
from odi.EVC.question_service import generate_session_questions, list_session_questions, QuestionGenerationInProgressError
from odi.EVC.schema import GeneratedQuestion, GeneratedQuestionSet, SmartStartOptions, TranscriptSegment
from odi.EVC.session_store import SessionStore


PAYLOAD = {"question_count": 1, "transcript_segments": [{"step": 1, "text": "지역 사회와 기업의 협력이 필요합니다."}]}


class Fault(RuntimeError):
    def __init__(self, status, code=None):
        self.status_code = status
        self.code = code


@pytest.mark.parametrize(("status", "code", "reason", "retryable", "calls"), [
    (401, None, "provider_auth", False, 1),
    (403, None, "provider_auth", False, 1),
    (429, "insufficient_quota", "provider_quota", False, 1),
    (400, None, "provider_configuration", False, 1),
    (404, None, "provider_configuration", False, 1),
    (429, None, "provider_rate_limited", True, 2),
    (503, None, "provider_unavailable", True, 2),
])
def test_supply_error_retry_classification(status, code, reason, retryable, calls):
    # The retry budget should measure the injected provider, not the cold SDK import.
    importlib.import_module("openai")
    received = []
    def parse(**kwargs):
        received.append(kwargs)
        raise Fault(status, code)
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    with pytest.raises(QuestionGenerationProviderError) as caught:
        asyncio.run(generate_questions(PAYLOAD, provider=OpenAIQuestionGenerationProvider("synthetic", client=client), timeout_s=2, retries=1))
    assert (caught.value.reason, caught.value.retryable, len(received)) == (reason, retryable, calls)


def test_question_deadline_does_not_wait_for_late_thread():
    class Provider:
        def generate(self, payload):
            time.sleep(.25)
            return result()
    started=time.monotonic()
    with pytest.raises(QuestionGenerationProviderError) as caught:
        asyncio.run(generate_questions(PAYLOAD, provider=Provider(), timeout_s=.07, retries=0))
    assert caught.value.reason == "provider_timeout"
    assert time.monotonic()-started < .2


def result():
    return GeneratedQuestionSet(questions=[GeneratedQuestion(
        id="q1",order=1,question="지역사회와 기업의 협력이 필요한 근거는 무엇인가요?",intent="근거",source_steps=[1],
    )])


def test_response_loss_reuses_generation_and_explicit_retry_changes_id():
    class Provider:
        def __init__(self, loop):
            self.calls = 0
            self.loop = loop
            self.started = asyncio.Event()
            self.release = threading.Event()

        def generate(self, payload):
            self.calls += 1
            self.loop.call_soon_threadsafe(self.started.set)
            if not self.release.wait(timeout=5):
                raise TimeoutError("Test did not release the question provider")
            return result()
    async def scenario():
        store=SessionStore()
        started=await create_pipeline_session(SmartStartOptions(presentation_title="재시도"),store=store)
        record=await store.get_authorized_session(started.session_id,started.session_token)
        record.transcript_segments=[TranscriptSegment(step=1,client_time_s=2,slide_index=0,text=PAYLOAD["transcript_segments"][0]["text"],word_count=5)]
        request_id=uuid4()
        provider=Provider(asyncio.get_running_loop())
        args=dict(session_id=started.session_id,token=started.session_token,request_id=request_id,question_count=1,
                  store=store,provider=provider,min_transcript_chars=1)
        task=asyncio.create_task(generate_session_questions(**args))
        try:
            await asyncio.wait_for(provider.started.wait(), timeout=5)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await task
            with pytest.raises(QuestionGenerationInProgressError):
                await generate_session_questions(**args)
        finally:
            provider.release.set()

        async with asyncio.timeout(5):
            while True:
                try:
                    response = await generate_session_questions(**args)
                    break
                except QuestionGenerationInProgressError:
                    await asyncio.sleep(.01)
        assert response.status=="ready"
        assert provider.calls==1
        assert (await list_session_questions(session_id=started.session_id,token=started.session_token,store=store)).questions==response.questions
    asyncio.run(scenario())


def test_terminal_provider_failure_is_cached_until_new_request():
    class Provider:
        calls=0
        def generate(self,payload):
            self.calls+=1
            if self.calls==1:
                raise QuestionGenerationProviderError("auth",reason="provider_auth",retryable=False)
            return result()
    async def scenario():
        store=SessionStore()
        started=await create_pipeline_session(SmartStartOptions(presentation_title="재시도"),store=store)
        record=await store.get_authorized_session(started.session_id,started.session_token)
        record.transcript_segments=[TranscriptSegment(step=1,client_time_s=2,slide_index=0,text=PAYLOAD["transcript_segments"][0]["text"],word_count=5)]
        provider=Provider()
        args=dict(session_id=started.session_id,token=started.session_token,request_id=uuid4(),question_count=1,
                  store=store,provider=provider,min_transcript_chars=1)
        failed=await generate_session_questions(**args)
        assert (failed.status,failed.reason,failed.retryable,failed.questions)==("unavailable","provider_auth",False,[])
        assert await generate_session_questions(**args)==failed
        assert provider.calls==1
        args["request_id"]=uuid4()
        assert (await generate_session_questions(**args)).status=="ready"
        assert provider.calls==2
    asyncio.run(scenario())


def test_interrupted_generation_snapshot_restores_terminal_state(monkeypatch, tmp_path):
    from odi.EVC.tests.test_report_integrity import bind_db
    from odi.EVC.tests.test_answer_service import setup
    from odi.EVC.qa_persistence import persist_qa_state, restore_qa_state
    async def scenario():
        template, pin = bind_db(monkeypatch, tmp_path / "generation-restart.db")
        store, record, token = await setup(2)
        record.owner_user_id, record.template_id, record.pre_session_pin = "owner", template, pin
        record.generated_questions = []
        record.question_generation_status = "generating"
        record.question_requested_count = 2
        record.question_generation_request_id = uuid4()
        persist_qa_state(record)
        record.question_generation_status = "not_started"
        assert restore_qa_state(record)
        assert record.question_generation_status == "failed"
        assert record.question_generation_error == "question_generation_interrupted"
        assert record.question_generation_retryable
        response = await list_session_questions(session_id=record.session_id, token=token, store=store)
        assert response.status == "unavailable"
        assert response.requested_count == 2
    asyncio.run(scenario())


def test_generation_storage_failure_reuses_validated_result(monkeypatch):
    from odi.EVC import question_service
    original=question_service.persist_qa_state
    failed=False
    def persist(record, **kwargs):
        nonlocal failed
        if "questions" in kwargs and not failed:
            failed=True
            raise OSError("synthetic disk error")
        return original(record, **kwargs)
    monkeypatch.setattr(question_service,"persist_qa_state",persist)
    class Provider:
        calls=0
        def generate(self,payload):
            self.calls+=1
            return result()
    async def scenario():
        store=SessionStore()
        started=await create_pipeline_session(SmartStartOptions(presentation_title="저장 복구"),store=store)
        record=await store.get_authorized_session(started.session_id,started.session_token)
        record.transcript_segments=[TranscriptSegment(step=1,client_time_s=2,slide_index=0,text=PAYLOAD["transcript_segments"][0]["text"],word_count=5)]
        provider=Provider()
        args=dict(session_id=started.session_id,token=started.session_token,request_id=uuid4(),question_count=1,
                  store=store,provider=provider,min_transcript_chars=1)
        with pytest.raises(OSError):
            await generate_session_questions(**args)
        assert (await generate_session_questions(**args)).status=="ready"
        assert provider.calls==1
    asyncio.run(scenario())


@pytest.mark.parametrize("mode,expected,answered",[
    ("partial","partial",1),("unavailable","unavailable",0),
    ("not_requested","not_requested",0),("adaptive","ended_early",1),
])
def test_report_retains_presentation_and_actual_qa_completion(monkeypatch,mode,expected,answered):
    from odi.EVC.tests.test_answer_service import setup, wav
    from odi.EVC.tests.test_report_generation import segment
    from odi.EVC.answer_service import submit_answer
    from odi.EVC.report_service import finish_session_with_report
    from odi.EVC.report_schema import ReportFinishRequest, AIInsight
    monkeypatch.setenv("EVC_REPORT_POLICY_MODE","legacy")
    class Insight:
        def generate(self,payload):
            return AIInsight(title="발표 분석",description="실제 발표 평가 보존")
    class Provider:
        def generate(self,payload):
            if payload.get("mode")=="adaptive_next_question":
                return GeneratedQuestionSet(questions=[])
            if mode=="unavailable":
                raise QuestionGenerationProviderError("auth",reason="provider_auth",retryable=False)
            if mode=="partial":
                return GeneratedQuestionSet(questions=result().questions,failure_reason="question_validation_failed",retryable=True)
            return GeneratedQuestionSet(questions=result().questions+[GeneratedQuestion(
                id="q2",order=2,question="기업의 참여 조건은 무엇인가요?",intent="조건",source_steps=[1])])
    async def scenario():
        store,record,token=await setup(0)
        record.question_generation_status="not_started"
        record.report_segments=[segment(1,.5,10)]
        record.step=1
        provider=Provider()
        if mode!="not_requested":
            response=await generate_session_questions(session_id=record.session_id,token=token,request_id=uuid4(),question_count=2,
                store=store,provider=provider,min_transcript_chars=1)
            if mode=="partial":
                assert response.status=="partial" and response.requested_count==2 and len(response.questions)==1
            elif mode=="unavailable":
                assert response.status=="unavailable" and not response.questions
            if answered:
                async def stt(_):return "실제 발표 응답입니다."
                await submit_answer(session_id=record.session_id,token=token,index=0,request_id=uuid4(),audio=wav(),store=store,provider=provider,transcriber=stt,limit_followup=True,next_audience_id="audience_02" if mode=="adaptive" else "")
        report=await finish_session_with_report(session_id=record.session_id,token=token,
            payload=ReportFinishRequest(request_id=uuid4(),qa_end_reason="not_requested" if mode=="not_requested" else None,qa_requested_count=0 if mode=="not_requested" else 2),
            provider=Insight(),store=store)
        assert report.status=="ready"
        assert report.report.qa_completion.status==expected
        assert report.report.qa_completion.answered_count==answered
        assert len(report.report.qa_history)==answered
        assert report.report.score is not None
    asyncio.run(scenario())
