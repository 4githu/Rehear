import type { Action } from 'svelte/action';

const referenceWidth = 1517.4;
const minimumProportionalWidth = 960;
const authReferenceHeight = 600;

/** Measure the content box once for text inside the page and its shared overlays. */
export const observeTypography: Action<HTMLElement> = (element) => {
	const owner = element.closest<HTMLElement>('.odi-typography-layout') ?? element;
	const isLayout = owner !== element;
	let contentWidth = 0;

	function updateAuthScale() {
		const scale = contentWidth / referenceWidth;
		const gutter = innerHeight <= 720 ? 12 : 24;
		const fits = innerWidth > 900 && contentWidth >= minimumProportionalWidth &&
			authReferenceHeight * scale <= innerHeight - 2 * gutter;
		owner.style.setProperty('--odi-auth-font-unit', fits ? scale + 'px' : 'initial');
		owner.style.setProperty('--odi-auth-target-floor', fits ? '0px' : '44px');
	}

	const observer = new ResizeObserver(([entry]) => {
		contentWidth = entry.contentRect.width;
		const unit = contentWidth >= minimumProportionalWidth ? contentWidth / referenceWidth + 'px' : 'initial';
		if (owner.style.getPropertyValue('--odi-font-unit') !== unit) {
			owner.style.setProperty('--odi-font-unit', unit);
		}
		if (isLayout) updateAuthScale();
	});
	if (isLayout) window.addEventListener('resize', updateAuthScale);
	observer.observe(element);
	return {
		destroy() {
			observer.disconnect();
			owner.style.removeProperty('--odi-font-unit');
			if (isLayout) {
				window.removeEventListener('resize', updateAuthScale);
				owner.style.removeProperty('--odi-auth-font-unit');
				owner.style.removeProperty('--odi-auth-target-floor');
			}
		}
	};
};
