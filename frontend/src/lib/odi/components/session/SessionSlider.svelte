<script lang="ts">
	type SliderMode = "node" | "range";

	type Tick = {
		value: number;
		label: string;
	};

	let {
		label,
		ariaLabel,
		describedBy,
		mode = "node",

		min,
		max,
		step,

		majorTicks,

		value = $bindable(min),

		showValue = false,
		valueDigits = 1,
		valueSuffix = "",
		showCurrentTick = false
	}: {
		label?: string;
		ariaLabel?: string;
		describedBy?: string;

		mode?: SliderMode;

		min: number;
		max: number;
		step: number;

		majorTicks: Tick[];

		value?: number;

		showValue?: boolean;
		valueDigits?: number;
		valueSuffix?: string;

		showCurrentTick?: boolean;
	} = $props();

	const progress = $derived(
		Math.max(0, Math.min(100, ((value - min) / (max - min)) * 100))
	);
	const unset = $derived(value < min || value > max);

	function left(v: number) {
		return `${((v - min) / (max - min)) * 100}%`;
	}

	const styleVars = $derived(
		`--progress:${progress}%;`
	);

	const minorTicks = $derived.by(() => {
		if (mode === "node") return [];

		return majorTicks.slice(0, -1).map((tick, index) => ({
			value: (tick.value + majorTicks[index + 1].value) / 2
		}));
	});

	function isPassed(v: number) {
		return v <= value;
	}
</script>

<div class="slider" class:with-value={showValue} class:initial={showValue && value === 0}>

	{#if label}

		<div class="header">

			<p class="text-title-small">{label}</p>

		</div>

	{/if}

	<div class="slider-body">
	<div class="slider-scale">
	<div
		class="track-area"
		class:unset
		style={styleVars}
	>

		<div class="track"></div>

		<div class="progress"></div>

		<div class="thumb"></div>

		{#each majorTicks as tick}

			<div
				class="major"
				class:passed={isPassed(tick.value)}
				class:hidden={!showCurrentTick && tick.value === value}
				style:left={left(tick.value)}
			></div>

		{/each}

		{#if mode === "range"}

			{#each minorTicks as tick}

				<div
					class="minor"
					class:passed={isPassed(tick.value)}
					style:left={left(tick.value)}
				></div>

			{/each}

		{/if}

		<input
			type="range"
			aria-label={ariaLabel ?? label}
			aria-describedby={describedBy}
			aria-valuetext={valueSuffix ? `${value}${valueSuffix}` : undefined}
			min={min}
			max={max}
			step={step}
			bind:value
		/>

	</div>

	<div class="labels">

		{#each majorTicks as tick, index}

			<span
				class="text-caption-medium slider-label"
				class:active={tick.value === value}
				class:first={index === 0}
				class:last={index === majorTicks.length - 1}
				style:left={left(tick.value)}
			>
				{tick.label}
			</span>

		{/each}

	</div>
	</div>
	{#if showValue}
		<p class="current-value" aria-live="polite"><output>{String(value).padStart(valueDigits, '0')}</output>{valueSuffix}</p>
	{/if}
	</div>

</div>

<style>
	.slider {
		width: 100%;

		display: inline-flex;
		flex-direction: column;

		gap: var(--space-4);
		container-type: inline-size;
	}

	.header {
		display: flex;
		justify-content: space-between;
		align-items: center;
	}

	.header p {
		color: #030812;
		font-family: var(--font-family);
		font-size: var(--odi-font-20, 20px);
		font-weight: 700;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.current-value {
		display: flex;
		align-items: center;
		gap: 4px;
		color: #616678;
		font-family: '42dot Sans', var(--font-family);
		font-size: var(--odi-font-18, 18px);
		font-weight: 500;
		line-height: 1.35;
		letter-spacing: -0.01em;
		white-space: nowrap;
	}

	.current-value output {
		display: grid;
		width: 55px;
		height: 50px;
		place-items: center;
		border: 1px solid #caced9;
		border-radius: 8px;
		font-size: var(--odi-font-18, 18px);
		font-family: var(--font-family);
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.slider-body {
		display: flex;
		gap: 20px;
		align-items: start;
	}

	.slider-scale {
		flex: 1;
		min-width: 0;
	}

	.with-value {
		gap: 5px;
	}

	.with-value .slider-scale {
		padding-inline: var(--slider-inline-start, 12px) var(--slider-inline-end, 12px);
	}

	.with-value .slider-body {
		padding-inline-end: var(--slider-outset, 0px);
	}

	.with-value .track-area {
		margin-top: 7px;
	}

	.with-value .thumb {
		width: 25px;
		height: 25px;
	}

	.with-value .track-area.unset .thumb {
		display: block;
		background: #caced9;
	}

	.initial .thumb {
		background: #caced9;
	}

	.track-area {
		position: relative;

		height: 32px;

		--progress: 0%;
	}

	.track-area:has(input:focus-visible) {
		outline: 2px solid var(--primary);
		outline-offset: 4px;
		border-radius: 8px;
	}

	.track {
		position: absolute;

		top: 15px;
		left: 0;
		right: 0;

		height: 2px;

		background: #d4d6e2;
	}

	.progress {
		position: absolute;

		top: 15px;
		left: 0;

		width: var(--progress);
		height: 2px;

		background: var(--primary);
	}

	.thumb {
		position: absolute;

		left: var(--progress);
		top: 15px;

		transform: translate(-50%, -50%);

		width: 30px;
		height: 30px;

		border-radius: var(--radius-full);

		background: var(--primary);

		z-index: 4;

		pointer-events: none;
	}

	.track-area.unset .progress,
	.track-area.unset .thumb {
		display: none;
	}
		.major,
	.minor {
		position: absolute;

		top: 15px;

		transform: translate(-50%, -50%);

		border-radius: var(--radius-full);

		pointer-events: none;

		z-index: 2;

		transition:
			background var(--transition-fast),
			opacity var(--transition-fast);
	}

	.major {
		width: 9px;
		height: 9px;

		background: #caced9;
	}

	.minor {
		width: 5px;
		height: 5px;

		background: #caced9;
	}

	.major.passed,
	.minor.passed {
		background: var(--primary);
	}

	.major.hidden {
		opacity: 0;
	}

	input {
		position: absolute;

		inset: 0 -15px;

		width: calc(100% + 30px);
		height: 32px;

		margin: 0;

		opacity: 0;

		cursor: pointer;

		z-index: 5;

		appearance: none;
		-webkit-appearance: none;
	}

	input::-webkit-slider-runnable-track {
		height: 32px;

		background: transparent;
	}

	input::-webkit-slider-thumb {
		appearance: none;
		-webkit-appearance: none;

		width: 30px;
		height: 30px;
	}

	input::-moz-range-track {
		height: 32px;

		background: transparent;

		border: none;
	}

	input::-moz-range-thumb {
		width: 30px;
		height: 30px;

		border: none;

		background: transparent;
	}

	.labels {
		position: relative;

		height: 24px;
		margin-top: var(--slider-label-gap, 0px);
	}

	.slider-label {
		position: absolute;

		transform: translateX(-50%);

		color: #616678;
		font-family: '42dot Sans', var(--font-family);
		font-size: var(--odi-font-16, 16px);
		font-weight: 500;
		line-height: 1.35;
		letter-spacing: -0.01em;

		white-space: nowrap;

		transition: color var(--transition-fast);
	}

	.slider-label.active {
		color: var(--primary);
	}

	.slider-label.first {
		transform: translateX(var(--slider-first-label-shift, 0%));
	}

	.slider-label.last {
		transform: translateX(var(--slider-last-label-shift, -100%));
	}

	@container (max-width: 360px) {
		.slider-body {
			display: grid;
			grid-template-columns: minmax(0, 1fr);
			gap: 8px;
		}

		.with-value .slider-body {
			padding-inline-end: 0;
		}

		.current-value {
			justify-self: end;
		}

		.slider-label {
			font-size: var(--odi-font-16, 13px);
		}
	}
</style>
