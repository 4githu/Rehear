import asyncio
import json
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import pytest

from odi.EVC.config import EVC_LLM_TIMEOUT_S
from odi.EVC.pipeline import create_pipeline_session
from odi.EVC.report_v2.report_draft import (
    DraftCitation,
    DraftContentFeedback,
    DraftFinding,
    DraftKeyFeedback,
    DraftScoreDescriptions,
    ReportDraft,
)
from odi.EVC.report_v2.report_schema import AIInsight, ReportFinishRequest, ReportSegmentRecord
from odi.EVC.report_v2.report_service import finish_session_with_report
from odi.EVC.schema import SmartStartOptions
from odi.EVC.session_store import SessionStore


@pytest.fixture
def recorded_wav():
    path = (Path(__file__).resolve().parents[3] / ".pytest_cache" / "rehear-wav-baseline" /
            "A00_S01_F_F_03_089_02_WA_MO.snapshot.json")
    if not path.is_file():
        pytest.skip("Capture the supplied A00 WAV baseline to generate this private fixture")
    snapshot = json.loads(path.read_text(encoding="utf-8"))
    return [ReportSegmentRecord.model_validate(row) for row in snapshot["segments"]]


class _LegacyNarrative:
    def generate(self, payload):
        assert "qa_history" in payload
        return AIInsight(title="친구들과의 관계", description="친구들과의 경험을 소개했습니다.")


def _candidate_reply(prompt, defect):
    supplied = json.loads(prompt)
    assert "qa_history" not in supplied and "reaction_trace" not in supplied
    context = supplied["observation"]
    refs = {row["ref_id"]: row for row in context["evidence"]}
    observations = {row["criterion_id"]: row for row in context["observations"]}

    def finding(criterion, quote, description, *, title=None, action=None):
        relevant = observations[criterion]
        ref_id = next(ref for ref in relevant["allowed_refs"] if quote in refs[ref].get("text", ""))
        return DraftFinding(
            criterion_id=criterion, observation_state="observed", coverage_ref=None,
            citations=[DraftCitation(ref_id=ref_id, quote=quote)], counter_citations=[],
            title=title, description=description, action=action, dimension=None,
        )

    message = finding("C2", "그들과의 관계를 통해 많은 것을 배우고 느끼게 되었습니다.",
                      "친구와의 관계에서 배운 점을 발표의 중심에 두었습니다.",
                      action="관계에서 배운 점을 소개하는 문장을 도입 끝에 넣어 보세요.")
    structure = finding("S1", "안녕하세요, 여러분, 오늘은 주변에.",
                        "도입에서 청중에게 인사하고 이야기를 꺼냈습니다.",
                        action="인사 뒤에 앞으로 말할 주제를 간단히 이어 보세요.")
    interest = finding("S1", "안녕하세요, 여러분, 오늘은 주변에.",
                       "도입에서 여러분이라고 청중을 직접 부르며 이야기를 시작했습니다.")
    summary = finding("C2", "그들과의 관계를 통해 많은 것을 배우고 느끼게 되었습니다.",
                      "친구들과의 관계에서 배운 점을 돌아본 발표입니다.", title="관계에서 얻은 배움")
    strength = finding("S1", "안녕하세요, 여러분, 오늘은 주변에.",
                       "발표 도입에서 청중을 직접 부르며 이야기를 열었습니다.", title="청중에게 건넨 인사",
                       action="이어서 듣는 사람에게 경험을 떠올려 볼 짧은 질문을 건네 보세요.")
    if defect == "wrong_quote":
        message.citations[0].quote = message.citations[0].quote + "문장 바깥"
    elif defect == "foreign_ref":
        message.citations[0].ref_id = "another-session:" + message.citations[0].ref_id
    elif defect == "unexpected_quantity":
        message.description = "친구와의 관계에서 82가지의 배움을 얻었습니다."
    elif defect == "unsupported_absence":
        message.observation_state = "observed_absent"
        message.coverage_ref = observations["C2"]["coverage_ref"]
        assert message.coverage_ref and not observations["C2"]["absence_supported"]
    elif defect == "disallowed_criterion":
        message.criterion_id = "I3"
    if defect == "matching_coverage_metadata":
        message.coverage_ref = observations["C2"]["coverage_ref"]
    if defect == "unused_coverage_metadata":
        message.coverage_ref = "unused"
    if defect == "unused_fields":
        message.title = "사용되지 않는 11단계 코칭"
        message.dimension = "credibility"
        summary.action = "사용되지 않는 22단계 코칭"
    return ReportDraft(
        policy_version=supplied["policy"]["policy_version"], overall_summary=summary,
        key_feedback=DraftKeyFeedback(strengths=[strength], improvements=[]),
        score_descriptions=DraftScoreDescriptions(engagement=interest, credibility=None, clarity=None),
        content_feedback=DraftContentFeedback(message_clarity=message, structure_flow=structure,
                                              evidence_use=None, claim_evidence_link=None,
                                              vocabulary_expression=None),
    )


@pytest.mark.parametrize("defect", [None, "wrong_quote", "foreign_ref", "unexpected_quantity",
                                    "unsupported_absence", "disallowed_criterion", "unavailable_provider",
                                    "matching_coverage_metadata", "unused_coverage_metadata", "unused_fields"])
def test_wav_policy_finish_keeps_existing_contract_and_isolates_invalid_findings(recorded_wav, defect, monkeypatch):
    imported = pytest.importorskip("openai")
    calls = []
    sdk_timeouts = []
    wait_timeouts = []
    wait_for = asyncio.wait_for

    async def record_wait_timeout(awaitable, timeout):
        wait_timeouts.append(timeout)
        return await wait_for(awaitable, timeout)

    class OpenAI:
        def __init__(self, **options):
            assert options["max_retries"] == 0
            sdk_timeouts.append(options["timeout"])
            self.chat = SimpleNamespace(completions=SimpleNamespace(parse=self.parse))

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def parse(self, **request):
            assert request["response_format"] is ReportDraft
            calls.append(request["response_format"])
            if defect == "unavailable_provider":
                raise RuntimeError("provider unavailable")
            result = _candidate_reply(request["messages"][1]["content"], defect)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=result))],
                                   model="report-test", usage=None)

    async def finish(mode):
        if mode is None:
            monkeypatch.delenv("EVC_REPORT_POLICY_MODE", raising=False)
        else:
            monkeypatch.setenv("EVC_REPORT_POLICY_MODE", mode)
        store = SessionStore()
        started = await create_pipeline_session(SmartStartOptions(presentation_title="친구와의 관계", seed=11), store=store)
        record = await store.get_authorized_session(started.session_id, started.session_token)
        record.report_segments.extend(recorded_wav)
        record.step = len(recorded_wav)
        response = await finish_session_with_report(
            session_id=started.session_id, token=started.session_token, store=store,
            payload=ReportFinishRequest(request_id=uuid4()), provider=_LegacyNarrative(),
        )
        return response.report.model_dump(mode="json", exclude={"generation": {"generated_at"}})

    monkeypatch.delenv("REHEAR_DATA_ROOT", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    monkeypatch.setattr(imported, "OpenAI", OpenAI)
    monkeypatch.setattr(asyncio, "wait_for", record_wait_timeout)
    baseline = asyncio.run(finish("legacy"))
    assert not calls
    assert wait_timeouts.count(EVC_LLM_TIMEOUT_S) == 1
    shadow = asyncio.run(finish("shadow"))
    assert shadow == baseline
    active = asyncio.run(finish(None))
    assert len(calls) == 2
    assert len(sdk_timeouts) == 2
    assert all(58 < timeout <= 60 and timeout in wait_timeouts for timeout in sdk_timeouts)
    assert wait_timeouts.count(EVC_LLM_TIMEOUT_S) == 3
    if defect == "unavailable_provider":
        assert active == baseline
        return

    stable = active.keys() - {"score_card", "detail_analysis", "ai_insight"}
    assert {key: active[key] for key in stable} == {key: baseline[key] for key in stable}
    assert active["score_card"]["scores"] == baseline["score_card"]["scores"]
    assert active["detail_analysis"]["delivery_metrics"] == baseline["detail_analysis"]["delivery_metrics"]
    assert active["score_card"]["descriptions"]["engagement"] != baseline["score_card"]["descriptions"]["engagement"]
    assert active["ai_insight"]["title"] == "관계에서 얻은 배움"
    assert active["ai_insight"]["strengths"][0]["evidence_ids"] == ["segment-1"]

    current = active["detail_analysis"]["content_metrics"]
    prior = baseline["detail_analysis"]["content_metrics"]
    assert [(item["id"], item["score"]) for item in current] == [(item["id"], item["score"]) for item in prior]
    assert current[1]["evidence_ids"] == ["segment-1"]
    assert "안녕하세요, 여러분, 오늘은 주변에." in current[1]["reason"]
    assert current[2:] == prior[2:]
    if defect in {None, "matching_coverage_metadata", "unused_coverage_metadata", "unused_fields"}:
        assert current[0]["evidence_ids"] == ["segment-4"]
        assert current[0]["reason"].startswith("친구와의 관계에서 배운 점을 발표의 중심에 두었습니다.")
        assert "그들과의 관계를 통해 많은 것을 배우고 느끼게 되었습니다." in current[0]["reason"]
        assert current[0]["coaching"] != prior[0]["coaching"]
    else:
        assert current[0] == prior[0]


@pytest.mark.parametrize(("mode", "defect"), [
    ("active", None), ("active", "negative_quote_index"), ("active", "duplicate"),
    ("active", "missing_quote_index"), ("active", "short_answer"), ("active", "indexed_quote"), ("active", "invalid_quote_index"), ("active", "mixed"),
    ("active", "fragmented_answer"), ("active", "no_candidate"),
    ("active", "oversized"), ("active", "unavailable"), ("shadow", None), ("legacy", None),
    ("active", "omitted"), ("active", "retry_recovered_citation"), ("active", "unassessable"),
])
def test_qa_policy_finish_validates_and_persists_question_feedback(monkeypatch, tmp_path, mode, defect):
    from odi.db import odidb
    from odi.EVC.answer_service import submit_answer
    from odi.EVC.tests.test_answer_service import Provider, setup, wav
    from odi.EVC.tests.test_report_integrity import bind_db
    from odi.EVC.tests.test_report_generation import segment

    calls = []
    db = tmp_path / "qa-report.sqlite"
    template, pin = bind_db(monkeypatch, db)
    answers = [
        "같은 매장의 같은 시간대를 비교했습니다.",
        "둘째 표본에서도 비교 조건은 그대로였습니다.",
    ]
    if defect == "oversized":
        answers[1] *= 3000
    elif defect == "short_answer":
        answers[1] = "네"
    elif defect == "indexed_quote":
        answers[1] += " 추가 근거를 확인했습니다."
    elif defect == "fragmented_answer":
        answers[1] = "네. 네. 네."
    elif defect == "no_candidate":
        answers[1] = "!" + " " * 150 + "가" + " " * 150 + "!"
    monkeypatch.setenv("EVC_REPORT_POLICY_MODE", mode)
    monkeypatch.delenv("REHEAR_DATA_ROOT", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")

    class OpenAI:
        def __init__(self, **_):
            self.chat = SimpleNamespace(completions=SimpleNamespace(parse=self.parse))

        def __enter__(self):
            return self

        def __exit__(self, *_):
            pass

        def parse(self, **request):
            payload = json.loads(request["messages"][1]["content"])
            calls.append(payload)
            schema = request["response_format"].model_json_schema()["$defs"]["DraftQaAssessment"]
            assert "answer_quote_index" in schema["required"]
            assert "answer_quote" not in schema["properties"]
            for row in payload["question_answers"]:
                for index, candidate in enumerate(row["quote_candidates"]):
                    assert candidate["index"] == index and candidate["text"] in row["answer"]
            if defect == "unavailable":
                raise RuntimeError("provider unavailable")
            first = {
                "question_index": 0,
                "answer_quote_index": 0,
                "scores": {"understanding": 100, "clarity": 75, "evidence": 50},
                "strength": "비교 조건을 구체적으로 설명했습니다.",
                "improvement": "그 조건을 선택한 이유를 덧붙여 보세요.",
                "suggested_answer": "같은 매장의 같은 시간대를 비교했습니다. 이 조건을 선택한 이유도 이어서 설명하겠습니다.",
            }
            second_index = 1 if defect == "indexed_quote" else 0
            if defect == "negative_quote_index":
                second_index = -1
            elif defect == "missing_quote_index" or defect == "no_candidate":
                second_index = None
            elif defect == "invalid_quote_index" or (defect == "retry_recovered_citation" and "policy" in payload):
                second_index = 999
            second = {
                "question_index": 1,
                "answer_quote_index": second_index,
                "scores": {"understanding": 25, "clarity": None, "evidence": None},
                "strength": None, "improvement": None, "suggested_answer": None,
            }
            indices = {item["question_index"] for item in payload["question_answers"]}
            if defect in {"unassessable", "no_candidate"}:
                second["scores"] = {"understanding": None, "clarity": None, "evidence": None}
                second["unassessable_reason"] = "insufficient_answer" if defect == "no_candidate" else "unclear_transcript"
            assessments = [item for item in (first, second) if item["question_index"] in indices]
            if defect == "omitted" and "policy" in payload:
                assessments = [first]
            if defect == "duplicate" and 1 in indices:
                assessments.append({**second, "scores": {"understanding": 100, "clarity": 100, "evidence": 100}})
            if "policy" not in payload:
                result = request["response_format"].model_validate({"qa_assessments": assessments})
                return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=result))],
                                       model="qa-report-test", usage=None)
            summary = None
            if defect == "mixed":
                refs = {row["ref_id"]: row for row in payload["observation"]["evidence"]}
                criterion = next(row for row in payload["observation"]["observations"] if row["criterion_id"] == "C2")
                citation = refs[criterion["allowed_refs"][0]]
                summary = DraftFinding(
                    criterion_id="C2", observation_state="observed", coverage_ref=None,
                    citations=[DraftCitation(ref_id=citation["ref_id"], quote=citation["text"])],
                    counter_citations=[], title="주장과 근거 점검",
                    description="발표에서 핵심 주장과 근거를 언급했습니다.", action=None, dimension=None,
                )
            result = request["response_format"].model_validate({
                "policy_version": payload["policy"]["policy_version"],
                "overall_summary": summary, "key_feedback": {"strengths": [], "improvements": []},
                "score_descriptions": {"engagement": None, "credibility": None, "clarity": None},
                "content_feedback": dict.fromkeys(
                    ("message_clarity", "structure_flow", "evidence_use", "claim_evidence_link", "vocabulary_expression")
                ),
                "qa_assessments": assessments,
            })
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=result))],
                                   model="qa-report-test", usage=None)

    monkeypatch.setattr(pytest.importorskip("openai"), "OpenAI", OpenAI)

    async def finish():
        source = iter(answers)

        async def transcribe(_):
            return next(source)

        store, record, token = await setup(2)
        record.owner_user_id, record.template_id, record.pre_session_pin = "owner", template, pin
        odidb.bind_pre_session_evc(pin, str(record.session_id), db_path=db)
        record.report_segments = [segment(1, .5, 10)]
        record.step = 1
        odidb.upsert_presentation_segment(evc_session_id=str(record.session_id), step=1,
            segment=record.report_segments[0].model_dump(mode="json"), owner_user_id="owner", pre_session_pin=pin)
        for index in range(2):
            saved = await submit_answer(session_id=record.session_id, token=token, index=index, request_id=uuid4(),
                audio=wav(), next_audience_id="audience_02" if index == 0 else "", transcriber=transcribe,
                provider=Provider(), store=store)
            assert saved["transcript"] == answers[index]
        response = await finish_session_with_report(
            session_id=record.session_id, token=token, store=store,
            payload=ReportFinishRequest(request_id=uuid4()), provider=_LegacyNarrative(),
        )
        persisted = odidb.get_session(response.persistent_session_id, db_path=db)["feedback"]
        assert persisted["qa_feedback"] == response.report.model_dump(mode="json")["qa_feedback"]
        return persisted

    report = asyncio.run(finish())
    qa = report["qa_feedback"]
    assert [row["answer"] for row in qa["questions"]] == answers
    assert report["score"]["overall_score"] == 75
    if mode == "legacy":
        assert not calls
    else:
        needs_retry = mode == "active" and defect in {"negative_quote_index", "duplicate", "missing_quote_index", "omitted", "retry_recovered_citation", "invalid_quote_index"}
        assert len(calls) == (2 if needs_retry else 1)
        if needs_retry:
            assert set(calls[1]) == {"question_answers"}
            assert [row["question_index"] for row in calls[1]["question_answers"]] == [1]
        assert [(row["question_index"], row["question"], row["answer"]) for row in calls[0]["question_answers"]] == [
            (i, qa["questions"][i]["question"], answers[i])
            for i in range(1 if defect == "oversized" else 2)
        ]
    first, second = qa["questions"]
    if mode != "active" or defect == "unavailable":
        assert qa["score"] is first["scores"] is second["scores"] is None
        assert first["strength"] is first["improvement"] is first["suggested_answer"] is None
        return
    assert first["scores"] == {"understanding": 100, "clarity": 75, "evidence": 50}
    assert first["assessment_status"] == "evaluated"
    assert first["evidence_id"] == "qa-0" and first["evidence_ids"] == ["qa-0"]
    assert first["answer_quote"] in answers[0]
    assert first["strength"] == "비교 조건을 구체적으로 설명했습니다."
    assert first["improvement"] == "그 조건을 선택한 이유를 덧붙여 보세요."
    assert first["suggested_answer"].startswith(answers[0])
    if defect == "mixed":
        assert report["ai_insight"]["title"] == "주장과 근거 점검"
    if defect in {"negative_quote_index", "duplicate", "missing_quote_index", "oversized", "unassessable", "invalid_quote_index", "no_candidate"}:
        assert second["scores"] is None and qa["score"] == 75
        assert second["assessment_status"] == ("unassessable" if defect in {"unassessable", "no_candidate"} else "failed")
        assert second["assessment_reason"] and second["answer_quote"] is None
        assert second["assessment_retryable"] is (defect not in {"oversized", "unassessable", "no_candidate"})
    else:
        assert second["scores"] == {"understanding": 25, "clarity": None, "evidence": None}
        assert second["assessment_status"] == "evaluated" and second["answer_quote"] in answers[1]
        assert second["evidence_id"] == "qa-1" and qa["score"] == 50
        if defect == "indexed_quote":
            assert second["answer_quote"] == "추가 근거를 확인했습니다."
        if defect == "fragmented_answer":
            assert second["answer_quote"] == answers[1]
