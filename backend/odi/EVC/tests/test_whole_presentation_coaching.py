import asyncio
import json
from uuid import uuid4

from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
import pytest

from odi.EVC.report_v2 import report_service
from odi.EVC.report_v2.coaching import CoachingDraft, OpenAICoachingProvider, generate_coaching
from odi.EVC.report_v2.report_schema import AIInsight, QuestionAnswerEvidence, ReportFinishRequest
from odi.EVC.router import router
from odi.EVC.schema import SmartStartOptions
from odi.EVC.session_store import session_store
from odi.EVC.tests.test_report_generation import segment


def _draft(*, quote="마지막 결론이 분명합니다.", gap=False):
    return CoachingDraft.model_validate({"criteria": [
        {"criterion": "structure", "score": None if gap else 4, "reason": "결론 확인",
         "next_practice": "첫 문장에 발표 목표를 넣는다.",
         "citations": [] if gap else [{"evidence_id": "segment-2:transcript", "quote": quote}]},
        {"criterion": "claim_support", "score": 3, "reason": "주장과 근거 연결",
         "next_practice": "비교 기준을 한 문장으로 말한다.",
         "citations": [{"evidence_id": "segment-1:transcript", "quote": "핵심 주장"}]},
        {"criterion": "delivery", "score": 3, "reason": "관측된 속도",
         "next_practice": "결론 앞에서 한 박자 쉰다.",
         "citations": [{"evidence_id": "segment-1:metrics", "quote": None}]},
        {"criterion": "questions_and_answers", "score": None, "reason": "답변 자료 없음",
         "next_practice": "근거를 한 문장으로 답해 본다.", "citations": []},
    ]})


def _segments():
    first, last = segment(1, .8, 5), segment(2, -.2, 12)
    last.transcript = "마지막 결론이 분명합니다."
    return [first, last]


def test_opt_in_report_uses_whole_transcript_and_is_restored_without_rebilling(monkeypatch):
    calls = []
    entered, resume = asyncio.Event(), asyncio.Event()

    async def assess(_, payload):
        calls.append(json.loads(payload))
        entered.set()
        await resume.wait()
        return _draft()

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(OpenAICoachingProvider, "assess", assess)

    async def run():
        opts = SmartStartOptions(presentation_title="합성 발표")
        old, old_token = await session_store.create_session(opts)
        new, new_token = await session_store.create_session(opts)
        old.report_segments, new.report_segments = _segments(), _segments()
        old.step, new.step = old.report_segments[-1].step, new.report_segments[-1].step
        app = FastAPI()
        app.include_router(router)
        try:
            async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
                async def finish(record, token, **fields):
                    return await http.post(f"/xreal_rehear/evc/sessions/{record.session_id}/finish",
                        headers={"X-EVC-Session-Token": token}, json={"request_id": str(uuid4()), **fields})

                legacy = await finish(old, old_token)
                report_url = f"/xreal_rehear/evc/sessions/{new.session_id}/report"
                auth = {"X-EVC-Session-Token": new_token}
                finishing = asyncio.create_task(finish(new, new_token, coaching_rubric=True))
                try:
                    await asyncio.wait_for(entered.wait(), timeout=2)
                    waiting = await http.get(report_url, headers=auth)
                    assert waiting.status_code == 200 and waiting.json()["status"] == "generating"
                    assert waiting.json()["report"] is None
                    duplicate = await finish(new, new_token, coaching_rubric=True)
                    assert duplicate.status_code == 409
                    assert duplicate.json()["detail"]["code"] == "report_generating"
                finally:
                    resume.set()
                    coached = await finishing
                assert legacy.status_code == coached.status_code == 200
                assert "coaching" not in legacy.json()["report"]
                rubric = coached.json()["report"]["coaching"]
                assert rubric["status"] == "ready"
                assert rubric["criteria"][0]["citations"][0]["client_time_s"] == 12
                assert rubric["criteria"][3]["score"] is None
                assert legacy.json()["report"]["score"] == coached.json()["report"]["score"]
                assert len(calls) == 1
                assert [e["payload"]["text"] for e in calls[0]["evidence"] if e["kind"] == "transcript"] == [
                    item.transcript for item in new.report_segments
                ]
                assert "vocal_delivery_score" not in str(calls[0])
                assert "evc_state" not in str(calls[0])
                read = await http.get(report_url, headers=auth)
                assert read.json()["status"] == "ready"
                assert read.json()["report"]["coaching"] == rubric
                retried = await finish(new, new_token, coaching_rubric=True)
                assert retried.json()["report"]["coaching"] == rubric and len(calls) == 1
        finally:
            await session_store.delete_session(old.session_id, old_token)
            await session_store.delete_session(new.session_id, new_token)

    asyncio.run(run())


@pytest.mark.parametrize("during_final_write", [False, True])
def test_coaching_and_narrative_overlap_and_cancelled_report_can_retry(monkeypatch, during_final_write):
    insight_started, coaching_started, complete = asyncio.Event(), asyncio.Event(), asyncio.Event()
    aggregation_finished = asyncio.Event()
    aggregate = report_service.aggregate_report

    async def insight(*args, **kwargs):
        insight_started.set()
        await complete.wait()
        return AIInsight(title="합성 제목", description="합성 결과")

    async def assess(_, payload):
        coaching_started.set()
        await complete.wait()
        return _draft()

    def observe_aggregation(**kwargs):
        result = aggregate(**kwargs)
        aggregation_finished.set()
        return result

    monkeypatch.setenv("OPENAI_API_KEY", "test")
    monkeypatch.setattr(report_service, "generate_report_insight", insight)
    monkeypatch.setattr(OpenAICoachingProvider, "assess", assess)
    monkeypatch.setattr(report_service, "aggregate_report", observe_aggregation)

    async def run():
        record, token = await session_store.create_session(SmartStartOptions(presentation_title="합성 발표"))
        record.report_segments = _segments()
        record.step = record.report_segments[-1].step
        fields = dict(session_id=record.session_id, token=token,
                      payload=ReportFinishRequest(request_id=uuid4(), coaching_rubric=True))
        try:
            finish = asyncio.create_task(report_service.finish_session_with_report(**fields))
            try:
                async with asyncio.timeout(2):
                    await insight_started.wait()
                    await coaching_started.wait()
                    if during_final_write:
                        async with session_store.locked_session(record.session_id, token):
                            complete.set()
                            await aggregation_finished.wait()
                            finish.cancel()
            finally:
                if not finish.cancelling():
                    finish.cancel()
                with pytest.raises(asyncio.CancelledError):
                    await finish
            assert record.report_generation_status == "failed"
            assert record.report_feedback is None
            complete.set()
            result = await report_service.finish_session_with_report(**fields)
            assert result.report.coaching.status == "ready"
        finally:
            await session_store.delete_session(record.session_id, token)

    asyncio.run(run())


def test_gap_requires_abstention_and_false_quotes_cannot_be_published():
    class Provider:
        async def assess(self, _):
            return self.output

    async def run():
        p = Provider()
        p.output = _draft()
        options = {"source_version": "seal-123", "missing_ranges": ({"first_seq": 2, "last_seq": 3},), "provider": p}
        wrong = await generate_coaching(_segments(), [], [], **options)
        assert wrong.status == "unavailable" and "audio_stream_gap" in wrong.missing_inputs
        p.output = _draft(gap=True)
        with_gap = await generate_coaching(_segments(), [], [], **options)
        assert with_gap.status == "ready" and with_gap.criteria[0].score is None
        assert with_gap.source_version == "seal-123"
        p.output = _draft(quote="근거에 없는 문장")
        invented = await generate_coaching(_segments(), [], [], source_version="complete", provider=p)
        assert invented.status == "unavailable" and invented.criteria == ()

    asyncio.run(run())


def test_qa_citations_quote_the_answer_and_never_a_question_only_excerpt():
    history = [QuestionAnswerEvidence(question_index=0, question="표본 규모가 얼마입니까?", answer="백 명입니다.")]

    class Provider:
        async def assess(self, _):
            draft = _draft().model_dump()
            draft["criteria"][3].update(score=3, citations=[{"evidence_id": "qa-1:qa", "quote": self.quote}])
            return CoachingDraft.model_validate(draft)

    async def run():
        provider = Provider()
        provider.quote = "표본 규모가 얼마입니까?"
        refused = await generate_coaching(_segments(), [], history, source_version="complete", provider=provider)
        assert refused.status == "unavailable" and refused.criteria == ()
        provider.quote = "백 명입니다."
        accepted = await generate_coaching(_segments(), [], history, source_version="complete", provider=provider)
        assert accepted.status == "ready"
        assert accepted.criteria[3].citations[0].quote == "백 명입니다."
        provider.quote = None
        resolved = await generate_coaching(_segments(), [], history, source_version="complete", provider=provider)
        assert resolved.status == "ready"
        assert resolved.criteria[3].citations[0].quote == "백 명입니다."

    asyncio.run(run())
