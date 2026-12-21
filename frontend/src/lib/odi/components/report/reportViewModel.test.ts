import { describe, expect, it } from 'vitest';
import { indexReportEvidence, localizeMetricText, qaMetricAverage, qaScore, questionEvidenceIds, verifiedAnswerQuote, qaCompletionMessage } from './reportViewModel';

const first = { question_index: 0, answer: '실제 답변의 근거입니다.', answer_quote: '답변의 근거', evidence_id: 'qa-0', evidence_ids: ['qa-0'], assessment_status: 'evaluated' as const, scores: { understanding: 75 } };
const failed = { question_index: 1, answer: '다른 답변입니다.', answer_quote: first.answer_quote, evidence_id: 'qa-1', evidence_ids: ['qa-0'], assessment_status: 'failed' as const, scores: { understanding: 100 } };

describe('report evidence and coverage', () => {
	it('shows only verified same-answer quotations and prevents cross-question links', () => {
		expect(verifiedAnswerQuote(first)).toBe('답변의 근거');
		expect(verifiedAnswerQuote(failed)).toBeNull();
		expect(questionEvidenceIds(failed)).toEqual([]);
		const index = indexReportEvidence({qa_feedback:{questions:[first,failed]}});
		expect(index.get('qa-0')).toMatchObject({kind:'answer',quote:'답변의 근거'});
		expect(index.get('qa-1')).toMatchObject({kind:'answer',quote:null});
	});
	it('excludes failed questions from a partial score and localizes internal metric labels', () => {
		expect(qaScore(failed)).toBeNull();
		expect(qaMetricAverage([first,failed], 'understanding')).toBe(75);
		expect(localizeMetricText('language_clarity 및 supporting_material', label => label)).toBe('어휘 및 표현 적절성 및 근거와 자료 활용');
	});
});

describe('Q&A completion states', () => {
  it('distinguishes intentional zero questions, unavailable generation and partial or adaptive completion', () => {
    const counts = { requested_count: 2, generated_count: 1, answered_count: 1 };
    expect(qaCompletionMessage({qa_completion:{...counts,status:'not_requested'}},'ko')).toContain('설정하지');
    expect(qaCompletionMessage({qa_completion:{...counts,status:'unavailable'}},'ko')).toContain('질문 생성에 실패');
    expect(qaCompletionMessage({qa_completion:{...counts,status:'partial'}},'ko')).toContain('2개 중 1개');
    expect(qaCompletionMessage({qa_completion:{...counts,status:'ended_early',reason:'adaptive_end'}},'ko')).toContain('적응형');
    expect(qaCompletionMessage({qa_completion:{...counts,status:'completed'}},'ko')).toBeNull();
    expect(qaCompletionMessage({},'ko')).toBeNull();
  });
});
