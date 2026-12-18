<script lang="ts">
	import { copy, locale } from '$lib/odi/i18n';

	let { score, grade, variant = 'default' }: { score?: number | null; grade?: string; variant?: 'default' | 'qa' } = $props();
	const value = $derived(typeof score === 'number' && Number.isFinite(score) ? score : null);
	const offset = $derived(100 - Math.max(0, Math.min(100, value ?? 0)));
</script>

<div class="score-ring" class:qa={variant === 'qa'}>
	<svg viewBox="0 0 126 126" aria-hidden="true">
		<circle class="track" cx="63" cy="63" r={variant === 'qa' ? 58.5 : 56} />
		{#if value !== null && value > 0}
			<circle class="value" cx="63" cy="63" r={variant === 'qa' ? 58.5 : 56} pathLength="100" style:--offset={offset} />
		{/if}
	</svg>
	<div class="score-value">
		{#if value === null}
			<span>{copy($locale, '미측정')}</span>
		{:else}
			<div><strong>{value}</strong><span>/100</span></div>
			{#if grade}<small>{grade}</small>{/if}
		{/if}
	</div>
</div>

<style>
	.score-ring {
		position: relative;
		width: 126px;
		aspect-ratio: 1;
		display: grid;
		place-items: center;
		text-align: center;
	}
	.score-ring svg {
		position: absolute;
		inset: 0;
		width: 100%;
		transform: rotate(-90deg);
		fill: none;
		stroke-width: 9;
	}
	.track { stroke: #e7e9ef; }
	.value {
		stroke: var(--primary);
		stroke-dasharray: 100;
		stroke-dashoffset: var(--offset);
		animation: fill-ring 400ms ease-out;
		transition: stroke-dashoffset 400ms ease-out;
	}
	.score-value { position: relative; display: grid; gap: 2px; }
	.score-value strong { font-size: 38px; line-height: 1; }
	.score-value span { font-size: 13px; }
	.score-value small { color: var(--text-secondary); font-size: 11px; }
	.score-ring.qa .score-value strong { font-size: clamp(42px, 5vw, 86px); font-weight: 700; line-height: 1.35; }
	.score-ring.qa .score-value span { font-size: 20px; color: #000; }
	.score-ring.qa .score-value small { font: 400 24px/1.35 Pretendard, sans-serif; color: #000; }
	@keyframes fill-ring { from { stroke-dashoffset: 100; } }
	@media (prefers-reduced-motion: reduce) { .value { animation: none; transition: none; } }
</style>
