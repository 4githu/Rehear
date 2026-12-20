<!-- src/lib/odi/components/login/Modal.svelte -->
<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import { onMount, type Snippet } from "svelte";

	let {
		children,
		onClose,
		labelledby,
		width = "536px",
		minHeight = "600px",
		panelClass = "",
		authPlacement
	}: {
		children: Snippet;
		onClose?: () => void;
		labelledby?: string;
		width?: string;
		minHeight?: string;
		panelClass?: string;
		authPlacement?: "viewport" | "content";
	} = $props();

	let panel: HTMLDialogElement;

	onMount(() => {
		const trigger = document.activeElement instanceof HTMLElement ? document.activeElement : null;
		panel.focus({ preventScroll: true });

		return () => {
			if (!trigger?.isConnected || trigger === document.body) return;
			const bounds = trigger.getBoundingClientRect();
			if (bounds.width && bounds.height && bounds.right > 0 && bounds.left < innerWidth) {
				trigger.focus({ preventScroll: true });
			}
		};
	});

	function handleKeydown(event: KeyboardEvent) {
		const dialogs = document.querySelectorAll('dialog.modal-panel[open]');
		if (dialogs[dialogs.length - 1] !== panel) return;

		if (event.key === "Escape") {
			event.preventDefault();
			onClose?.();
			return;
		}

		if (event.key !== "Tab") return;
		const controls = [...panel.querySelectorAll<HTMLElement>(
			'button, a[href], input, select, textarea, [tabindex]'
		)].filter((element) =>
			element.tabIndex >= 0 && !element.matches(':disabled') &&
			element.getClientRects().length && getComputedStyle(element).visibility === 'visible'
		);
		const current = document.activeElement;
		const first = controls[0];
		const last = controls.at(-1);
		const isWithin = controls.some((element) => element === current);

		if (!isWithin || (event.shiftKey ? current === first : current === last)) {
			event.preventDefault();
			(event.shiftKey ? last ?? panel : first ?? panel).focus();
		}
	}
</script>

<svelte:window onkeydown={handleKeydown} />

<div class="modal-root" class:auth-modal={authPlacement !== undefined} class:auth-content={authPlacement === "content"} style={`--modal-width: ${width}; --modal-min-height: ${minHeight};`}>
	<button
		type="button"
		class="modal-backdrop"
		aria-label={tr($siteLocale, "모달 닫기")}
		onclick={onClose}
	></button>

	<dialog
		bind:this={panel}
		open
		tabindex="-1"
		aria-modal="true"
		class={`modal-panel ${panelClass}`}
		aria-labelledby={labelledby}
	>
		{@render children()}
	</dialog>
</div>

<style>
	.modal-root {
		position: fixed;
		inset: 0;
		z-index: 1000;

		display: flex;
		align-items: center;
		justify-content: center;

		--modal-gutter: var(--space-6);
		padding: var(--modal-gutter);
	}

	.auth-modal {
		--auth-inset: 0px;
		--odi-font-unit: var(--odi-auth-font-unit, initial);
		--auth-unit: var(--odi-font-unit, 1px);
		--auth-target-floor: var(--odi-auth-target-floor, 44px);
		--auth-panel-width: calc(536 * var(--auth-unit));
		--auth-panel-height: min(calc(600 * var(--auth-unit)), calc(100dvh - 2 * var(--modal-gutter)));
		z-index: 1002;
	}

	.auth-content {
		--auth-inset: var(--sidebar-width, 0px);
		padding-inline-start: calc(var(--modal-gutter) + var(--auth-inset));
	}

	.modal-backdrop {
		position: absolute;
		inset: 0;

		width: 100%;
		height: 100%;

		background: rgba(255, 255, 255, 0.72);
		backdrop-filter: blur(1px);
	}

	.modal-panel {
		container: modal-panel / inline-size;
		position: relative;
		z-index: 1;

		width: min(var(--modal-width), 100%);
		max-width: 100%;
		min-height: min(var(--modal-min-height), calc(100dvh - 2 * var(--modal-gutter)));
		max-height: calc(100dvh - 2 * var(--modal-gutter));

		margin: 0;
		padding: 0;

		border: none;
		border-radius: var(--radius-md);

		background: var(--surface);
		color: var(--text-primary);

		box-shadow: 0 0 16px rgba(0, 0, 0, 0.15);

		overflow: auto;
		overscroll-behavior: contain;
	}

	.auth-modal .modal-panel {
		flex-shrink: 0;
		width: min(var(--auth-panel-width), 100%);
		height: var(--auth-panel-height);
		min-height: var(--auth-panel-height);
		max-height: var(--auth-panel-height);
		border-radius: calc(16 * var(--auth-unit));
	}

	.auth-content .modal-panel {
		translate:
			clamp(-24px, calc((var(--auth-panel-width) + 2 * var(--modal-gutter) - (100vw - var(--auth-inset))) / 2), 0px)
			clamp(0px, calc((100dvh - 2 * var(--modal-gutter) - 720px) / 2), 8px);
	}

	.modal-panel:focus {
		outline: none;
	}

	.modal-panel::backdrop {
		background: transparent;
	}

	@media (min-width: 901px) {
		.modal-root {
			--dialog-sidebar: var(--odi-overlay-sidebar, 0px);
			--dialog-inline-gutter: calc((100vw - var(--dialog-sidebar)) * 0.05);
			padding-inline: calc(var(--dialog-sidebar) + var(--dialog-inline-gutter)) var(--dialog-inline-gutter);
		}
	}
	@media (max-width: 560px), (max-height: 720px) {
		.modal-root {
			--modal-gutter: 12px;
		}
	}
</style>
