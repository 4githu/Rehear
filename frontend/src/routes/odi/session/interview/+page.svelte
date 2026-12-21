<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
 import { locale, copy } from "$lib/odi/i18n";
	import TemplateSaveBar from '$lib/odi/components/session/TemplateSaveBar.svelte';
	import { whiteright } from '$lib/odi/icons';
	import { goto } from '$app/navigation';
	import { onMount } from 'svelte';

	import Button from '$lib/odi/components/common/Button.svelte';
	import { template, type InterviewTemplate } from '$lib/odi/stores';
	import { interviewChoices, isInterviewChoice, isInterviewDuration, normalizeInterviewChoice } from '$lib/odi/domain/interviewSettings';
	import ProgressStepper from '$lib/odi/components/session/ProgressStepper.svelte';
	const steps = $derived([
		{ label: tr($siteLocale, "면접 기본 정보") },
		{ label: tr($siteLocale, "자료 업로드") },
		{ label: tr($siteLocale, "AI 면접관 설정") },
		{ label: tr($siteLocale, "세션 확인") }
	]);
	import SessionBasicInfoCard from '$lib/odi/components/session/InterviewSessionBasicInfoCard.svelte';

	let basicInfo = $state({
		company: '',
		department: '',
		position: '',
		jobDetail: '',

		interviewTime: 0,
		interviewSituation: '',
		language: '',
		interviewerCount: '0',
		answerOrder: ''
	});

	function ensureInterviewDraft(): InterviewTemplate {
		const current = template.get();

		if (current?.type === 'interview') {
			return current;
		}

		template.setDefault('interview');
		return template.get() as InterviewTemplate;
	}

	let ready = $state(false);

	onMount(() => {
		const draft = ensureInterviewDraft();

		basicInfo.company = draft.environment.company_name ?? '';
		basicInfo.department = draft.environment.department ?? '';
		basicInfo.position = draft.environment.position ?? '';
		basicInfo.jobDetail = draft.environment.job_detail ?? '';
		basicInfo.language = normalizeInterviewChoice(draft.environment.language, interviewChoices.language);
		basicInfo.interviewTime = draft.environment.duration_minutes ?? 0;
		basicInfo.interviewSituation = normalizeInterviewChoice(draft.environment.interview_context, interviewChoices.situation);
		basicInfo.interviewerCount = normalizeInterviewChoice(String(draft.environment.interviewer_count ?? 0), interviewChoices.count);
		basicInfo.answerOrder = normalizeInterviewChoice(draft.environment.answer_order, interviewChoices.answerOrder);

		ready = true;
	});

	function syncDraft() {
		if (!ready) return;
		template.patchEnvironment({
			company_name: basicInfo.company,
			department: basicInfo.department,
			position: basicInfo.position,
			job_detail: basicInfo.jobDetail,
			language: basicInfo.language,
			duration_minutes: basicInfo.interviewTime,
			interview_context: basicInfo.interviewSituation,
			interviewer_count: Number(basicInfo.interviewerCount),
			answer_order: basicInfo.answerOrder
		});
	}

	function goPrev() {
		goto('/');
	}

	function goNext() {
		if (!canNext) return;
		syncDraft();
		goto('/session/interview/upload');
	}

	const canNext = $derived(
		basicInfo.company.trim().length > 0 &&
			basicInfo.department.trim().length > 0 &&
			basicInfo.position.trim().length > 0 &&
			isInterviewDuration(basicInfo.interviewTime) &&
			isInterviewChoice(basicInfo.interviewSituation, interviewChoices.situation) &&
			isInterviewChoice(basicInfo.language, interviewChoices.language) &&
			isInterviewChoice(basicInfo.interviewerCount, interviewChoices.count) &&
			isInterviewChoice(basicInfo.answerOrder, interviewChoices.answerOrder)
	);
</script>

<main class="session-page setup-page">
	<header class="page-header">
		<p class="text-caption-main eyebrow">Session Setup</p>

		<div class="title-group">
			<h1 class="text-title-main">{tr($siteLocale, "면접 기본 정보")}</h1>

			<p class="text-caption-main description">
				{tr($siteLocale, "실전과 같은 환경을 설정하고, AI 면접관과 함께 연습을 시작해요.")}
			</p>
		</div>
	</header>

	<ProgressStepper {steps} currentStep={0} />

	<SessionBasicInfoCard
		bind:company={
			() => basicInfo.company,
			(value) => {
				basicInfo.company = value;
				if (ready) template.patchEnvironment({ company_name: value });
			}
		}
		bind:department={
			() => basicInfo.department,
			(value) => {
				basicInfo.department = value;
				if (ready) template.patchEnvironment({ department: value });
			}
		}
		bind:position={
			() => basicInfo.position,
			(value) => {
				basicInfo.position = value;
				if (ready) template.patchEnvironment({ position: value });
			}
		}
		bind:jobDetail={
			() => basicInfo.jobDetail,
			(value) => {
				basicInfo.jobDetail = value;
				if (ready) template.patchEnvironment({ job_detail: value });
			}
		}
		bind:interviewTime={
			() => basicInfo.interviewTime,
			(value) => {
				basicInfo.interviewTime = value;
				if (ready) template.patchEnvironment({ duration_minutes: value });
			}
		}
		bind:interviewSituation={
			() => basicInfo.interviewSituation,
			(value) => {
				basicInfo.interviewSituation = value;
				if (ready) template.patchEnvironment({ interview_context: value });
			}
		}
		bind:language={
			() => basicInfo.language,
			(value) => {
				basicInfo.language = value;
				if (ready) template.patchEnvironment({ language: value });
			}
		}
		bind:interviewerCount={
			() => basicInfo.interviewerCount,
			(value) => {
				basicInfo.interviewerCount = value;
				if (ready) template.patchEnvironment({ interviewer_count: Number(value) });
			}
		}
		bind:answerOrder={
			() => basicInfo.answerOrder,
			(value) => {
				basicInfo.answerOrder = value;
				if (ready) template.patchEnvironment({ answer_order: value });
			}
		}
	/>

	<div class="actions">
		<Button variant="secondary" width="212px" disabled>{copy($locale, "이전 단계")}</Button>

		<Button width="212px" trailingIcon={whiteright} disabled={!canNext} onclick={goNext}>{copy($locale, "다음 단계")}</Button>
	</div>
	<TemplateSaveBar />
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

	.actions {
		display: flex;
		justify-content: flex-end;
		align-items: center;

		gap: var(--space-4);
	}
</style>
