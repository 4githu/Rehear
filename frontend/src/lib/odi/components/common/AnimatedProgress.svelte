<script lang="ts">
	let {
		value,
		max = 100,
		label,
		title,
		height = '10px',
		radius = '8px',
		className = ''
	}: {
		value: number;
		max?: number;
		label: string;
		title?: string;
		height?: string;
		radius?: string;
		className?: string;
	} = $props();

	const validMax = $derived(Number.isFinite(max) && max > 0 ? max : 100);
	const currentValue = $derived(Number.isFinite(value) ? Math.max(0, Math.min(validMax, value)) : 0);
	const percent = $derived((currentValue / validMax) * 100);
</script>

<div class={`animated-progress ${className}`} style:--progress-height={height} style:--progress-radius={radius} {title}>
	<progress max={validMax} value={currentValue} aria-label={label}></progress>
	<span class="fill" aria-hidden="true" style:width={`${percent}%`}></span>
</div>

<style>
	.animated-progress {
		position: relative;
		display: block;
		width: 100%;
		min-width: 0;
		height: var(--progress-height);
		border-radius: var(--progress-radius);
		background: var(--animated-progress-track, #caced9);
		overflow: hidden;
	}

	progress {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		margin: 0;
		padding: 0;
		border: 0;
		opacity: 0;
	}

	.fill {
		position: absolute;
		inset: 0 auto 0 0;
		border-radius: inherit;
		background: var(--animated-progress-fill, var(--primary, #0033ff));
		pointer-events: none;
		transform-origin: left center;
		animation: fill-progress 350ms ease-out;
		transition: width 350ms ease-out;
	}

	@keyframes fill-progress {
		from { transform: scaleX(0); }
	}

	@media (prefers-reduced-motion: reduce) {
		.fill { animation: none; transition: none; }
	}
</style>
