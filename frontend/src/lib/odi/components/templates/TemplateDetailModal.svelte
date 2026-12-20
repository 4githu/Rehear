<script lang="ts">
	import { onMount } from 'svelte';
	import { API_BASE } from '$lib/config/api';
	import { locale, copy } from '$lib/odi/i18n';
	import type { StoredTemplate } from '$lib/odi/domain/templates';
	import { templateTitle } from '$lib/odi/domain/templates';
	import { figmaDescription, figmaPdf, figmaSafetyGoggles, figmaStylus } from '$lib/odi/icons';
	import Button from '../common/Button.svelte';
	let {
		row,
		onclose,
		onedit,
		onstart
	}: { row: StoredTemplate; onclose: () => void; onedit: (audienceCount?: number) => void; onstart: (audienceCount?: number) => void } =
		$props();
	let loadingAudience = $state(true);
	let previousAudience = $state<number>();
	const audienceCount = $derived(row.template.type === 'presentation'
		? previousAudience ?? row.template.audience.audience_count
		: undefined);
	const prompt = $derived(row.template.type === 'presentation' && !loadingAudience && previousAudience === undefined
		? '저장된 설정을 불러올까요?'
		: '이전에 사용한 설정을 불러올까요?');

	onMount(() => {
		if (row.template.type !== 'presentation') {
			loadingAudience = false;
			return;
		}
		const controller = new AbortController();
		void fetch(`${API_BASE}/odi/db/templates/${encodeURIComponent(row.template_id)}/last-audience`, {
			credentials: 'include', signal: controller.signal
		}).then(async (response) => {
			if (!response.ok) return;
			const { audience_count: count } = await response.json();
			if (Number.isInteger(count) && count >= 1 && count <= 50) previousAudience = count;
		}).catch(() => undefined).finally(() => {
			if (!controller.signal.aborted) loadingAudience = false;
		});
		return () => controller.abort();
	});
	const files = $derived.by(() => {
		const templateFiles = row.template.files;
		if (!templateFiles) return [];
		const { slide, paper, script, script_content } = templateFiles;
		return [
			{ id: 'slide', name: slide?.original_name, uploaded: slide?.uploaded_at, icon: figmaPdf },
			{ id: 'script', name: script?.original_name || (script_content ? copy($locale, '발표 스크립트') : null), uploaded: script?.uploaded_at, icon: figmaDescription },
			{ id: 'paper', name: paper?.original_name, uploaded: paper?.uploaded_at, icon: figmaPdf }
		].filter((file) => file.name);
	});
	const settings = $derived.by(() => {
		const value = row.template;
		if (value.type === 'presentation') {
			return [
				['유형', value.audience.audience_type],
				['규모', audienceCount ? `${audienceCount}${copy($locale, '명')}` : ''],
				['전문성', value.audience.expertise_level],
				['관심도', value.audience.interest_level],
			];
		}
		return [
			['유형', value.audience.interview_style],
			['규모', value.environment.interviewer_count ? `${value.environment.interviewer_count}${copy($locale, '명')}` : ''],
			['면접관', value.audience.interviewer_persona],
			['답변 순서', value.environment.answer_order],
		];
	});
	function openDialog(node: HTMLDialogElement) {
		node.showModal();
	}
</script>

<dialog {@attach openDialog} {onclose} aria-labelledby="template-detail-title">
	<header>
		<p>{templateTitle(row.template)}</p>
		<h2 id="template-detail-title">{copy($locale, prompt)}</h2>
	</header>
	<div class="details">
		<section>
			<h3>{copy($locale, '자료 업로드')}</h3>
			<ul>
				{#each files as file (file.id)}
					<li><img src={file.icon} alt="" />
						<div><strong>{file.name}</strong>
							{#if file.uploaded}<time datetime={file.uploaded}>{new Date(file.uploaded).toLocaleDateString($locale === 'en' ? 'en-US' : 'ko-KR').replace(/\.$/, '')} {copy($locale, '업로드')}</time>{/if}
						</div>
					</li>
				{:else}
					<li class="empty">{copy($locale, '등록된 발표 자료 없음')}</li>
				{/each}
			</ul>
		</section>
		<section>
			<h3>{copy($locale, row.template.type === 'presentation' ? '청중 설정' : 'AI 면접관 설정')}</h3>
			<dl aria-busy={loadingAudience}>
				{#each settings as [label, value] (label)}
					<div><dt>{copy($locale, label)}</dt><dd>{value ? copy($locale, value) : '—'}</dd></div>
				{/each}
			</dl>
		</section>
	</div>
	<div class="modal-actions">
		<div class="edit-action"><Button variant="soft" block leadingIcon={figmaStylus} disabled={loadingAudience} onclick={() => onedit(previousAudience)}>{copy($locale, '수정하기')}</Button></div>
		<Button variant="secondary" block onclick={onclose}>{copy($locale, '취소하기')}</Button>
		<Button block leadingIcon={figmaSafetyGoggles} iconSize={30} disabled={loadingAudience} onclick={() => onstart(previousAudience)}>{copy($locale, '시작하기')}</Button>
	</div>
</dialog>

<style>
	dialog {
		inset: 0;
		margin: auto;
		width: min(560px, calc(100% - 32px));
		max-width: none;
		max-height: calc(100% - 32px);
		border: 0;
		border-radius: 16px;
		padding: 38px 30px 21px;
		color: var(--text-primary);
		box-shadow: 0 5px 24px #05063233;
	}
	dialog::backdrop {
		background: rgb(0 0 0 / 35%);
	}
	dialog header {
		text-align: center;
		margin: 0 28px 30px;
	}
	dialog header p {
		overflow-wrap: anywhere;
		font: 500 var(--odi-font-18, 18px)/1.35 Pretendard, sans-serif;
		color: var(--primary);
		letter-spacing: -.01em;
	}
	dialog header h2 {
		margin: 3px 0 0;
		font: 700 var(--odi-font-24, 24px)/1.35 Pretendard, sans-serif;
		letter-spacing: -.01em;
		color: #030812;
	}
	.details {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 12px;
		margin: 0 0 13px;
	}
	.details section {
		min-height: 228px;
		padding: 20px 15px 12px;
		border: 1px solid #d4d6e2;
		border-radius: 8px;
		border-color: #caced9;
		box-shadow: 0 2px 10px rgb(5 6 50 / 8%);
	}
	.details h3 { margin: 0 6px 12px; font: 700 var(--odi-font-16, 16px)/1.35 'Noto Sans KR', Pretendard, sans-serif; letter-spacing: -.01em; color: #030812; }
	.details ul { display: grid; gap: 16px; max-height: 160px; overflow-y: auto; scrollbar-width: thin; margin: 0; padding: 0; list-style: none; }
	.details li { display: flex; align-items: center; gap: 16px; min-height: 72px; padding: 10px 19px; border: 1px solid #caced9; border-radius: 8px; }
	.details li img { width: 36px; height: 36px; }
	.details li div { min-width: 0; }
	.details li strong { font: 700 var(--odi-font-14, 14px)/1.35 Pretendard, sans-serif; color: #353841; letter-spacing: -.01em; overflow-wrap: anywhere; }
	.details li time { display: block; color: #616678; font: 500 var(--odi-font-12, 12px)/1.35 Pretendard, sans-serif; letter-spacing: -.03em; }
	.details li.empty { color: #616678; font-size: var(--odi-font-14, 14px); }
	.details dl { display: grid; gap: 12px; margin: 0 6px; padding-top: 9px; font: 500 var(--odi-font-16, 16px)/1.2 '42dot Sans', Pretendard, sans-serif; letter-spacing: -.01em; }
	.details dl div { display: grid; grid-template-columns: 56px 1fr; align-items: center; min-height: 26px; gap: 8px; }
	.details dt { color: #616678; border-right: 1px solid #81838f; }
	.details dd { margin: 0; text-align: center; overflow-wrap: anywhere; font: 700 var(--odi-font-16, 16px)/1.35 Pretendard, sans-serif; color: #353841; }
	.modal-actions {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 12px;
	}
	.edit-action { grid-column: 1 / -1; }
	.edit-action :global(.button) { background: #d9e0ff; }
	.modal-actions :global(.button.secondary) { color: #616678; border-color: #caced9; }
	.modal-actions :global(.text-button) { font: 500 var(--odi-font-18, 18px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; }
	@media (min-width: 901px) {
		dialog {
			--overlay-gutter: calc((100% - var(--odi-overlay-sidebar, 0px)) * 0.05);
			inset-inline-start: calc(var(--odi-overlay-sidebar, 0px) + var(--overlay-gutter));
			inset-inline-end: var(--overlay-gutter);
			width: min(560px, calc((100% - var(--odi-overlay-sidebar, 0px)) * 0.9));
		}
	}
	@media (min-width: 950px) {
		dialog { min-height: 500px; padding-bottom: 19px; }
	}
	@media (max-width: 510px) {
		dialog { padding: 30px 16px 16px; }
		.details { grid-template-columns: 1fr; }
		.details section { min-height: auto; }
	}
	@media (max-width: 420px) {
		.modal-actions :global(.button) { gap: 6px; padding-inline: 8px; }
		.modal-actions :global(.text-button) { font-size: var(--odi-font-18, 16px); word-break: keep-all; }
	}
</style>
