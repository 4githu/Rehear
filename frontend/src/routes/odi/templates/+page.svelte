<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
 import { locale, copy } from "$lib/odi/i18n";
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { API_BASE } from '$lib/config/api';
	import { odiuser, template } from '$lib/odi/stores';
	import TemplateCard from '$lib/odi/components/templates/TemplateCard.svelte';
	import { templateTags } from '$lib/odi/components/templates/templateTags';
	import TemplateDetailModal from '$lib/odi/components/templates/TemplateDetailModal.svelte';
	import Button from '$lib/odi/components/common/Button.svelte';
	import { figmaArrowForward, figmaChevronDown, figmaPlus, figmaSearch } from '$lib/odi/icons';
	import { templateTitle, type StoredTemplate } from '$lib/odi/domain/templates';
	let rows = $state<StoredTemplate[]>([]),
		loading = $state(true),
		hasIncompleteTemplates = $state(false),
		error = $state(''),
		query = $state(''),
		kind = $state('all'),
		sort = $state('recent'),
		page = $derived.by(() => {
			query;
			kind;
			sort;
			count;
			return 1;
		}),
		busy = $state(''),
		selected = $state<StoredTemplate | null>(null);
	const favoriteIds = $derived<string[]>(
		$odiuser?.config?.favorite_template_ids ?? $odiuser?.config?.favorite_templates ?? []
	);
	const favoritesOnly = $derived(sort.startsWith('favorites-'));
	const filtered = $derived(
		rows
			.filter(
				(r) =>
					(!favoritesOnly || favoriteIds.includes(r.template_id)) &&
					(kind === 'all' || r.template.type === kind) &&
					[templateTitle(r.template), ...templateTags(r.template)].join(' ').toLowerCase().includes(query.trim().toLowerCase())
			)
			.toSorted((a, b) =>
				sort.endsWith('used')
					? b.use_count - a.use_count ||
						(b.last_used_at ?? b.updated_at).localeCompare(a.last_used_at ?? a.updated_at)
					: (b.last_used_at ?? b.updated_at).localeCompare(a.last_used_at ?? a.updated_at)
			)
	);
	const count = $derived(Math.max(1, Math.ceil(filtered.length / 5)));
	async function load() {
		loading = true;
		error = '';
		try {
			const user = await odiuser.requireUser();
			const res = await fetch(`${API_BASE}/odi/db/users/${user.user_id}/templates`, {
				credentials: 'include'
			});
			if (!res.ok) throw new Error('템플릿을 불러오지 못했습니다.');
			const { templates }: { templates: StoredTemplate[] } = await res.json();
			if (!Array.isArray(templates)) throw new Error('템플릿을 불러오지 못했습니다.');
			rows = templates.filter(({ template }) =>
				(template?.type === 'presentation' || template?.type === 'interview') &&
				template.environment && template.audience
			);
			hasIncompleteTemplates = rows.length !== templates.length;
		} catch (e) {
			error = e instanceof Error ? e.message : tr($siteLocale, '불러오기 실패');
		} finally {
			loading = false;
		}
	}
	async function toggle(row: StoredTemplate) {
		if (busy) return;
		busy = row.template_id;
		try {
			await odiuser.updateConfig({
				...$odiuser?.config,
				favorite_template_ids: favoriteIds.includes(row.template_id)
					? favoriteIds.filter((id) => id !== row.template_id)
					: [...favoriteIds, row.template_id]
			});
		} catch (e) {
			error = e instanceof Error ? e.message : tr($siteLocale, '즐겨찾기 저장 실패');
		} finally {
			busy = '';
		}
	}
	function use(row: StoredTemplate, edit = false, previousAudience?: number) {
		const saved = { ...row.template, id: row.template_id, version: row.version };
		template.loadSaved(saved);
		if (saved.type === 'presentation' && previousAudience !== undefined && previousAudience !== saved.audience.audience_count) {
			template.set({ ...saved, audience: { ...saved.audience, audience_count: previousAudience } });
		}
		void goto(`/session/${row.template.type}${edit ? '' : '/confirm'}`);
	}
	function create() {
		template.setDefault('presentation');
		void goto('/session/presentation');
	}
	onMount(load);
</script>

<svelte:head><title>{tr($siteLocale, "템플릿 | Re:hear")}</title></svelte:head>
<main class="odi-workspace template-workspace">
	<header class="section-head">
		<div>
			<h1>{$locale === 'en' ? 'Favorite templates' : '즐겨찾는 템플릿'}</h1>
			<p class="muted">{$locale === 'en' ? 'Save presentation and interview templates to start practicing quickly.' : '자주 사용하는 발표·면접 템플릿을 저장하고, 빠르게 불러와 연습을 시작해보세요.'}</p>
		</div>
		<Button width="212px" variant="secondary" leadingIcon={figmaPlus} onclick={create}>{$locale === 'en' ? 'New template' : '새 템플릿 만들기'}</Button>
	</header>
	<div class="toolbar">
		<div class="tabs kind-filters" role="group" aria-label={copy($locale, '주제 종류')}>
			{#each [{ value: 'all', label: '전체' }, { value: 'presentation', label: '발표' }, { value: 'interview', label: '면접' }] as filter (filter.value)}
				<button type="button" class:active={kind === filter.value} aria-pressed={kind === filter.value} onclick={() => (kind = filter.value)}>{copy($locale, filter.label)}</button>
			{/each}
		</div>
		<div class="actions">
			<label class="sort-control">
				<select bind:value={sort} aria-label={copy($locale, '정렬')}>
					<option value="recent">{copy($locale, '최신순')}</option>
					<option value="used">{copy($locale, '사용 횟수순')}</option>
					<option value="favorites-recent">{copy($locale, '즐겨찾기만 · 최신순')}</option>
					<option value="favorites-used">{copy($locale, '즐겨찾기만 · 사용 횟수순')}</option>
				</select>
				<img src={figmaChevronDown} alt="" />
			</label>
			<label class="search-control">
				<input bind:value={query} type="search" placeholder={$locale === 'en' ? 'Search by name or tag' : '템플릿 이름 또는 태그 검색'} aria-label={copy($locale, '주제 검색')} />
				<img src={figmaSearch} alt="" />
			</label>
		</div>
	</div>
	{#if hasIncompleteTemplates}
		<p role="status" class="muted">{copy($locale, '일부 템플릿은 설정이 누락되어 표시할 수 없습니다.')}</p>
	{/if}
	{#if error}<p role="alert" class="error">{error}</p>
		<Button onclick={load}>{copy($locale, "다시 시도")}</Button>{/if}
	{#if loading}<p class="state">{copy($locale, "주제를 불러오는 중…")}</p>{:else if !filtered.length}<div
			class="state"
		>
			<h2>{favoritesOnly ? tr($siteLocale, "즐겨찾는 주제가 없어요") : tr($siteLocale, "표시할 주제가 없어요")}</h2>
			<p>{copy($locale, "새 주제를 만들거나 검색 조건을 바꿔 보세요.")}</p>
		</div>{:else}<div class="list">
			{#each filtered.slice((page - 1) * 5, page * 5) as row (row.template_id)}<TemplateCard
					{row}
					favorite={favoriteIds.includes(row.template_id)}
					busy={busy === row.template_id}
					onfavorite={() => toggle(row)}
					onselect={() => (selected = row)}
					onedit={() => use(row, true)}
				/>{/each}
		</div>{/if}
	<p class="muted template-count" role="status">{$locale === 'en' ? `${filtered.length} templates` : `총 ${filtered.length}개 템플릿`}</p>
	<footer class="pagination" aria-label={copy($locale, '페이지 이동')}>
		<button class="page-arrow previous" type="button" disabled={page <= 1} onclick={() => (page -= 1)} aria-label={copy($locale, '이전 페이지')}><img src={figmaArrowForward} alt="" /></button>
		{#each Array(count) as _, i (i)}<button
				type="button"
				class:active={page === i + 1}
				aria-current={page === i + 1 ? 'page' : undefined}
				onclick={() => (page = i + 1)}>{i + 1}</button
			>{/each}
		<button class="page-arrow" type="button" disabled={page >= count} onclick={() => (page += 1)} aria-label={copy($locale, '다음 페이지')}><img src={figmaArrowForward} alt="" /></button>
	</footer>
	{#if selected}<TemplateDetailModal
			row={selected}
			onclose={() => (selected = null)}
			onedit={(count) => selected && use(selected, true, count)}
			onstart={(count) => selected && use(selected, false, count)}
		/>{/if}
</main>

<style>
	.template-workspace { container: templates / inline-size; }
	.template-workspace .section-head {
		align-items: end;
		flex-wrap: wrap;
		margin: 0;
	}
	.section-head h1 {
		margin: 0;
		font: 700 var(--odi-font-42, clamp(30px, 2.4vw, 42px))/1.3 'Noto Sans KR', Pretendard, sans-serif;
		letter-spacing: -0.01em;
		color: #030812;
	}
	.section-head p {
		margin-top: 8px;
		font: 500 var(--odi-font-20, clamp(16px, 1.4vw, 20px))/1.45 'Noto Sans KR', Pretendard, sans-serif;
		letter-spacing: -.01em;
		color: #616678;
	}
	.section-head :global(.button) {
		justify-content: space-between;
		color: #616678;
		border-color: #caced9;
	}
	.section-head :global(.text-button) { font: 500 var(--odi-font-18, 18px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; }
	.template-workspace .toolbar {
		align-items: end;
		min-height: 66px;
		margin: 50px 0 16px;
		border-bottom: 1px solid #d4d6e2;
	}
	.template-workspace .actions { align-self: start; gap: 12px; }
	.sort-control, .search-control { position: relative; display: flex; max-width: 100%; }
	.sort-control select, .search-control input {
		min-height: 50px;
		padding: 0 44px 0 18px;
		font: 500 var(--odi-font-18, 18px)/1.2 Pretendard, sans-serif;
		letter-spacing: -.01em;
		border-color: #caced9;
	}
	.sort-control select { width: 128px; appearance: none; color: #050632; font-weight: 400; }
	.search-control input {
		width: 280px;
		max-width: 100%;
		min-width: 0;
	}
	.sort-control img, .search-control img {
		position: absolute;
		inset: 13px 12px auto auto;
		width: 24px;
		height: 24px;
		pointer-events: none;
	}
	.template-workspace .kind-filters {
		gap: 4px;
	}
	.template-workspace .kind-filters button { min-width: 80px; height: 34px; padding: 0 12px 10px; font: 500 var(--odi-font-18, 18px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; }
	.template-workspace .kind-filters button.active { font-weight: 700; }
	.template-count { margin-top: 16px; font: 700 var(--odi-font-18, 18px)/1.2 Pretendard, sans-serif; color: #81838f; }
	.template-workspace .pagination { margin-top: 24px; gap: 16px; align-items: center; }
	.template-workspace .pagination button { width: 40px; height: 40px; font: 700 var(--odi-font-20, 20px)/1.2 Pretendard, sans-serif; color: #616678; background: transparent; }
	.template-workspace .pagination button.active { background: #d9e0ff; color: #0033ff; font-weight: 500; }
	.template-workspace .pagination .page-arrow { display: grid; place-items: center; width: 12px; }
	.page-arrow img { width: 22px; height: 22px; max-width: none; filter: grayscale(1); }
	.page-arrow.previous img { transform: rotate(180deg); }
	@media (min-width: 1500px) {
		.template-workspace { padding-bottom: 30px; }
		.section-head :global(.button) { translate: 0 6px; }
	}
	@media (min-width: 901px) {
		.template-workspace { padding-top: clamp(24px, 3.33vh, 36px); }
	}
	@container templates (1000px <= width <= 1300px) {
		.section-head > div { min-width: 0; }
		.section-head h1 { font-size: var(--odi-font-42, clamp(28px, 3.1cqw, 37px)); }
		.section-head p { margin: 6px 0 0; font-size: var(--odi-font-20, 16px); }
		.section-head :global(.button) { width: 152px !important; min-height: 44px; padding: 6px 10px; }
		.section-head :global(.text-button) { font-size: var(--odi-font-18, 15px); }
		.section-head :global(.icon) { width: 18px !important; height: 18px !important; }
		.template-workspace .toolbar { min-height: 46px; margin: 32px 0 10px; }
		.template-workspace .actions { gap: 8px; }
		.sort-control select, .search-control input { min-height: 40px; padding: 0 32px 0 12px; font-size: var(--odi-font-18, 14px); }
		.sort-control select { width: 102px; }
		.search-control input { width: 210px; }
		.sort-control img, .search-control img { inset: 11px 10px auto auto; width: 18px; height: 18px; }
		.template-workspace .kind-filters button { min-width: 58px; height: 30px; padding: 0 8px 7px; font-size: var(--odi-font-18, 14px); }
		.template-workspace .list { gap: 8px; }
		.template-count { margin-top: 12px; font-size: var(--odi-font-18, 14px); }
		.template-workspace .pagination { margin-top: 17px; gap: 12px; }
		.template-workspace .pagination button { width: 32px; height: 32px; font-size: var(--odi-font-20, 16px); }
		.page-arrow img { width: 18px; height: 18px; }
	}
	@container templates (max-width: 900px) {
		.template-workspace .pagination .page-arrow { width: 40px; height: 40px; }
	}
	@container templates (max-width: 480px) {
		.kind-filters {
			width: 100%;
		}
		.kind-filters button {
			flex: 1;
		}
		.template-workspace .toolbar { margin-top: 24px; }
		.template-workspace .toolbar .actions { width: 100%; }
		.search-control { flex: 1 1 100%; }
		.search-control input { width: 100%; }
	}
</style>
