<script lang="ts">
	import { sessionTitle } from '$lib/odi/i18n';
	import { englishSummary } from './englishFeedback';
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
 import { locale, copy, duration } from "$lib/odi/i18n";
	import { grade, shortDate, type SessionSummary } from '$lib/odi/domain/sessionSummary';
	import { formatKoreanDuration } from './reportUtils';
	import Button from '../common/Button.svelte';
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
</script>

<div class="table-scroll">
	<table>
		<thead
			><tr
				><th>{rounds ? tr($siteLocale, "회차") : tr($siteLocale, "세션 정보")}</th><th>{tr($siteLocale, "소요 시간")}</th><th>{tr($siteLocale, "점수")}</th><th>{tr($siteLocale, "피드백 요약")}</th
				><th>{tr($siteLocale, "날짜")}</th><th><span class="sr-only">{tr($siteLocale, "동작")}</span></th></tr
			></thead
		><tbody
			>{#each rows as row, i (row.id)}<tr
					><td
						>{#if rounds}<span class="chip">{$locale === 'en' ? `Session ${roundNumbers[row.id] ?? total - offset - i}` : `${roundNumbers[row.id] ?? total - offset - i}회차`}</span
							>{:else}<span class="chip">{copy($locale, row.type)}</span><strong>{sessionTitle($locale, row.title)}</strong><small
								>{$locale === 'en' ? `${row.session.template?.environment?.duration_minutes ?? 0} min · ${row.audience} people` : `${row.details} · 청중 ${row.audience}인`}</small
							>{/if}</td
					><td>{duration($locale, row.seconds)}</td><td
						><b>{row.score ?? '—'}</b><small>{copy($locale, grade(row.score))}</small></td
					><td class="feedback">{$locale === 'en' ? englishSummary(row.summary, row.score) : row.summary}</td><td>{shortDate(row.date)}</td><td
						><div class="actions">
							<Button size="sm" href={`/report/${row.id}`}>{copy($locale, "자세히 보기")}</Button><button
								class="delete"
								disabled={deletingId === row.id}
								onclick={() => ondelete(row)}
								aria-label={$locale === 'en' ? `Delete report: ${sessionTitle($locale, row.title)}` : `${sessionTitle($locale, row.title)} 리포트 삭제`}>×</button
							>
						</div></td
					></tr
				>{/each}</tbody
		>
	</table>
</div>

<style>
	.table-scroll {
		position: relative;
		overflow-x: auto;
		max-width: 100%;
	}
	table {
		width: 100%;
		border-collapse: collapse;
		min-width: 740px;
		text-align: left;
		font-size: 14px;
	}
	th {
		font-weight: 500;
		color: #7c8497;
		padding: 14px 10px;
		border-bottom: 2px solid #dce0ea;
	}
	td {
		border-bottom: 1px solid #dce0ea;
		padding: 22px 10px;
	}
	td:first-child {
		min-width: 180px;
		max-width: 280px;
	}
	strong {
		display: block;
		margin: 8px 0;
	}
	small {
		display: block;
		color: #7c8497;
		font-size: 12px;
		margin-top: 6px;
	}
	.feedback {
		max-width: 300px;
		color: #697287;
		font-size: 13px;
	}
	.delete {
		background: none;
		border: 0;
		color: #747c91;
		font-size: 22px;
	}
	.sr-only {
		position: absolute;
		width: 1px;
		height: 1px;
		overflow: hidden;
		clip: rect(0, 0, 0, 0);
	}
</style>
