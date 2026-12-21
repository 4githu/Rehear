<script lang="ts">
	type Status = 'inactive' | 'active' | 'done';

	let {
		step = 1,
		label = 'text',
		status = 'inactive'
	}: {
		step?: number;
		label?: string;
		status?: Status;
	} = $props();
</script>

<div class="step-indicator">
	<div class="circle" class:active={status === 'active'} class:done={status === 'done'}>
		{#if status === 'done'}
			<svg width="24" height="24" viewBox="0 0 24 24" fill="none" aria-hidden="true">
				<path
					d="M20.2948 6.29468C20.6843 6.68413 20.6843 7.31556 20.2948 7.70501L10.4142 17.5856C9.63316 18.3667 8.36684 18.3667 7.58579 17.5856L4.20543 14.2053C3.81583 13.8157 3.81583 13.184 4.20543 12.7944C4.59469 12.4052 5.22569 12.4048 5.61543 12.7935L8.29323 15.4648C8.68376 15.8544 9.316 15.8541 9.70624 15.4643L18.8848 6.29434C19.2743 5.90521 19.9055 5.90535 20.2948 6.29468Z"
					fill="white"
				/>
			</svg>
		{:else}
			<span class="step-number">{step}</span>
		{/if}
	</div>

	<span
		class={status === 'active'
			? 'text-body-active label active'
			: 'text-body-medium label inactive'}
	>
		{label}
	</span>
</div>

<style>
	.step-indicator {
		min-width: min(120px, 100%);
		width: 100%;

		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 13px;
	}

	.circle {
		width: 40px;
		height: 40px;

		display: flex;
		align-items: center;
		justify-content: center;

		border-radius: var(--radius-full);

		background: var(--surface);
		border: 1px solid #caced9;

		transition:
			background var(--transition-fast),
			border-color var(--transition-fast),
			color var(--transition-fast);
	}

	.circle.active,
	.circle.done {
		background: var(--primary);
		border-color: var(--primary);
	}

	.step-number {
		font-family: var(--font-family);
		font-size: var(--odi-font-20, 20px);
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
		color: #616678;

		transition: color var(--transition-fast);
	}

	.circle.active .step-number {
		color: var(--text-on-primary);
	}

	.label {
		max-width: 100%;
		min-height: 24px;
		font-size: var(--odi-font-18, 18px);
		line-height: 1.33;
		letter-spacing: -0.01em;
		word-break: keep-all;
		text-align: center;
		transition: color var(--transition-fast);
	}

	.label.inactive {
		font-family: '42dot Sans', var(--font-family);
		font-weight: 500;
		line-height: 1.35;
		color: #616678;
	}

	.label.active {
		font-family: 'Noto Sans KR', var(--font-family);
		font-weight: 700;
		line-height: 1.2;
		color: #030812;
	}
</style>
