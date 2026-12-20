<script lang="ts">
	import { sessionTitle } from '$lib/odi/i18n';
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import type { StoredTemplate } from '$lib/odi/domain/templates';
	import { templateTitle } from '$lib/odi/domain/templates';
	import { templateTags } from './templateTags';
	import { figmaClose, figmaGroup, figmaSchedule, figmaTemplatePresentation, figmaTemplateSeminar, figmaTemplateInterview, kid_star } from '$lib/odi/icons';
	import Button from '../common/Button.svelte';
	let {
		row,
		favorite = false,
		busy = false,
		onfavorite,
		onselect,
		onedit
	}: {
		row: StoredTemplate;
		favorite?: boolean;
		busy?: boolean;
		onfavorite: () => void;
		onselect: () => void;
		onedit: () => void;
	} = $props();
	const en = $derived($siteLocale === 'en');
	const displayTitle = $derived(sessionTitle($siteLocale, templateTitle(row.template)));
	const tags = $derived(templateTags(row.template).filter((tag) => tag !== '한국어' && tag !== '혼합'));
	const icon = $derived(row.template.type === 'presentation'
		? row.template.environment.place === '학회 발표장' ? figmaTemplatePresentation : figmaTemplateSeminar
		: figmaTemplateInterview);
	const recentDate = $derived(row.last_used_at
		? new Date(row.last_used_at).toLocaleDateString($siteLocale === 'en' ? 'en-US' : 'ko-KR', $siteLocale === 'ko' ? { year: 'numeric', month: 'numeric', day: '2-digit' } : undefined).replace(/\.\s*/g, '.').replace(/\.$/, '')
		: '');
</script>

<article class="surface template-card">
	<div class="identity-group">
	<img class="type-icon" src={icon} alt="" />
	<div class="identity">
		<div class="title-row">
			<span class="chip" class:interview={row.template.type === 'interview'}>{row.template.type === 'presentation' ? tr($siteLocale, "발표") : tr($siteLocale, "면접")}</span>
			<h3>{displayTitle}</h3>
		</div>
		{#if tags.length}
			<ul class="tags" aria-label={$siteLocale === 'en' ? 'Template tags' : '템플릿 태그'}>
				{#each tags as tag (tag)}<li>#{tr($siteLocale, tag)}</li>{/each}
			</ul>
		{/if}
	</div>
	</div>
	<div class="muted environment">
		<p><img src={figmaSchedule} alt="" />
			{#if $siteLocale === 'ko'}{row.template.type === 'presentation' ? '발표 ' : '소요 시간 '}{/if}
			{row.template.environment.duration_minutes}{$siteLocale === 'en' ? ' min' : '분'}{row.template.type === 'presentation' && Number.isInteger(row.template.environment.question_count) && row.template.environment.question_count >= 0 ? ` · Q&A ${row.template.environment.question_count}${$siteLocale === 'ko' ? '개' : ''}` : ''}
		</p>
		<p><img src={figmaGroup} alt="" />
			{#if row.template.type === 'presentation'}
				{$siteLocale === 'ko' ? '청중 ' : ''}{row.template.audience.audience_count}{$siteLocale === 'en' ? ' people' : '인'}
			{:else if $siteLocale === 'ko' && row.template.environment.interviewer_count > 0}
				{row.template.environment.interviewer_count === 1 ? '일대일' : `일대다 · 면접관 ${row.template.environment.interviewer_count}명`}{row.template.audience.interviewer_persona ? ` · ${row.template.audience.interviewer_persona}` : ''}
			{:else}
				{row.template.environment.interviewer_count}{$siteLocale === 'en' ? ' people' : '인'}
			{/if}
		</p>
	</div>
	<div class="muted usage">
		<p>
			{recentDate
				? `${$siteLocale === 'ko' ? '마지막 사용' : 'Last used'} ${recentDate}`
				: tr($siteLocale, "아직 사용하지 않은 환경")}
		</p>
		<span>{en ? `Uses: ${row.use_count ?? 0}` : `총 사용 ${row.use_count ?? 0}회`}</span>
	</div>
	<div class="actions">
		<Button size="sm" width="96px" onclick={onselect}>{tr($siteLocale, "바로 시작")}</Button><Button
			size="sm"
			width="96px"
			variant="secondary"
			onclick={onedit}>{tr($siteLocale, "수정")}</Button
		><button
			class:favorite
			onclick={onfavorite}
			disabled={busy}
			aria-pressed={favorite}
			aria-label={en ? `${favorite ? "Remove from favorites" : "Add to favorites"}: ${displayTitle}` : `${displayTitle} 즐겨찾기 ${favorite ? "해제" : "추가"}`}
			><img src={favorite ? figmaClose : kid_star} alt="" /></button
		>
	</div>
</article>

<style>
	.surface.template-card {
		display: grid;
		grid-template-columns: minmax(0, 470fr) minmax(120px, 330fr) minmax(120px, 330fr) 264px;
		min-height: 128px;
		gap: clamp(14px, 1.9vw, 36.5px);
		align-items: center;
		padding: 23px 29px;
		border-radius: 8px;
		border-color: #caced9;
	}
	.identity-group {
		display: flex;
		align-items: center;
		gap: 22px;
		min-width: 0;
	}
	.type-icon {
		width: 48px;
		height: 48px;
		flex: 0 0 48px;
	}
	.identity {
		min-width: 0;
	}
	.title-row,
	.tags {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: 6px 9px;
	}
	.title-row h3 { color: #030812; font: 700 var(--odi-font-22, 22px)/1.35 Pretendard, sans-serif; letter-spacing: -.01em; }
	.title-row .chip { color: #4522c4; background: rgb(128 125 254 / 15%); font: 500 var(--odi-font-17, 17px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; border-radius: 999px; padding: 4px 9px; }
	.title-row .chip.interview { color: #9fe300; background: rgb(159 227 0 / 15%); }
	.tags {
		list-style: none;
		margin: 8px 0 0;
		padding: 0;
		color: var(--text-secondary);
		font: 500 var(--odi-font-14, 14px)/1.2 Pretendard, sans-serif;
		letter-spacing: -.01em;
		gap: 4px;
	}
	h3,
	.tags li {
		overflow-wrap: anywhere;
	}
	.tags li { padding: 2px 7px; border: 1px solid #616678; border-radius: 100px; }
	p {
		margin: 0;
		font: 500 var(--odi-font-14, 14px)/1.2 Pretendard, sans-serif;
		letter-spacing: -.01em;
	}
	.environment, .usage { display: grid; align-content: center; gap: 8px; color: #616678; min-height: 80px; }
	.environment { grid-template-rows: minmax(18px, auto) minmax(18px, auto); }
	.usage { grid-template-rows: minmax(19px, auto) minmax(17px, auto); }
	.environment p { display: flex; align-items: center; gap: 6px; margin: 0; }
	.environment img { width: 18px; height: 18px; flex-shrink: 0; }
	.environment, .usage { min-width: 0; overflow-wrap: anywhere; }
	.usage span { font: 500 var(--odi-font-14, 14px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; }
	.actions { gap: 12px; justify-content: flex-start; flex-wrap: nowrap; }
	.actions :global(.button) { padding-inline: 8px; white-space: nowrap; }
	.actions :global(.text-button) { font: 500 var(--odi-font-18, 18px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; }
	.actions :global(.secondary) { color: #030812; border-color: #caced9; }
	.actions > button {
		border: 0;
		background: transparent;
		border-radius: 8px;
		width: 24px;
		height: 42px;
		padding: 0;
		margin-left: 24px;
		display: grid;
		place-items: center;
	}
	.actions > button img {
		width: 24px;
		height: 24px;
	}
	@container templates (1000px <= width <= 1300px) {
		.surface.template-card {
			grid-template-columns: minmax(0, 470fr) minmax(120px, 330fr) minmax(120px, 330fr) clamp(190px, 18cqw, 230px);
			min-height: 92px;
			gap: clamp(14px, 1.7cqw, 22px);
			padding: 15px 20px;
		}
		.identity-group { gap: 14px; }
		.type-icon { width: 36px; height: 36px; flex-basis: 36px; }
		.title-row { gap: 4px 6px; }
		.title-row h3 { font-size: var(--odi-font-22, clamp(16px, 1.52cqw, 19px)); min-width: 0; }
		.title-row .chip { font-size: var(--odi-font-17, 13px); padding: 3px 7px; }
		.tags { margin-top: 5px; font-size: var(--odi-font-14, 12px); }
		.tags li { padding: 1px 5px; }
		.environment, .usage { grid-template-rows: repeat(2, minmax(14px, auto)); min-height: 0; gap: 5px; }
		.environment img { width: 14px; height: 14px; }
		p, .usage span { font-size: var(--odi-font-14, 12px); }
		.surface.template-card .actions {
			display: grid;
			grid-template-columns: repeat(2, minmax(0, 1fr)) 30px;
			gap: 8px;
		}
		.actions :global(.button) { width: 100% !important; min-height: 38px; padding: 6px 4px; white-space: normal; }
		.actions :global(.text-button) { font-size: var(--odi-font-18, 14px); }
		.actions > button { width: 30px; height: 38px; margin-left: 0; }
		.actions > button img { width: 18px; height: 18px; }
	}
	@container templates (width < 1000px) {
		.surface.template-card {
			grid-template-columns: repeat(2, minmax(0, 1fr));
			gap: 16px;
		}
		.identity-group, .actions { grid-column: 1 / -1; }
		.environment, .usage { min-height: 0; }
	}
	@container (max-width: 540px) {
		.surface.template-card {
			grid-template-columns: minmax(0, 1fr);
			gap: 16px;
			padding: 18px;
		}
		.environment, .actions, .usage { grid-column: 1 / -1; }
		.environment, .usage { min-height: 0; }
		.surface.template-card .actions {
			display: grid;
			grid-template-columns: repeat(2, minmax(0, 1fr)) 32px;
			gap: 8px;
		}
		.actions :global(.button) { min-height: 44px; padding-inline: 4px; white-space: normal; }
		.actions :global(.text-button) { font-size: var(--odi-font-18, 16px); }
		.actions > button { width: 32px; height: 44px; margin-left: 0; }
	}
</style>
