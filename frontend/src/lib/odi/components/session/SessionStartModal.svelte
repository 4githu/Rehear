<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import { locale, copy } from "$lib/odi/i18n";
	import { onMount } from "svelte";

	import SessionTypeCard from "$lib/odi/components/session/SessionTypeCard.svelte";
	import Button from "$lib/odi/components/common/Button.svelte";

	import {
		Close
	} from "$lib/odi/icons";

	import PresentationImage from "$lib/odi/assets/session-type-presentation.webp";
	import InterviewImage from "$lib/odi/assets/session-type-interview.webp";

	type SessionType =
		| "presentation"
		| "interview";

	let {
		onclose,
		onselect,
		onload
	}: {
		onclose?: () => void;
		onselect?: (type: SessionType) => void;
		onload?: () => void;
	} = $props();

	let selectedType = $state<SessionType | null>(null);
	let dialog: HTMLDialogElement;

	function close() {
		dialog.close();
	}

	function startSelectedSession() {
		if (selectedType === null) return;

		onselect?.(selectedType);
	}

	function loadPrevious() {
		onload?.();
	}

	onMount(() => {
		dialog.showModal();
		return close;
	});

	function closeOnBackdrop(event: PointerEvent) {
		if (event.target !== dialog) return;
		const { left, right, top, bottom } = dialog.getBoundingClientRect();
		if (event.clientX < left || event.clientX >= right || event.clientY < top || event.clientY >= bottom) close();
	}
</script>

<dialog
	bind:this={dialog}
	class="popup-card"
	aria-labelledby="session-start-title"
	aria-describedby="session-start-description"
	{onclose}
	onpointerdown={closeOnBackdrop}
>
		<button
			type="button"
			class="close-button clickable"
			aria-label={copy($locale, "닫기")}
			onclick={close}
		>
			<img
				src={Close}
				alt=""
			/>
		</button>

		<div class="modal-content">

			<header class="modal-header">

				<h2
					id="session-start-title"
					class="modal-title"
				>
					{copy($locale, "새 세션을 시작할까요?")}
				</h2>

				<p id="session-start-description" class="modal-description text-caption-medium">
					{tr($siteLocale, "연습할 유형을 선택하고, 맞춤 설정을 시작해보세요.")}
				</p>

			</header>

			<div class="card-row">

				<SessionTypeCard
					title={copy($locale, "발표 연습")}
					description={$locale === 'ko' ? '발표 시뮬레이션을 통해\n전달력과 설득력을 향상시켜요.' : tr($siteLocale, '발표 시뮬레이션을 통해 전달력과 설득력을 향상시켜요.')}
					image={PresentationImage}
					selected={selectedType === "presentation"}
					onselect={() => selectedType = "presentation"}
				/>

				<SessionTypeCard
					title={copy($locale, "면접 연습")}
					description={$locale === 'ko' ? '면접 시뮬레이션으로\n질문 대응력을 키워요.' : tr($siteLocale, '면접 시뮬레이션으로 질문 대응력을 키워요.')}
					image={InterviewImage}
					selected={selectedType === "interview"}
					onselect={() => selectedType = "interview"}
				/>

			</div>

			<Button
				variant="primary"
				width="100%"
				disabled={!selectedType}
				onclick={startSelectedSession}
			>
				{copy($locale, "이 유형으로 시작하기")}
			</Button>

			<button
				type="button"
				class="load-button clickable"
				onclick={loadPrevious}
			>
				{copy($locale, "기존 세션 불러오기")}
			</button>

		</div>

</dialog>

<style>
.popup-card::backdrop {
	background:rgb(0 0 0 / 49%);
}

.popup-card{
	width:min(560px, calc(100% - 32px));
	max-height:calc(100% - 32px);
	margin:auto;
	padding:0;
	border:0;

	background:var(--surface);
	color:var(--text-primary);

	border-radius:var(--radius-md);

	box-shadow:0 0 16px rgba(0,0,0,.15);
}

.close-button{

	position:absolute;

	top:18px;
	right:17px;

	width:32px;
	height:32px;

	display:flex;

	align-items:center;
	justify-content:center;
}

.close-button img{

	width:20px;
	height:20px;
}

.modal-content{

	padding:44px 30px 29px;

	display:flex;

	flex-direction:column;

	align-items:center;

	gap:8px;
}

.modal-header{

	width:100%;

	display:flex;

	flex-direction:column;

	align-items:center;

	gap:8px;

	text-align:center;
}

.modal-title{

	color:#030812;

	font-size:var(--odi-font-24, 24px);
	line-height:1.35;
	letter-spacing:-0.01em;

	font-weight:700;
}

.modal-description{

	color:#616678;
	font-size:var(--odi-font-16, 16px);
	font-weight:500;
	line-height:1.35;
	letter-spacing:-0.01em;
}

.card-row{

	width:100%;

	display:flex;

	justify-content:center;

	gap:20px;
	margin:22px 0 8px;
}

.modal-content > :global(.button:disabled) {
	background:#caced9;
	color:#fff;
}

.load-button{

	width:100%;
	height:50px;

	display:flex;

	align-items:center;
	justify-content:center;

	border-radius:var(--radius-sm);

	background:#dce1ff;

	color:var(--primary);

	font-weight:500;
	font-size:var(--odi-font-18, 18px);
	line-height:1.2;
	letter-spacing:-0.01em;

	transition:var(--transition-fast);
}

.load-button:hover{

	background:var(--blue-light-hover);
}

@media (min-width: 901px) {
	.popup-card {
		--overlay-gutter: calc((100% - var(--odi-overlay-sidebar, 0px)) * 0.05);
		inset-inline-start: calc(var(--odi-overlay-sidebar, 0px) + var(--overlay-gutter));
		inset-inline-end: var(--overlay-gutter);
		width: min(560px, calc((100% - var(--odi-overlay-sidebar, 0px)) * 0.9));
	}
}

@media (max-width: 720px) {
	.modal-content {
		padding:52px 18px 24px;
	}

	.card-row {
		flex-direction:column;
		align-items:center;
		gap:14px;
	}
}
</style>
