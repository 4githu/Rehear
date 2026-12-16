import type { ReportEvidence, ReportFeedback, ReportQaQuestion } from './reportTypes';

export type ReportEvidenceReference =
	| { kind: 'presentation'; segment: ReportEvidence }
	| { kind: 'answer'; question: ReportQaQuestion };

export function indexReportEvidence(feedback: ReportFeedback) {
	const evidence = new Map<string, ReportEvidenceReference>();
	for (const segment of feedback.evidence ?? []) {
		evidence.set(segment.evidence_id, { kind: 'presentation', segment });
	}
	for (const question of feedback.qa_feedback?.questions ?? []) {
		if (question.evidence_id && question.answer?.trim() && !evidence.has(question.evidence_id)) {
			evidence.set(question.evidence_id, { kind: 'answer', question });
		}
	}
	return evidence;
}

export function feedbackTone(type: string) {
	return type === 'positive' ? 'positive' : type === 'warning' ? 'warning' : 'negative';
}
export function metricEnglish(key: string) {
	return key === 'engagement' ? 'Engagement' : key === 'clarity' ? 'Clarity' : 'Credibility';
}
export function qaScore(question: ReportQaQuestion) {
	const values = Object.values(question.scores ?? {}).filter(Number.isFinite) as number[];
	return values.length ? Math.round(values.reduce((a, b) => a + b, 0) / values.length) : null;
}
export function qaMetricAverage(
	questions: ReportQaQuestion[],
	key: 'understanding' | 'clarity' | 'evidence'
) {
	const values = questions.map((q) => q.scores?.[key]).filter(Number.isFinite) as number[];
	return values.length ? Math.round(values.reduce((a, b) => a + b, 0) / values.length) : null;
}
