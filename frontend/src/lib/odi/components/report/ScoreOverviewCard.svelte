<!-- src/lib/odi/components/report/ScoreOverviewCard.svelte -->

<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import ReportCard from './ReportCard.svelte';
	import { clampScore } from './reportUtils';
	import type { ReportComparison, ReportFeedback } from './reportTypes';

	let {
		feedback,
		comparison,
		variant = 'default'
	}: {
		feedback: ReportFeedback;
		comparison?: ReportComparison;
		variant?: 'default' | 'v3';
	} = $props();

	const scores = $derived(feedback.score_card?.scores ?? {});
	const overall = $derived(feedback.score?.overall_score ?? null);
	const percentile = $derived((variant === 'v3' ? feedback.score?.presenter_percentile : feedback.score?.percentile) ?? null);
	const averageScores = $derived(
		comparison?.account_average ?? feedback.score_card?.average_scores
	);
	const hasUserScores = $derived(
		[scores.engagement, scores.clarity, scores.credibility].every((value) => Number.isFinite(value))
	);
	const hasAverageScores = $derived(
		Boolean(averageScores) &&
			[averageScores?.engagement, averageScores?.clarity, averageScores?.credibility].every(
				(value) => Number.isFinite(value)
			)
	);

	const radarValues = $derived([
		clampScore(scores.engagement),
		clampScore(scores.clarity),
		clampScore(scores.credibility)
	]);

	const averageValues = $derived([
		clampScore(averageScores?.engagement),
		clampScore(averageScores?.clarity),
		clampScore(averageScores?.credibility)
	]);

	function point(index: number, value: number, radius = variant === 'v3' ? 105 : 92) {
		const angle = -Math.PI / 2 + index * ((Math.PI * 2) / 3);
		const scaled = radius * (value / 100);
		const x = 160 + Math.cos(angle) * scaled;
		const y = 125 + Math.sin(angle) * scaled;

		return `${x},${y}`;
	}

	function polygon(values: number[]) {
		return values.map((value, index) => point(index, value)).join(' ');
	}

	function axisPoint(index: number, radius = 105) {
		const angle = -Math.PI / 2 + index * ((Math.PI * 2) / 3);
		const x = 160 + Math.cos(angle) * radius;
		const y = 125 + Math.sin(angle) * radius;

		return `${x},${y}`;
	}
</script>

{#snippet scoreLegend()}
	<div class="legend">
		{#if hasUserScores}<span><i class="dot user"></i>{tr($siteLocale, "나의 발표")}</span>{/if}
		{#if hasAverageScores}<span><i class="dot avg"></i>{tr($siteLocale, "평균 발표")} <span class="sr-only">{tr($siteLocale, '몰입도')} {averageScores?.engagement}, {tr($siteLocale, '신뢰도')} {averageScores?.credibility}, {tr($siteLocale, '명확도')} {averageScores?.clarity}</span></span>{/if}
	</div>
{/snippet}

<ReportCard padding={variant === 'v3' ? '0' : '24px'} minHeight={variant === 'v3' ? '0' : '380px'}>
	<div class:v3={variant === 'v3'} class="score-card">
		{#if variant === 'default'}<h2>{tr($siteLocale, "나의 발표 점수")}</h2>{/if}

		<div class="score-main">
			{#if percentile !== null}
				<span class="percent-chip">{$siteLocale === "en" ? `Top ${percentile}% of presenters` : `발표자 중 상위 ${percentile}%예요`}</span>
			{:else}
				<span class="percent-chip neutral" data-api-gap={variant === 'v3' ? 'report-presenter-percentile' : undefined}>{tr($siteLocale, feedback.score?.presenter_percentile_reason === 'insufficient_comparison_data' ? "비교 표본 부족" : "비교 데이터 준비 중")}</span>
			{/if}

			<div class="score-number">
				<strong>{Number.isFinite(overall) ? overall : '--'}</strong>
				{#if Number.isFinite(overall)}<span>{$siteLocale === "en" ? "pts" : "점"}</span>{/if}
			</div>
			{#if variant === 'v3'}{@render scoreLegend()}{/if}
		</div>

		<div class="radar-wrap">
			<svg class="radar" viewBox={variant === 'v3' ? '58 11 204 177' : '0 0 320 250'} role="img" aria-label={tr($siteLocale, "발표 점수 레이더 그래프")}>
				<polygon
					class="grid"
					points={`${axisPoint(0, 105)} ${axisPoint(1, 105)} ${axisPoint(2, 105)}`}
				/>
				<polygon
					class="grid dashed"
					points={`${axisPoint(0, 78)} ${axisPoint(1, 78)} ${axisPoint(2, 78)}`}
				/>
				<polygon
					class="grid dashed"
					points={`${axisPoint(0, 52)} ${axisPoint(1, 52)} ${axisPoint(2, 52)}`}
				/>
				<polygon
					class="grid dashed"
					points={`${axisPoint(0, 26)} ${axisPoint(1, 26)} ${axisPoint(2, 26)}`}
				/>

				<line class="axis" x1="160" y1="125" x2="160" y2="20" />
				<line class="axis" x1="160" y1="125" x2="70" y2="178" />
				<line class="axis" x1="160" y1="125" x2="250" y2="178" />

				{#if hasAverageScores}
					{#key polygon(averageValues)}
						<polygon class="average-polygon" points={polygon(averageValues)} />
					{/key}
				{/if}
				{#if hasUserScores}
					{#key polygon(radarValues)}
						<polygon class="user-polygon" points={polygon(radarValues)} />
					{/key}
				{/if}
			</svg>

			<div class="radar-label top">{tr($siteLocale, "몰입도")} {scores.engagement ?? '--'}</div>
			<div class="radar-label left">{tr($siteLocale, "신뢰도")} {scores.credibility ?? '--'}</div>
			<div class="radar-label right">{tr($siteLocale, "명확도")} {scores.clarity ?? '--'}</div>

			{#if variant === 'default'}{@render scoreLegend()}{/if}
		</div>
	</div>
</ReportCard>

<style>
	.score-card {
		position: relative;
		height: 332px;
		display: flex;
		flex-direction: column;
	}

	.score-card.v3 {
		display: grid;
		grid-template-columns: minmax(0, .44fr) minmax(0, 1.56fr);
		column-gap: 24px;
		height: auto;
	}

	.score-card.v3 .score-main {
		margin-top: 0;
		padding-left: 3px;
	}

	.score-card.v3 .score-number strong {
		font-size: var(--odi-font-128, clamp(54px, 9cqi, 128px));
		line-height: 1.2;
	}

	.score-card.v3 .radar-wrap {
		grid-column: 2;
		grid-row: 1;
		position: relative;
		inset: auto;
		width: min(100%, 820px);
		height: auto;
		margin: 0;
		padding: 40px 0 28px;
		transform: none;
	}

	.score-card.v3 .radar {
		width: 100%;
		height: auto;
	}

	.score-card.v3 .radar-label {
		font-size: var(--odi-font-28, clamp(12px, 2cqi, 28px));
	}

	.score-card.v3 .radar-label.top {
		top: 8px;
		left: 50%;
		transform: translateX(-50%);
	}

	.score-card.v3 .radar-label.left {
		left: 0;
		bottom: 16px;
	}

	.score-card.v3 .radar-label.right {
		right: 0;
		bottom: 16px;
	}

	.score-card.v3 .legend {
		position: static;
		margin-top: clamp(12px, 4cqi, 50px);
		flex-direction: column;
		font-size: var(--odi-font-24, clamp(14px, 1.6cqi, 24px));
	}

	h2 {
		color: var(--brand-black);
		font-size: var(--odi-font-20, 20px);
		font-weight: var(--font-bold);
	}

	.score-main {
		margin-top: var(--space-4);
		display: flex;
		flex-direction: column;
		align-items: flex-start;
	}

	.percent-chip {
		padding: 8px;
		border-radius: var(--radius-sm);
		background: rgba(0, 51, 255, 0.05);
		color: var(--primary);
		font-size: var(--odi-font-13, 13px);
		font-weight: var(--font-medium);
	}
	.score-card.v3 .percent-chip {
		padding: 10px 8px;
		font-size: var(--odi-font-24, clamp(13px, 2cqi, 24px));
	}
	.score-card.v3 .score-number span {
		padding-bottom: 12px;
		font-size: var(--odi-font-40, clamp(20px, 3cqi, 40px));
	}

	.percent-chip.neutral {
		background: var(--cool-grey-light);
		color: var(--text-secondary);
	}

	.score-number {
		display: flex;
		align-items: flex-end;
		gap: var(--space-1);
		color: var(--primary);
	}

	.score-number strong {
		font-size: var(--odi-font-42, 42px);
		font-weight: var(--font-bold);
		line-height: 1;
	}

	.score-number span {
		font-size: var(--odi-font-24, 24px);
		font-weight: var(--font-medium);
	}

	.radar-wrap {
		position: absolute;
		left: 50%;
		top: 76px;
		width: 320px;
		height: 230px;
		transform: translateX(-50%);
	}

	.radar {
		width: 320px;
		height: 250px;
	}

	.grid,
	.axis {
		fill: none;
		stroke: #caced9;
		stroke-width: 1;
	}

	.average-polygon {
		fill: rgba(207, 255, 94, 0.22);
		stroke: #9fe300;
		stroke-width: 1.2;
	}

	.user-polygon {
		fill: rgba(0, 51, 255, 0.3);
		stroke: var(--primary);
		stroke-width: 1.5;
	}
	.user-polygon, .average-polygon {
		transform-box: view-box;
		transform-origin: 50% 50%;
		animation: plot-score 400ms ease-out;
	}
	.score-card.v3 :is(.grid, .axis, .user-polygon, .average-polygon) { vector-effect: non-scaling-stroke; }
	.score-card.v3 .grid { stroke-width: .83; }
	.score-card.v3 .grid.dashed { stroke-dasharray: 11 10; }
	.score-card.v3 .axis { stroke-width: .67; }
	.score-card.v3 .average-polygon { fill: rgb(159 227 0 / 15%); stroke-width: 1; }
	.score-card.v3 .user-polygon { stroke-width: 1.16; }
	.score-card.v3 :is(.user-polygon, .average-polygon) { transform-origin: 50% 64.4068%; }
	@keyframes plot-score { from { transform: scale(0); opacity: 0; } }
	@media (prefers-reduced-motion: reduce) { .user-polygon, .average-polygon { animation: none; } }

	.radar-label {
		position: absolute;
		color: var(--brand-black);
		font-size: var(--odi-font-14, 14px);
		font-weight: var(--font-medium);
	}

	.radar-label.top {
		left: 135px;
		top: 0;
	}

	.radar-label.left {
		left: 0;
		bottom: 8px;
	}

	.radar-label.right {
		right: 0;
		bottom: 8px;
	}

	.legend {
		position: absolute;
		right: 0;
		top: 32px;
		display: flex;
		flex-direction: column;
		gap: var(--space-1);
		color: var(--text-secondary);
		font-size: var(--odi-font-13, 13px);
		font-weight: var(--font-medium);
	}

	.legend span {
		display: flex;
		align-items: center;
		gap: var(--space-2);
	}

	.dot {
		width: 8px;
		height: 8px;
		border-radius: var(--radius-full);
	}

	.dot.user {
		background: var(--primary);
	}

	.dot.avg {
		background: var(--lime);
	}
	.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }

	@container (min-width: 1100px) {
		.score-card.v3 .score-main { padding-top: 2px; }
		.score-card.v3 .score-number { margin-top: 4px; gap: 2px; }
		.score-card.v3 .score-number strong { letter-spacing: -.01em; }
		.score-card.v3 .score-number span { padding-bottom: 0; letter-spacing: -.01em; }
		.score-card.v3 .radar-label { letter-spacing: -.01em; }
		.score-card.v3 .radar-label.top { top: 10px; transform: translateX(calc(-50% + 4px)); }
		.score-card.v3 .radar-label.left { left: auto; right: calc(100% - 8px); bottom: 55px; }
		.score-card.v3 .radar-label.right { right: auto; left: calc(100% - 20px); bottom: 64px; }
		.score-card.v3 .radar-label.left,
		.score-card.v3 .radar-label.right { white-space: nowrap; }
	}

	/* 카드 폭이 좁아지면 절대 위치 레이더를 문서 흐름으로 되돌립니다. */
	@container (max-width: 540px) {
		.score-card {
			height: auto;
			min-height: 0;
		}

		.radar-wrap {
			position: relative;
			left: auto;
			top: auto;
			width: min(320px, 100%);
			height: 230px;
			margin: 10px auto 0;
			transform: none;
		}

		.radar {
			width: 100%;
			height: 250px;
		}

		.score-card.v3 {
			display: flex;
		}

		.score-card.v3 .radar-wrap {
			left: auto;
			top: auto;
			width: 100%;
			height: auto;
		}

		.score-card.v3 .radar {
			height: auto;
		}

		.score-card.v3 .radar-label {
			position: static;
			display: inline-block;
			margin: 0 4px 4px 0;
			transform: none;
		}

		.score-card.v3 .radar-label.top {
			transform: none;
		}

		.score-card.v3 .legend {
			right: 0;
			top: 38px;
		}
	}
</style>
