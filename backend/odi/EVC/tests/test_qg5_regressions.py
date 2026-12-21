import asyncio
import json
from types import SimpleNamespace

import pytest

from odi.EVC.question_generation import OpenAIQuestionGenerationProvider, generate_questions


def parsed_response(response_format, data):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(parsed=response_format.model_validate(data)))])


def audit(drafts, **overrides):
    return {"decisions": [{"order": item["order"], "asserted_premises": [], "unsupported_assertion": None,
        "current_practice": {"assumed_activity": None, "evidence": None}, "source_steps": item["source_steps"],
        "anchor_step": None, "inquiry": None, **overrides} for item in drafts]}


@pytest.mark.parametrize("proof", [None, "없는 검증 결과", "두 집단의 데이터를 비교하여 효과를 검증했습니다."])
def test_completed_validation_premise_requires_actual_source_excerpt(proof):
    prediction = "이 정책은 주민들의 참여를 높일 것으로 기대합니다."
    actual = "두 집단의 데이터를 비교하여 효과를 검증했습니다."
    text = prediction + (" " + actual if proof == actual else "")
    question = "이 정책의 효과를 어떻게 입증하셨나요?"
    def parse(*,response_format,messages,**kwargs):
        payload=json.loads(messages[-1]["content"])
        if "draft_questions" in payload:
            data=audit(payload["draft_questions"],completed_verification_evidence=proof)
        elif "repair_requests" in payload:
            data={"questions":[]}
        else:
            data={"questions":[{"question":question,"intent":"검증 방법","source_steps":[1]}]}
        return parsed_response(response_format,data)
    provider=OpenAIQuestionGenerationProvider("test",client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse))))
    result=asyncio.run(generate_questions({"question_count":1,"transcript_segments":[{"step":1,"text":text}]},provider=provider,retries=0))
    if proof==actual:
        assert result.questions[0].question==question
    else:
        assert not result.questions and result.failure_reason=="question_validation_failed"


def test_followup_reaudits_even_previously_accepted_question_after_answer():
    old="새 정책의 효과를 뒷받침하는 구체적인 데이터가 있나요?"
    fresh="새 정책을 적용할 때 예상되는 어려움은 무엇인가요?"
    answer="자료에 효과 측정 데이터는 없습니다."
    reviewed=[]
    def parse(*,response_format,messages,**kwargs):
        payload=json.loads(messages[-1]["content"])
        if "current_turn" in payload:
            data={"current":{"requested_detail":"효과 측정 근거","intelligible":True,"unavailable_excerpt":answer,
                  "answer_excerpt":None,"missing_detail":"측정 자료"},
                  "planned":{"requested_detail":"추가 효과 근거","answer_excerpt":None,"reusable":True}}
        elif "draft_questions" in payload:
            draft=payload["draft_questions"][0]
            assert payload["followup_focus"]["status"] == "unknown"
            assert payload["followup_focus"]["unavailable_excerpt"] == answer
            reviewed.append(draft["question"])
            data=audit([draft],quality_issue="이미 없다고 응답한 같은 근거를 다시 요청" if draft["question"]==old else None)
        else:
            data={"question":fresh,"intent":"한계","source_steps":[1]}
        return parsed_response(response_format,data)
    provider=OpenAIQuestionGenerationProvider("test",client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse))))
    payload={"question_count":1,"mode":"adaptive_next_question","allow_end":True,
             "qa_history":[{"question":"새 정책 효과의 근거는 무엇인가요?","answer":answer,"source_steps":[1]}],
             "planned_question":{"id":"q2","order":2,"question":old,"intent":"효과 근거","source_steps":[1]},
             "transcript_segments":[{"step":1,"text":"새 정책이 도움이 될 것으로 기대하며 도입을 검토 중입니다."}]}
    result=asyncio.run(generate_questions(payload,provider=provider,retries=0))
    assert [question.question for question in result.questions]==[fresh]
    assert reviewed==[old,fresh]


def test_compound_grounding_repair_cannot_duplicate_an_already_accepted_question():
    first = "새 기술을 도입할 때 예상되는 어려움은 무엇인가요?"
    compound = "새 기술의 근거와 한계는 무엇인가요?"
    repair = "새 기술을 적용할 때 예상되는 한계는 무엇인가요?"
    reviewed = []

    def parse(*, response_format, messages, **kwargs):
        payload = json.loads(messages[-1]["content"])
        if "draft_questions" not in payload:
            return parsed_response(response_format, {"questions": [
                {"question": first, "intent": "도입 한계", "source_steps": [1]},
                {"question": compound, "intent": "근거와 한계", "source_steps": [1]},
            ]})
        drafts = payload["draft_questions"]
        reviewed.append([d["question"] for d in drafts])
        if len(drafts) == 2:
            decisions = audit(drafts)["decisions"]
            decisions[1].update(request_count=2, quality_issue="두 요청", repair_question=repair, anchor_step=1)
            return parsed_response(response_format, {"decisions": decisions})
        assert payload["accepted_questions"] == [first]
        return parsed_response(response_format, audit(drafts, quality_issue="이미 수락한 질문과 의미 중복"))

    provider = OpenAIQuestionGenerationProvider("test", client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse))))
    result = asyncio.run(generate_questions({"question_count": 2, "transcript_segments": [{"step": 1, "text": "새 기술의 도입을 제안합니다."}]}, provider=provider, retries=0))
    assert [item.question for item in result.questions] == [first]
    assert reviewed == [[first, compound], [repair]]


def test_unknown_effect_pivot_uses_an_independent_action_without_missing_detail_as_target():
    unavailable = '효과를 검증하는 구체적인 자료는 없습니다.'
    repeated = '미디어 교육의 효과를 어떻게 확인할 수 있나요?'
    fresh = '미디어 사용시간을 관리할 때 어떤 조건을 먼저 고려해야 하나요?'
    pivots = []

    def parse(*, response_format, messages, **kwargs):
        payload = json.loads(messages[-1]['content'])
        if 'current_turn' in payload:
            data = {'current': {'requested_detail': '효과 확인 방법', 'intelligible': True, 'unavailable_excerpt': unavailable,
                'answer_excerpt': None, 'missing_detail': '효과 확인 방법'}, 'planned': None}
        elif 'draft_questions' in payload:
            data = audit(payload['draft_questions'])
        else:
            assert payload['followup_focus'] == {'status': 'unknown'}
            assert len(payload['transcript_segments']) == 1
            pivots.append(payload['transcript_segments'][0]['step'])
            data = {'question': repeated if len(pivots) == 1 else fresh, 'intent': '실행 조건', 'source_steps': pivots[-1:]}
        return parsed_response(response_format, data)

    provider = OpenAIQuestionGenerationProvider('test', client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse))))
    result = asyncio.run(generate_questions({'question_count': 1, 'mode': 'adaptive_next_question', 'allow_end': True,
        'qa_history': [{'question': '미디어 사용 제한 효과는 어떻게 확인할 수 있나요?', 'answer': unavailable, 'source_steps': [1]}],
        'transcript_segments': [{'step': 1, 'text': '정보를 올바르게 활용하고 과도한 미디어의 부정적 영향을 최소화하는 방안을 제안합니다.'},
            {'step': 2, 'text': '미디어 사용시간을 관리하고 일상생활에서 자기관리 능력을 키우는 습관을 가지는 것이 필요합니다.'},
            {'step': 3, 'text': '학교와 가정에서 미디어 리터러시 교육을 강화하고 올바른 미디어 활용 습관을 형성하는 것이 중요합니다.'}]}, provider=provider, retries=0))
    assert [question.question for question in result.questions] == [fresh]
    assert pivots == [3, 2]


def test_repeated_limitation_pivots_to_a_different_presentation_segment():
    prior = '선생님의 갈등 중재가 항상 효과적일 수 없는 한계는 무엇인가요?'
    repeated = '선생님의 갈등 중재가 특히 어려워질 수 있는 구체적인 환경이나 조건에는 어떤 것이 있을까요?'
    fresh = '친구의 의견을 이해하기 위해 어떤 대화 방법을 사용했나요?'
    answer = '양측의 입장을 이해하는 것이 중요합니다.'
    pivot_steps = []

    def parse(*, response_format, messages, **kwargs):
        payload = json.loads(messages[-1]['content'])
        if 'current_turn' in payload:
            data = {'current': {'requested_detail': '중재의 한계', 'intelligible': True, 'unavailable_excerpt': None,
                'answer_excerpt': None, 'missing_detail': '구체적인 한계'},
                'planned': {'requested_detail': '중재의 어려운 조건', 'answer_excerpt': None, 'reusable': False}}
        elif 'draft_questions' in payload:
            data = audit(payload['draft_questions'])
        else:
            assert payload['previous_questions'] == [prior, repeated]
            assert len(payload['transcript_segments']) == 1
            pivot_steps.append(payload['transcript_segments'][0]['step'])
            data = {'question': fresh, 'intent': '대화 방법', 'source_steps': [2]}
        return parsed_response(response_format, data)

    provider = OpenAIQuestionGenerationProvider('test', client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse))))
    result = asyncio.run(generate_questions({'question_count': 1, 'mode': 'adaptive_next_question', 'allow_end': True,
        'qa_history': [{'question': prior, 'answer': answer, 'source_steps': [1]}],
        'planned_question': {'id': 'q2', 'order': 2, 'question': repeated, 'intent': '한계', 'source_steps': [1]},
        'transcript_segments': [{'step': 1, 'text': '갈등 상황에서 선생님의 중재를 통해 서로의 입장을 이해하는 법을 배웠습니다.'},
            {'step': 2, 'text': '친구와 대화하고 자신의 생각을 말하면서 서로의 다른 의견을 이해하는 경험을 했습니다.'}]}, provider=provider, retries=0))
    assert [question.question for question in result.questions] == [fresh]
    assert pivot_steps == [2]


@pytest.mark.parametrize("question,expected", [
    ("오프라인 활동의 효과를 어떻게 기대하시나요? 어떤 근거인가요?", False),
    ("다른 방법인가요？ 설명해 주세요.", False),
    ("스마트 도시 기술의 한계에는 어떤 것들이 있으며, 이를 확인할 수 있는 방법은 무엇인가요?", False),
    ("미디어 리터러시 교육의 내용과 방식을 설명해 주시겠어요?", False),
    ("효과의 근거나 데이터를 제시할 수 있나요?", True),
    ("오프라인 활동의 효과를 예상한 근거는 무엇인가요?", True),
    ("구체적인 사례를 설명해 주세요.", True),
])
def test_spoken_question_does_not_join_two_interrogative_sentences(question, expected):
    from odi.EVC.question_generation import is_spoken_question
    assert is_spoken_question(question) is expected
