<!-- src/lib/odi/components/login/OdiGuestModal.svelte -->
<script lang="ts">
	import { locale, copy } from "$lib/odi/i18n";
	import { onMount } from 'svelte';
	import { API_BASE } from '$lib/config/api';
	import GoogleAuthButton from "$lib/personal-project/shared/GoogleAuthButton.svelte";
	import Modal from "$lib/odi/components/login/Modal.svelte";
	import Apple from '$lib/odi/icons/auth/apple.webp';
	import Google from '$lib/odi/icons/auth/google.svg';
	import Mail from '$lib/odi/icons/auth/signup-mail.svg';

    import Lock from "$lib/odi/icons/lock.png";
	import {
		Close,
		star as KidStar,
		paper as ListAlt,
		voice as VoiceSelection
	} from "$lib/odi/icons";

	let {
		onClose,
		onRegister,
		onLogin
	}: {
		onClose?: () => void;
		onRegister?: () => void;
		onLogin?: () => void;
	} = $props();

	const titleId = "odi-guest-modal-title";
	let choosingSignup = $state(false);
	let appleAvailable = $state(false);
	onMount(() => {
		void fetch(`${API_BASE}/auth/apple/status`, { credentials: 'include' })
			.then(async (response) => { appleAvailable = response.ok && (await response.json()).available === true; })
			.catch(() => { appleAvailable = false; });
	});
</script>

<Modal
	width="536px"
	minHeight={choosingSignup ? "540px" : "600px"}
	labelledby={titleId}
	{onClose}
	panelClass={choosingSignup ? "account-choices-panel" : "guest-modal-panel"}
>
	{#if choosingSignup}
		<div class="account-choices">
			<button type="button" class="close-button clickable" aria-label={copy($locale, "닫기")} onclick={() => (choosingSignup = false)}>
				<img src={Close} alt="" />
			</button>
			<h2 id={titleId}>{copy($locale, "회원가입")}</h2>
			<p>{copy($locale, "Re:hear 계정을 생성하고")}<br />{copy($locale, "맞춤 훈련과 분석을 시작해보세요")}</p>
			<div class="provider-options" style:--google-icon={'url("' + Google + '")'}>
				<GoogleAuthButton signup signupLabel={copy($locale, "Google로 계속하기")} />
				<button class="provider" type="button" disabled={!appleAvailable} data-api-gap={appleAvailable ? undefined : 'account-apple-auth'} onclick={() => location.assign(`${API_BASE}/auth/apple/start`)}><img src={Apple} alt="" />{copy($locale, "Apple로 계속하기")}</button>
				<button class="provider" type="button" onclick={onRegister}><img src={Mail} alt="" />{copy($locale, "이메일로 계속하기")}</button>
			</div>
			<div class="divider">{copy($locale, "또는")}</div>
			<p>{copy($locale, "이미 계정이 있나요?")}</p>
			<button class="existing-account" type="button" onclick={onLogin}>{copy($locale, "로그인")}</button>
		</div>
	{:else}
	<div class="guest-modal">
		<button
			type="button"
			class="close-button clickable"
			aria-label={copy($locale, "닫기")}
			onclick={onClose}
		>
			<img src={Close} alt="" />
		</button>

		<div class="hero">
			<div class="lock-frame">
				<img src={Lock} alt="" />
			</div>

			<p class="welcome text-body-active">{copy($locale, "만나서 반가워요!")}</p>

			<h2 id={titleId} class="modal-title">
				{copy($locale, "계정을 만들고 맞춤 리포트와")}<br />
				{copy($locale, "훈련 기능을 이용해보세요")}
			</h2>
		</div>

		<div class="benefits">
			<div class="benefit-item">
				<div class="benefit-icon built-in">
					<img src={KidStar} alt="" />
				</div>

				<div class="benefit-text">
					<strong>{copy($locale, "개인 맞춤 분석 리포트")}</strong>
					<p>{copy($locale, "나의 스타일을 분석하고 개선 지점을 코칭받아요")}</p>
				</div>
			</div>

			<div class="benefit-item">
				<div class="benefit-icon built-in">
					<img src={ListAlt} alt="" />
				</div>

				<div class="benefit-text">
					<strong>{copy($locale, "기록 및 성과 관리")}</strong>
					<p>{copy($locale, "성장 추이를 확인하고 꾸준히 실력을 향상시켜요")}</p>
				</div>
			</div>

			<div class="benefit-item">
				<div class="benefit-icon">
					<img src={VoiceSelection} alt="" />
				</div>

				<div class="benefit-text">
					<strong>{copy($locale, "체계적인 훈련 미션")}</strong>
					<p>{copy($locale, "목표 설정부터 피드백까지 한 번에 관리해요")}</p>
				</div>
			</div>
		</div>

		<div class="actions">
			<button
				type="button"
				class="register-button clickable text-button"
				onclick={() => (choosingSignup = true)}
			>
				{copy($locale, "회원가입")}
			</button>

			<button
				type="button"
				class="login-button clickable text-button"
				onclick={onLogin}
			>
				{copy($locale, "로그인")}
			</button>
		</div>
	</div>
	{/if}
</Modal>

<style>
	:global(.modal-root:has(.guest-modal-panel) .modal-backdrop) {
		background: linear-gradient(rgb(255 255 255 / 30%), white) left bottom / 100% calc(100% - 131px) no-repeat;
		backdrop-filter: none;
	}
	:global(.modal-root:has(.account-choices-panel) .modal-backdrop) {
		background: linear-gradient(#00000080, #00000080), linear-gradient(rgb(255 255 255 / 30%), white) right bottom / 100% calc(100% - 131px) no-repeat;
		backdrop-filter: none;
	}
	@media (min-width: 1100px) {
		:global(.modal-root:has(.guest-modal-panel) .modal-backdrop) {
			inset-inline-start: 260px;
			width: calc(100% - 260px);
		}
		:global(.modal-root:has(.account-choices-panel) .modal-backdrop) {
			background-size: 100% 100%, calc(100% - 260px) calc(100% - 131px);
		}
		:global(.modal-root .guest-modal-panel) { transform: translate(106px, 8px); }
	}
	.account-choices {
		min-height: 540px;
		padding: 44px min(18%, 96px) 43px;
		text-align: center;
		position: relative;
		display: flex;
		flex-direction: column;
	}
	.account-choices h2 { font-size: 32px; color: #030812; font-weight: 700; line-height: 1.2; letter-spacing: -0.01em; }
	.account-choices p { color: #353841; font-size: 18px; font-weight: 500; line-height: 1.3; letter-spacing: -0.01em; margin-top: 8px; }
	.account-choices h2, .account-choices > p:first-of-type { width: min(407px, calc(100% + 64px)); align-self: center; }
	.provider-options { display: grid; gap: 8px; margin-top: 29px; }
	.provider,
	.provider-options :global(.google-auth),
	.existing-account {
		display: flex;
		min-height: 50px;
		align-items: center;
		justify-content: center;
		gap: 8px;
		color: #616678;
		font: inherit;
		font-size: 18px;
		font-weight: 400;
		line-height: 1.3;
		letter-spacing: -0.01em;
		border: 1px solid #caced9;
		border-radius: 8px;
		margin: 0;
		padding: 0 8px;
	}
	.provider img { width: 24px; }
	.provider:disabled { cursor: not-allowed; }
	.provider-options :global(.google-auth::before) { content: ''; width: 24px; height: 24px; background: var(--google-icon) center / contain no-repeat; }
	.divider { display: flex; align-items: center; gap: 16px; color: #353841; font-size: 18px; font-weight: 500; line-height: 1.3; letter-spacing: -0.01em; margin: 30px 0 12px; }
	.divider::before, .divider::after { content: ''; flex: 1; height: 1px; background: #caced9; }
	button.existing-account { color: var(--primary); border-color: var(--primary); margin-top: 15px; font-weight: 500; line-height: 1.35; }
	.guest-modal {
		box-sizing: border-box;
		position: relative;

		width: 100%;
		min-height: 600px;

		padding: 38px 18px 18px;

		display: flex;
		flex-direction: column;
		align-items: center;

		background: var(--surface);
		border-radius: var(--radius-md);
		overflow-y: auto;
	}

	.close-button {
		position: absolute;

		top: 20px;
		right: 20px;

		width: 24px;
		height: 24px;

		display: flex;
		align-items: center;
		justify-content: center;
	}

	.close-button img {
		width: 20px;
		height: 20px;
		object-fit: contain;
	}

	.hero {
		width: 100%;
		max-width: 420px;

		display: flex;
		flex-direction: column;
		align-items: center;

		gap: var(--space-1);

		text-align: center;
	}

	.lock-frame {
		width: 143px;
		height: 143px;

		display: flex;
		align-items: center;
		justify-content: center;
	}

	.lock-frame img {
		width: 143px;
		height: 143px;
		object-fit: contain;
	}

	.welcome {
		width: min(273px, 100%);
		color: var(--primary);
		font-size: 18px;
		font-weight: 500;
		line-height: 135%;
		letter-spacing: -0.01em;
	}

	.modal-title {
		margin-top: 0;

		color: var(--brand-black);

		font-family: var(--font-family);
		font-size: 24px;
		font-weight: var(--font-bold);
		line-height: 135%;
		letter-spacing: -0.01em;

		text-align: center;
		white-space: normal;
	}

	.benefits {
		width: min(100%, 349px);

		margin-top: 31px;

		margin-bottom: 16px;

		display: flex;
		flex-direction: column;
		gap: 16.8px;
	}

	.benefit-item {
		width: 100%;

		display: flex;
		align-items: center;

		gap: var(--space-5);
	}

	.benefit-icon {
		width: 36px;
		height: 36px;

		display: flex;
		align-items: center;
		justify-content: center;

		flex-shrink: 0;

		border-radius: var(--radius-full);
		background: rgba(0, 51, 255, 0.15);
	}

	.benefit-icon img {
		width: 20px;
		height: 20px;
		object-fit: contain;
	}
	.benefit-icon.built-in { background: transparent; }
	.benefit-icon.built-in img { width: 36px; height: 36px; }

	.benefit-text {
		flex: 1;
		min-width: 0;

		display: flex;
		flex-direction: column;

		gap: var(--space-1);
	}

	.benefit-text strong {
		width: min(279px, 100%);
		color: var(--brand-black);

		font-family: var(--font-family);
		font-size: 16px;
		font-weight: var(--font-bold);
		line-height: 135%;
		letter-spacing: -0.01em;
	}

	.benefit-text p {
		color: #616678;

		font-family: var(--font-family);
		font-size: 16px;
		font-weight: var(--font-medium);
		line-height: 135%;
		letter-spacing: -0.01em;
	}

	.actions {
		width: 100%;
		max-width: 500px;

		margin-top: auto;
		padding-top: var(--space-4);
		padding-bottom: 2px;

		display: flex;
		gap: var(--space-3);
		background: var(--surface);
	}

	.actions button {
		flex: 1;

		height: 50px;

		display: flex;
		align-items: center;
		justify-content: center;

		border-radius: var(--radius-sm);
		font-size: 18px;
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.register-button {
		background: var(--primary);
		color: var(--text-on-primary);
		border: 1px solid transparent;
	}

	.register-button:hover {
		background: var(--primary-hover);
	}

	.login-button {
		border: 1px solid #d4d6e2;

		background: var(--surface);
		color: #616678;
	}

	.login-button:hover {
		border-color: var(--primary);

		background: var(--blue-light);
		color: var(--primary);
	}

	@media (max-width: 640px) {
		.guest-modal {
			min-height: auto;
			padding: var(--space-8) var(--space-5) var(--space-5);
		}

		.benefits,
		.actions {
			width: 100%;
		}

		.actions {
			margin-top: var(--space-8);
		}
	}
	@media (max-width: 430px) {
		.modal-title { font-size: 20px; word-break: keep-all; text-wrap: balance; max-width: 100%; }
	}
</style>
