<!-- src/lib/odi/components/login/RegisterBasicStep.svelte -->
<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
 import { locale, copy } from "$lib/odi/i18n";
	import {
		authPerson as Person,
		authMail as Mail,
		authLock as Lock
	} from "$lib/odi/icons";

	import AuthField from "$lib/odi/components/login/AuthField.svelte";
	import AgreementBox from "$lib/odi/components/login/AgreementBox.svelte";

	let {
		name = $bindable(""),
		email = $bindable(""),
		password = $bindable(""),
		passwordConfirm = $bindable(""),
		allAgreed = $bindable(false),
		serviceAgreed = $bindable(false),
		privacyAgreed = $bindable(false),
		marketingAgreed = $bindable(false),
		passwordError = "",
		passwordConfirmError = "",
		nameSuccess = "",
		emailValid = false,
		passwordValid = false,
		onOpenTerm
	}: {
		name?: string;
		email?: string;
		password?: string;
		passwordConfirm?: string;
		allAgreed?: boolean;
		serviceAgreed?: boolean;
		privacyAgreed?: boolean;
		marketingAgreed?: boolean;
		passwordError?: string;
		passwordConfirmError?: string;
		nameSuccess?: string;
		emailValid?: boolean;
		passwordValid?: boolean;
		onOpenTerm?: (type: "all" | "service" | "privacy" | "marketing") => void;
	} = $props();
</script>

<div class="basic-step">
	<div class="field-grid">
		<AuthField
			label={tr($siteLocale, "이름")}
			placeholder={tr($siteLocale, "이름을 입력해주세요")}
			icon={Person}
			autocomplete="name"
			bind:value={name}
			success={nameSuccess}
			setup
			required
		/>

		<AuthField
			label={copy($locale, "이메일")}
			type="email"
			placeholder={copy($locale, "이메일 주소를 입력해주세요")}
			icon={Mail}
			autocomplete="email"
			bind:value={email}
			success={emailValid ? tr($siteLocale, "이메일 형식이 올바릅니다") : ""}
			setup
			required
		/>

		<AuthField
			label={copy($locale, "비밀번호")}
			type="password"
			placeholder={tr($siteLocale, "영문, 숫자, 특수문자 포함 8자리 이상")}
			icon={Lock}
			autocomplete="new-password"
			bind:value={password}
			error={passwordError}
			success={passwordValid ? tr($siteLocale, "비밀번호 요구 사항을 충족합니다") : ""}
			setup
			required
		/>

		<AuthField
			label={tr($siteLocale, "비밀번호 확인")}
			type="password"
			placeholder={tr($siteLocale, "비밀번호를 다시 입력해주세요")}
			icon={Lock}
			autocomplete="new-password"
			bind:value={passwordConfirm}
			error={passwordConfirmError}
			success={passwordConfirm && !passwordConfirmError ? "비밀번호가 일치합니다" : ""}
			setup
			required
		/>
	</div>

	<div class="agreements">
		<AgreementBox
			bind:allAgreed
			bind:serviceAgreed
			bind:privacyAgreed
			bind:marketingAgreed
			{onOpenTerm}
		/>
	</div>
</div>

<style>
	.basic-step {
		display: flex;
		flex-direction: column;
	}

	.field-grid {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 40px;
	}

	.agreements {
		margin-top: 40px;
		border-top: 2px solid #dce0e8;
		padding-top: 46px;
	}

	@media (max-width: 1100px) {
		.field-grid {
			grid-template-columns: minmax(0, 1fr);
			gap: 20px;
		}
	}
	@media (max-height: 850px), (max-width: 1100px) {
		.field-grid { row-gap: 20px; }
		.agreements { margin-top: 20px; padding-top: 22px; }
	}
</style>
