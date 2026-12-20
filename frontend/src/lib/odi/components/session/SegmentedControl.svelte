<script lang="ts">
	import SegmentItem from "$lib/odi/components/session/SegmentItem.svelte";

	type SegmentVariant = "button" | "card";

	type SegmentOption = {
		label: string;
		value: string;
		description?: string;
		icon?: string;
		disabled?: boolean;
	};

	let {
		items = [],
		selected = $bindable(""),
		variant = "button",
		itemWidth,
		gap = "20px",
		disabled = false,
		stretch = false,
		label,
		onselect
	}: {
		items?: SegmentOption[];
		selected?: string;
		variant?: SegmentVariant;
		itemWidth?: string;
		gap?: string;
		disabled?: boolean;
		stretch?: boolean;
		label?: string;
		onselect?: (value: string) => void;
	} = $props();

	const styleVars = $derived(`--segment-gap:${gap};`);

	function select(value: string) {
		if (disabled || selected === value) return;

		selected = value;
		onselect?.(value);
	}
</script>

<div class={["segmented-control", variant]} class:stretch style={styleVars} role="group" aria-label={label}>
	{#each items as item}
		<SegmentItem
			label={item.label}
			description={item.description}
			icon={item.icon}
			selected={selected === item.value}
			disabled={disabled || item.disabled}
			{variant}
			width={itemWidth}
			onclick={() => select(item.value)}
		/>
	{/each}
</div>

<style>
	.segmented-control {
		width: 100%;
		display: inline-flex;
		align-items: center;
		flex-wrap: wrap;
		gap: var(--segment-gap);
	}

	.card {
		align-items: flex-start;
	}

	.stretch > :global(.segment-item) {
		flex: 1 1 0;
	}

	@container session-personas (max-width: 800px) {
		.card.stretch {
			display: grid;
			grid-template-columns: repeat(2, minmax(0, 1fr));
			align-items: stretch;
			gap: 12px;
		}

		.card.stretch > :global(.segment-item) {
			width: 100%;
		}

		.card.stretch :global(.text-group) {
			min-width: 0;
		}

		.card.stretch :global(.text-group span) {
			overflow-wrap: anywhere;
		}
	}

	@container session-personas (max-width: 210px) {
		.card.stretch {
			grid-template-columns: 1fr;
		}
	}

	@media (max-width: 640px) {
		.segmented-control {
			gap: var(--space-2);
		}

		.segmented-control:not(.stretch) :global(.segment-item) {
			width: 100% !important;
		}
	}
</style>
