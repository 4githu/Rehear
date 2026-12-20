<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import type { ScriptAnalysis } from '$lib/odi/domain/scriptAnalysis';
	import Button from '../common/Button.svelte';
	import LengthIcon from './category-length.svg';
	import StructureIcon from './category-structure.svg';
	import TermsIcon from './category-terms.svg';
	import RhythmIcon from './category-rhythm.svg';
	let {
		analysis,
		stale = false,
		onapply
	}: { analysis: ScriptAnalysis; stale?: boolean; onapply: (ids: string[]) => void } = $props();
	const categories = [
		{ id: 'length', label: '문장 길이 줄이기', icon: LengthIcon },
		{ id: 'structure', label: '두괄식 구조 개선', icon: StructureIcon },
		{ id: 'terms', label: '직관적 용어 사용', icon: TermsIcon },
		{ id: 'rhythm', label: '구어체 리듬 보완', icon: RhythmIcon }
	];
	let category = $state('length'),
		selected = $derived.by<string[]>(() => {
			analysis;
			return [];
		});

	const visible = $derived(analysis.suggestions.filter((s) => s.category === category));
	const activeCategory = $derived(categories.find((item) => item.id === category));
	const firstVisibleSlide = $derived.by(() => {
		if (!visible.length) return null;
		let offset = 0;
		for (const section of analysis.sections) {
			offset += Array.from(section.text).length;
			if (offset > visible[0].start) return section.slide;
		}
		return null;
	});
</script>

<section class="surface suggestions">
	<h2>{tr($siteLocale, "수정 제안")} <span class="chip">{categories.filter(({ id }) => analysis.suggestions.some((suggestion) => suggestion.category === id)).length}{tr($siteLocale, '개')}</span></h2>
	<div class="categories">
		{#each categories as item (item.id)}<button
				class:active={category === item.id}
				aria-pressed={category === item.id}
				onclick={() => (category = item.id)}
				><span class="category-icon" aria-hidden="true"><img src={item.icon} alt="" /></span><strong>{tr($siteLocale, item.label)}</strong><small
					>{analysis.suggestions.filter((s) => s.category === item.id).length}문장</small
				></button
			>{/each}
	</div>
	<div class="toolbar">
		<h3>{#if activeCategory}<span class="toolbar-icon" aria-hidden="true"><img src={activeCategory.icon} alt="" /></span>{/if}{tr($siteLocale, activeCategory?.label ?? '')} <span class="chip">{selected.filter((id) => visible.some((item) => item.id === id)).length}/{visible.length}</span></h3>
		<div class="actions">
			<Button
				size="sm"
				width="200px"
				variant="outline"
				disabled={stale || !selected.length}
				onclick={() => onapply(selected)}>{tr($siteLocale, "선택 항목 적용하기")}</Button
			><Button
				size="sm"
				width="200px"
				disabled={stale || !analysis.suggestions.length}
				onclick={() => onapply(analysis.suggestions.map((s) => s.id))}>{tr($siteLocale, "모두 적용하기")}</Button
			>
		</div>
	</div>
	<div class="suggestion-list">
	{#if firstVisibleSlide}<div class="slide-chip">{tr($siteLocale, '슬라이드')} {firstVisibleSlide}</div>{/if}
	{#if stale}<p role="status" class="error">
			{tr($siteLocale, "원문이 변경되었어요. 다시 검사해 주세요.")}
		</p>{/if}{#each visible as suggestion (suggestion.id)}<article>
			<div class="original">
				<span>{tr($siteLocale, "원문")}</span>
				<p>{suggestion.original}</p>
			</div>
			<div class="replacement">
				<span>{tr($siteLocale, "제안")}</span>
				<p>{suggestion.replacement}</p>
				<label class="select-suggestion">
					<input type="checkbox" aria-label={tr($siteLocale, '수정 제안 선택')}
						checked={selected.includes(suggestion.id)} disabled={stale}
						onchange={() => (selected = selected.includes(suggestion.id)
							? selected.filter((id) => id !== suggestion.id) : [...selected, suggestion.id])} />
					<span aria-hidden="true">✓</span>
				</label>
			</div>
	</article>{:else}<p class="state">{tr($siteLocale, "이 항목에 수정 제안이 없어요.")}</p>{/each}
	</div>
</section>

<style>
	section.suggestions {
		display: flex;
		flex-direction: column;
		gap: 22px;
		padding: 19px;
		height: 946px;
		color: #030812;
	}

	.suggestions h2 {
		display: flex;
		align-items: center;
		gap: 12px;
		font-size: var(--odi-font-20, 20px);
		font-weight: 700;
		margin: 0;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.suggestions h3 {
		display: flex;
		align-items: center;
		gap: 10px;
		font-size: var(--odi-font-20, 18px);
		font-weight: 700;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	h3 .chip { margin-inline-start: 4px; }

	.suggestions .chip {
		display: inline-block;
		vertical-align: middle;
		padding: 3px 10px;
		border-radius: 999px;
		background: rgb(0 51 255 / 15%);
		color: var(--primary);
		font-size: var(--odi-font-14, 14px);
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.suggestions .toolbar {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 12px;
		flex-wrap: wrap;
		margin: 22px 0 0;
	}

	.actions {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
	}

	.actions :global(.button) {
		min-height: 47px;
	}

	.actions :global(.button.outline:disabled) {
		background: var(--surface);
		color: var(--primary);
		border: 1px solid var(--primary);
		opacity: 1;
	}

	.suggestion-list {
		flex: 1;
		min-height: 0;
		overflow: auto;
		scrollbar-width: thin;
		scrollbar-color: #caced9 transparent;
		margin-block-start: -2px;
	}

	.slide-chip {
		display: inline-flex;
		align-items: center;
		min-height: 38px;
		padding: 0 8px;
		border-radius: 8px;
		background: rgb(0 51 255 / 5%);
		color: var(--primary);
		font-size: var(--odi-font-18, 18px);
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.categories {
		display: grid;
		grid-template-columns: repeat(4, 1fr);
		gap: 8px;
	}
	.categories button {
		display: grid;
		justify-items: center;
		align-content: center;
		gap: 10px;
		min-height: 144px;
		background: white;
		border: 1px solid #caced9;
		border-radius: 8px;
		padding: 8px;
		color: #343846;
		font-size: var(--odi-font-20, clamp(14px, 1.07vw, 20px));
	}
	.categories button.active {
		border-color: #03f;
		background: var(--surface);
	}

	.category-icon {
		display: grid;
		place-items: center;
		width: 42px;
		height: 42px;
		border-radius: 50%;
		background: rgb(0 51 255 / 15%);
		color: var(--primary);
	}
	.category-icon img { width: 24px; height: 24px; }
	.toolbar-icon {
		display: grid;
		place-items: center;
		width: 28px;
		height: 28px;
		border-radius: 50%;
		background: rgb(0 51 255 / 15%);
	}
	.toolbar-icon img { width: 16px; height: 16px; }
	.categories strong {
		font-weight: 700;
		line-height: 1.35;
		letter-spacing: -0.01em;
	}
	.categories small {
		display: block;
		padding: 4px 9px;
		border-radius: 999px;
		background: rgb(129 131 143 / 15%);
		color: #81838f;
		font-size: var(--odi-font-17, 17px);
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}
	article {
		margin: 0 0 28px;
	}
	article:last-child { margin-bottom: 0; }
	article:last-child .replacement { margin-bottom: 0; }
	.select-suggestion {
		position: absolute;
		top: 12px;
		right: 12px;
		width: 28px;
		height: 28px;
		cursor: pointer;
	}

	.select-suggestion input {
		position: absolute;
		inset: 0;
		margin: 0;
		opacity: 0;
		cursor: inherit;
	}

	.select-suggestion span {
		display: grid;
		place-items: center;
		width: 100%;
		height: 100%;
		border-radius: 50%;
		background: var(--primary);
		color: white;
		opacity: 0.5;
	}

	.select-suggestion input:checked + span {
		opacity: 1;
	}

	.select-suggestion input:focus-visible + span {
		outline: 2px solid var(--primary);
		outline-offset: 3px;
	}
	.original,
	.replacement {
		display: flex;
		align-items: stretch;
		min-height: 128px;
		gap: 8px;
		margin: 8px 0;
		border-radius: 8px;
		color: #81838f;
	}
	.replacement {
		position: relative;
		color: #03f;
	}

	.replacement p {
		padding-inline-end: 44px;
	}
	.original > span,
	.replacement > span {
		flex: 0 0 36px;
		display: grid;
		place-items: center;
		background: rgb(129 131 143 / 15%);
		border-radius: 8px;
		font-size: var(--odi-font-15, 15px);
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}
	p {
		flex: 1;
		display: flex;
		align-items: center;
		border-radius: 8px;
		background: rgb(129 131 143 / 5%);
		padding: 12px 16px;
		font-size: var(--odi-font-18, 18px);
		font-weight: 500;
		line-height: 1.45;
		letter-spacing: -0.01em;
		white-space: pre-wrap;
		margin: 0;
	}
	.replacement p { background: rgb(0 63 250 / 5%); }
	.replacement > span {
		background: rgb(0 51 255 / 15%);
	}
	@media (max-width: 1380px) {
		section.suggestions {
			height: auto;
		}

		.suggestion-list {
			overflow: visible;
		}
	}

	@media (max-width: 700px) {
		.categories {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}

		.categories button {
			min-height: 118px;
			overflow-wrap: anywhere;
		}

		.suggestions .toolbar {
			margin-top: 10px;
		}

		.actions {
			display: grid;
			grid-template-columns: repeat(2, minmax(0, 1fr));
			width: 100%;
		}

		.actions :global(.button) {
			width: 100% !important;
		}

		p {
			min-width: 0;
			font-size: var(--odi-font-18, 16px);
			padding: 12px;
			overflow-wrap: anywhere;
		}

		.replacement p {
			padding-inline-end: 44px;
		}
	}

	@media (max-width: 380px) {
		.actions {
			grid-template-columns: 1fr;
		}
	}
	@media (max-height: 850px) and (min-width: 1381px) {
		section.suggestions { height: max(500px, calc(100dvh - 110px)); gap: 14px; }
		.suggestions .toolbar { margin-top: 10px; }
	}
	p { min-width: 0; overflow-wrap: anywhere; }
</style>
