<!-- src/lib/odi/components/login/AuthField.svelte -->
<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import type { HTMLInputAttributes } from 'svelte/elements';
	import { authCheck as Check, authVisibility as Visibility } from '$lib/odi/icons';

	let {
		label,
		type = 'text',
		value = $bindable(''),
		placeholder = '',
		icon,
		message = '',
		error = '',
		success = '',
		disabled = false,
		autocomplete = undefined,
		required = false,
		setup = false
	}: {
		label: string;
		type?: 'text' | 'email' | 'password';
		value?: string;
		placeholder?: string;
		icon?: string;
		message?: string;
		error?: string;
		success?: string;
		disabled?: boolean;
		autocomplete?: HTMLInputAttributes['autocomplete'];
		required?: boolean;
		setup?: boolean;
	} = $props();

	let visible = $state(false);
	const inputId = $props.id();
	const inputType = $derived(type === 'password' && visible ? 'text' : type);
	const hasFeedback = $derived(Boolean(error || success || message));
</script>

<div class="field" class:setup>
	<label class="field-label text-body-active" for={inputId}>
		{label}
		{#if required && !setup}
			<span>*</span>
		{/if}
	</label>

	<div class="input-shell" class:error={Boolean(error)} class:success={Boolean(success)}>
		{#if icon}
			<img class="field-icon" src={icon} alt="" />
		{/if}

		<input
			id={inputId}
			class="field-input text-body"
			type={inputType}
			bind:value
			{placeholder}
			{disabled}
			{autocomplete}
			{required}
			aria-invalid={Boolean(error)}
			aria-describedby={hasFeedback ? inputId + '-feedback' : undefined}
		/>

		{#if type === 'password'}
			<button
				type="button"
				class="visibility-button clickable"
				onclick={() => (visible = !visible)}
				aria-label={visible ? tr($siteLocale, "비밀번호 숨기기") : tr($siteLocale, "비밀번호 보기")}
				aria-pressed={visible}
			>
				<img src={Visibility} alt="" />
			</button>
		{/if}
	</div>

	{#if hasFeedback}
		<p
			class="feedback text-caption-medium"
			id={inputId + '-feedback'}
			class:error={Boolean(error)}
			class:success={Boolean(success)}
		>
			{#if success}
				<img src={Check} alt="" />
				<span>{success}</span>
			{:else if error}
				<span>{error}</span>
			{:else}
				<span>{message}</span>
			{/if}
		</p>
	{/if}
</div>

<style>
	.field {
		display: flex;
		flex-direction: column;
		gap: var(--space-4);
	}

	.field-label {
		display: flex;
		align-items: center;
		gap: var(--space-1);
		color: var(--brand-black);
	}

	.field-label span {
		color: var(--primary);
	}

	.input-shell {
		width: 100%;
		height: 50px;
		padding: 0 11px 0 20px;
		display: flex;
		align-items: center;
		gap: var(--space-3);
		border: 1px solid var(--cool-grey-light-active);
		border-radius: var(--radius-sm);
		background: var(--surface);
	}

	.input-shell:focus-within {
		border-color: var(--primary);
		box-shadow: 0 0 0 2px var(--blue-light);
	}

	.input-shell.error {
		border-color: var(--accent);
	}

	.input-shell.success {
		border-color: #44c699;
	}

	.field-icon {
		width: 24px;
		height: 24px;
		object-fit: contain;
		flex-shrink: 0;
	}

	.field-input {
		flex: 1;
		min-width: 0;
		height: 100%;
		border: 0;
		background: transparent;
		color: var(--brand-black);
	}

	.field-input::placeholder {
		color: var(--text-secondary);
	}

	.visibility-button {
		width: 24px;
		height: 24px;
		display: flex;
		align-items: center;
		justify-content: center;
		flex-shrink: 0;
	}

	.visibility-button img {
		width: 22px;
		height: 22px;
		object-fit: contain;
	}

	.feedback {
		display: flex;
		align-items: center;
		gap: var(--space-2);
		color: var(--text-secondary);
	}

	.feedback img {
		width: 17px;
		height: 17px;
		object-fit: contain;
	}

	.feedback > span { min-width: 0; overflow-wrap: anywhere; }
	.feedback.error {
		color: var(--accent);
	}

	.feedback.success {
		color: #44c699;
	}

	.setup {
		gap: 16px;
		min-height: 118px;
	}

	.setup .field-label {
		font-size: var(--odi-font-18, 18px);
		min-height: 22px;
		line-height: 1.2;
		font-weight: 700;
		letter-spacing: -0.01em;
	}

	.setup .input-shell {
		border-color: #d4d6e2;
		padding-inline: 19px 26px;
		gap: 10px;
	}

	.setup .input-shell.error { border-color: var(--accent); }
	.setup .input-shell:focus-within { border-color: var(--primary); }
	.setup .field-input { font-size: var(--odi-font-18, 18px); line-height: 1.2; letter-spacing: -0.01em; }
	.setup .field-input::placeholder { color: #616678; }
	.setup .feedback { margin-top: -11px; font-size: var(--odi-font-14, 14px); line-height: 1.2; letter-spacing: -0.01em; }
	.setup .feedback.success { color: #44c699; }
	@media (max-width: 1100px), (max-height: 850px) {
		.field { min-width: 0; }
		.setup { min-height: 98px; gap: 10px; }
		.setup .feedback { margin-top: 0; }
	}
	@media (max-width: 760px) {
		.input-shell, .setup .input-shell { padding-inline: 12px; gap: 8px; }
		.setup .field-input { font-size: var(--odi-font-18, 16px); }
		.visibility-button { width: 40px; height: 44px; }
	}
</style>
