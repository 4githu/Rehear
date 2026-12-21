import type { ReportEvidence, ReportFeedback, ReportQaQuestion } from './reportTypes';

export type ReportEvidenceReference =
	| { kind: 'presentation'; segment: ReportEvidence }
	| { kind: 'answer'; question: ReportQaQuestion; quote: string | null };

export function indexReportEvidence(feedback: ReportFeedback) {
	const evidence = new Map<string, ReportEvidenceReference>();
	for (const segment of feedback.evidence ?? []) {
		evidence.set(segment.evidence_id, { kind: 'presentation', segment });
	}
	for (const question of feedback.qa_feedback?.questions ?? []) {
		if (question.evidence_id && question.answer?.trim() && !evidence.has(question.evidence_id)) {
			evidence.set(question.evidence_id, { kind: 'answer', question, quote: verifiedAnswerQuote(question) });
		}
	}
	return evidence;
}

export function verifiedAnswerQuote(question: ReportQaQuestion): string | null {
	const quote = question.answer_quote;
	return quote && quote === quote.trim() && question.answer?.includes(quote) ? quote : null;
}

export function questionEvidenceIds(question: ReportQaQuestion | undefined): string[] {
	if (!question?.evidence_id) return [];
	return !question.evidence_ids?.length || question.evidence_ids.includes(question.evidence_id)
		? [question.evidence_id] : [];
}

export function qaAssessmentStatus(question: ReportQaQuestion | undefined) {
	if (!question) return 'failed';
	return question.assessment_status ?? (Object.values(question.scores ?? {}).some(Number.isFinite) ? 'evaluated' : 'failed');
}

export function qaAssessmentReason(question: ReportQaQuestion | undefined) {
	const reasons: Record<string, string> = {
		unclear_transcript: '인식된 답변이 불명확하여 평가할 수 없습니다.',
		insufficient_answer: '평가할 수 있는 답변 내용이 부족합니다.',
		insufficient_input: '평가에 필요한 질문 또는 답변 기록이 부족합니다.',
		invalid_citation: '답변 평가의 근거를 확인하지 못했습니다.',
		invalid_score: '평가 결과를 확인하지 못했습니다.',
		model_omitted: '모델 응답에 문항 평가가 누락되었습니다.',
		duplicate_assessment: '모델 응답에 중복 평가가 있어 확인이 필요합니다.',
		input_budget_exceeded: '저장 답변이 평가 입력 한도를 초과했습니다.',
		qa_provider_unavailable: '질의응답 평가 공급자가 응답하지 못했습니다.',
		evaluation_unavailable: '평가 모델 응답을 받지 못했습니다.',
		input_budget_or_provider_unavailable: '평가 입력 또는 공급자 응답 기한을 확인해 주세요.',
		source_unavailable: '원래 발표 기록을 불러올 수 없습니다.',
		source_mismatch: '원래 질문과 답변 기록을 확인할 수 없습니다.'
	};
	return reasons[question?.assessment_reason ?? ''] ?? 'AI 평가 결과를 아직 확인할 수 없습니다.';
}

const metricNames: Record<string, string> = {
	central_message: '메시지 명확성', message_clarity: '메시지 명확성',
	organization: '발표 구조와 흐름', structure_flow: '발표 구조와 흐름',
	supporting_material: '근거와 자료 활용', evidence_use: '근거와 자료 활용',
	cer_validity: '주장 - 근거 연결성', claim_evidence_link: '주장 - 근거 연결성',
	language_clarity: '어휘 및 표현 적절성', vocabulary_expression: '어휘 및 표현 적절성',
	gaze_delivery: '시선 처리', gaze: '시선 처리', vocal_delivery: '발화 속도', speech_rate: '발화 속도',
	slide_speech_alignment: '슬라이드 정렬도', pronunciation: '발음 정확도', filler_words: '습관어 사용', time_management: '시간 운영'
};

export function localizeMetricText(text: string, translate: (label: string) => string): string {
	return text.split(/(‘[^’]*’|“[^”]*”)/g).map((part, index) => index % 2 ? part : part.replace(/\b[a-z]+(?:_[a-z]+)*\b/g, key => metricNames[key] ? translate(metricNames[key]) : key)).join('');
}

export function displayReportWarnings(warnings: string[], translate: (label: string) => string): string[] {
	return [...new Set(warnings.map(warning => {
		const gazeCoverage = /^gaze_coverage:(\d+\/\d+)/.exec(warning);
		if (gazeCoverage) return `${translate('시선 측정 가능 구간')} ${gazeCoverage[1]}`;
		if (warning === 'gaze_delivery_score') return translate('시선 측정 데이터 일부 미제공');
		if (warning === 'ai_insight_fallback') return translate('발표 AI 서술 미완료');
		if (['slides_outline','current_slide','slide_context','slide content','slide_speech_alignment'].includes(warning)) return translate('슬라이드 정보 일부 미제공');
		const translated = localizeMetricText(warning, translate);
		return translated === warning && /^[a-z0-9_:-]+$/i.test(warning) ? translate('일부 측정 정보 미제공') : translated;
	}))];
}

export function feedbackTone(type: string) {
	return type === 'positive' ? 'positive' : type === 'warning' ? 'warning' : 'negative';
}
export function metricEnglish(key: string) {
	return key === 'engagement' ? 'Engagement' : key === 'clarity' ? 'Clarity' : 'Credibility';
}
export function qaScore(question: ReportQaQuestion) {
	if (qaAssessmentStatus(question) !== 'evaluated') return null;
	const values = Object.values(question.scores ?? {}).filter(Number.isFinite) as number[];
	return values.length ? Math.round(values.reduce((a, b) => a + b, 0) / values.length) : null;
}
export function qaMetricAverage(
	questions: ReportQaQuestion[],
	key: 'understanding' | 'clarity' | 'evidence'
) {
	const values = questions.filter(q => qaAssessmentStatus(q) === 'evaluated').map((q) => q.scores?.[key]).filter(Number.isFinite) as number[];
	return values.length ? Math.round(values.reduce((a, b) => a + b, 0) / values.length) : null;
}

export function qaCompletionMessage(feedback: ReportFeedback, language: string): string | null {
	const completion = feedback.qa_completion;
	if (!completion || completion.status === 'completed') return null;
	const en = language === 'en';
	const { requested_count: requested, generated_count: generated, answered_count: answered, reason } = completion;
	switch (completion.status) {
		case 'not_requested':
			return en ? 'Q&A was not included in this presentation.' : '이번 발표에서는 질의응답을 설정하지 않았습니다.';
		case 'unavailable':
			return en ? 'Question generation failed. Presentation feedback is available.' : '질문 생성에 실패해 질의응답을 진행하지 못했습니다. 발표 피드백은 확인할 수 있습니다.';
		case 'partial':
			return en ? `${generated} of ${requested} requested questions were available, and ${answered} were answered.` : `요청한 ${requested}개 중 ${generated}개 질문이 생성됐고 ${answered}개에 답변했습니다.`;
		case 'ended_early':
			if (reason === 'adaptive_end') return en ? `Adaptive Q&A ended after ${answered} answers.` : `적응형 질의응답이 ${answered}개 답변 후 종료됐습니다.`;
			if (reason === 'question_audio_failed') return en ? `Question audio failed. ${answered} answers were retained.` : `질문 음성을 재생할 수 없어 종료했습니다. ${answered}개 답변을 보존했습니다.`;
			if (reason === 'answer_unavailable') return en ? `Answer recording or saving failed. ${answered} answers were retained.` : `응답 녹음 또는 저장 오류로 종료했습니다. ${answered}개 답변을 보존했습니다.`;
			return en ? `Q&A ended early after ${answered} answers.` : `질의응답을 중도 종료했습니다. ${answered}개 답변을 보존했습니다.`;
	}
}
