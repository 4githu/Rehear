<!-- src/lib/odi/components/login/OdiJoinOptionCard.svelte -->
<script lang="ts">
	let {
		title,
		description = "",
		icon,
		iconSize = 28,
		selected = false,
		wide = false,
		onclick
	}: {
		title: string;
		description?: string;
		icon?: string;
		iconSize?: number;
		selected?: boolean;
		wide?: boolean;
		onclick?: () => void;
	} = $props();
</script>

<button
	type="button"
	class="option-card clickable"
	class:selected
	class:wide
	class:simple={!description}
	aria-pressed={selected}
	onclick={onclick}
>
	{#if icon}
		<div class="icon-box" aria-hidden="true">
			<span class="option-icon" style:--option-icon={'url("' + icon + '")'} style:--option-icon-size={`${iconSize}px`}></span>
		</div>
	{/if}

	<div class="text-group">
		<strong>{title}</strong>

		{#if description}
			<p>{description}</p>
		{/if}
	</div>
</button>

<style>
	.option-card {
		min-height: 80px;
		padding: 11px 19px;
		display: flex;
		align-items: center;
		gap: 28px;
		border: 1px solid #d4d6e2;
		border-radius: var(--radius-sm);
		background: var(--surface);
		text-align: left;
		color: #616678;
	}

	.option-card.wide {
		min-height: 80px;
	}

	.option-card.selected {
		padding: 10px 18px;
		border: 2px solid var(--primary);
		background: rgb(0 51 255 / 5%);
		color: var(--brand-black);
	}

	.icon-box {
		width: 48px;
		height: 48px;
		display: flex;
		align-items: center;
		justify-content: center;
		flex-shrink: 0;
		border-radius: var(--radius-sm);
		background: #d4d6e2;
	}

	.simple .icon-box {
		background: transparent;
		width: 34px;
	}

	.option-card.selected .icon-box {
		background: rgba(0, 51, 255, 0.15);
	}

	.option-icon {
		width: var(--option-icon-size);
		height: var(--option-icon-size);
		background: #616678;
		mask: var(--option-icon) center / contain no-repeat;
	}
	.option-card.selected .option-icon { background: var(--primary); }

	.text-group {
		display: flex;
		flex-direction: column;
		gap: var(--space-1);
		min-width: 0;
	}

	.text-group strong {
		color: inherit;
		font-size: var(--odi-font-18, 18px);
		font-weight: var(--font-medium);
		line-height: 1.4;
		letter-spacing: -0.01em;
	}

	.text-group p {
		color: #616678;
		font-size: var(--odi-font-14, 14px);
		font-weight: var(--font-medium);
		line-height: 1.4;
		letter-spacing: -0.01em;
	}
	.option-card.selected:not(.wide):not(.simple) .text-group strong { color: #000; }

	.wide .text-group strong, .simple .text-group strong { line-height: 1.2; }
	.wide .text-group p { line-height: 1.35; }
</style>
