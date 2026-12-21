<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
 import { locale, copy } from "$lib/odi/i18n";
	import SessionSlider from "$lib/odi/components/session/SessionSlider.svelte";
	import SegmentedControl from "$lib/odi/components/session/SegmentedControl.svelte";
	import SessionSelect from "$lib/odi/components/session/SessionSelect.svelte";
	import LegacyInterviewValueHint from '$lib/odi/components/session/LegacyInterviewValueHint.svelte';
	import { interviewChoices, interviewDuration, isInterviewChoice, isInterviewDuration } from '$lib/odi/domain/interviewSettings';

	let {
		interviewTime = $bindable(0),
		interviewSituation = $bindable(""),
		language = $bindable(""),
		interviewerCount = $bindable("0"),
		answerOrder = $bindable("")
	}: {
		interviewTime?: number;
		interviewSituation?: string;
		language?: string;
		interviewerCount?: string;
		answerOrder?: string;
	} = $props();

	const timeTicks = $derived([
		{ value: 10, label: tr($siteLocale, "10분") },
		{ value: 20, label: tr($siteLocale, "20분") },
		{ value: 30, label: tr($siteLocale, "30분") },
		{ value: 40, label: tr($siteLocale, "40분") },
		{ value: 50, label: tr($siteLocale, "50분") },
		{ value: 60, label: tr($siteLocale, "60분") }
	]);

	const situationItems = $derived([
		{ label: tr($siteLocale, "일대일"), value: "one-to-one" },
		{ label: tr($siteLocale, "일대다"), value: "one-to-many" },
		{ label: tr($siteLocale, "다대다"), value: "many-to-many" }
	]);

	const legacyTime = $derived(interviewTime !== 0 && !isInterviewDuration(interviewTime));
	const validSituation = $derived(isInterviewChoice(interviewSituation, interviewChoices.situation));
	const legacyLanguage = $derived(language !== '' && !isInterviewChoice(language, interviewChoices.language));
	const legacyCount = $derived(interviewerCount !== '' && interviewerCount !== '0' && !isInterviewChoice(interviewerCount, interviewChoices.count));
	const legacyAnswerOrder = $derived(answerOrder !== '' && !isInterviewChoice(answerOrder, interviewChoices.answerOrder));

	const languageItems = $derived([
		...(legacyLanguage ? [{ label: language, value: language, disabled: true }] : []),
		{ label: tr($siteLocale, "한국어"), value: "ko" },
		{ label: tr($siteLocale, "영어"), value: "en" }
	]);

	const interviewerCountItems = $derived([
		...(legacyCount ? [{ label: interviewerCount, value: interviewerCount, disabled: true }] : []),
		{ label: tr($siteLocale, "1명"), value: "1" },
		{ label: tr($siteLocale, "2명"), value: "2" },
		{ label: tr($siteLocale, "3명"), value: "3" }
	]);

	const answerOrderItems = $derived([
		...(legacyAnswerOrder ? [{ label: answerOrder, value: answerOrder, disabled: true }] : []),
		{ label: tr($siteLocale, "첫번째"), value: "sequential" },
		{ label: tr($siteLocale, "자유 순서"), value: "free" },
		{ label: tr($siteLocale, "면접관 지정"), value: "interviewer-led" }
	]);
</script>

<section class="interview-section">
	<h2 class="text-title-middle">
		{tr($siteLocale, "면접 환경 정보")}
	</h2>

	<div class="environment-grid">
		<div class="field slider-field">
			<p class="text-body-active">
				{tr($siteLocale, "면접 시간")}
			</p>

			<div class="slider-wrap">
				<SessionSlider
					ariaLabel={copy($locale, "면접 시간")}
					mode="range"
					showValue
					valueDigits={2}
					valueSuffix={$locale === 'ko' ? '분' : ''}
					min={interviewDuration.min}
					max={interviewDuration.max}
					step={interviewDuration.step}
					majorTicks={timeTicks}
					bind:value={interviewTime}
				/>
			</div>
			{#if legacyTime}
				<LegacyInterviewValueHint value={interviewTime} />
			{/if}
		</div>

		<div class="field situation-field">
			<p class="text-body-active">
				{tr($siteLocale, "면접 상황")}
			</p>

			<SegmentedControl
                items={situationItems}
                label={tr($siteLocale, '면접 상황')}
                bind:selected={interviewSituation}
            />
			{#if interviewSituation && !validSituation}
				<LegacyInterviewValueHint value={interviewSituation} />
			{/if}
		</div>

		<div class="field language-field">
			<p class="text-body-active">
				{copy($locale, "사용 언어")}
			</p>

			<SessionSelect
				label={copy($locale, '사용 언어')}
				width="343px"
				placeholder={tr($siteLocale, "선택해주세요")}
				items={languageItems}
				bind:value={language}
			/>
			{#if legacyLanguage}
				<LegacyInterviewValueHint value={language} />
			{/if}
		</div>

		<div class="field interviewer-field">
			<p class="text-body-active">
				{tr($siteLocale, "면접관 수")}
			</p>

			<SessionSelect
				label={tr($siteLocale, '면접관 수')}
				width="343px"
				placeholder={tr($siteLocale, "선택해주세요")}
				items={interviewerCountItems}
				disabled={!validSituation}
				bind:value={interviewerCount}
			/>
			{#if legacyCount}
				<LegacyInterviewValueHint value={interviewerCount} />
			{/if}
		</div>

		<div class="field order-field">
			<p class="text-body-active">
				{tr($siteLocale, "답변 순서")}
			</p>

			<SessionSelect
				label={tr($siteLocale, '답변 순서')}
				width="343px"
				placeholder={tr($siteLocale, "선택해주세요")}
				items={answerOrderItems}
				disabled={!validSituation}
				bind:value={answerOrder}
			/>
			{#if legacyAnswerOrder}
				<LegacyInterviewValueHint value={answerOrder} />
			{/if}
		</div>
	</div>
</section>

<style>
	.interview-section {
		display: flex;
		flex-direction: column;
		gap: var(--space-6);
		container-type: inline-size;
	}

	.interview-section h2 {
		font-family: 'Noto Sans KR', var(--font-family);
		color: #030812;
		font-weight: 700;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.environment-grid {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		grid-template-rows: minmax(115px, auto) auto;
		column-gap: var(--space-10);
		row-gap: 34px;
		align-items: start;
	}

	.field {
		display: flex;
		flex-direction: column;
		gap: var(--space-4);
	}

	.field > p {
		font-family: '42dot Sans', var(--font-family);
		font-size: var(--odi-font-18, 18px);
		font-weight: 500;
		line-height: 1.5;
		color: #030812;
		letter-spacing: -0.01em;
	}

	.slider-field {
		grid-column: 1 / span 2;
		grid-row: 1;
		width: 100%;
		gap: 15px;
	}

	.situation-field {
		grid-column: 3 / span 2;
		grid-row: 1;
		width: 100%;
		gap: 18px;
	}

	.language-field {
		grid-column: 1;
		grid-row: 2;
		width: 100%;
	}

	.interviewer-field {
		grid-column: 3;
		grid-row: 2;
		width: 100%;
	}

	.order-field {
		grid-column: 4;
		grid-row: 2;
		width: 100%;
	}

	.slider-wrap {
		--slider-outset: 8px;
		--slider-label-gap: 3px;
		--slider-first-label-shift: -40%;
		--slider-last-label-shift: -50%;
		width: 100%;
		margin-top: 0;
	}

	@container (max-width: 1000px) {
		.environment-grid {
			grid-template-columns: repeat(2, minmax(0, 1fr));
			grid-template-rows: auto;
			gap: 24px;
		}

		.slider-field,
		.situation-field {
			grid-column: 1 / -1;
			grid-row: auto;
		}

		.language-field,
		.interviewer-field,
		.order-field {
			grid-column: auto;
			grid-row: auto;
		}

		.field :global(.select) {
			width: 100% !important;
		}

		.situation-field :global(.segmented-control) {
			display: grid;
			grid-template-columns: repeat(3, minmax(0, 1fr));
			gap: 8px;
		}

		.situation-field :global(.segment-item) {
			width: 100% !important;
		}
	}

	@container (max-width: 520px) {
		.environment-grid {
			grid-template-columns: 1fr;
			grid-template-rows: auto;
			row-gap: 20px;
		}

		.slider-field,
		.situation-field,
		.language-field,
		.interviewer-field,
		.order-field {
			grid-column: 1;
			grid-row: auto;
		}

		.situation-field :global(.segmented-control) {
			grid-template-columns: 1fr;
		}
	}
</style>
