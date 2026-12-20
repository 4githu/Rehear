import asyncio
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from odi.EVC.pipeline import create_pipeline_session
from odi.EVC.question_generation import (
    OpenAIQuestionGenerationProvider,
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


def test_repeated_question_guard_preserves_distinct_requests():
    from odi.EVC.question_generation import is_repeated_question
    previous = '소수 의견을 존중하는 교육을 실제로 어떻게 실천할 수 있을까요?'
    assert is_repeated_question('소수 의견을 존중하는 교육을 학교에서 구체적으로 어떻게 실천할 수 있을까요?', [previous])
    assert is_repeated_question('소수 의견 존중 교육을 실천하기 위한 구체적인 교육활동이나 프로그램에는 어떤 것들이 있나요?', [previous])
    assert not is_repeated_question('소수 의견을 존중하는 교육을 왜 실천해야 할까요?', [previous])
    assert not is_repeated_question('소수 의견을 존중하는 교육의 한계는 무엇인가요?', [previous])
    assert not is_repeated_question('소수 의견을 존중하는 교육을 실천하기 위한 예산은 얼마인가요?', [previous])
    limitations = '선생님의 갈등 중재가 항상 효과적일 수 없는 한계는 무엇인가요?'
    assert is_repeated_question('선생님의 갈등 중재가 항상 효과적일 수 없는 구체적인 한계에는 어떤 것들이 있나요?', [limitations])
    difficult = '선생님의 갈등 중재가 효과를 내기 어려운 구체적인 상황이나 조건에는 어떤 것들이 있을까요?'
    assert is_repeated_question(difficult, [limitations])
    assert is_repeated_question('선생님의 갈등 중재가 실제로 어려워질 수 있는 구체적인 상황이나 조건에는 어떤 것들이 있을까요?', [difficult])
    assert is_repeated_question('선생님의 갈등 중재가 특히 어려워질 수 있는 구체적인 환경이나 조건에는 어떤 것이 있을까요?', [difficult])
    assert not is_repeated_question('선생님의 갈등 중재가 항상 효과적일 수 없는 한계는 어떻게 개선할 수 있나요?', [limitations])
    assert not is_repeated_question('선생님의 갈등 중재가 학생들에게 미치는 긍정적인 효과는 무엇인가요?', [limitations])
    assert not is_repeated_question('2027년에 계획된 프로그램의 비용은 얼마인가요?', ['2028년에 계획된 프로그램의 비용은 얼마인가요?'])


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


def supported_questions(drafts):
    return {"decisions": [
        {"order": draft["order"], "asserted_premises": [], "unsupported_assertion": None,
         "current_practice": {"assumed_activity": None, "evidence": None},
         "source_steps": draft["source_steps"], "anchor_step": None, "inquiry": None} for draft in drafts
    ]}


@pytest.mark.parametrize("invalid_steps", [[], [99], [8, 99]])
@pytest.mark.parametrize("correct_on_retry", [True, False])
def test_openai_question_retries_unusable_references(invalid_steps, correct_on_retry) -> None:
    text = "소수 의견을 존중하고 포용하는 교육은 음 문제 해결 능력을 키우는 데 많은 도움이 됩니다."
    question = "소수 의견을 존중하는 교육이 문제 해결 능력에 도움이 된다고 판단한 근거는 무엇인가요?"
    intent = "문제 해결 능력에 도움이 된다는 판단의 근거 확인"
    calls = 0

    def parse(*, response_format, messages, **_kwargs):
        nonlocal calls
        payload = json.loads(messages[-1]["content"])
        if "draft_questions" in payload:
            parsed = response_format.model_validate(supported_questions(payload["draft_questions"]))
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))])
        calls += 1
        source_steps = [8] if correct_on_retry and calls == 2 else invalid_steps
        parsed = response_format.model_validate({"questions": [{
            "question": question,
            "intent": intent,
            "source_steps": source_steps,
        }]})
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    provider = OpenAIQuestionGenerationProvider("test-key", client=client)
    payload = {"question_count": 1, "transcript_segments": [{"step": 8, "text": text}]}

    async def scenario():
        if correct_on_retry:
            result = await generate_questions(payload, provider=provider, retries=1)
            assert result.questions[0].model_dump() == {
                "id": "q1", "order": 1, "question": question,
                "intent": intent, "source_steps": [8], "source_evidence": [{"step": 8, "quote": text}],
            }
        else:
            with pytest.raises(QuestionGenerationProviderError):
                await generate_questions(payload, provider=provider, retries=1)
        assert calls == 2

    asyncio.run(scenario())


def test_openai_initial_question_count_is_independent_of_adaptive_instructions() -> None:
    text = "새 방식은 훨씬 많은 동시 접속을 처리할 수 있다고 판단했습니다."

    def parse(*, response_format, messages, **_kwargs):
        payload = json.loads(messages[-1]["content"])
        if "draft_questions" in payload:
            parsed = response_format.model_validate(supported_questions(payload["draft_questions"]))
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))])
        prompt = messages[0]["content"]
        assert "question_count distinct questions" in prompt
        assert "planned_question" not in prompt
        parsed = response_format.model_validate({"questions": [
            {"question": f"발표에 관한 {index}번 질문은 무엇인가요?", "intent": f"질문 {index}",
             "source_steps": [1]}
            for index in range(1, 4)
        ]})
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    provider = OpenAIQuestionGenerationProvider("test-key", client=client)
    payload = {"question_count": 3, "transcript_segments": [{"step": 1, "text": text}]}
    result = asyncio.run(generate_questions(payload, provider=provider, retries=0))
    assert [item.order for item in result.questions] == [1, 2, 3]


def test_openai_grounding_review_repairs_only_the_question_with_an_unsupported_premise():
    transcript = [
        {"step": 4, "text": "선생님께서 갈등을 해결하는 데 도움을 주셨습니다."},
        {"step": 22, "text": "지금 교육 현장은 격동의 시기를 보내고 있다고 생각합니다."},
    ]
    questions = [
        {"question": "현재 교사들의 중재가 부족한 이유는 무엇인가요?", "intent": "이유 확인", "source_steps": [22]},
        {"question": "선생님께서 갈등을 중재한 방식은 무엇인가요?", "intent": "중재 방식 확인", "source_steps": [4]},
    ]
    def parse(*, response_format, messages, **_kwargs):
        payload = json.loads(messages[-1]["content"])
        if "repair_requests" in payload:
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=response_format.model_validate({"questions": []})))])
        if "draft_questions" in payload:
            assert [draft["question"] for draft in payload["draft_questions"]] == [q["question"] for q in questions]
            assert payload["transcript_segments"] == transcript
            data = supported_questions(payload["draft_questions"])
            data["decisions"][0].update(
                asserted_premises=["현재 교사들의 중재가 부족하다"],
                unsupported_assertion="현재 교사들의 중재가 부족한",
                source_steps=[4, 22],
                anchor_step=22,
                inquiry="example",
            )
        else:
            data = {"questions": questions}
        parsed = response_format.model_validate(data)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    provider = OpenAIQuestionGenerationProvider("test-key", client=client)
    payload = {"question_count": 2, "transcript_segments": transcript}
    result = asyncio.run(generate_questions(payload, provider=provider, retries=0))
    assert result.failure_reason == "question_validation_failed"
    assert len(result.questions) == 1
    second = result.questions[0]
    assert (second.order, second.question, second.source_steps) == (1, questions[1]["question"], [4])
    assert second.source_evidence[0].quote == transcript[0]["text"]


@pytest.mark.parametrize("proof", ["missing", "wrong_step", "past_teacher", "wrong_recipients", "verified", "hypothetical"])
def test_openai_current_practice_requires_transcript_support(proof):
    past = "그때 선생님께 갈등을 중재하는 방법을 배웠습니다."
    current = "지금 제 수업에서 이 중재 방법을 학생들에게 적용하고 있습니다."
    if proof == "wrong_recipients":
        current = "지금 교사 연수에서 동료 교사들에게 이 중재 방법을 적용하고 있습니다."
    transcript = [{"step": 3, "text": "어린 시절 친구와 갈등이 생기곤 했습니다."},
                  {"step": 4, "text": past}]
    if proof in {"wrong_step", "wrong_recipients", "verified"}:
        transcript.append({"step": 9, "text": current})
    assume = proof != "hypothetical"
    question = (
        "학생들에게 그 중재 방법을 어떻게 적용하고 계신가요?"
        if assume else "그 중재 방법을 오늘날 학교에 적용한다면 어떤 조건이 필요할까요?"
    )
    evidence = {
        "wrong_step": {"step": 4, "quote": current},
        "past_teacher": {"step": 4, "quote": past},
        "wrong_recipients": {"step": 9, "quote": current},
        "verified": {"step": 9, "quote": current},
    }.get(proof)

    def parse(*, response_format, messages, **_kwargs):
        payload = json.loads(messages[-1]["content"])
        if "repair_requests" in payload:
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=response_format.model_validate({"questions": []})))])
        if "practice_checks" in payload:
            assert [item["excerpt"] for item in payload["practice_checks"]] == [evidence["quote"]]
            data = {"decisions": [{
                "order": 1, "actor": "other" if proof == "past_teacher" else "presenter",
                "time": "past" if proof == "past_teacher" else "current",
                "action_matches": proof != "past_teacher", "recipients_match": proof == "verified",
                "context_steps": [3, 999] if proof == "past_teacher" else [],
            }]}
        elif "draft_questions" in payload:
            data = supported_questions(payload["draft_questions"])
            data["decisions"][0]["current_practice"] = {
                "assumed_activity": "발표자가 현재 학생들에게 중재 방법을 적용한다" if assume else None,
                "evidence": evidence,
            }
        else:
            data = {"questions": [{"question": question, "intent": "적용 사례 확인", "source_steps": [4]}]}
        parsed = response_format.model_validate(data)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    provider = OpenAIQuestionGenerationProvider("test-key", client=client)
    payload = {"question_count": 1, "transcript_segments": transcript}
    result = asyncio.run(generate_questions(payload, provider=provider, retries=0))
    if proof in {"verified", "hypothetical"}:
        confirmed = result.questions[0]
        assert confirmed.question == question
        assert confirmed.source_steps == ([4, 9] if proof == "verified" else [4])
    else:
        assert not result.questions
        assert result.failure_reason == "question_validation_failed"


@pytest.mark.parametrize(
    ("answer_status", "plan_status", "draft_kind", "allow_end", "expected"),
    [
        ("unclear", "unanswered", None, True, "confirm"),
        ("unclear", "answered", None, True, "confirm"),
        ("partial", "unanswered", "new", True, "new"),
        ("partial", "unanswered", "unsupported", True, "repaired"),
        ("partial", "answered", "new", True, "new"),
        ("partial", "unanswered", "planned", True, "error"),
        ("sufficient", "unanswered", None, True, "planned"),
        ("unknown", "unanswered", None, True, "planned"),
        ("unknown", "unsuitable", "new", True, "new"),
        ("sufficient", "answered", "new", False, "new"),
        ("sufficient", "answered", "planned", False, "error"),
        ("sufficient", "answered", None, True, "finish"),
        ("sufficient", "answered_earlier", None, True, "finish"),
        ("sufficient", "answered_in_talk", None, True, "finish"),
        ("sufficient", "unproven", "new", True, "new"),
    ],
)
def test_openai_adaptive_action_is_consistent_with_answer_and_plan(
    answer_status, plan_status, draft_kind, allow_end, expected,
) -> None:
    planned = "어느 지역부터 확대할 계획인가요?"
    clarification = "말씀하신 비교 조건을 다시 설명해 주시겠어요?"
    plan_excerpt = "대전을 먼저 검토합니다."
    text = "다른 매장으로 예약 서비스를 확대하는 방안을 검토합니다."
    if plan_status == "answered_in_talk":
        text = f"{text} {plan_excerpt}"
    answer = {
        "unclear": "어… [전사 불명확]",
        "partial": "같은 매장을 비교했습니다.",
        "unknown": "시간대를 확인하지 못했습니다.",
        "sufficient": "두 기간에 같은 시간대를 사용했습니다.",
    }[answer_status]
    spoken = f"{answer} {plan_excerpt}" if plan_status == "answered" else answer
    history = [{"question": "어떤 조건에서 비교하셨나요?", "source_steps": [1], "answer": spoken}]
    if plan_status == "answered_earlier":
        history.insert(0, {"question": "어떤 계획을 세우셨나요?", "source_steps": [1], "answer": plan_excerpt})

    def parse(*, response_format, messages, **_kwargs):
        request = json.loads(messages[-1]["content"])
        if "repair_requests" in request:
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=response_format.model_validate({"questions": []})))])
        if "draft_questions" in request:
            data = supported_questions(request["draft_questions"])
            if draft_kind == "unsupported":
                data["decisions"][0].update(unsupported_assertion="unsupported", anchor_step=1,
                    inquiry="validation")
        elif "followup_focus" in request and "draft_questions" not in request:
            assert draft_kind is not None
            data = {"question": clarification if draft_kind in {"new", "unsupported"} else planned,
                    "intent": "확인", "source_steps": [1]}
        else:
            data = {
                "current": {"requested_detail": "동일 시간대", "intelligible": answer_status != "unclear",
                            "answer_excerpt": answer if answer_status == "sufficient" else None,
                            "unavailable_excerpt": answer if answer_status == "unknown" else None,
                            "missing_detail": "같은 시간대 사용 여부" if answer_status in {"partial", "unknown"} else None},
                "planned": {"requested_detail": "우선 지역", "reusable": plan_status == "unanswered",
                            "answer_excerpt": plan_excerpt if plan_status.startswith("answered") else
                            ("제주부터 확대합니다." if plan_status == "unproven" else None)},
            }
        parsed = response_format.model_validate(data)
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=parsed))])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    provider = OpenAIQuestionGenerationProvider("test-key", client=client)
    payload = {
        "mode": "adaptive_next_question", "question_count": 1,
        "qa_history": history,
        "planned_question": {"id": "q2", "order": 2, "question": planned, "intent": "확대 계획", "source_steps": [1]},
        "transcript_segments": [{"step": 1, "text": text}],
    }
    payload["allow_end"] = allow_end
    if expected == "finish":
        result = asyncio.run(generate_questions(payload, provider=provider, retries=0))
        assert result.questions == []
        return
    expected_text = {"confirm": "방금 답변하신 내용을 다시 한번 말씀해 주시겠어요?",
                     "new": clarification, "planned": planned}
    if expected == "repaired":
        result = asyncio.run(generate_questions(payload, provider=provider, retries=0))
        assert not result.questions
        assert result.failure_reason == "question_validation_failed"
        return
    if expected in expected_text:
        result = asyncio.run(generate_questions(payload, provider=provider, retries=0))
        assert [item.question for item in result.questions] == [expected_text[expected]]
        assert result.questions[0].source_steps == [1]
    else:
        with pytest.raises(QuestionGenerationProviderError):
            asyncio.run(generate_questions(payload, provider=provider, retries=0))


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
        invalid_metadata.questions[0].source_steps = [2, 0, 2]
        invalid_metadata.questions[1].id = "question-two"
        invalid_metadata.questions[1].order = 1
        provider = Provider(invalid_metadata)

        repaired = await generate_questions(payload, provider=provider, retries=2)

        assert provider.calls == 1
        assert [question.id for question in repaired.questions] == ["q1", "q2", "q3"]
        assert [question.order for question in repaired.questions] == [1, 2, 3]
        assert repaired.questions[0].source_steps == [2]

    asyncio.run(scenario())


@pytest.mark.parametrize("unusable_steps", [[], [99]])
def test_question_without_usable_citations_is_retried(unusable_steps) -> None:
    async def scenario() -> None:
        payload = {
            "question_count": 3,
            "transcript_segments": [{"step": 1}, {"step": 2}],
        }
        invalid = question_set()
        invalid.questions[0].source_steps = unusable_steps
        valid = question_set()
        valid.questions[0].source_steps = [2]

        class RetryProvider(Provider):
            def generate(self, payload):
                super().generate(payload)
                return valid if self.calls > 1 else invalid

        provider = RetryProvider()
        result = await generate_questions(payload, provider=provider, retries=1)
        assert provider.calls == 2
        assert result.questions[0].source_steps == [2]

        provider = Provider(invalid)
        with pytest.raises(QuestionGenerationProviderError):
            await generate_questions(payload, provider=provider, retries=1)
        assert provider.calls == 2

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


@pytest.mark.parametrize(
    ("closing", "expected_step", "first_question"),
    [
        ("경청해 주셔서 감사합니다.", 1, "여러 그룹의 전달력 차이를 어떻게 측정했나요?"),
        ("마지막으로 발표 경험이 없는 참가자에게서 가장 큰 개선 효과가 나타났습니다.",
         2, "발표 경험이 없는 참가자의 개선 폭은 어떻게 측정했나요?"),
    ],
    ids=["earlier-substantive-evidence", "final-substantive-evidence"],
)
def test_question_api_accepts_support_from_across_the_transcript(
    monkeypatch, closing, expected_step, first_question,
) -> None:
    opening = "저희는 발표 연습이 전달력에 미치는 효과를 알아보기 위해 여러 그룹을 비교했습니다. " * 3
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
                    assert history["answer"] == answer and history["source_steps"] == [expected_step]
                    question = question_set(1).questions[0].model_copy(update={
                        "question": "발표 전후의 차이를 어떤 평가 기준으로 계산했나요?",
                        "source_steps": [expected_step],
                    })
                    return GeneratedQuestionSet(questions=[question])
                self.initial_calls += 1
                questions = question_set(2)
                questions.questions[0].source_steps = [expected_step]
                questions.questions[0].question = first_question
                return questions

        provider = Provider()

        async def transcribe_answer(*args, **kwargs):
            return SpeechTextResult(transcript=answer, words=[])

        monkeypatch.setattr("odi.EVC.question_generation.OpenAIQuestionGenerationProvider", lambda: provider)
        monkeypatch.setattr("odi.EVC.pipeline.transcribe_audio", transcribe)
        monkeypatch.setattr("odi.EVC.pipeline.default_segment_provider", lambda _: EvaluationProvider())
        monkeypatch.setattr("odi.EVC.speech2text.transcribe_wav_bytes", transcribe_answer)
        monkeypatch.setenv("AZURE_SPEECH_KEY", "test-key")
        monkeypatch.setenv("AZURE_SPEECH_REGION", "koreacentral")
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
            assert question["source_steps"] == [expected_step]
            assert question["question"] == first_question
            assert (await client.post(generate_path, headers=headers, json=request)).json() == result.json()
            assert provider.initial_calls == 1

            answer_headers = {**headers, "X-Request-Id": str(uuid4()), "X-Next-Audience-Id": "audience_02"}
            answer_path = f"{questions_path}/0/answer"
            recording = wav()
            saved = await client.post(answer_path, headers=answer_headers, content=recording)
            assert saved.status_code == 200, saved.text
            assert saved.json()["saved"]
            followup = saved.json()["next_question"]
            assert followup["order"] == 2 and followup["source_steps"] == [expected_step]
            assert "평가 기준" in followup["question"]
            assert (await client.post(answer_path, headers=answer_headers, content=recording)).json() == saved.json()
            assert (await client.get(questions_path, headers=headers)).json()["questions"] == [question, followup]
            assert provider.followup_calls == 1
        await session_store.delete_session(started.session_id, started.session_token)

    asyncio.run(scenario())


@pytest.mark.parametrize("supported_repair", [True, False])
def test_natural_question_repair_is_audited_before_use(supported_repair):
    original = "A speaker proposes a new service but has not measured its impact."
    unsupported = "Why has the new service already doubled sales?"
    improved = "How could you measure the effect of the new service?"
    audits = []
    def parse(*, response_format, messages, **kwargs):
        payload = json.loads(messages[-1]["content"])
        if "draft_questions" not in payload:
            data = {"questions": [{"question": unsupported, "intent": "evidence", "source_steps": [1]}]}
        else:
            audits.append(payload["draft_questions"][0]["question"])
            data = supported_questions(payload["draft_questions"])
            if len(audits) == 1:
                data["decisions"][0].update(unsupported_assertion="already doubled", anchor_step=1,
                    inquiry="validation", repair_question=improved)
            elif not supported_repair:
                data["decisions"][0].update(unsupported_assertion="unsupported", anchor_step=1,
                    inquiry="validation")
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=response_format.model_validate(data)))])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    provider = OpenAIQuestionGenerationProvider("test-key", client=client)
    result = asyncio.run(generate_questions({"question_count": 1, "transcript_segments": [{"step": 1, "text": original}]}, provider=provider, retries=0))
    assert audits == [unsupported, improved]
    if supported_repair:
        question = result.questions[0]
        assert question.question == improved
        assert question.source_evidence[0].quote == original
        assert question.source_steps == [1]
    else:
        assert not result.questions
        assert result.failure_reason == "question_validation_failed"


def test_stt_fragment_is_rewritten_using_the_complete_context():
    transcript = [{"step": 1, "text": "먼저 살펴보겠습니다. 소수 의견을 존중하면 창의성을 키울 수 있습니다."}]
    awkward = "‘먼저 살펴보겠습니다’에 대해 어떤 근거를 제시할 수 있을까요?"
    natural = "소수 의견을 존중하면 창의성을 키울 수 있다고 판단한 근거는 무엇인가요?"
    audits = []
    def parse(*, response_format, messages, **kwargs):
        payload = json.loads(messages[-1]["content"])
        if "draft_questions" in payload:
            question = payload["draft_questions"][0]["question"]
            audits.append(question)
            data = supported_questions(payload["draft_questions"])
            if question == awkward:
                data["decisions"][0].update(quality_issue="incomplete transcript quotation", repair_question=natural)
        else:
            data = {"questions": [{"question": awkward, "intent": "근거 확인", "source_steps": [1]}]}
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=response_format.model_validate(data)))])
    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))
    result = asyncio.run(generate_questions({"question_count": 1, "transcript_segments": transcript},
        provider=OpenAIQuestionGenerationProvider("test-key", client=client), retries=0))
    assert audits == [awkward, natural]
    assert result.questions[0].question == natural
    assert result.questions[0].source_evidence[0].quote == transcript[0]["text"]


def test_adaptive_question_does_not_reuse_legacy_quote_that_passed_old_contract():
    transcript = [{"step": 1, "text": "지역 경제 활성화와 사회복지 개선을 제안했습니다."}]
    old_question = "‘합리적 이것이 기반의 산업분야에’에 대해 어떤 근거를 제시할 수 있을까요?"
    fresh = "지역 경제 활성화를 위해 어떤 제도를 우선 추진할 계획인가요?"
    def parse(*, response_format, messages, **kwargs):
        payload = json.loads(messages[-1]["content"])
        if "current_turn" in payload:
            data = {"current":{"requested_detail":"경제 활성화","intelligible":True,"unavailable_excerpt":None,
                      "answer_excerpt":"지역 기업 협력을 늘립니다.","missing_detail":None},
                    "planned":{"requested_detail":"산업 분야","answer_excerpt":None,"reusable":True}}
        elif "draft_questions" in payload:
            data=supported_questions(payload["draft_questions"])
        else:
            data={"question":fresh,"intent":"계획","source_steps":[1]}
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=response_format.model_validate(data)))])
    payload={"question_count":1,"mode":"adaptive_next_question","transcript_segments":transcript,"allow_end":True,
             "qa_history":[{"question":"경제를 활성화할 방법은 무엇인가요?","answer":"지역 기업 협력을 늘립니다.","source_steps":[1]}],
             "planned_question":{"id":"q2","order":2,"question":old_question,"intent":"근거","source_steps":[1]}}
    result=asyncio.run(generate_questions(payload,provider=OpenAIQuestionGenerationProvider("test",client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)))),retries=0))
    assert result.questions[0].question == fresh
