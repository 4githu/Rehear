<!-- src/lib/odi/components/report/AudienceReactionCard.svelte -->

<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
 import { locale, copy } from "$lib/odi/i18n";
	import type { AudienceGraphPoint, ReportFeedback } from './reportTypes';
	import { Exclude, sentiment_satisfied, sms } from '$lib/odi/icons';

	let {
		feedback,
		variant = 'default',
		visibleSeries = ['E', 'V', 'C'],
		selectedTime = null,
		showHeader = true
	}: {
		feedback: ReportFeedback;
		variant?: 'default' | 'timeline';
		visibleSeries?: ('E' | 'V' | 'C')[];
		selectedTime?: number | null;
		showHeader?: boolean;
	} = $props();

	const graph = $derived((feedback.audience_analysis?.graph ?? []).filter((point) =>
		Number.isFinite(point.time_sec) && point.time_sec >= 0 &&
		Number.isFinite(point.E) && Number.isFinite(point.V) && Number.isFinite(point.C)
	));
	const events = $derived(feedback.audience_analysis?.events ?? []);
	const maxTime = $derived(graph.reduce((time, point) => Math.max(time, point.time_sec), 1));
	const minIntensity = $derived(graph.some(({ E, V, C }) => E < 0 || V < 0 || C < 0) ? -1 : 0);
	const xTicks = $derived.by(() => {
		if (variant !== 'timeline' || maxTime < 900) return [0, maxTime / 3, (maxTime * 2) / 3, maxTime];
		const interval = Math.max(300, Math.ceil(maxTime / (7 * 300)) * 300);
		const ticks = Array.from({ length: Math.floor(maxTime / interval) + 1 }, (_, index) => index * interval);
		const remainder = maxTime - ticks[ticks.length - 1];
		if (remainder === 0) return ticks;
		if (remainder < interval / 2) return [...ticks.slice(0, -1), maxTime];
		return [...ticks, maxTime];
	});
	const plotBottom = $derived(variant === 'timeline' ? 150 : 160);
	const chartId = $props.id();
	let showValues = $state(false);
	const series = $derived(([
		{ key: 'E', label: copy($locale, '시선 응시') },
		{ key: 'V', label: copy($locale, '질문 생성') },
		{ key: 'C', label: copy($locale, '긍정 반응') }
	] as const).filter(({ key }) => visibleSeries.includes(key)));
	const timelineEvents = $derived((feedback.timeline ?? []).filter((event) => event.time_sec >= 0 && event.time_sec <= maxTime));

	function formatTime(seconds: number) {
		const rounded = Math.max(0, Math.round(seconds));
		return `${String(Math.floor(rounded / 60)).padStart(2, '0')}:${String(rounded % 60).padStart(2, '0')}`;
	}

	function pointY(value: number) {
		return plotBottom - ((value - minIntensity) / (1 - minIntensity)) * 150;
	}

	function pathFor(points: AudienceGraphPoint[], key: 'E' | 'V' | 'C') {
		if (points.length === 0) return '';

		const width = 430;

		return points
			.map((point, index) => {
				const x = (point.time_sec / maxTime) * width;
				const y = pointY(point[key]);
				const command = index === 0 ? 'M' : 'L';

				return `${command} ${x.toFixed(2)} ${y.toFixed(2)}`;
			})
			.join(' ');
	}
	function areaFor(points: AudienceGraphPoint[], key: 'E' | 'V' | 'C') {
		return `${pathFor(points, key)} L 430 ${plotBottom} L ${(points[0].time_sec / maxTime) * 430} ${plotBottom} Z`;
	}
	function intensityAt(time: number, key: 'E' | 'V' | 'C') {
		const nextIndex = graph.findIndex((point) => point.time_sec >= time);
		if (nextIndex < 0) return graph[graph.length - 1]?.[key];
		const next = graph[nextIndex];
		const previous = graph[nextIndex - 1];
		if (!previous || previous.time_sec === next.time_sec) return next[key];
		return previous[key] + (next[key] - previous[key]) * (time - previous.time_sec) / (next.time_sec - previous.time_sec);
	}

	const summaryCards = $derived(
		events.slice(0, 3).map((event, index) => ({
			type: event.type === 'positive' ? 'positive' : index === 0 ? 'eye' : 'question',
			icon: event.type === 'positive' ? sentiment_satisfied : index === 0 ? Exclude : sms,
			title: event.label,
			description: $locale === 'en' ? `Audience reactions changed at ${formatTime(event.time_sec)}.` : `${formatTime(event.time_sec)} 구간에서 청중 반응 변화가 감지되었어요.`
		}))
	);
</script>

<div class:timeline={variant === 'timeline'} class:compact-header={!showHeader} class="audience-shell">
	{#if graph.length === 0 && summaryCards.length === 0}
		<div class="audience-empty">
			<strong>{tr($siteLocale, "청중 반응 분석")}</strong>
			<p>{tr($siteLocale, "청중 반응 데이터가 아직 생성되지 않았습니다.")}</p>
		</div>
	{:else}
		<div class="audience-card">
			<section class="chart-area">
				{#if showHeader}<div class="chart-header">
					<h2>{tr($siteLocale, "청중 반응 분석")}</h2>

					<div class="legend">
						{#each series as { key, label } (key)}
							<span><i class={`dot ${key.toLowerCase()}`}></i>{label}</span>
						{/each}
					</div>
				</div>{/if}

				{#if graph.length > 0}
				<div class="chart-wrap">
					<div class="y-labels">
						<span>100</span>
						<span>{(1 + minIntensity) * 50}</span>
						<span>{minIntensity * 100}{variant === 'timeline' ? '(%)' : ''}</span>
					</div>

					<svg viewBox={variant === 'timeline' ? '0 0 430 150' : '0 0 430 170'} preserveAspectRatio={variant === 'timeline' ? 'none' : 'xMidYMid meet'} class="line-chart" role="img" aria-label={tr($siteLocale, "청중 반응 그래프")}>
						{#if variant === 'timeline'}
							<defs>
								<radialGradient id={`${chartId}-E`} cx=".48825" cy=".19262" r=".64753">
									<stop offset="0" stop-color="#0050ff" stop-opacity=".4" />
									<stop offset="1" stop-color="#0050ff" stop-opacity="0" />
								</radialGradient>
								<radialGradient id={`${chartId}-V`} cx=".29577" cy="-.89333" r=".83696">
									<stop offset=".516" stop-color="#807dfe" stop-opacity=".7" />
									<stop offset=".97679" stop-color="#4d4b98" stop-opacity="0" />
								</radialGradient>
								<radialGradient id={`${chartId}-C`} cx=".3342" cy="-.1573" r="1.76642">
									<stop offset=".13186" stop-color="#9fe300" stop-opacity=".3" />
									<stop offset=".49967" stop-color="#9fe300" stop-opacity="0" />
								</radialGradient>
							</defs>
						{/if}
						{#if variant === 'timeline'}
							{#each Array.from({ length: 11 }, (_, index) => index * 15) as tick (tick)}
								<line class="grid" class:dashed={tick !== 0 && tick !== 75 && tick !== 150} x1="0" y1={tick} x2="430" y2={tick} />
							{/each}
							{#each xTicks.slice(0, -1) as tick, index (tick)}
								<line class="grid" x1={tick / maxTime * 430} y1="0" x2={tick / maxTime * 430} y2="150" />
								{#each [1, 2, 3] as subdivision (subdivision)}
									{@const x = (tick + (xTicks[index + 1] - tick) * subdivision / 4) / maxTime * 430}
									<line class="grid dashed" x1={x} y1="0" x2={x} y2="150" />
								{/each}
							{/each}
						{:else}
							<line class="grid" x1="0" y1="10" x2="430" y2="10" />
							<line class="grid" x1="0" y1="85" x2="430" y2="85" />
							<line class="grid" x1="0" y1="160" x2="430" y2="160" />
						{/if}

						{#if variant === 'timeline' && graph.length > 1}
							{#each series as { key } (key)}
								{@const areaPath = areaFor(graph, key)}
								{#key areaPath}<path class="graph-area" d={areaPath} fill={`url(#${chartId}-${key})`} />{/key}
							{/each}
						{/if}
						{#each series as { key } (key)}
							{#if graph.length === 1}
								<circle class={`point ${key.toLowerCase()}`} cx={(graph[0].time_sec / maxTime) * 430} cy={pointY(graph[0][key])} r="4" />
							{:else}
								{@const linePath = pathFor(graph, key)}
								{#key linePath}<path class={`line ${key.toLowerCase()}`} d={linePath} pathLength="100" />{/key}
							{/if}
						{/each}
						{#if variant === 'timeline' && selectedTime !== null && selectedTime >= 0 && selectedTime <= maxTime && series[0]}
							{@const selectedX = selectedTime / maxTime * 430}
							<line class="selected-time" x1={selectedX} x2={selectedX} y1="0" y2="150" />
							{#each timelineEvents as event}
								{@const x = event.time_sec / maxTime * 430}
								{@const intensity = intensityAt(event.time_sec, series[0].key)}
								{#if intensity != null}<line class="event-point" class:chosen={event.time_sec === selectedTime} x1={x} x2={x + 0.01} y1={pointY(intensity)} y2={pointY(intensity)} />{/if}
							{/each}
						{/if}
					</svg>

					<div class="x-labels">
						{#each xTicks as tick}
							<span style:left={variant === 'timeline' ? `${tick / maxTime * 100}%` : undefined}>{formatTime(tick)}</span>
						{/each}
					</div>
				</div>
				<details class="graph-data" ontoggle={(event) => (showValues = event.currentTarget.open)}>
					<summary>{$locale === 'en' ? 'View graph values' : '그래프 수치 보기'}</summary>
					{#if showValues}
					<table>
						<thead><tr><th scope="col">{$locale === 'en' ? 'Time' : '시간'}</th>{#each series as { key, label } (key)}<th scope="col">{label}</th>{/each}</tr></thead>
						<tbody>{#each graph as point}<tr><th scope="row">{formatTime(point.time_sec)}</th>{#each series as { key } (key)}<td>{Math.round(point[key] * 100)}</td>{/each}</tr>{/each}</tbody>
					</table>
					{/if}
				</details>
				{:else}
					<p>{copy($locale, '청중 반응 데이터가 아직 생성되지 않았습니다.')}</p>
				{/if}
			</section>

			<section class="summary-list">
				{#each summaryCards as card}
					<article class="summary-card">
						<div class={`summary-icon ${card.type}`}>
							<img src={card.icon} alt="" aria-hidden="true" />
						</div>

						<div>
							<strong>{card.title}</strong>
							<p>{card.description}</p>
						</div>
					</article>
				{/each}
			</section>
		</div>
	{/if}
</div>

<style>
	.graph-data { margin-top: 12px; color: var(--text-secondary); font-size: var(--odi-font-13, 13px); }
	.graph-data summary { cursor: pointer; }
	.graph-data table { width: 100%; margin-top: 8px; border-collapse: collapse; table-layout: fixed; }
	.graph-data th, .graph-data td { padding: 4px; border-bottom: 1px solid #e3e5ee; text-align: left; overflow-wrap: anywhere; }
	.line { animation: reveal-line 420ms ease-out; }
	.graph-area { animation: reveal-area 420ms ease-out; }
	.point.e { fill: #516dff; }
	.point.v { fill: #a25ed9; }
	.point.c { fill: #56a981; }
	@keyframes reveal-line { from { stroke-dasharray: 100; stroke-dashoffset: 100; } to { stroke-dasharray: 100; stroke-dashoffset: 0; } }
	@keyframes reveal-area { from { opacity: 0; } }
	@media (prefers-reduced-motion: reduce) { .line, .graph-area { animation: none; } }
	.audience-shell {
		container-type: inline-size;
		min-width: 0;
	}

	.audience-card {
		display: grid;
		grid-template-columns: minmax(320px, 1.25fr) minmax(220px, 0.75fr);
		gap: var(--space-6);
		align-items: center;
	}

	.audience-shell.timeline .audience-card {
		grid-template-columns: minmax(0, 1fr);
	}

	.audience-shell.timeline .summary-list {
		display: none;
	}

	.audience-shell.timeline .line-chart,
	.audience-shell.timeline .y-labels {
		height: 230px;
	}
	.audience-shell.timeline .grid,
	.audience-shell.timeline .line {
		vector-effect: non-scaling-stroke;
	}
	.audience-shell.timeline .grid { stroke: #d4d6e2; stroke-dasharray: none; }
	.audience-shell.timeline .grid.dashed { stroke-dasharray: 11 10; }
	.audience-shell.timeline .line { stroke-width: 1.2; }
	.audience-shell.timeline .line.e { stroke: #0033ff; stroke-width: 1.12; }
	.audience-shell.timeline .line.v { stroke: #4522c4; stroke-width: 1.12; }
	.audience-shell.timeline .line.c { stroke: #9fe300; stroke-width: .93; }
	.selected-time { stroke: #0033ff; stroke-width: 1.5; vector-effect: non-scaling-stroke; }
	.event-point { stroke: #0033ff; stroke-opacity: .5; stroke-width: 14; stroke-linecap: round; vector-effect: non-scaling-stroke; }
	.event-point.chosen { stroke-opacity: 1; }
	.audience-shell.timeline .x-labels { position: relative; display: block; height: 24px; }
	.audience-shell.timeline .x-labels span { position: absolute; white-space: nowrap; transform: translateX(-50%); }
	.audience-shell.timeline .x-labels span:first-child { transform: none; }
	.audience-shell.timeline .x-labels span:last-child { transform: translateX(-100%); }
	.compact-header .chart-area { gap: 12px; }
	.compact-header .chart-wrap { grid-template-columns: minmax(38px, max-content) minmax(0, 1fr); column-gap: 13px; row-gap: 8px; }
	.compact-header .x-labels,
	.compact-header .y-labels { font: 500 var(--odi-font-20, 20px)/1.2 Pretendard, sans-serif; color: #81838f; }
	.compact-header .y-labels span { white-space: nowrap; }
	.compact-header .y-labels span:first-child { transform: translateY(-50%); }
	.compact-header .y-labels span:last-child { transform: translateY(50%); white-space: nowrap; }
	.compact-header .graph-data { align-self: flex-end; margin-top: 0; }
	@container (max-width: 650px) {
		.audience-shell.timeline .x-labels span:nth-child(even):not(:last-child) { visibility: hidden; }
		.compact-header .x-labels, .compact-header .y-labels { font-size: var(--odi-font-20, 13px); }
	}
	@container (max-width: 380px) {
		.audience-shell.timeline .x-labels span:not(:first-child):not(:nth-child(4)):not(:last-child) { visibility: hidden; }
		.audience-shell.timeline .x-labels span:nth-child(4) { visibility: visible; }
	}

	.audience-empty {
		min-height: 340px;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: var(--space-2);
		border: 1px dashed var(--cool-grey-light-active);
		border-radius: var(--radius-sm);
		color: var(--text-secondary);
		text-align: center;
	}

	.audience-empty strong {
		color: var(--brand-black);
		font-size: var(--odi-font-18, 18px);
	}

	.chart-area {
		display: flex;
		flex-direction: column;
		gap: var(--space-6);
	}

	.chart-header {
		display: flex;
		align-items: center;
		gap: var(--space-8);
	}

	h2 {
		color: var(--brand-black);
		font-size: var(--odi-font-20, 20px);
		font-weight: var(--font-bold);
	}

	.legend {
		display: flex;
		align-items: center;
		gap: var(--space-4);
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

	.dot.e {
		background: var(--primary);
	}

	.dot.v {
		background: var(--purple-dark);
	}

	.dot.c {
		background: var(--lime);
	}

	.chart-wrap {
		position: relative;
		display: grid;
		grid-template-columns: 32px 1fr;
		gap: var(--space-3);
	}

	.y-labels {
		height: 170px;
		display: flex;
		flex-direction: column;
		justify-content: space-between;
		align-items: flex-end;
		color: var(--text-secondary);
		font-size: var(--odi-font-13, 13px);
		font-weight: var(--font-medium);
	}

	.line-chart {
		width: 100%;
		height: 170px;
		overflow: visible;
	}

	.grid {
		stroke: #e4e7ef;
		stroke-width: 1;
		stroke-dasharray: 4 4;
	}

	.line {
		fill: none;
		stroke-width: 2;
		stroke-linecap: round;
		stroke-linejoin: round;
	}

	.line.e {
		stroke: var(--primary);
	}

	.line.v {
		stroke: var(--purple-dark);
	}

	.line.c {
		stroke: var(--lime);
	}

	.x-labels {
		grid-column: 2;
		display: flex;
		justify-content: space-between;
		color: var(--text-secondary);
		font-size: var(--odi-font-13, 13px);
		font-weight: var(--font-medium);
	}

	.summary-list {
		min-width: 0;
		display: flex;
		flex-direction: column;
		gap: var(--space-5);
	}

	.summary-card {
		display: flex;
		align-items: center;
		gap: var(--space-3);
	}

	.summary-card > div:last-child {
		min-width: 0;
	}

	.summary-icon {
		width: 42px;
		height: 42px;
		border-radius: var(--radius-full);
		flex-shrink: 0;
		display: grid;
		place-items: center;
	}

	.summary-icon img {
		width: 24px;
		height: 24px;
		object-fit: contain;
	}

	.summary-icon.eye img {
		width: 26px;
		height: 18px;
	}

	.summary-icon.eye {
		background: rgba(0, 51, 255, 0.15);
	}

	.summary-icon.question {
		background: rgba(128, 125, 254, 0.15);
	}

	.summary-icon.positive {
		background: rgba(159, 227, 0, 0.15);
	}

	.summary-card strong {
		color: var(--brand-black);
		font-size: var(--odi-font-15, 15px);
		font-weight: var(--font-bold);
		line-height: 135%;
	}

	.summary-card p {
		margin-top: 4px;
		color: var(--text-secondary);
		font-size: var(--odi-font-14, 14px);
		font-weight: var(--font-medium);
		line-height: 135%;
	}

	/* 이 카드는 큰 화면 안에서도 좁은 열에 놓일 수 있으므로 viewport가 아닌 카드 폭을 봅니다. */
	@container (max-width: 580px) {
		.audience-card {
			grid-template-columns: 1fr;
		}
	}

	@container (max-width: 600px) {
		.chart-header,
		.legend {
			flex-wrap: wrap;
		}

		.summary-card strong {
			font-size: var(--odi-font-15, 14px);
		}
	}
</style>
