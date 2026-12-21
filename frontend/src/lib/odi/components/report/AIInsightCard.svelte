<!-- src/lib/odi/components/report/AIInsightCard.svelte -->

<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import type { ReportFeedback } from './reportTypes';
	import { figmaArrowForward } from '$lib/odi/icons';
	import ReportEvidenceDisclosure from './ReportEvidenceDisclosure.svelte';
	import { indexReportEvidence } from './reportViewModel';

	let {
		feedback,
		onStartTraining
	}: {
		feedback: ReportFeedback;
		onStartTraining?: () => void;
	} = $props();

	const title = $derived(feedback.ai_insight?.title ?? 'AI 인사이트가 아직 생성되지 않았습니다.');
	const description = $derived(feedback.ai_insight?.description ?? '');
	const improvements = $derived(feedback.ai_insight?.improvements ?? []);
	const evidenceById = $derived(indexReportEvidence(feedback));
</script>

<section class="ai-card">
	<div class="text-area">
		<h2>{tr($siteLocale, "AI 핵심 결과")}</h2>
		<strong>{title}</strong>

		{#if description}
			<p>{description}</p>
		{/if}
	</div>
	{#if improvements.length > 0}
		<section class="improvements">
			<h3>{tr($siteLocale, '개선 포인트')}</h3>
			{#each improvements as item}
				<article>
					<h4>{item.title}</h4>
					<p>{item.description}</p>
					{#if item.action}<p>{tr($siteLocale, '다음 행동')} · {item.action}</p>{/if}
					<ReportEvidenceDisclosure evidenceIds={item.evidence_ids} {evidenceById} />
				</article>
			{/each}
		</section>
	{/if}

	<button type="button" class="training-button clickable" onclick={onStartTraining}>
		<span>{tr($siteLocale, "맞춤 훈련 시작")}</span>
		<span class="arrow-icon" aria-hidden="true"><img src={figmaArrowForward} alt="" /></span>
	</button>
</section>

<style>
	.ai-card {
		width: 100%;
		min-width: 0;
		padding: 8px 0;
		display: flex;
		flex-direction: column;
		gap: var(--space-5);
	}

	.text-area {
		display: flex;
		flex-direction: column;
		gap: 11px;
	}

	.improvements {
		display: grid;
		gap: 12px;
		overflow-wrap: anywhere;
	}

	.improvements article {
		padding: 12px;
		border: 1px solid var(--cool-grey-light-active);
		border-radius: var(--radius-sm);
	}

	.improvements article p {
		font-size: var(--odi-font-14, 14px);
	}

	h2 {
		color: var(--brand-black);
		font-size: var(--odi-font-20, 20px);
		font-weight: var(--font-bold);
	}

	strong {
		color: var(--primary);
		font-size: var(--odi-font-22, 22px);
		font-weight: var(--font-bold);
		line-height: 140%;
		white-space: pre-line;
	}

	p {
		color: var(--text-secondary);
		font-size: var(--odi-font-18, 18px);
		font-weight: var(--font-medium);
		line-height: 145%;
	}

	.training-button {
		width: 100%;
		height: 50px;
		padding: 11px 16px;
		display: flex;
		align-items: center;
		justify-content: space-between;
		border-radius: var(--radius-sm);
		background: var(--primary);
		color: var(--text-on-primary);
		font-size: var(--odi-font-18, 18px);
		font-weight: var(--font-medium);
		margin-top: auto;
	}

	.training-button:hover {
		background: var(--primary-hover);
	}

	.arrow-icon {
		display: grid;
		width: 24px;
		height: 24px;
		place-items: center;
	}
	.arrow-icon img {
		display: block;
		width: 24px;
		height: 24px;
		object-fit: contain;
	}
</style>
