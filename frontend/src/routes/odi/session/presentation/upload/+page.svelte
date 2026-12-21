<!-- src/routes/session/presentation/upload/+page.svelte -->

<script lang="ts">
	import { locale, copy } from "$lib/odi/i18n";
	import { goto } from '$app/navigation';
	import { onMount } from 'svelte';

	import { template, type OdiFileRef, type PresentationTemplate } from '$lib/odi/stores';
	import { uploadTempFile } from '$lib/odi/stores';

	import ProgressStepper from '$lib/odi/components/session/ProgressStepper.svelte';
	import Button from '$lib/odi/components/common/Button.svelte';
	import TipCard from '$lib/odi/components/session/TipCard.svelte';
	import PresentationUploadFileCard from '$lib/odi/components/session/PresentationUploadFileCard.svelte';

	import { TextSnippetIcon, MyLocationIcon, whiteright as grayright } from '$lib/odi/icons';

	const steps = $derived([
		{ label: copy($locale, "발표 기본 정보") },
		{ label: copy($locale, "자료 업로드") },
		{ label: copy($locale, "AI 청중 설정") },
		{ label: copy($locale, "세션 확인") }
	]);

	let ready = $state(false);

	let slideFileRef = $state(null as OdiFileRef | null);
	let paperFileRef = $state(null as OdiFileRef | null);
	let scriptText = $state('');

	let slideUploading = $state(false);
	let paperUploading = $state(false);
	let slideError = $state('');
	let paperError = $state('');
	let savingScript = $state(false);
	let scriptSaveError = $state('');

	function ensurePresentationDraft(): PresentationTemplate {
		const current = template.get();

		if (current?.type === 'presentation') {
			return current;
		}

		// 새 세션 화면에서는 저장된 최근 템플릿 대신 빈 기본 draft만 사용합니다.
		template.setDefault('presentation');
		return template.get() as PresentationTemplate;
	}

	onMount(() => {
		const draft = ensurePresentationDraft();

		slideFileRef = draft.files.slide;
		paperFileRef = draft.files.paper;
		scriptText = draft.files.script_content ?? '';

		ready = true;
	});

	function syncScript() {
		if (!ready) return;

		if (template.get()?.files.script_content !== scriptText)
			template.patchFiles({ script_content: scriptText, script_sections: undefined });
	}

	const canNext = $derived(
		Boolean(slideFileRef?.storage_path) && !slideUploading && !paperUploading
	);

	async function handleSlideSelected(file: File) {
		slideUploading = true;
		slideError = '';

		try {
			const uploaded = await uploadTempFile(file, 'slide');
			slideFileRef = uploaded;

			template.patchFiles({
				slide: uploaded
			});
		} catch (error) {
			slideError = error instanceof Error ? error.message : '발표 슬라이드 업로드에 실패했습니다.';
		} finally {
			slideUploading = false;
		}
	}

	async function handlePaperSelected(file: File) {
		paperUploading = true;
		paperError = '';

		try {
			const uploaded = await uploadTempFile(file, 'paper');
			paperFileRef = uploaded;

			template.patchFiles({
				paper: uploaded
			});
		} catch (error) {
			paperError = error instanceof Error ? error.message : '논문 PDF 업로드에 실패했습니다.';
		} finally {
			paperUploading = false;
		}
	}

	function clearSlide() {
		slideFileRef = null;
		slideError = '';

		template.patchFiles({
			slide: null
		});
	}

	function clearPaper() {
		paperFileRef = null;
		paperError = '';

		template.patchFiles({
			paper: null
		});
	}

	async function checkScript() {
		if (savingScript) return;
		savingScript = true;
		scriptSaveError = '';
		try {
			template.patchFiles({ script_content: scriptText });
			await template.saveToRecent();
			await goto('/session/presentation/script');
		} catch (error) {
			scriptSaveError = error instanceof Error ? error.message : '스크립트를 저장하지 못했어요.';
		} finally {
			savingScript = false;
		}
	}
</script>

<main class="session-page setup-page">
	<header class="page-header">
		<p class="page-label text-caption-main">Session Setup</p>

		<div class="title-group">
			<h1 class="text-title-main">{copy($locale, "자료 업로드")}</h1>
			<p class="subtitle text-caption-main">
				{copy($locale, "발표 준비에 필요한 자료를 업로드하면 더 정교한 질문과 피드백을 받을 수 있어요.")}
			</p>
		</div>
	</header>

	<ProgressStepper {steps} currentStep={1} />
	{#if scriptSaveError}<p role="alert">{scriptSaveError}</p>{/if}

	<section class="content-grid">
		<PresentationUploadFileCard
			{slideFileRef}
			{paperFileRef}
			bind:scriptText={
				() => scriptText,
				(value) => {
					scriptText = value;
					syncScript();
				}
			}
			{slideUploading}
			{paperUploading}
			slideError={copy($locale, slideError)}
			paperError={copy($locale, paperError)}
			onSlideSelected={handleSlideSelected}
			onPaperSelected={handlePaperSelected}
			onClearSlide={clearSlide}
			onClearPaper={clearPaper}
			onCheckScript={checkScript}
		/>

		<TipCard
			variant="upload"
			title={copy($locale, "자료 업로드 TIP")}
			description={copy($locale, "업로드된 자료는 세션 시작 시 서버 파일 묶음으로 확정되며, 세션 파일은 일정 기간 이후 삭제할 수 있습니다.")}
			tips={[
				{
					icon: MyLocationIcon,
					title: copy($locale, "PDF 이미지 변환"),
					description:
						copy($locale, "발표 슬라이드는 세션 시작 시 페이지별 이미지로 변환되어 VR 환경에서 바로 사용할 수 있습니다.")
				},
				{
					icon: TextSnippetIcon,
					title: copy($locale, "파일명 보존"),
					description:
						copy($locale, "서버 저장명은 고정되지만 원본 파일명은 기록되어 최근 세션에서 다시 확인할 수 있습니다.")
				}
			]}
		/>
	</section>

	<footer class="page-actions">
		<Button variant="primary" width="212px" onclick={() => goto('/session/presentation')}>
			{copy($locale, "이전 단계")}
		</Button>

		<Button
			variant="primary"
			width="212px"
			disabled={!canNext}
			trailingIcon={grayright}
			onclick={() => goto('/session/presentation/AIsetup')}
		>
			{copy($locale, "다음 단계")}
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
