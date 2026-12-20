<script lang="ts">
	import { locale, copy } from "$lib/odi/i18n";
	import { onMount } from 'svelte';
	import { API_BASE } from '$lib/config/api';
	import { availableTrainingIds, trainingNames } from '$lib/odi/domain/sessionSummary';
	import { practiceAxisLabels, practiceDifficultyLabels, type PracticeExercise } from '$lib/odi/domain/practice';
	import type { ReportTraining } from '$lib/odi/components/report/reportTypes';
	import { practiceIcon } from '$lib/odi/icons/practice';
	let { ids, recommended = [], sample = false }: { ids: string[]; recommended?: ReportTraining[]; sample?: boolean } = $props();
	let catalog = $state<PracticeExercise[]>([]);
	const examples = [
		{ id: 'filler_words', title: '습관어 줄이기', description: '자주 사용하는 추임새와 불필요한 반복 표현을 줄여 메시지를 더 명확하게 전달해요.', group: '명확도 훈련', difficulty: '난이도 : 쉬움', tone: 'lime', available: true, href: '/practice' },
		{ id: 'speech_rate', title: '적정 말하기 속도 유지', description: '말하기 속도를 안정적으로 유지하여 전달력을 높이도록 연습해요.', group: '몰입도 훈련', difficulty: '난이도 : 보통', tone: 'blue', available: true, href: '/practice' },
		{ id: 'qa_answer_structure', title: 'Q&A 답변 구조 강화', description: '두괄식으로 핵심을 먼저 말하고, 근거를 덧붙이는 답변 구조를 학습해요.', group: '신뢰도 훈련', difficulty: '난이도 : 보통', tone: 'violet', available: true, href: '/practice' }
	];
	const cards = $derived.by(() => {
		if (sample) return examples;
		const declared = recommended.filter((item) => item.id).map((item) => ({ ...item, id: item.id!.replace(/^training-/, '') }));
		const keys = [...new Set([...declared.map((item) => item.id), ...ids])].slice(0, 3);
		return keys.map((id) => {
			const detail = declared.find((item) => item.id === id);
			const exercise = catalog.find((item) => item.id === id);
			return {
				id,
				title: detail?.title ?? exercise?.title ?? trainingNames[id] ?? id,
				description: detail?.description ?? exercise?.task ?? '짧은 음성 연습으로 한 가지 역량에 집중해 보세요.',
				group: exercise?.axis ? practiceAxisLabels[exercise.axis] : exercise ? (exercise.group === 'content' ? '내용 구성' : exercise.group === 'qa' ? '질의응답' : '전달 방식') : undefined,
				difficulty: exercise?.difficulty ? practiceDifficultyLabels[exercise.difficulty] : undefined,
				tone: exercise?.axis === 'clarity' ? 'lime' : exercise?.axis === 'credibility' ? 'violet' : 'blue',
				available: exercise?.execution_mode === 'xr' || (exercise?.available ?? availableTrainingIds.includes(id)),
				href: exercise?.execution_mode === 'xr' ? '/session/presentation?training=gaze' : `/practice?training=${encodeURIComponent(id)}`
			};
		});
	});
	onMount(() => {
		if (sample) return;
		const controller = new AbortController();
		void fetch(`${API_BASE}/odi/coaching/practice`, { credentials: 'include', signal: controller.signal })
			.then(async (response) => { if (response.ok) catalog = (await response.json()).catalog ?? []; })
			.catch(() => undefined);
		return () => controller.abort();
	});
</script>

{#snippet cardContent(card: (typeof cards)[number])}
	<img src={practiceIcon('speech_rate')} alt="" />
	<div>
		<h3>{copy($locale, card.title)}</h3>
		<p>{copy($locale, card.description)}</p>
		<div class="training-tags">
			{#if card.group}<span class={['training-tag', card.tone]}>{copy($locale, card.group)}</span>{/if}
			{#if card.difficulty}
				<span class={['training-tag', card.difficulty.includes('쉬움') ? 'easy' : 'normal']}>{copy($locale, card.difficulty)}</span>
			{:else if !sample}
				<span class="training-tag unmeasured" data-api-gap="home-training-difficulty">{$locale === 'en' ? 'Difficulty unavailable' : '난이도 미제공'}</span>
			{/if}
		</div>
	</div>
{/snippet}

<section class="surface">
	<div class="section-head">
		<div>
			<h2>{copy($locale, "추천 훈련")}</h2>
			<p class="muted">{copy($locale, "최근 세션 분석을 바탕으로 맞춤 추천해드려요.")}</p>
		</div>
		<a href="/practice">{copy($locale, "훈련하러 가기 ›")}</a>
	</div>
	<div class="training-grid">
		{#each cards as card (card.id)}
			{#if card.available}
				<a href={card.href} class="training">
					{@render cardContent(card)}
					<span class="training-action">{copy($locale, "훈련 시작")}</span>
				</a>
			{:else}
				<div class="training" data-api-gap="home-training-unavailable">
					{@render cardContent(card)}
					<button class="training-action" type="button" disabled>{$locale === 'en' ? 'Unavailable' : '훈련 미제공'}</button>
				</div>
			{/if}
		{/each}
	</div>
</section>

<style>
	section.surface { border: 0; border-radius: 16px; box-shadow: 0 0 12px rgb(0 0 0 / 13%); padding: 18px 20px 14px; }
	.section-head { margin-bottom: 13px; }
	.section-head > div { display: flex; align-items: baseline; gap: 26px; flex-wrap: wrap; }
	.section-head h2 { font-size: var(--odi-font-20, 20px); line-height: var(--odi-font-24, 24px); letter-spacing: -0.01em; margin: 0; }
	.section-head p { font-size: var(--odi-font-18, 18px); font-weight: 500; line-height: 1.2; letter-spacing: -0.01em; margin: 0; }
	.training-grid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 12px;
	}
	.training {
		display: grid;
		grid-template-columns: auto minmax(0, 1fr) auto;
		gap: 22px;
		align-items: start;
		min-height: 128px;
		padding: 19px 13px 15px 15px;
		border: 1px solid #caced9;
		border-radius: 8px;
	}
	.training img {
		width: 36px;
		height: 36px;
		object-fit: contain;
	}
	.training h3 {
		color: #030812;
		font-size: var(--odi-font-18, 18px);
		font-weight: 700;
		line-height: 1.35;
		letter-spacing: -0.01em;
	}
	.training p {
		font-size: var(--odi-font-14, 14px);
		color: #616678;
		font-weight: 500;
		line-height: 1.35;
		letter-spacing: -0.01em;
	}
	.training-tags { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 8px; }
	.training-tag { padding: 2px 8px; border-radius: 999px; font: 500 var(--odi-font-12, 12px)/1.2 Pretendard, sans-serif; letter-spacing: -0.01em; white-space: nowrap; }
	.training-tag.lime { color: #9fe300; background: #eff9d5; }
	.training-tag.blue { color: #0033ff; background: #d9e0ff; }
	.training-tag.violet { color: #4522c4; background: #ebe8ff; }
	.training-tag.easy { color: #00bd4f; background: #dcf7df; }
	.training-tag.normal { color: #ffd736; background: #fff5d5; }
	.training-tag.unmeasured { color: #616678; background: #f4f5f7; }
	.training-action {
		align-self: end;
		padding: 7px 16px;
		font-size: var(--odi-font-18, 18px);
		border: 1px solid var(--primary);
		border-radius: 8px;
		white-space: nowrap;
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}
	.training-action:disabled { color: #81838f; background: #f4f5f7; border-color: #caced9; }
	@container home (width < 1000px) {
		.training-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); }
		.training { grid-template-columns: 36px minmax(0, 1fr); gap: 10px 14px; }
		.training-action { grid-column: 2; justify-self: start; white-space: normal; }
		.training > div { min-width: 0; overflow-wrap: anywhere; }
	}
	@container home (max-width: 700px) {
		.training-grid {
			grid-template-columns: 1fr;
		}
	}
	@media (max-width: 550px) {
		.training { grid-template-columns: 36px minmax(0, 1fr); gap: 10px 14px; }
		.training-action { grid-column: 2; justify-self: start; }
	}

	@container home (1000px <= width <= 1300px) {
		section.surface { padding: 14px; }
		.section-head { margin-bottom: 10px; gap: 10px; }
		.section-head h2 { font-size: var(--odi-font-20, 17px); }
		.section-head p { font-size: var(--odi-font-18, 14px); }
		.training-grid { gap: 10px; }
		.training { grid-template-columns: 28px minmax(0, 1fr); gap: 6px 10px; min-height: 108px; padding: 10px; }
		.training > div { min-width: 0; overflow-wrap: anywhere; }
		.training img { width: 28px; height: 28px; }
		.training h3 { font-size: var(--odi-font-18, 15px); }
		.training p { font-size: var(--odi-font-14, 12px); }
		.training-tag { font-size: var(--odi-font-12, 11px); padding: 2px 5px; }
		.training-action { font-size: var(--odi-font-18, 13px); padding: 5px 10px; grid-column: 2; justify-self: end; white-space: normal; }
	}
</style>
