import { describe, expect, it } from 'vitest';
import { englishFeedback, englishSummary } from './englishFeedback';
import type { ReportFeedback } from './reportTypes';

describe('English report view', () => {
	const summary = '전체 3개 발표 구간을 종합했습니다. 강점인 organization은 유지하고 cer_validity을 중심으로 다음 연습 목표를 설정해 보세요.';
	it('keeps the segment count, strength and improvement in list and detail', () => {
		const text = englishSummary(summary, 54);
		expect(text).toContain('3 segments');
		expect(text).toContain('organization');
		expect(text).toContain('link between claims and evidence');
		expect(englishFeedback({ ai_insight: { description: summary } }).ai_insight?.description).toBe(text);
	});
	it('localizes generated copy without mutating Korean originals or evidence', () => {
		const source: ReportFeedback = {
			score: { overall_score: 54 },
			ai_insight: { title: '가장 강한 요소는 organization, 우선 개선 요소는 cer_validity입니다.',
				description: summary, strengths: [{ title: 'organization이 안정적이었습니다.',
					description: '해당 평가가 가장 높았던 대표 구간을 근거로 선정했습니다.',
					action: '같은 구성과 전달 방식을 다음 발표에서도 유지해 보세요.' }] },
			score_card: { descriptions: { clarity: '내용 명료성을 우선 개선하면 발표의 전달 효과가 크게 좋아질 수 있습니다.' } },
			detail_analysis: { content_metrics: [{ id: 'message_clarity', score: 0, reason: '평가' }] },
			timeline: [{ time_sec: 21, title: '개선 구간', description: '다시 보기', type: 'warning' }],
			qa_feedback: { summary: '질문 요약', questions: [{ question: '질문', answer: '답변', strength: '장점' }] }
		};
		const before = structuredClone(source);
		const view = englishFeedback(source);
		expect(source).toEqual(before);
		expect(view.score).toEqual(source.score);
		expect(view.qa_feedback?.questions?.[0]).toMatchObject({ question: '질문', answer: '답변' });
		expect(view.detail_analysis?.content_metrics?.[0].reason).toContain('0/100');
		expect(JSON.stringify({ ...view, qa_feedback: undefined })).not.toMatch(/[가-힣]/);
	});
	it('keeps English, handles missing data and never invents a score', () => {
		expect(englishSummary('Make eye contact.', 81)).toBe('Make eye contact.');
		expect(englishSummary('기존 요약', null)).not.toContain('/100');
		expect(englishSummary('기존 요약', 0)).toContain('0/100');
		expect(englishFeedback({}).ai_insight).toBeUndefined();
	});
});
