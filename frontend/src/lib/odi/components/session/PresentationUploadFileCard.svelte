<!-- src/lib/odi/components/session/PresentationUploadFileCard.svelte -->

<script lang="ts">
	import { locale, copy } from "$lib/odi/i18n";
	import SurfaceCard from "$lib/odi/components/common/SurfaceCard.svelte";
	import UploadSection from "$lib/odi/components/session/UploadSection.svelte";
	import Button from "$lib/odi/components/common/Button.svelte";
	import { DocumentIcon } from "$lib/odi/icons";

	import type { OdiFileRef } from "$lib/odi/stores/template";

	let {
		slideFileRef = null,
		paperFileRef = null,
		scriptText = $bindable(""),
		slideUploading = false,
		paperUploading = false,
		slideError = "",
		paperError = "",
		onSlideSelected,
		onPaperSelected,
		onClearSlide,
		onClearPaper,
		onCheckScript
	}: {
		slideFileRef?: OdiFileRef | null;
		paperFileRef?: OdiFileRef | null;
		scriptText?: string;
		slideUploading?: boolean;
		paperUploading?: boolean;
		slideError?: string;
		paperError?: string;
		onSlideSelected?: (file: File) => void | Promise<void>;
		onPaperSelected?: (file: File) => void | Promise<void>;
		onClearSlide?: () => void;
		onClearPaper?: () => void;
		onCheckScript?: () => void;
	} = $props();

	const maxScriptLength = 10000;
	const scriptLength = $derived(scriptText.length);

	function handleScriptInput(event: Event) {
		const target = event.currentTarget as HTMLTextAreaElement;
		scriptText = target.value.slice(0, maxScriptLength);
	}
</script>

<SurfaceCard padding="43px 36px 28px" minHeight="609px">
	<div class="upload-card-content">
		<UploadSection
			title={copy($locale, "발표 슬라이드 PDF")}
			required
			accept=".pdf"
			compact
			maxSizeMB={300}
			fileRef={slideFileRef}
			uploading={slideUploading}
			error={slideError}
			onFileSelected={onSlideSelected}
			onClear={onClearSlide}
		/>

		<UploadSection
			title={copy($locale, "논문 PDF")}
			accept=".pdf"
			compact
			maxSizeMB={300}
			fileRef={paperFileRef}
			uploading={paperUploading}
			error={paperError}
			onFileSelected={onPaperSelected}
			onClear={onClearPaper}
		/>

		<section class="script-section">
			<div class="section-title">
				<div class="title-icon" aria-hidden="true">
					<img src={DocumentIcon} alt="" />
				</div>

				<h2 class="text-title-middle">{copy($locale, "발표 스크립트")}</h2>
				<span class="optional text-caption-medium">{copy($locale, "선택")}</span>
			</div>

			<textarea
				class="script-input text-body"
				value={scriptText}
				maxlength={maxScriptLength}
				placeholder={copy($locale, "스크립트를 입력해주세요")}
				oninput={handleScriptInput}
			></textarea>

			<div class="script-footer">
				{#if scriptLength}<p class="counter text-caption">{scriptLength}/ {maxScriptLength.toLocaleString()}</p>{/if}

				<Button
					variant="outline"
					width="228px"
					disabled={scriptText.trim().length === 0}
					onclick={onCheckScript}
				>
					{copy($locale, "스크립트 검사하기")}
				</Button>
			</div>
		</section>
	</div>
</SurfaceCard>

<style>
	.upload-card-content {
		display: flex;
		flex-direction: column;
		gap: 24px;
	}

	.script-section {
		display: flex;
		flex-direction: column;
		gap: var(--space-3);
	}

	.section-title {
		display: flex;
		align-items: center;
		gap: var(--space-2);
	}

	.section-title h2 {
		color: #030812;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.title-icon {
		width: 36px;
		height: 36px;
		display: flex;
		align-items: center;
		justify-content: center;
		border-radius: var(--radius-full);
		background: rgba(0, 80, 255, 0.15);
	}

	.title-icon img {
		width: 24px;
		height: 24px;
		display: block;
	}

	.optional {
		padding: 3px 8px;
		border-radius: var(--radius-full);
		background: var(--cool-grey-light);
		color: var(--text-secondary);
	}

	.script-input {
		width: 100%;
		height: 104px;
		padding: 18px 19px;
		resize: none;
		border: 1.4px solid var(--cool-grey-light-active);
		border-radius: var(--radius-sm);
		background: var(--surface);
		color: #030812;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.script-input:placeholder-shown {
		padding-inline: 29px;
	}

	.script-input::placeholder {
		color: var(--text-disabled);
	}

	.script-input:focus {
		border-color: var(--primary);
	}

	.script-footer {
		display: flex;
		align-items: center;
		justify-content: flex-end;
		gap: var(--space-5);
		margin-top: 4px;
	}

	@media (max-width: 640px) {
		.script-footer {
			align-items: stretch;
			flex-direction: column;
		}

		.script-footer :global(.button) {
			width: 100% !important;
		}
	}

	.counter {
		color: var(--text-disabled);
	}

	.script-input:not(:focus) + .script-footer .counter {
		visibility: hidden;
	}
</style>
