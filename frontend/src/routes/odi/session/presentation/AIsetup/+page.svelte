<!-- src/routes/session/presentation/audience/+page.svelte -->
<script lang="ts">
	import { locale, copy } from "$lib/odi/i18n";
	import { goto } from '$app/navigation';
	import { onMount } from 'svelte';

	import { odiuser, template, type PresentationTemplate } from '$lib/odi/stores';
	import { audienceCountDefault, isAudienceCount } from '$lib/odi/domain/audienceCount';
	import ProgressStepper from '$lib/odi/components/session/ProgressStepper.svelte';
	import Button from '$lib/odi/components/common/Button.svelte';
	import TipCard from '$lib/odi/components/session/TipCard.svelte';
	import PresentationAISettingCard from '$lib/odi/components/session/PresentationAISettingCard.svelte';
	import { Check, whiteright as grayright } from '$lib/odi/icons';

	type PersonaType = '' | 'general' | 'student' | 'judge' | 'mixed';

	const steps = $derived([
		{ label: copy($locale, "발표 기본 정보") },
		{ label: copy($locale, "자료 업로드") },
		{ label: copy($locale, "AI 청중 설정") },
		{ label: copy($locale, "세션 확인") }
	]);

	let ready = $state(false);
	let isSaving = $state(false);
	let saveError = $state('');

	let personaType = $state('' as PersonaType);
	let audienceSize = $state(0);
	let previousInvalidAudience = $state<string | null>(null);
	let expertiseLevel = $state(0);
	let interestLevel = $state(0);

	function getPresentationDraft(): PresentationTemplate | null {
		const current = template.get();

		if (current?.type === 'presentation' && current.files.slide?.storage_path) {
			return current;
		}

		return null;
	}

	function toPersonaType(value: string): PersonaType {
		if (value === 'general' || value === 'student' || value === 'judge' || value === 'mixed') {
			return value;
		}

		if (value === '일반 청중') return 'general';
		if (value === '학생 중심') return 'student';
		if (value === '심사위원 중심') return 'judge';
		if (value === '혼합') return 'mixed';

		return '';
	}

	function toAudienceType(value: PersonaType) {
		if (value === '') return '';
		if (value === 'general') return '일반 청중';
		if (value === 'student') return '학생 중심';
		if (value === 'judge') return '심사위원 중심';
		return '혼합';
	}

	function toLevelNumber(value: string) {
		if (!value) return 0;
		if (value === '낮음') return 1;
		if (value === '높음') return 3;
		return 2;
	}

	function toLevelText(value: number) {
		if (value === 0) return '';
		if (value === 1) return '낮음';
		if (value === 3) return '높음';
		return '중간';
	}

	onMount(() => { void initialize(); });
	async function initialize() {
		if (!template.get()) {
			await odiuser.requireUser();
			template.loadFromRecent();
		}
		const draft = getPresentationDraft();
		if (draft === null) {
			void goto('/session/presentation/upload');
			return;
		}

		personaType = toPersonaType(draft.audience.audience_type);
		const savedAudience = draft.audience.audience_count === undefined ? audienceCountDefault : draft.audience.audience_count;
		if (isAudienceCount(savedAudience)) audienceSize = savedAudience;
		else previousInvalidAudience = String(savedAudience);
		expertiseLevel = toLevelNumber(draft.audience.expertise_level);
		interestLevel = toLevelNumber(draft.audience.interest_level);

		ready = true;
	}

	$effect(() => {
		if (!ready) return;

		template.patchAudience({
			audience_type: toAudienceType(personaType),
			...(isAudienceCount(audienceSize) ? { audience_count: audienceSize } : {}),
			expertise_level: toLevelText(expertiseLevel),
			interest_level: toLevelText(interestLevel)
		});
	});

	const canNext = $derived(personaType !== '' && isAudienceCount(audienceSize) && expertiseLevel >= 1 && interestLevel >= 1);

	async function goNext() {
		if (!canNext) return;
		if (isSaving || !template.get()?.files.slide?.storage_path) {
			await goto('/session/presentation/upload');
			return;
		}

		isSaving = true;
		saveError = '';

		try {
			// Wait VR에서 새로고침되어 메모리 store가 초기화돼도 일반 세션이 현재
			// 발표 자료와 옵션을 서버 recent_template에서 복구할 수 있게 보존합니다.
			await template.saveToRecent();
			await goto('/session/presentation/confirm');
		} catch (error) {
			saveError = error instanceof Error ? error.message : '발표 설정을 저장하지 못했습니다.';
		} finally {
			isSaving = false;
		}
	}
</script>

<main class="session-page setup-page">
	<header class="page-header">
		<p class="page-label text-caption-main">Session Setup</p>

		<div class="title-group">
			<h1 class="text-title-main">{copy($locale, "AI 청중 설정")}</h1>
			<p class="subtitle text-caption-main">
				{copy($locale, "청중 페르소나를 설정하여 원하는 발표 분위기를 구성할 수 있어요.")}
			</p>
		</div>
	</header>

	<ProgressStepper {steps} currentStep={2} />
	{#if previousInvalidAudience !== null && !isAudienceCount(audienceSize)}
		<p class="save-error" role="alert">{copy($locale, '이전 청중 규모는 현재 회의실 지원 범위를 벗어납니다. 4~10명 중 다시 선택해 주세요.')} ({previousInvalidAudience})</p>
	{/if}

	<section class="content-grid">
		<PresentationAISettingCard
			bind:personaType
			bind:audienceSize
			bind:expertiseLevel
			bind:interestLevel
		/>

		<TipCard
			title={copy($locale, "청중 페르소나 선택 TIP")}
			description={copy($locale, "AI 청중은 실시간으로 발표에 반응합니다.")}
			tips={[
				{
					icon: Check,
					description: copy($locale, "청중 유형에 따라 질문 수준과 반응이 달라집니다.")
				},
				{
					icon: Check,
					description: copy($locale, "발표 내용에 맞춰 피드백을 제공합니다.")
				},
				{
					icon: Check,
					description: copy($locale, "실제 청중처럼 다양한 반응을 경험할 수 있습니다.")
				},
				{
					icon: Check,
					description: copy($locale, "전문성을 고려한 현실적인 질의를 제공합니다.")
				},
				{
					icon: Check,
					description:
						copy($locale, "청중 규모와 분위기에 따라 발표 몰입도와 대응력을 효과적으로 훈련할 수 있습니다.")
				}
			]}
		/>
	</section>

	<footer class="page-actions">
		{#if saveError}
			<p class="save-error" role="alert">{copy($locale, saveError)}</p>
		{/if}
		<Button
			variant="primary"
			width="212px"
			onclick={() => goto('/session/presentation/upload')}
		>
			{copy($locale, "이전 단계")}
		</Button>

		<Button
			variant="primary"
			width="212px"
			disabled={!canNext || isSaving}
			trailingIcon={grayright}
			onclick={goNext}
		>
			{isSaving ? copy($locale, "설정 저장 중...") : copy($locale, "다음 단계")}
		</Button>
	</footer>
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

	.page-label {
		color: var(--primary);
	}

	.title-group {
		display: flex;
		flex-direction: column;
		gap: var(--space-2);
	}

	.subtitle {
		color: var(--text-secondary);
	}

	.content-grid {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 432px;
		gap: var(--space-5);
		align-items: stretch;
	}

	.page-actions {
		display: flex;
		justify-content: flex-end;
		gap: var(--space-4);
	}

	.save-error {
		margin: auto 0;
		color: var(--accent);
		font-size: var(--odi-font-14, 14px);
	}

	@media (max-width: 1180px) {
		.content-grid {
			grid-template-columns: 1fr;
		}
	}

	@media (max-width: 640px) {
		.session-page {
			padding-block: 24px 32px;
		}
		.page-actions {
			align-items: stretch;
			flex-direction: column-reverse;
		}
		.page-actions :global(.button) {
			width: 100% !important;
		}
	}
</style>
