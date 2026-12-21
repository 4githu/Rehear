<script lang="ts">
	import { locale, copy } from "$lib/odi/i18n";
	import { down, authLock } from "$lib/odi/icons";
	type Option = {
		label: string;
		value: string;
		disabled?: boolean;
	};

	let {
		items = [],
		value = $bindable(""),
		label,
		placeholder = "선택",
		width = "343px",
		visibleOptions = 5,
		disabled = false,
		icon,
		onchange
	}: {
		items?: Option[];
		value?: string;
		label?: string;
		placeholder?: string;
		width?: string;
		visibleOptions?: number;
		disabled?: boolean;
		icon?: string;
		onchange?: (event: Event) => void;
	} = $props();
</script>

<label class="select clickable" class:disabled class:with-icon={Boolean(icon)} style:width style:--visible-options={visibleOptions} style:--select-icon={icon ? `url(${JSON.stringify(icon)})` : undefined}>
	<div class="content">
		{#if icon}
			<img class="icon" src={icon} alt="" aria-hidden="true" />
		{/if}

		<select class="text-body" aria-label={label} bind:value {disabled} {onchange}>
			<option value="" disabled>{copy($locale, placeholder)}</option>

			{#each items as item}
				<option value={item.value} disabled={item.disabled}>{item.label}</option>
			{/each}
		</select>
	</div>

	{#if disabled}
		<span class="lock-icon" style:--locked-icon={`url(${JSON.stringify(authLock)})`} aria-hidden="true"></span>
	{:else}
		<img class="chevron" src={down} alt="" aria-hidden="true" />
	{/if}
</label>

<style>
	.select {
		max-width: 100%;
		height: 50px;

		display: flex;
		align-items: center;
		justify-content: space-between;

		position: relative;
		padding: 0 20px;

		background: var(--surface);

		border: 1px solid #caced9;
		border-radius: var(--radius-sm);
	}

	.select:hover:not(.disabled) {
		border-color: var(--primary);
	}

	.select:focus-within {
		outline: 2px solid var(--primary);
		outline-offset: 2px;
	}

	.select.disabled {
		background: rgba(212, 214, 226, 0.2);
		border-color: #caced9;
	}

	.content {
		flex: 1;
		min-width: 0;

		display: flex;
		align-items: center;
		gap: var(--space-2);
	}

	.icon {
		width: 24px;
		height: 24px;

		flex-shrink: 0;
		position: relative;
		pointer-events: none;
		z-index: 1;
	}

	select {
		width: 100%;
		min-width: 0;

		border: none;
		outline: none;
		background: transparent;

		color: #050632;
		font-family: var(--font-family);
		font-size: var(--odi-font-18, 18px);
		font-weight: 400;
		line-height: 1.3;
		letter-spacing: -0.01em;
		height: 48px;

		appearance: none;
		cursor: pointer;
	}

	.select.disabled select {
		color: #caced9;
		cursor: default;
	}

	.lock-icon {
		width: 24px;
		height: 24px;
		flex: 0 0 24px;
		mask: var(--locked-icon) center / contain no-repeat;
		background: #caced9;
		pointer-events: none;
		position: relative;
		z-index: 1;
	}

	.chevron {
		width: 18px;
		height: 18px;

		flex-shrink: 0;

		pointer-events: none;
		position: relative;
		z-index: 1;
	}

	@supports (appearance: base-select) {
		select,
		select::picker(select) {
			appearance: base-select;
		}

		select::picker-icon {
			display: none;
		}

		select {
			position: absolute;
			inset: 0;
			display: flex;
			align-items: center;
			padding: 0 42px 0 19px;
		}

		.with-icon select {
			padding-inline-start: 51px;
			line-height: 1.2;
		}

		select::picker(select) {
			position-area: block-end span-inline-end;
			position-try-fallbacks: flip-block;
			margin: 0;
			min-width: anchor-size(width);
			max-height: calc(51px * var(--visible-options) + 14px);
			border: 1px solid #caced9;
			border-radius: 8px;
			padding: 5px 12px;
			scrollbar-width: thin;
			scrollbar-color: #969db0 transparent;
			box-shadow: none;
		}

		.select:not(.with-icon) select::picker(select) {
			margin-block-start: -3px;
			margin-inline-start: -1px;
			min-width: calc(anchor-size(width) + 1px);
		}

		.with-icon select::picker(select) {
			max-height: calc(51px * var(--visible-options) + 4px);
			padding: 2px 6px;
		}

		/* The long time picker fits below the trigger on the desktop reference.
		 * On smaller viewports the browser may flip it to the available space. */
		@media (min-width: 1300px) and (min-height: 1024px) {
			.with-icon select::picker(select) {
				position-try-fallbacks: none;
			}
		}

		option {
			display: flex;
			align-items: center;
			gap: 8px;
			min-height: 51px;
			padding: 12px 10px;
			border-bottom: 1px solid #caced9;
			color: #626a7e;
		}

		.with-icon option::before {
			content: '';
			width: 24px;
			height: 24px;
			flex: 0 0 24px;
			mask: var(--select-icon) center / contain no-repeat;
			background: currentColor;
		}

		.with-icon option { padding-inline: 14px; }

		option::checkmark {
			display: none;
		}

		option:checked {
			color: #969cac;
			background: transparent;
		}

		option:hover {
			color: #343846;
			background: #f6f7fb;
		}

		option:focus-visible {
			outline: 2px solid var(--primary);
			outline-offset: -2px;
		}

		option[value=''] {
			display: none;
		}
	}
</style>
