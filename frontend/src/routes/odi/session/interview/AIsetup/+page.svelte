<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
 import { locale, copy } from "$lib/odi/i18n";
	import { onMount } from 'svelte';
	import { template } from '$lib/odi/stores';
	import { interviewChoices, isInterviewChoice, normalizeInterviewChoice } from '$lib/odi/domain/interviewSettings';
	import { goto } from '$app/navigation';

	import Button from '$lib/odi/components/common/Button.svelte';
	import ProgressStepper from '$lib/odi/components/session/ProgressStepper.svelte';
	import InterviewerSettingCard from '$lib/odi/components/session/InterviewAISettingCard.svelte';
	import TipCard from '$lib/odi/components/session/TipCard.svelte';

	import { Check, puplecheck, whiteright } from '$lib/odi/icons';

	const steps = $derived([
		{ label: tr($siteLocale, "면접 기본 정보") },
		{ label: tr($siteLocale, "자료 업로드") },
		{ label: tr($siteLocale, "AI 면접관 설정") },
		{ label: tr($siteLocale, "세션 확인") }
	]);

	let interviewerPersona = $state('');
	let interviewStyle = $state('');
	const canNext = $derived(
		isInterviewChoice(interviewerPersona, interviewChoices.persona) &&
		isInterviewChoice(interviewStyle, interviewChoices.style)
	);

	const tips = $derived([
		{
			icon: puplecheck,
			description: tr($siteLocale, "페르소나에 따라 질문의 영역, 난이도가 조절됩니다.")
		},
		{
			icon: Check,
			description: tr($siteLocale, "답변에 맞춰 후속 질문을 제공합니다.")
		},
		{
			icon: Check,
			description: tr($siteLocale, "중립적인 태도로 균형 잡힌 피드백을 제공합니다.")
		},
		{
			icon: Check,
			description: tr($siteLocale, "직무 중심 질문으로 핵심 역량을 집중 평가합니다.")
		},
		{
			icon: Check,
			description:
				tr($siteLocale, "스타일에 따라 압박 및 분위기를 조성하여 집중도를 높이고 유연한 대처 능력을 훈련할 수 있습니다.")
		}
	]);

	function previousStep() {
		goto('/session/interview/upload');
	}

	onMount(() => {
		const draft = template.get();
		if (draft?.type === 'interview') {
			interviewerPersona = normalizeInterviewChoice(draft.audience?.interviewer_persona, interviewChoices.persona);
			interviewStyle = normalizeInterviewChoice(draft.audience?.interview_style, interviewChoices.style);
		}
	});
	function nextStep() {
		if (!canNext) return;
		template.patchAudience({
			interviewer_persona: interviewerPersona,
			interview_style: interviewStyle
		});
		void goto('/session/interview/confirm');
	}
</script>

<main class="session-page setup-page">
	<header class="page-header">
		<p class="text-caption-main eyebrow">Session Setup</p>

		<div class="title-group">
			<h1 class="text-title-main">{tr($siteLocale, "AI 면접관 설정")}</h1>

			<p class="text-caption-main description">
				{tr($siteLocale, "면접관의 역할과 스타일을 설정하여 원하는 면접 분위기를 구성할 수 있어요.")}
			</p>
		</div>
	</header>

	<ProgressStepper {steps} currentStep={2} />

	<div class="content-row">
		<InterviewerSettingCard bind:interviewerPersona bind:interviewStyle />

		<TipCard
			title={tr($siteLocale, "면접관 선택 TIP")}
			description={tr($siteLocale, "AI 면접관은 실시간으로 지원자와 소통합니다.")}
			{tips}
		/>
	</div>

	<div class="actions">
		<Button variant="secondary" width="212px" onclick={previousStep}>{copy($locale, "이전 단계")}</Button>

		<Button width="212px" trailingIcon={whiteright} disabled={!canNext} onclick={nextStep}>{copy($locale, "다음 단계")}</Button>
	</div>
</main>

<style>
	.session-page {
		width: 100%;
		min-height: 100vh;
		padding: var(--odi-page-padding-top) var(--odi-page-padding-inline)
			var(--odi-page-padding-bottom);

		display: flex;
		flex-direction: column;

		gap: var(--space-6);
		background: var(--surface);
	}

	.page-header {
		display: flex;
		flex-direction: column;

		gap: var(--space-6);
	}

	.eyebrow {
		color: var(--primary);
	}

	.title-group {
		display: flex;
		flex-direction: column;

		gap: var(--space-2);
	}

	.description {
		color: var(--text-secondary);
	}

	.content-row {
		display: grid;

		grid-template-columns: minmax(0, 1fr) 432px;

		align-items: stretch;

		gap: var(--space-3);
	}

	.actions {
		display: flex;
		justify-content: flex-end;
		align-items: center;

		gap: var(--space-4);
	}

	@media (max-width: 1180px) {
		.content-row {
			grid-template-columns: 1fr;
		}
	}

	@media (max-width: 640px) {
		.session-page {
			padding-block: 24px 32px;
		}
		.actions {
			align-items: stretch;
			flex-direction: column-reverse;
		}
		.actions :global(.button) {
			width: 100% !important;
		}
	}
</style>
