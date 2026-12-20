import asyncio
import re
from uuid import uuid4

from odi.EVC.pipeline import create_pipeline_session
from odi.EVC.presentation_language import language_tag
from odi.EVC.report_schema import ReportFinishRequest, ReportFeedback
from odi.EVC.report_service import finish_session_with_report
from odi.EVC.schema import SmartStartOptions
from odi.EVC.session_store import SessionStore
from odi.EVC.tests.test_report_generation import segment
from odi.coaching.service import delivery_score


def test_english_report_without_provider(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    async def scenario():
        store = SessionStore()
        start = await create_pipeline_session(
            SmartStartOptions(presentation_title="Recommendations", seed=11),
            store=store, presentation_language="영어",
        )
        record = await store.get_authorized_session(start.session_id, start.session_token)
        assert record.presentation_language == "en-US"
        for n, score in enumerate([0.8, -0.2], 1):
            part = segment(n, score, n * 6.0)
            part.transcript = "Consider the top three results."
            record.report_segments.append(part)
        record.step = len(record.report_segments)
        record.qa_answers[0] = dict(question="Why three?", transcript="For comparison.", response=True)
        request = ReportFinishRequest(request_id=uuid4(), planned_seconds=60)
        async def finish():
            return await finish_session_with_report(
                session_id=start.session_id, token=start.session_token, payload=request, store=store
            )
        result = await finish()
        assert result == await finish()
        report = ReportFeedback.model_validate_json(result.report.model_dump_json())
        assert len(report.detail_analysis.content_metrics + report.detail_analysis.delivery_metrics) == 10
        assert report.qa_feedback.questions[0].answer == "For comparison."
        assert not re.search("[가-힣]", report.model_dump_json())
    asyncio.run(scenario())


def test_session_language_and_practice():
    assert language_tag("en_US") == language_tag("English") == "en-US"
    assert language_tag("한국어") == "ko-KR"
    assert language_tag(None) is None
    for metric in ("speech_rate", "filler_words", "time_management"):
        result = delivery_score(metric, "Um, look here.", 10, 30, True)
        assert not re.search("[가-힣]", result.feedback)
        if metric == "filler_words":
            assert "detected: 1" in result.feedback
