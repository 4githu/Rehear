<script lang="ts">
	type SegmentVariant = "button" | "card";

	let {
		label = "text",
		description,
		icon,
		selected = false,
		disabled = false,
		variant = "button",
		width,
		onclick
	}: {
		label?: string;
		description?: string;
		icon?: string;
		selected?: boolean;
		disabled?: boolean;
		variant?: SegmentVariant;
		width?: string;
		onclick?: (event: MouseEvent) => void;
	} = $props();

	const styleVars = $derived(
		`--segment-width:${width ?? (variant === "card" ? "184px" : "228.33px")};`
	);
</script>

<button
	type="button"
	class={["segment-item", "clickable", variant, selected && "selected"]}
	style={styleVars}
	disabled={disabled}
	aria-pressed={selected}
	onclick={onclick}
>
	{#if icon && variant === 'card'}
		<span class="card-icon" style:--icon={'url(' + JSON.stringify(icon) + ')'} aria-hidden="true"></span>
	{:else if icon}
		<span class="button-icon" style:--icon={'url(' + JSON.stringify(icon) + ')'} aria-hidden="true"></span>
	{/if}

	<div class="text-group">
		<span class={variant === "card" ? "text-body-active" : "text-body"}>
			{label}
		</span>

		{#if description}
			<span class="description text-caption-medium">
				{description}
			</span>
		{/if}
	</div>
</button>

<style>
	.segment-item {
		width: var(--segment-width);
		max-width: 100%;
		min-width: 0;

		display: inline-flex;
		align-items: center;
		justify-content: center;

		overflow: hidden;

		border: 1px solid #caced9;
		border-radius: var(--radius-sm);

		background: var(--surface);

		color: #616678;
	}

	.segment-item:hover:not(:disabled) {
		border-color: var(--primary);
	}

	.segment-item.selected {
		border-color: var(--primary);

		color: var(--primary);
	}

	.segment-item:disabled {
		background: rgba(212, 214, 226, 0.2);

		color: var(--text-disabled);
	}

	.button {
		height: 50px;
		gap: 8px;
		padding: 11px;
	}

	.button-icon {
		width: 24px;
		height: 24px;
		flex: 0 0 24px;
		mask: var(--icon) center / contain no-repeat;
		background: currentColor;
	}

	.button .text-body {
		font-size: var(--odi-font-18, 18px);
		font-weight: 400;
		line-height: 1.3;
		letter-spacing: -0.01em;
	}

	.card {
		min-height: var(--segment-card-height, 148px);

		flex-direction: column;

		gap: var(--segment-card-gap, 9px);

		padding: 12px 6px;
		color: #616678;
		letter-spacing: -0.01em;
	}

	.card.selected {
		background: var(--blue-light);
		color: var(--primary);
	}

	.card-icon {
		width: 36px;
		height: 36px;
		flex: 0 0 36px;
		mask: var(--icon) center / contain no-repeat;
		background: var(--segment-icon-color, #616678);
	}

	.selected .card-icon {
		background: currentColor;
	}

	.text-group {
		display: flex;
		flex-direction: column;
		align-items: center;

		gap: var(--space-1);

		text-align: center;
	}

	.card .text-group {
		gap: var(--segment-description-gap, 0px);
		font-family: '42dot Sans', var(--font-family);
	}

	.card .text-body-active {
		font-family: inherit;
		font-size: var(--odi-font-18, 18px);
		font-weight: 500;
		line-height: 1.5;
		letter-spacing: -0.01em;
	}

	.description {
		color: var(--text-disabled);
	}

	.selected .description {
		color: var(--text-secondary);
	}

	.card .description {
		font-family: inherit;
		font-size: var(--odi-font-16, 16px);
		font-weight: 500;
		line-height: 1.35;
		letter-spacing: -0.01em;
		color: inherit;
		white-space: pre-line;
		word-break: keep-all;
	}
</style>
