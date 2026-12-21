<script lang="ts">
	import StepIndicator from './StepIndicator.svelte';
	import { locale } from '$lib/odi/i18n';

	type Step = {
		label: string;
	};

	type StepStatus = 'inactive' | 'active' | 'done';

	let {
		steps = [],
		currentStep = 0
	}: {
		steps?: Step[];
		currentStep?: number;
	} = $props();

	function getStatus(index: number): StepStatus {
		if (index < currentStep) return 'done';
		if (index === currentStep) return 'active';
		return 'inactive';
	}
</script>

<ol class="progress-stepper" role="list" aria-label={$locale === 'en' ? 'Session setup progress' : '세션 설정 진행 상황'}>
	{#each steps as step, index}
		<li class="step-wrapper" aria-current={index === currentStep ? 'step' : undefined}>
			<StepIndicator step={index + 1} label={step.label} status={getStatus(index)} />

			{#if index < steps.length - 1}
				<div class="connector" class:completed={index <= currentStep} aria-hidden="true"></div>
			{/if}
		</li>
	{/each}
</ol>

<style>
	.progress-stepper {
		width: 100%;
		margin: 0;
		list-style: none;

		display: flex;
		align-items: flex-start;

		padding: clamp(20px, 2vw, 31px) 24px 25px;

		background: var(--surface);

		border-radius: var(--radius-md);

		box-shadow: 0 0 12px rgb(0 0 0 / 12%);
	}

	@media (max-width: 640px), (min-width: 901px) and (max-width: 1020px) {
		.progress-stepper {
			display: grid;
			grid-template-columns: repeat(2, minmax(0, 1fr));
			gap: 20px 12px;
			padding: 20px 14px;
		}

		.step-wrapper {
			min-width: 0;
		}

		.connector {
			display: none;
		}
	}

	.step-wrapper {
		position: relative;
		align-items: flex-start;
		flex: 1 1 0;
		min-width: 0;
	}

	.connector {
		position: absolute;
		left: calc(50% + 30px);
		top: 19px;
		width: max(0px, calc(100% - 60px));
		height: 2px;

		background: #d4d6e2;

		transition: background var(--transition-fast);
	}

	.connector.completed {
		background: var(--primary);
	}
</style>
