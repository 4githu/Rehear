import asyncio
from types import SimpleNamespace
from uuid import uuid4

import fitz

from odi.EVC.inputs import extract_slides
from odi.EVC.pipeline import create_pipeline_session
from odi.EVC.question_service import generate_session_questions
from odi.EVC.schema import GeneratedQuestion, GeneratedQuestionSet, SmartStartOptions, TranscriptSegment
from odi.EVC.session_store import SessionStore


def test_pdf_and_original_speech_are_available_to_question_generation(tmp_path):
    file = tmp_path / "context-only-test.pdf"
    with fitz.open() as pdf:
        page = pdf.new_page()
        page.insert_text((72, 72), "Minority opinions and creative thinking")
        pdf.new_page()
        pdf.save(file)
    slides = extract_slides(file)
    assert "Minority opinions" in slides[0].text
    assert slides[1].text == ""

    class Provider:
        def generate(self, payload):
            self.payload = payload
            return GeneratedQuestionSet(questions=[GeneratedQuestion(
                id="q1", order=1, question="소수 의견을 존중하면 어떤 변화가 기대되나요?",
                intent="기대 효과의 근거 확인", source_steps=[1],
            )])

    async def scenario():
        store = SessionStore()
        started = await create_pipeline_session(
            SmartStartOptions(presentation_title="컨텍스트 테스트"), slides=slides, store=store,
        )
        record = await store.get_authorized_session(started.session_id, started.session_token)
        raw = "소수 의견을 존중하 음 창의적 사고가 중요하다고 생각합니다."
        record.transcript_segments.append(TranscriptSegment(
            step=1, slide_index=0, client_time_s=20, text=raw, word_count=10,
        ))
        record.report_segments.append(SimpleNamespace(
            step=1, evaluation=SimpleNamespace(segment_note="소수 의견과 창의적 사고의 관련성"),
            speech_metrics=SimpleNamespace(avg_confidence=.85),
        ))
        provider = Provider()
        result = await generate_session_questions(
            session_id=started.session_id, token=started.session_token, request_id=uuid4(),
            question_count=1, provider=provider, store=store, min_transcript_chars=1,
        )
        assert provider.payload["transcript_segments"][0]["text"] == raw
        assert provider.payload["segment_context"] == [
            {"step":1, "note":"소수 의견과 창의적 사고의 관련성","avg_confidence":.85},
        ]
        assert provider.payload["slides_outline"][0]["text"] == slides[0].text
        assert provider.payload["slides_outline"][1]["text"] == ""
        assert result.questions[0].source_evidence[0].quote == raw

    asyncio.run(scenario())


def test_long_context_retains_early_final_and_referenced_source_steps():
    from odi.EVC.question_context import bounded_question_context
    segments = [{"step": n, "text": "가" * 10000, "slide_index": 0} for n in range(1, 18)]
    result = bounded_question_context({
        "transcript_segments": segments, "qa_history": [{"question":"후속 질문", "source_steps":[13]}],
        "segment_context": [{"step": n, "note": "메모", "avg_confidence":0.8} for n in range(1,18)],
    })
    selected = {item["step"] for item in result["transcript_segments"]}
    assert {1, 13, 17} <= selected
    assert sum(len(item["text"]) for item in result["transcript_segments"]) <= 80000
    assert {item["step"] for item in result["segment_context"]} == selected
    assert all(item["text"] == segments[item["step"]-1]["text"] for item in result["transcript_segments"])
