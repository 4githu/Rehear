<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import TextInput from "$lib/odi/components/common/TextInput.svelte";

	let {
		company = $bindable(""),
		department = $bindable(""),
		position = $bindable(""),
		jobDetail = $bindable("")
	}: {
		company?: string;
		department?: string;
		position?: string;
		jobDetail?: string;
	} = $props();
</script>

<section class="company-section">
	<h2 class="text-title-middle">
		{tr($siteLocale, "지원 회사 정보")}
	</h2>

	<div class="input-row">
		<TextInput
			label={tr($siteLocale, "기업명")}
			required
			width="342.5px"
			placeholder={tr($siteLocale, "입력해주세요")}
			bind:value={company}
		/>

		<TextInput
			label={tr($siteLocale, "지원 부서")}
			required
			width="342.5px"
			placeholder={tr($siteLocale, "입력해주세요")}
			bind:value={department}
		/>

		<TextInput
			label={tr($siteLocale, "지원 포지션")}
			required
			width="342.5px"
			placeholder={tr($siteLocale, "입력해주세요")}
			bind:value={position}
		/>

		<TextInput
			label={tr($siteLocale, "상세 직무")}
			width="342.5px"
			placeholder={tr($siteLocale, "입력해주세요")}
			bind:value={jobDetail}
		/>
	</div>
</section>

<style>
	.company-section {
		display: flex;
		flex-direction: column;
		gap: var(--space-6);
		container-type: inline-size;
	}

	.company-section h2 {
		color: #030812;
		font-family: 'Noto Sans KR', var(--font-family);
		font-weight: 700;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.input-row :global(.text-input .label) {
		font-family: '42dot Sans', var(--font-family);
		font-weight: 500;
		font-size: var(--odi-font-18, 18px);
		line-height: 1.5;
		letter-spacing: -0.01em;
		color: #030812;
	}

	.input-row :global(.text-input) {
		gap: 10px;
	}

	.input-row :global(.text-input .required) {
		color: #030812;
	}

	.input-row :global(.text-input input) {
		border-color: #caced9;
		font-size: var(--odi-font-18, 18px);
		font-weight: 400;
		line-height: 1.3;
		letter-spacing: -0.01em;
		padding-inline-start: 19px;
		color: #030812;
	}

	.input-row :global(.text-input input::placeholder) {
		color: #969cac;
	}

	.input-row {
		display: flex;
		align-items: flex-start;
		gap: var(--space-10);
	}

	@container (max-width: 1050px) {
		.input-row {
			display: grid;
			grid-template-columns: repeat(2, minmax(0, 1fr));
			gap: 20px;
		}

		.input-row :global(.text-input) {
			width: 100% !important;
			min-width: 0;
		}
	}

	@container (max-width: 480px) {
		.input-row {
			grid-template-columns: 1fr;
			gap: 16px;
		}
	}
</style>
