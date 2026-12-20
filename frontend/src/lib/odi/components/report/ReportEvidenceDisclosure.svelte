<script lang="ts">
	import { copy, locale } from '$lib/odi/i18n';
	import { formatSeconds } from './reportUtils';
	import type { ReportEvidenceReference } from './reportViewModel';

	let {
		evidenceIds = [],
		evidenceById,
		initiallyOpen = false,
		summaryText = ''
	}: {
		evidenceIds?: string[];
		evidenceById: ReadonlyMap<string, ReportEvidenceReference>;
		initiallyOpen?: boolean;
		summaryText?: string;
	} = $props();

	const ids = $derived([...new Set(evidenceIds)]);
	const entries = $derived(
		ids.flatMap((id) => {
			const evidence = evidenceById.get(id);
			return evidence ? [{ id, evidence }] : [];
		})
	);
</script>

{#if entries.length > 0}
	<details open={initiallyOpen}>
		<summary class:summary-text={summaryText} title={summaryText ? copy($locale, '근거 보기') : undefined}>
			{summaryText || copy($locale, '근거 보기')}
		</summary>
		{#each entries as { id, evidence } (id)}
			<div class="evidence-entry">
				{#if evidence.kind === 'presentation'}
					<strong>{copy($locale, '발표 발언')}</strong>
					<small>
						{formatSeconds(evidence.segment.start_sec)} · {copy($locale, '슬라이드')}
						{evidence.segment.slide}
					</small>
					{#if evidence.segment.transcript_excerpt?.trim()}
						<blockquote>{evidence.segment.transcript_excerpt}</blockquote>
					{:else}
						<p>{copy($locale, '저장된 발언이 없습니다.')}</p>
					{/if}
					{#if evidence.segment.evaluation_summary}<p>{evidence.segment.evaluation_summary}</p>{/if}
				{:else}
					<strong>{copy($locale, '내 답변')}</strong>
					{#if evidence.question.question}<p>{evidence.question.question}</p>{/if}
					{#if evidence.quote}<blockquote>{evidence.quote}</blockquote>{:else}<p>{copy($locale, '검증된 답변 인용이 없습니다.')}</p>{/if}
				{/if}
			</div>
		{/each}
		{#if entries.length < ids.length}
			<p class="evidence-entry">{copy($locale, '연결된 근거를 불러올 수 없습니다.')}</p>
		{/if}
	</details>
{:else if ids.length > 0}
	<p class="evidence-entry">{copy($locale, '연결된 근거를 불러올 수 없습니다.')}</p>
{/if}

<style>
	details {
		min-width: 0;
		overflow-wrap: anywhere;
	}

	summary {
		width: fit-content;
		min-height: 44px;
		padding: 10px 4px;
		color: var(--primary);
		font-size: var(--odi-font-14, 14px);
		font-weight: var(--font-bold);
		cursor: pointer;
	}

	summary:focus-visible {
		outline: 2px solid var(--primary);
		outline-offset: 2px;
	}

	.summary-text {
		width: 100%;
		min-height: 0;
		padding: 0;
		color: #81838f;
		font-size: var(--odi-font-15, 15px);
		font-weight: 400;
		line-height: 1.55;
		white-space: pre-line;
		list-style: none;
	}
	.summary-text::-webkit-details-marker { display: none; }
	.summary-text:hover { text-decoration: underline; }

	.evidence-entry {
		padding: 8px 0;
		border-top: 1px solid var(--cool-grey-light-active);
		font-size: var(--odi-font-14, 14px);
		line-height: 1.5;
	}

	small {
		display: block;
		color: var(--text-secondary);
	}

	p,
	blockquote {
		margin: 4px 0 0;
		white-space: pre-wrap;
	}
</style>
