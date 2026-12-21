import { describe, expect, it } from 'vitest';
import {
	interviewChoices,
	isInterviewChoice,
	isInterviewDuration,
	normalizeInterviewChoice
} from './interviewSettings';

describe('interview settings compatibility', () => {
	it('normalizes equivalent historical labels and keeps canonical IDs', () => {
		expect(normalizeInterviewChoice('한국어', interviewChoices.language)).toBe('ko');
		expect(normalizeInterviewChoice('순서대로', interviewChoices.answerOrder)).toBe('sequential');
		expect(normalizeInterviewChoice('실무 면접관', interviewChoices.persona)).toBe('practical');
		expect(normalizeInterviewChoice('일대다', interviewChoices.situation)).toBe('one-to-many');
		expect(normalizeInterviewChoice('일반적', interviewChoices.style)).toBe('neutral');
		expect(normalizeInterviewChoice('ko', interviewChoices.language)).toBe('ko');
	});

	it('preserves unknown historical values and requires explicit supported choices', () => {
		const situation = normalizeInterviewChoice('직무 면접', interviewChoices.situation);
		const style = normalizeInterviewChoice('경험 중심', interviewChoices.style);
		expect(situation).toBe('직무 면접');
		expect(style).toBe('경험 중심');
		expect(isInterviewChoice(situation, interviewChoices.situation)).toBe(false);
		expect(isInterviewChoice(style, interviewChoices.style)).toBe(false);
		expect(isInterviewChoice('4', interviewChoices.count)).toBe(false);
		expect(isInterviewChoice('constructor', interviewChoices.persona)).toBe(false);
		expect(isInterviewChoice('one-to-many', interviewChoices.situation)).toBe(true);
		expect(normalizeInterviewChoice(undefined, interviewChoices.language)).toBe('');
	});

	it('accepts both major and displayed five-minute intermediate ticks', () => {
		for (const value of [10, 15, 20, 55, 60]) {
			expect(isInterviewDuration(value)).toBe(true);
		}
		for (const value of [0, 12, 65, NaN]) {
			expect(isInterviewDuration(value)).toBe(false);
		}
	});
});
