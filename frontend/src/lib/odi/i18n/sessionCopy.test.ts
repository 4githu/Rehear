import { expect, it } from 'vitest';
import { copy, sessionTitle } from './index';
import { trainingNames } from '../domain/sessionSummary';

it('covers every recommended exercise and presentation room in English', () => {
	for (const label of [...Object.values(trainingNames), '강의실', '세미나실', '학회 발표장']) {
		expect(copy('en', label)).not.toMatch(/[가-힣]/);
		expect(copy('ko', label)).toBe(label);
	}
});

it('only localizes untitled placeholders', () => {
	expect(sessionTitle('en', '제목 없는 세션')).toBe('Untitled session');
	expect(sessionTitle('ko', '제목 없는 발표')).toBe('제목 없는 발표');
	expect(sessionTitle('en', '추천 알고리즘')).toBe('추천 알고리즘');
});
