<script lang="ts">
	import { sessionTitle } from '$lib/odi/i18n';
	import { englishSummary } from './englishFeedback';
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
 import { locale, copy, duration } from "$lib/odi/i18n";
	import { grade, numberOrNull, type SessionSummary } from '$lib/odi/domain/sessionSummary';
	import { figmaClose, figmaGroup, figmaSchedule, figmaTemplatePresentation, figmaTemplateSeminar, figmaTemplateInterview } from '$lib/odi/icons';
	import Button from '../common/Button.svelte';
	import MetricBadge from './MetricBadge.svelte';
	let {
		rows,
		ondelete,
		deletingId = '',
		rounds = false,
		total = 0,
		offset = 0,
		roundNumbers = {}
	}: {
		rows: SessionSummary[];
		ondelete: (row: SessionSummary) => void;
		deletingId?: string;
		rounds?: boolean;
		total?: number;
		offset?: number;
		roundNumbers?: Record<string, number>;
	} = $props();
	function typeIcon(row: SessionSummary) {
		if (row.type === '면접') return figmaTemplateInterview;
		return row.session.template?.environment?.place === '학회 발표장' ? figmaTemplatePresentation : figmaTemplateSeminar;
	}
	function timeScore(row: SessionSummary) {
		const metrics = (row.session.feedback as { detail_analysis?: { delivery_metrics?: { id: string; score?: number }[] } } | null)?.detail_analysis?.delivery_metrics;
		return numberOrNull(metrics?.find(metric => metric.id === 'time_management')?.score);
	}
	function gradeType(score: number | null) { return score === null ? 'normal' as const : score >= 80 ? 'good' as const : score >= 65 ? 'normal' as const : 'bad' as const; }
	function formatElapsed(seconds: number) {
		if ($locale === 'ko' && seconds % 60 === 0) return `${seconds / 60}분`;
		return duration($locale, seconds);
	}
	function dateParts(value: string) {
		const date = new Date(value);
		return {
			day: date.toLocaleDateString($locale === 'ko' ? 'ko-KR' : 'en-US').replace(/\.$/, ''),
			time: date.toLocaleTimeString($locale === 'ko' ? 'ko-KR' : 'en-US', { hour: '2-digit', minute: '2-digit', hour12: false })
		};
	}
</script>

{#snippet dateLabel(value: string)}
	{@const parts = dateParts(value)}
	<span class="date-label"><span>{parts.day}</span><span>{parts.time}</span></span>
{/snippet}

<!-- svelte-ignore a11y_no_noninteractive_tabindex (The wide table needs a keyboard focus target for horizontal scrolling.) -->
<div class="table-scroll" class:rounds role="region" aria-label={tr($siteLocale, '세션 리포트')} tabindex="0">
	<table class:rounds>
		<colgroup>
			{#if rounds}<col class="round-col" /><col class="round-date-col" />{:else}<col class="type-col" /><col class="session-col" />{/if}
			<col class="duration-col" /><col class="score-col" /><col class="feedback-col" />
			{#if !rounds}<col class="date-col" />{/if}<col class="action-col" />
		</colgroup>
		<thead><tr>
			<th class="type-heading">{rounds ? tr($siteLocale, '회차') : tr($siteLocale, '유형')}</th>
			<th class="session-heading">{rounds ? tr($siteLocale, '날짜') : tr($siteLocale, '세션 정보')}</th>
			<th class="metric-heading duration-metric">{tr($siteLocale, '소요 시간')}</th><th class="metric-heading score-metric">{tr($siteLocale, '점수')}</th><th class="feedback-heading">{tr($siteLocale, '피드백 요약')}</th>
			{#if !rounds}<th>{tr($siteLocale, '날짜')}</th>{/if}<th><span class="sr-only">{tr($siteLocale, '동작')}</span></th>
		</tr></thead>
		<tbody>{#each rows as row, i (row.id)}
			<tr>
				{#if rounds}<td class="type-cell"><span class="round-chip">{$locale === 'en' ? `Session ${roundNumbers[row.id] ?? total - offset - i}` : `${roundNumbers[row.id] ?? total - offset - i}회차`}</span></td><td class="date-cell">{@render dateLabel(row.date)}</td>
				{:else}<td class="type-cell"><img src={typeIcon(row)} alt="" /></td><td>
					<div class="session-title"><span class="session-chip" class:interview={row.type === '면접'}>{copy($locale, row.type)}</span><strong>{sessionTitle($locale, row.title)}</strong></div>
					<div class="session-meta"><span><img src={figmaSchedule} alt="" />{row.type === '발표' && $locale === 'ko' ? '발표 ' : ''}{row.details}</span><span><img src={figmaGroup} alt="" />{$locale === 'en' ? `${row.audience} people` : `${row.type === '면접' ? '면접관' : '청중'} ${row.audience}인`}</span></div>
				</td>{/if}
				<td class="metric duration-metric"><div><b>{formatElapsed(row.seconds)}</b>{#if timeScore(row) !== null}<MetricBadge label={copy($locale, grade(timeScore(row)))} type={gradeType(timeScore(row))} size={rounds ? 'lg' : 'sm'} />{/if}</div></td>
				<td class="metric score-metric"><div><b>{row.score ?? '—'}</b>{#if row.score !== null}<MetricBadge label={copy($locale, grade(row.score))} type={gradeType(row.score)} size={rounds ? 'lg' : 'sm'} />{/if}</div></td>
				<td class="feedback"><p>{$locale === 'en' ? englishSummary(row.summary, row.score) : row.summary}</p></td>{#if !rounds}<td class="date-cell">{@render dateLabel(row.date)}</td>{/if}
				<td><div class="actions"><Button size="sm" width="96px" href={`/report/${row.id}`}>{copy($locale, '자세히 보기')}</Button><button class="delete" disabled={deletingId === row.id} onclick={() => ondelete(row)} aria-label={$locale === "en" ? `Delete report: ${sessionTitle($locale, row.title)}` : `${row.title} 리포트 삭제`}><img src={figmaClose} alt="" /></button></div></td>
			</tr>
		{/each}</tbody>
	</table>
</div>

<style>
	.table-scroll {
		position: relative;
		overflow-x: auto;
		max-width: 100%;
		container-type: inline-size;
	}
	table {
		width: 100%;
		border-collapse: collapse;
		min-width: 1080px;
		table-layout: fixed;
		text-align: left;
		font: 500 var(--odi-font-16, 16px)/1.3 Pretendard, sans-serif;
		letter-spacing: -.01em;
	}
	.type-col { width: 5.94%; }
	.session-col { width: 33.55%; }
	.duration-col { width: 6.58%; }
	.score-col { width: 6.06%; }
	.feedback-col { width: 22.71%; }
	.date-col { width: 11.61%; }
	.action-col { width: 13.55%; }
	.round-col { width: 6.65%; }
	.round-date-col { width: 14.07%; }
	.rounds .duration-col { width: 12.53%; }
	.rounds .score-col { width: 18.54%; }
	.rounds .feedback-col { width: 28.64%; }
	.rounds .action-col { width: 19.57%; }
	th {
		font: 500 var(--odi-font-18, 18px)/1.2 Pretendard, sans-serif;
		color: #616678;
		padding: 12px 8px;
		border-bottom: 2px solid #caced9;
	}
	.type-heading, .metric-heading { text-align: center; }
	td {
		border-bottom: 1px solid #caced9;
		height: 108px;
		padding: 16px 8px;
	}
	.type-cell { text-align: center; }
	.type-cell > img { width: 48px; height: 48px; display: block; margin: auto; }
	.session-title { display: flex; gap: 8px; align-items: center; }
	.session-title strong { font: 700 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; letter-spacing: -.01em; color: #030812; overflow-wrap: anywhere; }
	.session-chip { flex: 0 0 auto; border-radius: 999px; background: rgb(128 125 254 / 15%); color: #4522c4; padding: 4px 9px; font: 500 var(--odi-font-17, 17px)/1.2 Pretendard, sans-serif; }
	.session-chip.interview { background: rgb(159 227 0 / 15%); color: #9fe300; }
	.session-meta { display: flex; align-items: center; flex-wrap: wrap; gap: 16px; margin-top: 8px; color: #616678; }
	.session-meta span { display: flex; align-items: center; gap: 7px; font: 500 var(--odi-font-16, 16px)/1.2 Pretendard, sans-serif; }
	.session-meta img { width: 17px; height: 17px; }
	.round-chip { display: inline-block; background: #d9e0ff; color: #0033ff; border-radius: 8px; padding: 4px 9px; font: 500 var(--odi-font-20, 20px)/1.2 Pretendard, sans-serif; }
	.metric > div { display: grid; justify-items: center; gap: 3px; }
	.metric b { font: 500 var(--odi-font-24, 24px)/1.35 Pretendard, sans-serif; color: #030812; white-space: nowrap; }
	.rounds .metric > div { display: flex; justify-content: center; align-items: center; gap: 10px; }
	.feedback { color: #616678; font: 500 var(--odi-font-16, 16px)/1.3 Pretendard, sans-serif; overflow-wrap: anywhere; }
	.feedback p { max-width: 297px; }
	.date-cell { color: #616678; font: 500 var(--odi-font-16, 16px)/1.2 Pretendard, sans-serif; white-space: nowrap; }
	.date-label { display: inline-flex; gap: 8px; }
	.rounds .date-cell { font-size: var(--odi-font-18, 18px); }
	.actions { display: flex; justify-content: space-between; flex-wrap: nowrap; padding: 0 24px 0 4px; }
	.actions :global(.button) { min-width: max-content; padding-inline: 4px; white-space: nowrap; }
	.actions :global(.text-button) { font: 500 var(--odi-font-18, 18px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; }
	.delete {
		background: none;
		border: 0;
		color: #747c91;
		width: 24px;
		height: 24px;
	}
	.delete img { display: block; width: 24px; height: 24px; }
	.sr-only {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip: rect(0, 0, 0, 0);
	}
	@media (min-width: 1450px) {
		.type-cell, .type-heading { padding-inline-start: 24px; }
		.feedback, .feedback-heading { padding-inline-start: 20px; }
		.table-scroll:not(.rounds) .duration-metric { padding-inline-start: 18px; }
		.table-scroll:not(.rounds) .date-cell { padding-inline-start: 13px; }
		.table-scroll.rounds :is(.date-cell, .session-heading) { padding-inline-start: 18px; }
		.table-scroll.rounds .duration-metric { padding-inline-end: 36px; }
		.table-scroll.rounds .score-metric { padding-inline-end: 42px; }
	}
	@container (max-width: 1450px) {
		table { min-width: 1280px; }
		.type-col { width: 76px; }
		.session-col { width: 339px; }
		.duration-col { width: 130px; }
		.score-col { width: 100px; }
		.feedback-col { width: 280px; }
		.date-col { width: 185px; }
		.action-col { width: 170px; }
		.round-col { width: 90px; }
		.round-date-col { width: 190px; }
		.rounds .duration-col { width: 190px; }
		.rounds .score-col { width: 175px; }
		.rounds .feedback-col { width: 340px; }
		.rounds .action-col { width: 295px; }
		.round-chip { white-space: nowrap; }
		.metric b { white-space: normal; text-align: center; overflow-wrap: anywhere; }
		.rounds .metric > div { flex-wrap: wrap; }
		.date-label { flex-wrap: wrap; }
	}
	@container (min-width: 1000px) and (max-width: 1450px) {
		table { min-width: 1000px; font-size: var(--odi-font-16, 14px); }
		.type-col { width: 6%; }
		.session-col { width: 26%; }
		.duration-col { width: 8%; }
		.score-col { width: 7%; }
		.feedback-col { width: 22%; }
		.date-col { width: 13%; }
		.action-col { width: 18%; }
		.round-col { width: 7%; }
		.round-date-col { width: 15%; }
		.rounds .duration-col { width: 13%; }
		.rounds .score-col { width: 12%; }
		.rounds .feedback-col { width: 34%; }
		.rounds .action-col { width: 19%; }
		th { padding: 8px 6px; font-size: var(--odi-font-18, 14px); }
		td { height: 76px; padding: 10px 6px; }
		.type-cell > img { width: 36px; height: 36px; }
		.session-title { gap: 6px; }
		.session-title strong { font-size: var(--odi-font-20, 16px); }
		.session-chip, .round-chip { padding: 3px 7px; }
		.session-chip { font-size: var(--odi-font-17, 13px); }
		.round-chip { font-size: var(--odi-font-20, 13px); }
		.round-chip { white-space: normal; overflow-wrap: anywhere; }
		.session-meta { gap: 8px; margin-top: 6px; }
		.session-meta span { gap: 4px; font-size: var(--odi-font-16, 13px); }
		.session-meta img { width: 14px; height: 14px; }
		.metric b { font-size: var(--odi-font-24, 18px); }
		.rounds .metric > div { gap: 6px; }
		.metric :global(.badge) { height: 22px; min-width: 36px; padding-inline: 5px; }
		.metric :global(.badge.sm) { font-size: var(--odi-font-14, 13px); }
		.metric :global(.badge.lg) { font-size: var(--odi-font-17, 13px); }
		.feedback { font-size: var(--odi-font-16, 14px); }
		.feedback p { max-width: none; }
		.date-cell, .rounds .date-cell { white-space: normal; }
		.date-cell { font-size: var(--odi-font-16, 14px); }
		.rounds .date-cell { font-size: var(--odi-font-18, 14px); }
		.date-label { gap: 2px 6px; }
		.actions { gap: 8px; padding: 0; }
		.actions :global(.button) { width: max-content !important; min-height: 36px; }
		.actions :global(.text-button) { font-size: var(--odi-font-18, 14px); }
		.delete { flex: 0 0 32px; width: 32px; height: 32px; display: grid; place-items: center; }
	}
</style>
