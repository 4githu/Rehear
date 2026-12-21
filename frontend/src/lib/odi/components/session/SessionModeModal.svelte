<script lang="ts">
	import { onMount } from "svelte";
	import { copy, locale } from "$lib/odi/i18n";
	import SessionTypeCard from "$lib/odi/components/session/SessionTypeCard.svelte";
	import Button from "$lib/odi/components/common/Button.svelte";
	import ExperienceImage from "$lib/odi/assets/presentation-ready.png";
	import RegularImage from "$lib/odi/assets/session-presentation.png";

	type SessionMode = "experience" | "regular";

	let {
		busy = false,
		errorMessage = "",
		onclose,
		onselect
	}: {
		busy?: boolean;
		errorMessage?: string;
		onclose?: () => void;
		onselect?: (mode: SessionMode) => void;
	} = $props();

	let selectedMode = $state<SessionMode | null>(null);
	let dialog: HTMLDialogElement;

	onMount(() => {
		dialog.showModal();
		return () => dialog.close();
	});

	function startSelectedSession() {
		if (selectedMode === null || busy) return;
		onselect?.(selectedMode);
	}
</script>

<dialog class="popup-card" bind:this={dialog} {onclose} aria-labelledby="session-mode-title" aria-describedby="session-mode-description">
		<div class="modal-content">
			<header class="modal-header">
				<p class="eyebrow">Session Type</p>
				<h2 id="session-mode-title" class="modal-title">진행할 세션을 선택해 주세요</h2>
				<p id="session-mode-description" class="modal-description text-caption-medium">
					처음 이용한다면 주요 기능을 자연스럽게 둘러볼 수 있는 체험 세션을 추천해요.
				</p>
			</header>

			<div class="card-row">
				<SessionTypeCard
					title={copy($locale, "체험 세션")}
					description={copy($locale, "AI 청중 반응부터 결과 리포트까지\nRe:hear의 주요 기능을 경험해요.")}
					meta={copy($locale, "설정한 발표 자료 · 청중 수 적용")}
					badge={copy($locale, "추천")}
					image={ExperienceImage}
					selected={selectedMode === "experience"}
					onselect={() => selectedMode = "experience"}
				/>

				<SessionTypeCard
					title={copy($locale, "일반 세션")}
					description={copy($locale, "방금 설정한 발표 자료와 옵션으로\n실제 세션을 시작해요.")}
					meta={copy($locale, "현재 설정 그대로 진행")}
					image={RegularImage}
					selected={selectedMode === "regular"}
					onselect={() => selectedMode = "regular"}
				/>
			</div>

			<Button
				variant="primary"
				width="100%"
				disabled={selectedMode === null || busy}
				onclick={startSelectedSession}
			>
				{busy ? copy($locale, "세션 준비 중...") : copy($locale, "선택한 세션으로 시작하기")}
			</Button>
			<Button variant="secondary" block disabled={busy} onclick={() => dialog.close()}>
				{copy($locale, "닫기")}
			</Button>

			{#if errorMessage}
				<p class="error-message" role="alert">{copy($locale, errorMessage)}</p>
			{/if}
		</div>
</dialog>

<style>
	.popup-card::backdrop {
		background: rgba(3, 8, 18, 0.55);
		backdrop-filter: blur(2px);
	}

	.popup-card {
		box-sizing: border-box;
		width: min(720px, calc(100% - 32px));
		max-height: calc(100% - 32px);
		margin: auto;
		padding: 0;
		border: 0;
		border-radius: var(--radius-md);
		background: var(--surface);
		color: var(--text-primary);
		box-shadow: 0 0 16px rgba(0, 0, 0, 0.15);
	}

	.modal-content {
		padding: 36px 40px 32px;
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 22px;
	}

	.modal-header {
		width: 100%;
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 10px;
		text-align: center;
	}

	.eyebrow {
		margin: 0;
		color: var(--primary);
		font-size: var(--odi-font-13, 13px);
		font-weight: var(--font-bold);
		letter-spacing: 0.08em;
		text-transform: uppercase;
	}

	.modal-title {
		margin: 0;
		color: var(--brand-black);
		font-size: var(--odi-font-24, 24px);
		font-weight: var(--font-bold);
	}

	.modal-description {
		margin: 0;
		color: var(--text-secondary);
	}

	.card-row {
		width: 100%;
		display: flex;
		justify-content: center;
		gap: 20px;
	}

	.error-message {
		margin: 0;
		color: var(--accent);
		font-size: var(--odi-font-14, 14px);
		text-align: center;
	}

	@media (min-width: 901px) {
		.popup-card {
			--overlay-gutter: calc((100% - var(--odi-overlay-sidebar, 0px)) * 0.05);
			inset-inline-start: calc(var(--odi-overlay-sidebar, 0px) + var(--overlay-gutter));
			inset-inline-end: var(--overlay-gutter);
			width: min(720px, calc((100% - var(--odi-overlay-sidebar, 0px)) * 0.9));
		}
	}

	@media (max-width: 640px) {
		.modal-content { padding: 36px 20px 24px; }
		.card-row { flex-direction: column; align-items: center; }
	}
</style>
