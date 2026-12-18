<script lang="ts">
	let {
		label,
		icon,
		href,

		selected = false,

		onclick
	}: {
		label: string;

		icon?: string;
		href: string;

		selected?: boolean;

		onclick?: (event: MouseEvent) => void;
	} = $props();
</script>

<a {href} class={['navigation-item', 'clickable', selected && 'selected']} aria-current={selected ? 'page' : undefined} {onclick}>
	{#if icon}
		<img class="icon" src={icon} alt="" />
	{/if}

	<span class="text-body-medium">
		{label}
	</span>
</a>

<style>
	.navigation-item {
		display: inline-flex;

		align-items: center;

		justify-content: flex-start;

		width: 100%;
		max-width: 212px;
		height: 50px;

		padding: 0 12px;

		gap: 10px;

		border-radius: var(--radius-sm);

		background: transparent;

		color: var(--surface);

		transition:
			background var(--transition-fast),
			color var(--transition-fast);
	}

	.navigation-item:hover {
		background: rgb(from var(--purple) r g b / 20%);
	}

	.navigation-item.selected {
		background: rgb(from var(--purple) r g b / 40%);
	}

	.icon {
		width: 24px;
		height: 24px;

		flex-shrink: 0;
	}

	.text-body-medium {
		font-size: 18px;
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}
</style>
