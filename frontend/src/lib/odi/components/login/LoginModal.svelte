<!-- src/lib/odi/components/login/LoginModal.svelte -->
<script lang="ts">
	import { locale, copy } from "$lib/odi/i18n";
	import GoogleAuthButton from "$lib/personal-project/shared/GoogleAuthButton.svelte";
	import { goto } from "$app/navigation";
	import Modal from "$lib/odi/components/login/Modal.svelte";
	import AuthField from "$lib/odi/components/login/AuthField.svelte";
	import Button from "$lib/odi/components/common/Button.svelte";
	import { odiuser } from "$lib/odi/stores";
	import { authMail as Mail, authLock as Lock } from "$lib/odi/icons";
	import { API_BASE as API } from '$lib/config/api';

	const titleId = "login-modal-title";

	let {
		onClose,
		onLoginSuccess,
		authPlacement = "viewport"
	}: {
		onClose?: () => void;
		onLoginSuccess?: () => void;
		authPlacement?: "viewport" | "content";
	} = $props();

	let email = $state("");
	let password = $state("");
	let loading = $state(false);
	let errorMessage = $state("");

	const canLogin = $derived(email.trim().length > 0 && password.trim().length > 0 && !loading);

	async function fetchJson(res: Response) {
		const data = await res.json().catch(() => null);

		if (!res.ok) {
			throw new Error(data?.detail ?? data?.message ?? "요청 실패");
		}

		return data;
	}

	async function login() {
		if (!canLogin) return;

		loading = true;
		errorMessage = "";

		try {
			const res = await fetch(`${API}/auth/login`, {
				method: "POST",
				credentials: "include",
				headers: {
					"Content-Type": "application/json"
				},
				body: JSON.stringify({
					email,
					password
				})
			});

			const data = await fetchJson(res);

			if (!data.success) {
				throw new Error(data.message ?? "이메일 또는 비밀번호가 올바르지 않습니다.");
			}

			const access = await odiuser.checkAccess();

			onLoginSuccess?.();
			onClose?.();

			if (access.status === "main_authenticated_needs_odi_join") {
				goto("/join");
			}
		} catch (error) {
			errorMessage = error instanceof Error ? error.message : "로그인에 실패했습니다.";
		} finally {
			loading = false;
		}
	}

	function goRegister() {
		onClose?.();
		goto("/register");
	}

	function goPasswordReset() {
		onClose?.();
		goto("/login/reset");
	}
</script>

<Modal {authPlacement} labelledby={titleId} {onClose}>
	<div class="login-modal">
		<div class="title-group">
			<p class="page-label text-caption-main">Welcome Back</p>
			<h2 id={titleId} class="text-title-main">{copy($locale, "로그인")}</h2>
			<p class="subtitle text-caption-main">{copy($locale, "이메일과 비밀번호로 Re:hear에 접속하세요")}</p>
		</div>

		<GoogleAuthButton loginLabel={copy($locale, "Google로 로그인")} signupLabel={copy($locale, "Google로 가입 / 로그인")} linkError={copy($locale, "기존 계정과 연결이 필요합니다. 이메일·비밀번호로 로그인해주세요.")} loginError={copy($locale, "Google 로그인을 완료하지 못했습니다. 다시 시도해주세요.")} />
		<div class="form">
			<AuthField
				label={copy($locale, "이메일")}
				type="email"
				placeholder={copy($locale, "이메일 주소를 입력해주세요")}
				icon={Mail}
				autocomplete="email"
				bind:value={email}
				required
			/>

			<AuthField
				label={copy($locale, "비밀번호")}
				type="password"
				placeholder={copy($locale, "비밀번호를 입력해주세요")}
				icon={Lock}
				autocomplete="current-password"
				bind:value={password}
				required
			/>

			{#if errorMessage}
				<p class="error-message text-caption-medium">{errorMessage}</p>
			{/if}
		</div>

		<div class="actions">
			<Button variant="primary" width="100%" disabled={!canLogin} onclick={login}>
				{copy($locale, "로그인")}
			</Button>

			<button class="reset-link text-caption-medium" type="button" onclick={goPasswordReset}>
				{copy($locale, "비밀번호를 잊으셨나요?")}
			</button>

			<Button variant="secondary" width="100%" onclick={goRegister}>
				{copy($locale, "회원가입")}
			</Button>
		</div>
	</div>
</Modal>

<style>
	.login-modal {
		width: 100%;
		min-height: 100%;
		padding: calc(24 * var(--auth-unit)) calc(48 * var(--auth-unit));
		display: flex;
		flex-direction: column;
		gap: calc(8 * var(--auth-unit));
		background: var(--surface);
		border-radius: inherit;
	}

	.title-group {
		display: flex;
		flex-direction: column;
		gap: calc(8 * var(--auth-unit));
		text-align: center;
	}

	.page-label {
		color: var(--primary);
	}

	.subtitle {
		color: var(--text-secondary);
	}

	.login-modal > :global(.google-auth) {
		display: flex;
		align-items: center;
		justify-content: center;
		min-height: max(calc(38 * var(--auth-unit)), var(--auth-target-floor));
		padding: 0 calc(12 * var(--auth-unit));
		margin: calc(16 * var(--auth-unit)) 0;
		border-width: calc(1 * var(--auth-unit));
		border-radius: calc(9 * var(--auth-unit));
		font-size: var(--odi-font-14, 14px);
	}
	.login-modal > :global(p[role='alert']) { font-size: var(--odi-font-13, 13px); }

	.form {
		display: flex;
		flex-direction: column;
		gap: calc(16 * var(--auth-unit));
	}

	.form :global(.field) { gap: calc(8 * var(--auth-unit)); }
	.form :global(.field-label) { gap: calc(4 * var(--auth-unit)); }
	.form :global(.input-shell) {
		height: max(calc(50 * var(--auth-unit)), var(--auth-target-floor));
		padding: 0 calc(11 * var(--auth-unit)) 0 calc(20 * var(--auth-unit));
		gap: calc(12 * var(--auth-unit));
		border-width: calc(1 * var(--auth-unit));
		border-radius: calc(8 * var(--auth-unit));
	}
	.form :global(.field-icon) {
		width: calc(24 * var(--auth-unit));
		height: calc(24 * var(--auth-unit));
	}
	.form :global(.visibility-button) {
		width: max(calc(24 * var(--auth-unit)), var(--auth-target-floor));
		height: max(calc(24 * var(--auth-unit)), var(--auth-target-floor));
	}
	.form :global(.visibility-button img) {
		width: calc(22 * var(--auth-unit));
		height: calc(22 * var(--auth-unit));
	}

	.error-message {
		padding: calc(12 * var(--auth-unit)) calc(16 * var(--auth-unit));
		border-radius: calc(8 * var(--auth-unit));
		overflow-wrap: anywhere;
		background: var(--accent-light);
		color: var(--accent);
	}

	.actions {
		margin-top: auto;
		display: flex;
		flex-direction: column;
		gap: calc(12 * var(--auth-unit));
	}

	.actions :global(.button) {
		min-height: max(calc(50 * var(--auth-unit)), var(--auth-target-floor));
		padding: calc(10 * var(--auth-unit)) calc(16 * var(--auth-unit));
		gap: calc(10 * var(--auth-unit));
		border-width: calc(1 * var(--auth-unit));
		border-radius: calc(8 * var(--auth-unit));
	}

	.reset-link {
		align-self: center;
		min-height: var(--auth-target-floor);
		padding: 0;
		border: 0;
		background: transparent;
		color: var(--primary);
		text-decoration: underline;
		text-underline-offset: calc(3 * var(--auth-unit));
		cursor: pointer;
	}
	@media (max-width: 560px) {
		.login-modal { padding-inline: calc(24 * var(--auth-unit)); }
	}
</style>
