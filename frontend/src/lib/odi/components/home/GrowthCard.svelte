<script lang="ts">
 import { locale, copy } from "$lib/odi/i18n";
	import type { SessionSummary } from '$lib/odi/domain/sessionSummary';
	import { shortDate } from '$lib/odi/domain/sessionSummary';
	import { reportTrendingUp as Trend } from '$lib/odi/icons';
	let { rows, sample = false }: { rows: Pick<SessionSummary, 'id' | 'date' | 'evc'>[]; sample?: boolean } = $props();
	const chartId = $props.id();
	const points = $derived((sample ? rows.slice(0, 13) : rows).toReversed());
	const displayedDates = $derived.by(() => {
		if (sample) return points.filter((_, index) => index % 3 === 0);
		const dates = new Set<string>();
		const dailyPoints = points.filter((point) => {
			const day = displayDate(point.date);
			if (dates.has(day)) return false;
			dates.add(day);
			return true;
		});
		if (dailyPoints.length <= 5) return dailyPoints;
		return Array.from({ length: 5 }, (_, index) => dailyPoints[Math.round(index * (dailyPoints.length - 1) / 4)]);
	});
	const axes = $derived([
		{ id: 'engagement', label: copy($locale, "몰입도"), color: '#03f', fill: '#0050ff', cx: .48825, cy: .19262, radius: .64754, start: 0, end: 1, opacity: .4 },
		{ id: 'credibility', label: copy($locale, "신뢰도"), color: '#9fe300', fill: '#9fe300', cx: .30418, cy: -.03158, radius: 1.36364, start: .13186, end: .43994, opacity: .3 },
		{ id: 'clarity', label: copy($locale, "명확도"), color: '#4522c4', fill: '#807dfe', cx: .65881, cy: -.22764, radius: 1.26964, start: .12753, end: .38891, opacity: .3 }
	] as const);
	const plotLeft = 32;
	const plotRight = 490;
	const plotBottom = 136;
	const scoreY = (score: number) => plotBottom - Math.max(0, Math.min(100, score)) * 1.18;
	const pointX = (index: number) => {
		const first = Date.parse(points[0]?.date ?? '');
		const last = Date.parse(points.at(-1)?.date ?? '');
		const time = Date.parse(points[index]?.date ?? '');
		const ratio = !sample && last > first && Number.isFinite(time)
			? (time - first) / (last - first)
			: index / Math.max(1, points.length - 1);
		return plotLeft + ratio * (plotRight - plotLeft);
	};
	const displayDate = (date: string) => new Intl.DateTimeFormat('en-US', { month: 'numeric', day: 'numeric', timeZone: 'Asia/Seoul' }).format(new Date(date));
	const changes = $derived(axes.flatMap((axis) => {
		const values = points.map((point) => point.evc[axis.id]).filter((score): score is number => score !== null);
		return values.length > 1 ? [{ label: axis.label, before: values[0], after: values.at(-1)! }] : [];
	}));
	function path(key: 'engagement' | 'credibility' | 'clarity') {
		let active = false;
		return points
			.map((p, i) => {
				const n = p.evc[key];
				if (n === null) {
					active = false;
					return '';
				}
				const command = active ? 'L' : 'M';
				active = true;
				return `${command}${pointX(i)},${scoreY(n)}`;
			})
			.join(' ');
	}
	const hasScores = $derived(points.some((point) => axes.some((axis) => point.evc[axis.id] !== null)));
</script>

<section class="surface">
	<div class="section-head">
		<h2>{$locale === 'en' ? 'E/V/C analysis' : 'E/V/C 요소 분석'}</h2>
		<a class="period" href="/report" aria-label={copy($locale, "상세 보기 ›")}>{$locale === 'en' ? 'Last two weeks' : '최근 2주'} <span aria-hidden="true">⌄</span></a>
	</div>
	{#if hasScores}
	<div class="legend">
		{#each axes as axis, rowIndex0 (rowIndex0)}<span
				><i style:background={axis.color}></i>{axis.label}</span
			>{/each}
	</div>
	<div class="chart" role="img" aria-label={$locale === 'en' ? 'Engagement, credibility and clarity over the last two weeks' : '최근 2주 몰입도 신뢰도 명확도 점수 추이'}>
	<svg viewBox="0 0 502 142">
		<defs>
			<pattern id={chartId + '-grid'} width="28.625" height="11.8" patternUnits="userSpaceOnUse" x={plotLeft} y={scoreY(100)}>
				<path d="M0 0h28.625 M0 0v11.8" fill="none" stroke="#d4d6e2" stroke-width="1" stroke-dasharray="8 5" />
			</pattern>
			{#each axes as axis (axis.id)}
				<radialGradient id={chartId + '-' + axis.id} cx={axis.cx} cy={axis.cy} r={axis.radius}>
					<stop offset={axis.start} stop-color={axis.fill} stop-opacity={axis.opacity} />
					<stop offset={axis.end} stop-color={axis.fill} stop-opacity="0" />
				</radialGradient>
			{/each}
		</defs>
		<rect x={plotLeft} y={scoreY(100)} width={plotRight - plotLeft} height={plotBottom - scoreY(100)} fill={'url(#' + chartId + '-grid)'} />
		<path d={`M${plotLeft} ${scoreY(100)}v118h${plotRight - plotLeft}`} stroke="#caced9" fill="none" />
		{#each axes as axis (axis.id)}
			{@const linePath = path(axis.id)}
			{#if points.length > 1 && points.every(point => point.evc[axis.id] !== null)}
				<path d={linePath + ` L${pointX(points.length - 1)},${plotBottom} L${plotLeft},${plotBottom}Z`} fill={'url(#' + chartId + '-' + axis.id + ')'} />
			{/if}
			{#key linePath}
			<path
				d={linePath}
				fill="none"
				stroke={axis.color}
				stroke-width="1.2"
				pathLength="100"
				class="trend-line"
			/>
			{/key}
			{#if points.length === 1 && points[0].evc[axis.id] !== null}
				<circle cx={pointX(0)} cy={scoreY(points[0].evc[axis.id] ?? 0)} r="2.5" fill={axis.color} />
			{/if}
		{/each}
	</svg>
	{#each [0, 50, 100] as n (n)}
		<span class="chart-axis" style:top={`${Math.min(130, scoreY(n) + 1) / 142 * 100}%`}>{n}</span>
	{/each}
	</div>
	<div class="dates">
		{#each displayedDates as point (point.id)}<span style:left={`${((pointX(points.indexOf(point)) - plotLeft) / (plotRight - plotLeft)) * 100}%`}>{displayDate(point.date)}</span>{/each}
	</div>
	<div class="trend">
		<img src={Trend} alt="" />
		<div>
			{#if sample}
				<strong>{copy($locale, '전반적인 전달력이 꾸준히 향상하고 있어요!')}</strong>
				<p>{copy($locale, '몰입도와 신뢰도가 최근 눈에 띄게 개선되었어요. 시선 처리와 메시지 구조가 더 명확해진 영향이에요. 다음 단계로는 표현의 생동감을 올려 명확도를 성장한다면 설득력이 한층 강화될 거예요.')}</p>
			{:else}
				<strong>{$locale === 'en' ? 'Follow changes in your scores' : '연습별 말하기 점수 변화를 확인해보세요'}</strong>
				{#if changes.length}<p>{changes.map(({ label, before, after }) => `${label} ${before} → ${after}`).join(' · ')}</p>{/if}
				<details>
				<summary>{$locale === 'en' ? 'Read the scores' : '점수 자세히 보기'}</summary>
				<ul>
					{#each points as point (point.id)}
						<li>{shortDate(point.date)} · {axes.map((axis) => `${axis.label} ${point.evc[axis.id] ?? '—'}`).join(' · ')}</li>
					{/each}
				</ul>
				</details>
			{/if}
		</div>
	</div>
	{:else}
		<p class="state">{copy($locale, '분석 기록이 없어요')}</p>
	{/if}
</section>

<style>
	section.surface { padding: 24px 22px 32px; }
	.section-head { margin-bottom: 0; padding: 0 8px 0 4px; }
	.section-head h2 { margin: 0; font-size: var(--odi-font-20, 20px); line-height: var(--odi-font-24, 24px); letter-spacing: -0.01em; color: #030812; }
	a.period { border: 1px solid #caced9; border-radius: 8px; min-width: 100px; padding: 7px 12px; color: #050632; font: 400 var(--odi-font-16, 16px)/1.2 Pretendard, sans-serif; letter-spacing: -0.01em; text-align: center; }
	.legend {
		display: flex;
		flex-wrap: wrap;
		gap: 18px;
		font-size: var(--odi-font-14, 14px);
		margin: 6px 0 25px 4px;
		color: #5f6578;
	}
	.legend span {
		display: flex;
		gap: 6px;
		align-items: center;
	}
	i {
		width: 7px;
		height: 7px;
		border-radius: 50%;
	}
	svg {
		width: 100%;
		height: auto;
	}
	.chart { position: relative; container-type: inline-size; }
	.chart-axis {
		position: absolute;
		left: 4.98%;
		transform: translate(-100%, -0.85em);
		white-space: nowrap;
		pointer-events: none;
		font-size: var(--odi-font-13-28, max(12px, 2.191235cqw));
		line-height: 1;
		color: #5f6578;
	}
	.dates {
		position: relative;
		height: 18px;
		color: #616678;
		font-size: var(--odi-font-13-28, 13.28px);
		margin: 0 2.39% 0 6.37%;
	}
	.dates span { position: absolute; transform: translateX(-50%); white-space: nowrap; }
	.dates span:first-child { transform: none; }
	.dates span:last-child:not(:first-child) { transform: translateX(-100%); }
	details {
		margin-top: 6px;
		font-size: var(--odi-font-14, 14px);
		color: #5f6578;
	}
	.trend {
		display: flex;
		align-items: center;
		gap: 25px;
		margin-top: 28px;
		padding: 15px 22px;
		background: rgb(0 51 255 / 6%);
		min-height: 120px;
		border-radius: 8px;
	}
	.trend img { width: 90px; height: 90px; flex-shrink: 0; object-fit: contain; }
	.trend > div { align-self: flex-start; margin-top: 4px; }
	.trend strong { color: var(--primary); font-size: var(--odi-font-18, 18px); font-weight: 700; line-height: 1.35; letter-spacing: -0.01em; }
	.trend p { color: #616678; margin-top: 4px; font-size: var(--odi-font-14, 14px); font-weight: 500; line-height: 1.35; letter-spacing: -0.01em; }
	.trend-line {
		stroke-dasharray: 100;
		animation: draw-trend 380ms ease-out;
	}
	@keyframes draw-trend {
		from { stroke-dashoffset: 100; }
		to { stroke-dashoffset: 0; }
	}
	@media (prefers-reduced-motion: reduce) {
		.trend-line { animation: none; }
	}

	@container home (1000px <= width <= 1300px) {
		section.surface { min-width: 0; padding: 15px 13px; }
		.section-head { gap: 8px; margin-bottom: 12px; padding: 0; }
		.section-head h2 { font-size: var(--odi-font-20, 17px); line-height: var(--odi-font-24, 1.25); }
		a.period { min-width: 75px; font-size: var(--odi-font-16, 13px); padding: 6px 8px; }
		.legend { font-size: var(--odi-font-14, 12px); gap: 12px; margin: 6px 0 12px; }
		.dates { font-size: var(--odi-font-13-28, 10px); }
		.trend { gap: 10px; margin-top: 15px; padding: 12px; min-height: 80px; }
		.trend img { width: 46px; height: 46px; }
		.trend strong { font-size: var(--odi-font-18, 15px); }
		.trend p, details { font-size: var(--odi-font-14, 12px); }
	}
</style>
