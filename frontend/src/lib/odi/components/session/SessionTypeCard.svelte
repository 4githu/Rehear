<script lang="ts">
	import { grayright } from "$lib/odi/icons";

	let {
		title,
		description,
		image,
		badge,
		meta,
		selected = false,
		onselect
	}: {
		title: string;
		description: string;
		image: string;
		badge?: string;
		meta?: string;
		selected?: boolean;
		onselect?: () => void;
	} = $props();
</script>

<button
	type="button"
	class="session-type-card clickable"
	class:selected
	aria-pressed={selected}
	onclick={onselect}
>
	{#if badge}
		<span class="badge">{badge}</span>
	{/if}
	<div class="content">
		<div class="image-wrap">
			<img
				class="type-image"
				src={image}
				alt=""
				decoding="sync"
			/>
		</div>

		<div class="text-group">
			<p class="text-title-small">
				{title}
			</p>

			<p class="description text-caption-medium">
				{description}
			</p>

			{#if meta}
				<p class="meta">{meta}</p>
			{/if}
		</div>

		<div class="arrow-button">
			<span class="arrow-icon" style:--arrow={'url(' + JSON.stringify(grayright) + ')'} aria-hidden="true"></span>
		</div>
	</div>
</button>

<style>
	.session-type-card {
		position: relative;
		isolation: isolate;
		box-sizing: border-box;
		width: 240px;
		max-width: 100%;
		min-height: 301px;

		padding: 10px 14px 14px;

		background: var(--surface);

		border: 1px solid var(--cool-grey-light-active);
		border-radius: var(--radius-sm);

		box-shadow: none;

		transition:
			background var(--transition-fast),
			border-color var(--transition-fast),
			box-shadow var(--transition-fast);
	}

	.badge {
		position: absolute;
		top: 12px;
		right: 12px;
		z-index: 1;
		padding: 5px 9px;
		border-radius: var(--radius-full);
		background: var(--primary);
		color: var(--text-on-primary);
		font-size: var(--odi-font-11, 11px);
		font-weight: var(--font-bold);
	}

	.session-type-card:hover {
		border-color: var(--primary);
		background: #dce1ff;
	}

	.session-type-card.selected {
		background: #dce1ff;

		border-color: var(--primary);

		box-shadow: 7px 7px 14px rgba(0, 51, 255, .11);
	}

	.content {
		width: 100%;
		height: 100%;

		display: flex;
		flex-direction: column;
		align-items: center;

		gap: 0;
	}

	.image-wrap {
		flex: 0 0 143px;
		width: 100%;
		height: 143px;

		display: flex;
		align-items: center;
		justify-content: center;

		transition: var(--transition-fast);
	}

	.session-type-card:hover .image-wrap,
	.session-type-card.selected .image-wrap {
		background: transparent;
	}

	.type-image {
		max-width: 100%;
		width: 143px;
		height: 143px;
		mix-blend-mode: multiply;

		object-fit: contain;
	}

	.text-group {
		width: 100%;
		min-height: 95px;

		display: flex;
		flex-direction: column;
		align-items: center;

		gap: 8px;

		text-align: center;
	}

	.text-title-small {
		margin: 0;
		color: #030812;
		font-weight: 700;
		line-height: 1.35;
		letter-spacing: -0.01em;

		transition: var(--transition-fast);
	}

	.description {
		margin: 0;
		max-width: 210px;
		color: #616678;
		font-size: var(--odi-font-16, 16px);
		font-weight: 500;

		line-height: 135%;
		letter-spacing: -0.01em;

		white-space: pre-line;
		word-break: keep-all;

		transition: var(--transition-fast);
	}

	.meta {
		margin: 0;
		color: var(--primary);
		font-size: var(--odi-font-12, 12px);
		font-weight: var(--font-medium);
	}

	.arrow-button {
		flex: 0 0 36px;
		width: 36px;
		height: 36px;

		display: flex;
		align-items: center;
		justify-content: center;

		margin-top: 0;

		border: 1px solid var(--cool-grey);
		color: #616678;
		border-radius: var(--radius-full);

		background: transparent;

		transition:
			border-color var(--transition-fast),
			background var(--transition-fast),
			transform var(--transition-fast);
	}

	.session-type-card:hover .arrow-button,
	.session-type-card.selected .arrow-button {
		border-color: var(--primary);
		color: var(--primary);
	}

	.arrow-icon {
		width: 24px;
		height: 24px;
		mask: var(--arrow) center / contain no-repeat;
		background: currentColor;
	}

	.session-type-card:active {
		transform: scale(.98);
	}
</style>
