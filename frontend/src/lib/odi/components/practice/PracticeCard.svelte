<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import { practiceDifficultyLabels, type PracticeExercise } from '$lib/odi/domain/practice';
	import { practiceIcon } from '$lib/odi/icons/practice';
	import arrowLeft from '$lib/odi/icons/figma-ui/practice-arrow-left.svg';
	import AnimatedProgress from '../common/AnimatedProgress.svelte';
	let {
		exercise,
		level = 0,
		progress = 0,
		onselect
	}: {
		exercise: PracticeExercise;
		level?: number;
		progress?: number;
		onselect: () => void;
	} = $props();
</script>

<button class="practice-card" disabled={!exercise.available && exercise.execution_mode !== 'xr'} data-api-gap={!exercise.available && exercise.execution_mode !== 'xr' ? `practice-unavailable-${exercise.id}` : undefined} onclick={onselect}
	><div class="card-top">
		<img class="practice-icon" src={practiceIcon(exercise.id)} alt="" />
		<div>
			<h3>{exercise.title}</h3>
			<p title={exercise.task}>{exercise.task}</p>
			{#if exercise.difficulty}<small>{tr($siteLocale, practiceDifficultyLabels[exercise.difficulty])}</small>{/if}
		</div>
		<span class="card-arrow" aria-hidden="true"><img src={arrowLeft} alt="" /></span>
	</div>
	{#if exercise.execution_mode === 'xr'}<p class="soon">VR 훈련 · 헤드셋 필요</p>{:else if exercise.available}<footer>
			<span>Lv. {level}</span><AnimatedProgress
				max={3}
				value={progress}
				label={`${exercise.title} 다음 레벨 진도`}
				title={`${progress}/3`}
				height="3px"
				radius="3px"
			/>
		</footer>{:else}<p class="soon">{tr($siteLocale, "준비 중")}</p>{/if}</button
>

<style>
	.practice-card {
		text-align: left;
		padding: 15px;
		border: 1px solid #caced9;
		border-radius: 8px;
		background: white;
		min-height: 174px;
		color: #030812;
		position: relative;
		display: flex;
		flex-direction: column;
		justify-content: space-between;
	}
	.card-top {
		display: flex;
		gap: 22px;
		width: 100%;
	}
	.practice-icon {
		width: 48px;
		height: 48px;
		flex-shrink: 0;
	}
	.card-top > div {
		flex: 1;
		min-width: 0;
		padding-right: 62px;
	}
	.card-arrow {
		display: grid;
		place-items: center;
		width: 48px;
		height: 48px;
		flex-shrink: 0;
		border: 2px solid #caced9;
		border-radius: 50%;
		position: absolute;
		right: 27px;
		top: 62px;
	}
	.card-arrow img {
		width: 18px;
		height: 18px;
		transform: rotate(180deg);
	}
	.card-top h3 {
		font: 500 22px/1.35 '42dot Sans', Pretendard, sans-serif;
		letter-spacing: -.01em;
		color: #030812;
		margin: 0 0 4px;
	}
	.card-top p {
		font: 400 18px/1.3 Pretendard, sans-serif;
		color: #616678;
		letter-spacing: -.01em;
		display: -webkit-box;
		-webkit-box-orient: vertical;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		overflow: hidden;
	}
	footer {
		display: flex;
		align-items: center;
		gap: 22px;
		font: 500 18px/1.35 Pretendard, sans-serif;
		letter-spacing: -0.01em;
		color: #616678;
		margin-top: 16px;
		width: 100%;
	}
	footer :global(.animated-progress) {
		flex: 1;
		min-width: 0;
		max-width: 203px;
		width: auto;
	}
	footer > span {
		white-space: nowrap;
	}
	.soon {
		font-size: 12px;
		color: #858c9c;
	}
	@media (max-width: 550px) {
		.card-top {
			display: grid;
			grid-template-columns: 40px minmax(0, 1fr);
			gap: 8px 12px;
			align-items: start;
		}
		.practice-icon { width: 40px; height: 40px; }
		.card-top > div { grid-column: 2; grid-row: 1 / span 2; padding-right: 0; }
		.card-arrow { grid-column: 1; grid-row: 2; position: static; width: 34px; height: 34px; }
		.card-top h3 { font-size: 20px; word-break: keep-all; overflow-wrap: anywhere; }
		.card-top p { display: block; overflow: visible; font-size: 16px; -webkit-line-clamp: unset; line-clamp: unset; }
	}
</style>
