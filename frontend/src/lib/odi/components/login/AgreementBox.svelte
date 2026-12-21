<!-- src/lib/odi/components/login/AgreementBox.svelte -->
<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import {
		authCheckboxChecked as CheckBox,
		authCheckboxUnchecked as CheckBoxOutlineBlank,
		authChevronDown as ChevronRight
	} from "$lib/odi/icons";

	let {
		allAgreed = $bindable(false),
		serviceAgreed = $bindable(false),
		privacyAgreed = $bindable(false),
		marketingAgreed = $bindable(false),
		onOpenTerm
	}: {
		allAgreed?: boolean;
		serviceAgreed?: boolean;
		privacyAgreed?: boolean;
		marketingAgreed?: boolean;
		onOpenTerm?: (type: "all" | "service" | "privacy" | "marketing") => void;
	} = $props();

	const partiallyAgreed = $derived(!allAgreed && (serviceAgreed || privacyAgreed || marketingAgreed));

	function toggleAll() {
		const next = !allAgreed;
		allAgreed = next;
		serviceAgreed = next;
		privacyAgreed = next;
		marketingAgreed = next;
	}

	function syncAll() {
		allAgreed = serviceAgreed && privacyAgreed && marketingAgreed;
	}

	function toggleService() {
		serviceAgreed = !serviceAgreed;
		syncAll();
	}

	function togglePrivacy() {
		privacyAgreed = !privacyAgreed;
		syncAll();
	}

	function toggleMarketing() {
		marketingAgreed = !marketingAgreed;
		syncAll();
	}
</script>

<div class="agreement-section">
	<p class="agreement-label text-body-active">{tr($siteLocale, "약관 동의")}</p>

	<div class="agreement-box">
		<div class="agreement-row">
			<button
				type="button"
				class="check-area clickable"
				role="checkbox"
				aria-checked={partiallyAgreed ? "mixed" : allAgreed}
				onclick={toggleAll}
			>
				{#if partiallyAgreed}
					<svg class="mixed-mark" width="24" height="24" viewBox="0 0 24 24" aria-hidden="true">
						<rect x="3" y="3" width="18" height="18" rx="2" fill="#0033ff" />
						<path d="M7 12h10" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" />
					</svg>
				{:else}
					<img src={allAgreed ? CheckBox : CheckBoxOutlineBlank} alt="" />
				{/if}
				<span class="text-body">{tr($siteLocale, "모든 약관에 동의합니다.")}</span>
			</button>

		</div>

		<div class="agreement-row">
			<button type="button" class="check-area clickable" role="checkbox" aria-checked={serviceAgreed} onclick={toggleService}>
				<img src={serviceAgreed ? CheckBox : CheckBoxOutlineBlank} alt="" />
				<span class="text-body">{tr($siteLocale, "[필수] 서비스 이용약관 동의")}</span>
			</button>

			<button type="button" class="term-button clickable" onclick={() => onOpenTerm?.("service")}>
				<span>{tr($siteLocale, "전문 보기")}</span>
				<img src={ChevronRight} alt="" />
			</button>
		</div>

		<div class="agreement-row">
			<button type="button" class="check-area clickable" role="checkbox" aria-checked={privacyAgreed} onclick={togglePrivacy}>
				<img src={privacyAgreed ? CheckBox : CheckBoxOutlineBlank} alt="" />
				<span class="text-body">{tr($siteLocale, "[필수] 개인정보 수집 및 이용 동의")}</span>
			</button>

			<button type="button" class="term-button clickable" onclick={() => onOpenTerm?.("privacy")}>
				<span>{tr($siteLocale, "전문 보기")}</span>
				<img src={ChevronRight} alt="" />
			</button>
		</div>

		<div class="agreement-row">
			<button type="button" class="check-area clickable" role="checkbox" aria-checked={marketingAgreed} onclick={toggleMarketing}>
				<img src={marketingAgreed ? CheckBox : CheckBoxOutlineBlank} alt="" />
				<span class="text-body">{tr($siteLocale, "[선택] 서비스 소식 및 혜택 알림 수신 동의")}</span>
			</button>

			<button type="button" class="term-button clickable" onclick={() => onOpenTerm?.("marketing")}>
				<span>{tr($siteLocale, "전문 보기")}</span>
				<img src={ChevronRight} alt="" />
			</button>
		</div>
	</div>
</div>

<style>
	.agreement-section {
		display: flex;
		flex-direction: column;
		gap: var(--space-4);
	}

	.agreement-label {
		color: var(--brand-black);
		font-size: var(--odi-font-18, 18px);
		font-weight: 700;
		min-height: 22px;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.agreement-box {
		width: 100%;
		padding: 15px 19px;
		display: flex;
		flex-direction: column;
		gap: var(--space-4);
		border: 1px solid #d4d6e2;
		border-radius: var(--radius-sm);
		background: var(--surface);
	}

	.agreement-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-5);
	}

	.check-area {
		display: flex;
		align-items: center;
		gap: 10px;
		color: var(--brand-black);
		text-align: left;
	}

	.check-area img,
	.mixed-mark {
		width: 24px;
		height: 24px;
		object-fit: contain;
		flex-shrink: 0;
	}
	.check-area span { font-size: var(--odi-font-18, 18px); line-height: 1.2; letter-spacing: -0.01em; }

	.term-button {
		display: flex;
		align-items: center;
		gap: 4px;
		color: #616678;
		font-size: var(--caption-size);
		font-weight: var(--font-medium);
		line-height: 1.2;
		letter-spacing: -0.01em;
		white-space: nowrap;
	}

	.term-button img {
		transform: rotate(-90deg);
		width: 15px;
		height: 15px;
		object-fit: contain;
	}
	@media (max-width: 760px) {
		.agreement-row { gap: 12px; }
		.check-area { flex: 1 1 auto; min-width: 0; }
		.check-area span { word-break: keep-all; overflow-wrap: anywhere; }
		.term-button, .term-button img { flex-shrink: 0; }
	}
</style>
