import { describe, expect, it } from 'vitest';
import { render } from 'vitest-browser-svelte';
import ReportScoreRing from './ReportScoreRing.svelte';
import '$lib/odi/styles/globals.css';

describe('responsive Q&A score ring', () => {
	const cases = [0, 1, 9, 10, 99, 100, null];

	for (const diameter of [140, 238, 278]) {
		for (const score of cases) {
			for (const grade of ['우수', '매우 안정적인 답변 수준']) {
				it('fits ' + String(score) + ' at ' + diameter + 'px with ' + grade, async () => {
					const { container } = render(ReportScoreRing, {
						variant: 'qa',
						score,
						grade
					});
					const ring = container.querySelector<HTMLElement>('.score-ring.qa')!;
					ring.style.width = diameter + 'px';
					await document.fonts.ready;

					const bounds = ring.getBoundingClientRect();
					const centerX = bounds.x + bounds.width / 2;
					const centerY = bounds.y + bounds.height / 2;
					const radius = bounds.width * 54 / 126;
					const value = ring.querySelector('.score-value')!;
					const walker = document.createTreeWalker(value, NodeFilter.SHOW_TEXT);
					const textBounds: DOMRect[] = [];
					while (walker.nextNode()) {
						const range = document.createRange();
						range.selectNodeContents(walker.currentNode);
						textBounds.push(...range.getClientRects());
					}

					expect(bounds.width).toBe(diameter);
					expect(textBounds.length).toBeGreaterThan(0);
					for (let i = 0; i < textBounds.length; i++) {
						const first = textBounds[i];
						for (const second of textBounds.slice(i + 1)) {
							const width = Math.max(0, Math.min(first.right, second.right) - Math.max(first.left, second.left));
							const height = Math.max(0, Math.min(first.bottom, second.bottom) - Math.max(first.top, second.top));
							expect(width * height).toBeLessThanOrEqual(1);
						}
					}
					for (const rect of textBounds) {
						for (const x of [rect.left, rect.right]) {
							for (const y of [rect.top, rect.bottom]) {
								expect(Math.hypot(x - centerX, y - centerY)).toBeLessThanOrEqual(radius + 1);
							}
						}
					}
				});
			}
		}
	}
});
