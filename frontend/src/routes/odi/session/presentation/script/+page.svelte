<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import { onMount } from 'svelte';
	import { odiuser, template } from '$lib/odi/stores';
	import { API_BASE } from '$lib/config/api';
	import Button from '$lib/odi/components/common/Button.svelte';
	import ActionSearch from '$lib/odi/components/script/action-search.svg';
	import ActionEdit from '$lib/odi/components/script/action-edit.svg';
	import SuggestionPanel from '$lib/odi/components/script/SuggestionPanel.svelte';
	import {
		applySuggestions,
		type ScriptAnalysis,
		type ScriptSection
	} from '$lib/odi/domain/scriptAnalysis';
	let text = $state(''),
		sections = $state<ScriptSection[]>([]),
		manual = $state(false),
		busy = $state(false),
		error = $state(''),
		providerUnavailable = $state(false),
		notice = $state(''),
		version = $state(0),
		analysis = $state<ScriptAnalysis | null>(null),
		ready = $state(false),
		editing = $state(false),
		requestNumber = 0;
	const pageCount = $derived($template?.files.slide?.page_count ?? analysis?.page_count ?? 0);
	onMount(() => {
		void (async () => {
			try {
				if (!template.get()) {
					await odiuser.requireUser();
					template.loadFromRecent();
				}
				const draft = template.get();
				if (draft?.type !== 'presentation') throw new Error('저장된 발표 스크립트가 없어요. 자료 업로드에서 다시 시작해 주세요.');
				text = draft.files.script_content ?? '';
				sections = draft.files.script_sections ?? [{ slide: 1, text }];
				manual = Boolean(draft.files.script_sections?.length);
				ready = true;
				if (text.trim()) void check();
			} catch (cause) {
				error = cause instanceof Error ? cause.message : '저장된 스크립트를 불러오지 못했어요.';
			}
		})();
	});
	function persist() {
		template.patchFiles({ script_content: text, script_sections: manual ? sections : undefined });
		version++;
	}
	function wholeChanged(value: string) {
		text = value.slice(0, 10000);
		sections = [{ slide: null, text }];
		manual = false;
		persist();
	}
	function sectionChanged(index: number, value: string) {
		const next = sections.map((s, i) => (i === index ? { ...s, text: value } : s));
		if (next.reduce((n, s) => n + s.text.length, 0) > 10000) {
			providerUnavailable = false;
			error = '스크립트는 최대 10,000자입니다.';
			return;
		}
		sections = next;
		text = sections.map((s) => s.text).join('');
		persist();
	}
	function move(i: number, delta: number) {
		const next = [...sections];
		[next[i], next[i + delta]] = [next[i + delta], next[i]];
		sections = next;
		text = sections.map((s) => s.text).join('');
		persist();
	}
	function useManual() {
		manual = true;
		if (!sections.length) sections = [{ slide: 1, text }];
		persist();
	}
	async function check() {
		if (!text.trim() || busy) return;
		const n = ++requestNumber,
			sent = text,
			sentVersion = version;
		busy = true;
		error = '';
		providerUnavailable = false;
		try {
			const res = await fetch(`${API_BASE}/odi/coaching/script/check`, {
				method: 'POST',
				credentials: 'include',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({
					text: sent,
					version: sentVersion,
					slide_path: $template?.files.slide?.storage_path,
					sections: manual ? sections : null
				})
			});
			const data = await res.json();
			if (!res.ok) {
				providerUnavailable = res.status === 502 || res.status === 503;
				throw new Error(typeof data.detail === 'string' ? data.detail : '검사에 실패했습니다.');
			}
			if (n !== requestNumber) return;
			analysis = data;
			editing = false;
			if (text === sent && version === sentVersion) {
				sections = data.sections;
				template.patchFiles({ script_sections: sections });
				await template.saveToRecent();
			}
			notice = data.mapping_available
				? '슬라이드 자동 분배를 확인하고 필요하면 수정해 주세요.'
				: 'PDF 페이지를 읽을 수 없어 전체 스크립트를 검사했어요. 직접 슬라이드를 지정할 수 있습니다.';
		} catch (e) {
			error = e instanceof Error ? e.message : '검사 실패';
		} finally {
			if (n === requestNumber) busy = false;
		}
	}
	async function apply(ids: string[]) {
		if (!analysis || busy) return;
		busy = true;
		try {
			if (analysis.version !== version)
				throw new Error('원문 또는 슬라이드 구성이 변경되었습니다. 다시 검사해 주세요.');
			sections = applySuggestions(analysis, ids, text);
			manual = true;
			text = sections.map((s) => s.text).join('');
			persist();
			await template.saveToRecent();
			analysis = null;
			notice = '제안을 적용했어요. 필요하면 다시 검사해 주세요.';
		} catch (e) {
			providerUnavailable = false;
			error = e instanceof Error ? e.message : '적용 실패';
		} finally {
			busy = false;
		}
	}
	async function copy() {
		try {
			await navigator.clipboard.writeText(text);
			notice = '스크립트를 복사했어요.';
		} catch {
			providerUnavailable = false;
			error = '클립보드에 복사하지 못했습니다.';
		}
	}
	const estimatedMinutes = $derived(Math.max(1, Math.round(text.replace(/\s/g, '').length / 320)));
</script>

<svelte:head><title>{tr($siteLocale, "스크립트 검사 | Re:hear")}</title></svelte:head>
<main class="odi-workspace">
	<header class="script-header">
		<a href="/session/presentation/upload" aria-label={tr($siteLocale, "‹ 자료 업로드로 돌아가기")}>‹</a>
		<h1>{tr($siteLocale, "스크립트 검사하기")}</h1>
	</header>
	{#if ready}<div class="script-grid">
			<section class="surface editor">
				<div class="section-head">
					<h2>{tr($siteLocale, "내 스크립트")}</h2>
					<button class="copy-script" type="button" onclick={copy} aria-label={tr($siteLocale, '복사')}>
						<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true">
							<rect x="8" y="3" width="12" height="15" rx="1" /><path d="M5 7v14h12" />
						</svg>
					</button>
				</div>
				{#if analysis && !editing}
					<div class="section-preview">
						{#each sections as section, i (i)}
							<article>
								<strong>{tr($siteLocale, '슬라이드')} {section.slide ?? i + 1}</strong>
								<p>{section.text}</p>
							</article>
						{/each}
					</div>
				{:else}
				<div class="tabs">
					<button
						class:active={!manual}
						onclick={() => {
							manual = false;
							persist();
						}}>{tr($siteLocale, "전체 입력")}</button
					><button class:active={manual} onclick={useManual}>{tr($siteLocale, "슬라이드별 입력")}</button>
				</div>
				{#if manual}{#each sections as section, i (i)}<div class="section-editor">
							<div class="actions">
								<label
									>{tr($siteLocale, "슬라이드")} <input
										type="number"
										min="1"
										max={pageCount || 999}
										value={section.slide ?? i + 1}
										oninput={(e) => {
											sections = sections.map((s, j) =>
												j === i
													? {
															...s,
															slide: Math.max(
																1,
																Math.min(pageCount || 999, Number(e.currentTarget.value))
															)
														}
													: s
											);
											persist();
										}}
									/></label
								><button disabled={i === 0} onclick={() => move(i, -1)}>{tr($siteLocale, "위로")}</button><button
									disabled={i === sections.length - 1}
									onclick={() => move(i, 1)}>{tr($siteLocale, "아래로")}</button
								>
							</div>
							<textarea
								aria-label={$siteLocale === 'en' ? `Slide ${i + 1} script` : `슬라이드 ${i + 1} 스크립트`}
								value={section.text}
								oninput={(e) => sectionChanged(i, e.currentTarget.value)}
								rows="6"
							></textarea>
						</div>{/each}<Button
						size="sm"
						variant="outline"
						onclick={() => {
							sections = [
								...sections,
								{ slide: Math.min(pageCount || 999, sections.length + 1), text: '' }
							];
							persist();
						}}>{tr($siteLocale, "슬라이드 구간 추가")}</Button
					>{:else}<textarea
						class="whole"
						value={text}
						oninput={(e) => wholeChanged(e.currentTarget.value)}
						maxlength="10000"
						aria-label={tr($siteLocale, "전체 스크립트")}
						placeholder={tr($siteLocale, "발표 스크립트를 입력하세요. PDF에 맞춰 슬라이드별로 자동 분배해 드려요.")}
					></textarea>{/if}
				{/if}
				<footer>
					<div class="duration">
						{#if analysis}<p>{$siteLocale === 'en' ? 'Estimated time ' : '예상 발표 시간 '}{Math.floor(analysis.estimated_seconds / 60)}{$siteLocale === 'en' ? ' min ' : '분 '}{analysis.estimated_seconds % 60}{$siteLocale === 'en' ? ' sec' : '초'}</p>{/if}
						<p>{$siteLocale === 'en' ? `${text.length.toLocaleString('en-US')} characters` : `총 ${text.length.toLocaleString()}자`}</p>
					</div>
					<div class="footer-actions">
						{#if analysis && !editing}<Button width="200px" variant="outline" size="sm" leadingIcon={ActionEdit} onclick={() => (editing = true)}>{tr($siteLocale, '수정하기')}</Button>{/if}
						<Button width="200px" variant="outline" size="sm" leadingIcon={ActionSearch} disabled={busy || !text.trim()} onclick={check}
							>{busy ? tr($siteLocale, "검사 중…") : tr($siteLocale, "다시 검사하기")}</Button>
					</div>
				</footer>
			</section>
			{#if analysis}<SuggestionPanel
					{analysis}
					stale={analysis.source_text !== text || analysis.version !== version}
					onapply={apply}
				/>{:else}<section class="surface">
					<h2>{busy ? tr($siteLocale, "스크립트를 분석하고 있어요") : tr($siteLocale, "더 자연스러운 발표를 준비하세요")}</h2>
					<p class="muted">
						{tr($siteLocale, "문장 길이, 두괄식 구조, 용어와 구어체 리듬을 살펴봅니다. 제안을 적용하기 전 원문과 비교해 보세요.")}
					</p>
					{#if notice}<p role="status">{tr($siteLocale, notice)}</p>{/if}
				</section>{/if}
		</div>
		{/if}{#if error}<p class="error" role="alert" data-api-gap={providerUnavailable ? 'script-check-provider' : undefined}>{tr($siteLocale, error)}</p>{/if}
</main>

<style>
	.odi-workspace {
		width: 100%;
		min-height: 100vh;
		padding: 35px var(--odi-page-padding-inline) 44px;
		background: var(--surface);
	}

	.script-header {
		display: flex;
		align-items: center;
		gap: 16px;
		margin-bottom: 24px;
		color: #030812;
	}

	.script-header a {
		display: inline-grid;
		place-items: center;
		min-width: 24px;
		min-height: 44px;
		margin-block: -6px;
		flex-shrink: 0;
		font-size: var(--odi-font-34, 34px);
		line-height: 1;
		text-decoration: none;
		color: inherit;
	}

	.script-header h1 {
		font-size: var(--odi-font-26, 26px);
		font-weight: 700;
		line-height: var(--odi-font-31, 31px);
		letter-spacing: -0.01em;
		margin: 0;
	}

	.script-grid {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 23px;
		align-items: start;
	}

	.script-grid :global(.surface) {
		border: 1px solid #d4d6e2;
		border-radius: 8px;
		box-shadow: none;
		min-width: 0;
	}

	section.editor {
		padding: 20px;
	}

	.editor:has(.section-preview) {
		display: flex;
		flex-direction: column;
		height: 946px;
	}

	.section-head {
		display: flex;
		align-items: center;
		justify-content: space-between;
		color: #030812;
	}

	.section-head h2 {
		font-size: var(--odi-font-20, 20px);
		font-weight: 700;
		line-height: 1.2;
		letter-spacing: -0.01em;
		margin: 0;
	}

	.copy-script {
		display: grid;
		place-items: center;
		width: 28px;
		height: 28px;
		color: #81838f;
	}

	.section-preview {
		flex: 1;
		min-height: 0;
		overflow-y: scroll;
		display: grid;
		align-content: start;
		gap: 40px;
		margin: 36px -14px 0 0;
		padding: 0 22px 24px 3px;
		color: #030812;
		scrollbar-width: auto;
		scrollbar-gutter: stable;
	}

	.section-preview::-webkit-scrollbar {
		width: 5px;
	}

	.section-preview::-webkit-scrollbar-thumb {
		background: #caced9;
		border-radius: 4px;
	}

	.section-preview strong {
		display: inline-block;
		padding: 8px;
		border-radius: 8px;
		color: var(--primary);
		background: #f1f3ff;
		font-size: var(--odi-font-18, 18px);
		font-weight: 500;
	}

	.section-preview p {
		margin-top: 10px;
		font-size: var(--odi-font-20, 20px);
		font-weight: 500;
		line-height: 1.5;
		letter-spacing: 0;
		white-space: pre-wrap;
	}
	.editor textarea {
		width: 100%;
		resize: vertical;
		line-height: 1.7;
		font-size: var(--odi-font-15, 15px);
	}
	.whole {
		min-height: 560px;
		margin: 18px 0;
	}
	.section-editor {
		margin: 18px 0;
	}
	.section-editor input {
		width: 75px;
	}
	.section-editor .actions {
		margin-bottom: 8px;
	}
	.section-editor button {
		background: none;
		border: 1px solid #dce0ea;
		padding: 6px 10px;
		border-radius: 6px;
	}
	footer {
		display: flex;
		justify-content: space-between;
		align-items: center;
		flex-wrap: wrap;
		gap: 10px;
		margin-top: 20px;
	}
	footer p {
		font-size: var(--odi-font-18, 18px);
		color: #030812;
	}

	.editor:has(.section-preview) footer {
		min-height: 110px;
		padding: 18px 29px;
		margin: 24px -20px -20px;
		border-top: 1px solid #d4d6e2;
	}

	.footer-actions {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
	}

	.footer-actions :global(.button) {
		min-height: 47px;
	}

	.footer-actions :global(.button.outline:last-child:not(:disabled)) {
		background: rgb(0 51 255 / 5%);
	}

	.footer-actions :global(.text-button) {
		font-family: var(--font-family);
		font-size: var(--odi-font-18, 18px);
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.duration p:first-child {
		color: var(--primary);
	}
	@media (max-width: 1380px) {
		.odi-workspace {
			padding-block: 24px 32px;
		}
		.script-grid {
			grid-template-columns: minmax(0, 1fr);
		}
		.whole {
			min-height: 300px;
		}

		.editor:has(.section-preview) {
			height: auto;
		}

		.section-preview {
			max-height: min(55dvh, 520px);
		}
	}

	@media (max-width: 640px) {
		section.editor {
			padding: 16px;
		}

		.editor .tabs {
			display: grid;
			grid-template-columns: repeat(2, minmax(0, 1fr));
			gap: 8px;
		}

		.editor .tabs button {
			width: 100%;
			min-height: 44px;
			padding: 8px 4px;
			font-size: var(--odi-font-16, 16px);
			word-break: keep-all;
		}

		.section-editor .actions {
			display: grid;
			grid-template-columns: minmax(0, 1fr) auto auto;
			align-items: center;
			gap: 6px;
		}

		.section-editor .actions label {
			display: flex;
			align-items: center;
			gap: 6px;
			min-width: 0;
		}

		.section-editor .actions input {
			width: 50px;
		}

		.section-editor .actions button {
			min-height: 44px;
			padding-inline: 8px;
		}

		.section-preview {
			margin: 20px 0 0;
			padding: 0 8px 12px 0;
			gap: 24px;
		}

		.section-preview p {
			font-size: var(--odi-font-20, 16px);
			overflow-wrap: anywhere;
		}

		.editor:has(.section-preview) footer {
			margin: 20px -16px -16px;
			padding: 16px;
		}

		.footer-actions {
			width: 100%;
		}

		.footer-actions :global(.button) {
			width: 100% !important;
		}
	}
	@media (max-height: 850px) and (min-width: 1381px) {
		.editor:has(.section-preview) { height: max(500px, calc(100dvh - 110px)); }
		.section-preview { margin-top: 20px; gap: 24px; }
	}
	.section-preview p { overflow-wrap: anywhere; }
</style>
