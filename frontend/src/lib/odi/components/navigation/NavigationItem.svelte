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
		max-width: var(--nav-item-width, 212px);
		height: var(--nav-row-height, 50px);

		padding: 0 var(--nav-item-padding, 12px);

		gap: var(--nav-item-gap, 10px);

		border-radius: var(--nav-radius, var(--radius-sm));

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
		width: var(--nav-icon-size, 24px);
		height: var(--nav-icon-size, 24px);

		flex-shrink: 0;
	}

	.text-body-medium {
		font-size: var(--nav-label-size, 18px);
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}
</style>
