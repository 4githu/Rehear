<!-- src/lib/odi/components/login/AuthStepper.svelte -->
<script lang="ts">
	import { copy, locale } from '$lib/odi/i18n';
	let {
		currentStep = 0,
		steps = []
	}: {
		currentStep?: number;
		steps?: string[];
	} = $props();
</script>

<div class="stepper">
	{#each steps as step, index}
		<div class="step" class:active={index === currentStep} class:done={index < currentStep} aria-current={index === currentStep ? 'step' : undefined}>
			<div class="circle text-body-active" aria-hidden="true">
				{#if index < currentStep}
					<svg width="22" height="22" viewBox="0 0 22 22" fill="none"><path d="m4 11 4.5 4.5 9-9" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" /></svg>
				{:else}
					{index + 1}
				{/if}
			</div>
			<p class="text-caption-medium">{copy($locale, step)}</p>
		</div>

		{#if index < steps.length - 1}
			<div class="line" class:done={index === 0 || index < currentStep} aria-hidden="true"></div>
		{/if}
	{/each}
</div>

<style>
	.stepper {
		width: 100%;
		min-height: 133px;
		padding: 31px clamp(20px, 8.54vw, 164px) 27px;
		display: flex;
		align-items: flex-start;
		justify-content: center;
		border-radius: 16px;
		background: var(--surface);
		box-shadow: 0 0 8px rgb(0 0 0 / 15%);
	}

	.step {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 13px;
		color: #616678;
		flex: 0 1 100px;
		min-width: 0;
		position: relative;
		text-align: center;
		overflow-wrap: anywhere;
	}

	.circle {
		width: 40px;
		height: 40px;
		display: flex;
		align-items: center;
		justify-content: center;
		border: 1px solid #d4d6e2;
		border-radius: var(--radius-full);
		background: var(--surface);
		color: #616678;
		font-size: var(--odi-font-20, 20px);
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.step.active .circle,
	.step.done .circle {
		border-color: var(--primary);
		background: var(--primary);
		color: var(--text-on-primary);
	}

	.step p {
		color: #616678;
		font-size: var(--odi-font-18, 18px);
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
		white-space: nowrap;
	}

	.step.active p {
		color: #030812;
		font-weight: var(--font-bold);
	}

	.line {
		flex: 1;
		height: 2px;
		margin: 19px -18px 0;
		background: #dce0e8;
	}

	.line.done {
		background: #4b68ff;
	}

	@media (max-width: 720px) {
		.stepper {
			align-items: flex-start;
		}

		.step {
			flex: 1;
		}
		.step p { font-size: var(--odi-font-18, 14px); white-space: normal; }

		.line {
			flex: 0 0 10px;
			margin: 18px 4px 0;
		}
	}
	@media (max-height: 850px), (max-width: 760px) {
		.stepper { min-height: 0; padding-block: 16px; }
		.step { gap: 8px; }
	}
</style>
