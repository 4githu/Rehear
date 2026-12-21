"""Penpot example content for the disposable Re:hear review database."""

from copy import deepcopy


TITLE = "AI 요약 도구는 실질적인 글쓰기 부담을 줄여주는가?"
REPORT_START = "2026-06-26T14:00:00+09:00"
REPORT_END = "2026-06-26T14:35:00+09:00"


def presentation_template(base, template_id, title, minutes, questions, place, purpose,
                          audience_count, language="한국어", expertise="보통", interest="높음"):
    return {
        **base, "id": template_id,
        "environment": {
            **base["environment"], "title": title, "duration_minutes": minutes,
            "question_count": questions, "place": place, "purpose": purpose, "language": language,
        },
        "audience": {
            **base["audience"], "audience_type": "혼합", "audience_count": audience_count,
            "expertise_level": expertise, "interest_level": interest,
        },
    }


def interview_template(base, template_id, title, minutes, context, persona, count):
    return {
        **base, "id": template_id,
        "environment": {
            **base["environment"], "position": title, "duration_minutes": minutes,
            "interview_context": context, "interviewer_count": count,
        },
        "audience": {**base["audience"], "interviewer_persona": persona},
    }


def report_with_score(base, score, minutes, summary=None):
    result = deepcopy(base)
    result["score"]["overall_score"] = score
    result["duration"].update(actual_seconds=minutes * 60, qa_seconds=0)
    if summary:
        result["ai_insight"]["description"] = summary
    return result


def review_content(presentation, interview, current, earlier, report_id, previous_id):
    main_template = presentation_template(
        presentation, presentation["id"], TITLE, 30, 2, "세미나실", "연구 결과 공유", 6,
    )
    review_files = deepcopy(presentation["files"])
    for role, name in (("slide", "발표 슬라이드.pdf"), ("script", "발표 스크립트.txt"), ("paper", "참고 논문.pdf")):
        review_files[role].update(original_name=name, uploaded_at="2026-06-24T10:00:00+09:00")
    main_template["files"] = review_files

    conference = presentation_template(
        presentation, "review-conference", "학회 발표 및 Q&A", 30, 3, "학회 발표장", "연구 결과 공유", 50,
    )
    seminar = presentation_template(
        presentation, "review-seminar", "세미나실 발표 30분", 30, 2, "세미나실", "아이디어 제안", 6,
    )
    seminar["files"] = {**review_files, "paper": None}
    investment = presentation_template(
        presentation, "review-investment", "투자 IR 발표 10분", 10, 3, "세미나실", "설득", 6, language="영어",
    )
    portfolio = interview_template(
        interview, interview["id"], "포트폴리오 면접 대비", 50, "포트폴리오", "실무자 집중", 1,
    )
    executive = interview_template(
        interview, "review-executive", "고난이도 임원 면접 대비", 20, "임원 면접", "혼합", 3,
    )
    saved_templates = [
        (conference, 6, "2026-07-16T09:00:00+09:00"),
        (seminar, 12, "2026-06-24T09:00:00+09:00"),
        (investment, 3, "2026-05-14T09:00:00+09:00"),
        (portfolio, 6, "2026-05-04T09:00:00+09:00"),
        (executive, 2, "2026-04-10T09:00:00+09:00"),
        (main_template, 2, "2026-03-28T09:00:00+09:00"),
    ]

    pitch = presentation_template(
        presentation, "review-pitch-topic", "제품 아이디어 피칭 발표", 10, 1, "세미나실", "아이디어 제안", 6,
    )
    marketing = presentation_template(
        presentation, "review-marketing-topic", "마케팅 전략 기획안 발표", 20, 1, "세미나실", "설득", 6,
    )
    research = presentation_template(
        presentation, "review-research-topic", "연구 논문 중간 발표", 15, 2, "학회 발표장", "연구 결과 공유", 50,
    )
    detail = report_with_score(current, 84, 30, "논리적인 흐름으로 청중의 집중을 안정적으로 이끌어냈어요")
    detail["score"]["percentile"] = 16
    detail["score"]["presenter_percentile"] = 22
    detail["duration"]["qa_seconds"] = 300
    detail["score_card"]["scores"].update(engagement=86)
    detail_narratives = (
        ("핵심 메시지가 분명해 청중이 발표의 요점을 쉽게 파악할 수 있었어요.",
         "중요한 문장 앞뒤에 짧은 여백을 두고, 핵심 키워드를 한 번 더 강조해보세요."),
        ("내용이 자연스러운 순서로 이어져 발표의 흐름을 따라가기 쉬웠어요.",
         "각 파트가 전환될 때 ‘다음으로’, ‘정리하면’ 같은 안내 표현을 활용해 구조를 더 선명하게 만들어보세요."),
        ("주장에 필요한 자료를 적절히 활용해 내용의 설득력을 높였어요.",
         "핵심 주장마다 가장 중요한 근거 하나를 선별하고, 그 근거가 무엇을 의미하는지 함께 설명해보세요."),
        ("주장과 근거의 관계가 비교적 명확해 논리를 이해하기 쉬웠어요.",
         "근거를 제시한 뒤 ‘따라서 이 결과는…’처럼 의미를 한 문장으로 정리해 연결을 더 명확히 해보세요."),
        ("발표 주제에 적합한 표현을 사용해 전문성을 유지했어요.",
         "전문 용어가 연속되는 구간에서는 쉬운 표현이나 짧은 예시를 덧붙여 이해 부담을 낮춰보세요."),
        ("일부 구간에서 자료에 시선이 오래 머물렀어요.",
         "문단이나 슬라이드가 전환될 때 한 번씩 청중을 바라보는 습관을 연습해보세요."),
        ("전반적인 속도는 안정적이었지만 일부 구간에서 말이 빨라졌어요.",
         "핵심 메시지 전후에는 1–2초 정도 멈추고, 한 문장씩 또렷하게 전달해보세요."),
        ("대부분의 단어와 발음이 어려운 어휘도 또렷하게 발음했어요.",
         "긴 전문 용어나 익숙하지 않은 표현은 발표 전에 소리 내어 반복해 발음과 리듬을 익혀보세요."),
        ("자연스럽게 말했지만 일부 습관어가 반복됐어요.",
         "습관어 대신 짧게 멈추는 연습을 해보세요. 잠깐의 침묵이 오히려 메시지를 또렷하게 만들어줘요."),
        ("전체 발표 시간을 안정적으로 관리했지만 일부 구간의 비중을 조정할 여지가 있어요.",
         "도입·본론·결론의 목표 시간을 미리 정하고, 결론을 위한 시간을 최소 10% 정도 남겨두고 연습해보세요."),
    )
    metrics = detail["detail_analysis"]["content_metrics"] + detail["detail_analysis"]["delivery_metrics"]
    detail_evidence = (
        "도입에서 주제를 명확히 제시했고, 주요 내용과 결론에서 핵심 메시지가 일관되게 반복됐어요.",
        "도입–본론–결론이 구분되어 있고, 주제가 바뀔 때 연결 표현을 사용해 맥락을 이어갔어요.",
        "주요 주장 뒤에 사례·수치·참고 자료가 제시되어 내용을 구체적으로 뒷받침했어요.",
        "근거를 제시한 뒤 이를 주장과 연결하는 설명이 이어져 논리적 흐름이 유지됐어요.",
        "문맥에 맞는 용어를 일관되게 사용했으며 의미가 불분명하거나 지나치게 모호한 표현이 적었어요.",
        "핵심 메시지를 전달할 때는 정면 응시가 유지됐지만, 슬라이드와 대본을 확인하는 구간에서 청중 응시 비율이 낮아졌어요.",
        "설명이 길거나 정보량이 많은 구간에서 평균보다 발화 속도가 높아졌고 문장 사이의 간격이 짧아졌어요.",
        "주요 단어와 문장 종결부의 발음이 명확했으며 반복적으로 인식이 어려운 표현이 적었어요.",
        "문장 시작이나 전환 구간에서 ‘음’, ‘어’, ‘그러니까’와 같은 표현이 반복적으로 나타났어요.",
        "계획한 시간 안에 발표를 마쳤지만 본론 일부에 시간이 집중되어 결론 구간이 상대적으로 짧았어요.",
    )
    for metric, (reason, coaching), explanation in zip(metrics, detail_narratives, detail_evidence, strict=True):
        step = len(detail["evidence"]) + 1
        evidence_id = f"segment-{step}"
        detail["evidence"].append({
            "evidence_id": evidence_id, "source_step": step, "start_sec": 0, "end_sec": 0, "slide": 1,
            "transcript_excerpt": "", "evaluation_summary": explanation, "metric_impacts": {},
            "confidence": 1.0, "missing_inputs": [],
        })
        metric.update(score=82, reason=reason, coaching=coaching, evidence_ids=[evidence_id])

    # These are plot coordinates digitized from the Penpot review board, not production measurements.
    chart_y = {
        "E": (798, 798, 789.17, 779.60, 789.17, 798, 798, 779.60, 759, 779.60, 798, 798, 779.60),
        "V": (857.23, 857.23, 833.61, 857.23, 880, 833.61, 833.61, 810, 833.61, 836.14, 833.61, 810, 810),
        "C": (802.09, 802.09, 825.24, 802.09, 825.24, 826.09, 826.09, 802.09, 802.09, 780.67, 802.09, 778.09, 780.67),
    }
    detail["audience_analysis"]["graph"] = [
        {"time_sec": index * 175, **{key: round(min(1.0, max(0.0, (998.1 - values[index]) / 229.1)), 4)
                                    for key, values in chart_y.items()}}
        for index in range(13)
    ]
    timeline_examples = (
        (312, "청중 집중도 상승", "핵심 메시지를 제시하여 청중의 집중도가 높아졌어요.", "positive"),
        (438, "시선 맞춤 감소", "슬라이드 읽기에 집중하며 청중과의 시선이 줄었어요.", "warning"),
        (933, "질문 반응 증가", "핵심 내용을 다시 강조한 직후, 청중의 정면 시선 응시와 질문 생성이 증가했어요.", "positive"),
        (1512, "청중 집중도 상승", "핵심 메시지를 제시하여 청중의 집중도가 높아졌어요.", "positive"),
    )
    detail["timeline"] = []
    detail["audience_analysis"]["events"] = []
    for index, (seconds, title, explanation, tone) in enumerate(timeline_examples, start=1):
        evidence = detail["evidence"][index - 1]
        evidence.update(start_sec=seconds, end_sec=seconds + 8, evaluation_summary=explanation)
        if index == 3:
            evidence["transcript_excerpt"] = "정리하면, 편안한 VR 경험의 핵심은 멀미를 줄이고, 시각 자극을 조절하며, 충분한 휴식을 보장하는 것입니다."
        detail["timeline"].append({
            "time_sec": seconds, "end_sec": seconds + 8, "title": title, "description": explanation,
            "type": tone, "source_step": index, "evidence_ids": [evidence["evidence_id"]],
        })
        detail["audience_analysis"]["events"].append({
            "time_sec": seconds, "label": title, "type": tone, "source_step": index,
        })
    questions = detail["qa_feedback"]["questions"]
    questions[0].update(
        question="AI 요약 도구가 기존 방식과 가장 다른 점은 무엇인가요?",
        intent="이 도구의 핵심 차별점과 기존 방식과의 비교를 이해하고 싶어하는 질문이에요.",
        answer="AI 요약 도구는 단순히 글을 줄이는 것이 아니라 사용자가 중요하게 봐야 할 정보를 먼저 파악하고, 핵심 내용을 중심으로 다시 구성한다는 점에서 기존 방식과 차이가 있습니다.",
        time_sec=134, answer_end_sec=176, answer_duration_sec=42,
        scores={"understanding": 86, "clarity": 86, "evidence": 86},
        strength="질문의 핵심인 ‘기존 방식과의 차이’를 바로 언급해 답변의 방향이 명확했어요.",
        improvement="실제 사용 사례를 하나 덧붙이면 차별점에 대한 설득력이 더욱 높아질 수 있어요.",
        suggested_answer="AI 요약 도구는 단순히 글을 줄이는 것이 아니라 사용자가 중요한 의사결정을 내리는 데 필요한 핵심 정보를 먼저 파악하고, 핵심 내용을 중심으로 다시 구성해줍니다. 예를 들어, 긴 보고서를 요약할 때 핵심 의사결정 근거만 추려주기 때문에, 사용자는 더 빠르고 정확한 판단을 내릴 수 있습니다.",
    )
    questions[1].update(
        question="AI가 잘못된 내용을 요약할 가능성은 어떻게 해결하나요?",
        intent="요약 오류를 확인하고 수정하는 방법을 확인하려는 질문이에요.",
        answer="중요한 주장에는 원문 근거를 표시하고, 확인이 필요한 문장은 사용자가 검토하도록 안내합니다.",
        time_sec=190, answer_end_sec=232, answer_duration_sec=42,
        scores={"understanding": 86, "clarity": 86, "evidence": 86},
    )
    questions.append({
        "question_index": 2,
        "question": "실제 사용자가 이 서비스를 사용했을 때 가장 큰 장점은 무엇인가요?",
        "intent": "실제 작업 과정에서 어떤 도움이 되는지 확인하려는 질문이에요.",
        "answer": "원문을 검토할 순서를 정하기 쉬워져 핵심 근거를 더 빨리 찾을 수 있습니다.",
        "time_sec": 246, "answer_end_sec": 288, "answer_duration_sec": 42,
        "scores": {"understanding": 86, "clarity": 86, "evidence": 86},
    })
    detail["qa_feedback"].update(
        score=82, average_answer_seconds=42, answer_speed_score=86,
        summary="질문의 의도는 잘 파악했지만, 일부 답변에서 결론이 늦게 제시되었어요.",
    )
    detail["recommended_trainings"] = [
        {"id": "speech_rate", "title": "발화 속도 안정화 훈련", "duration_minutes": 3, "type": "VR 훈련",
         "priority": True, "description": "후반부에서 나타난 발화 속도 증가를 조절하여 청중의 집중을 안정적으로 유지하는 연습입니다."},
        {"id": "gaze", "title": "시선 분배 훈련", "duration_minutes": 3, "type": "VR 훈련",
         "description": "정면에 집중된 시선을 자연스럽게 분산하는 연습입니다."},
    ]

    displayed = (
        ("review-list-4", main_template, 82, 35, "논리적 구조가 명확하고 근거 제시가 우수했어요. 도입부의 문제 제기가 인상적이었어요."),
        ("review-list-3", pitch, 74, 15, "핵심 가치 전달은 좋았으나 차별성 설명이 부족했어요. 시장 규모 수치 보완을 추천해요."),
        ("review-list-2", marketing, 68, 29, "전략은 좋았지만 계획이 구체적이지 않았어요. 성과 지표를 명확히 설정해보세요."),
        ("review-list-1", research, 88, 25, "연구 배경과 문제 정의가 탁월했어요. 데이터 해석과 시사점 도출이 인상적이었어요."),
    )
    list_date = "2026-07-16T14:00:00+09:00"
    review_sessions = [
        (session_id, template, report_with_score(earlier, score, minutes, description), list_date, list_date)
        for session_id, template, score, minutes, description in displayed
    ]
    review_sessions.extend([
        (report_id, main_template, detail, REPORT_START, REPORT_END),
        (previous_id, main_template, report_with_score(earlier, 78, 30), "2026-06-25T14:00:00+09:00", "2026-06-25T14:30:00+09:00"),
        ("review-list-older-2", portfolio, report_with_score(earlier, 87, 63), "2026-06-10T14:00:00+09:00", "2026-06-10T15:03:00+09:00"),
        ("review-list-older-1", research, report_with_score(earlier, 87, 58), "2026-06-01T14:00:00+09:00", "2026-06-01T14:58:00+09:00"),
    ])
    return saved_templates, review_sessions, main_template, detail
