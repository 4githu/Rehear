<script lang="ts">
	import { sessionTitle } from '$lib/odi/i18n';
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import { locale, copy } from "$lib/odi/i18n";
	import { onMount } from 'svelte';
	import { session, type OdiSession } from '$lib/odi/stores';
	import {
		completedSummaries,
		summarizeHistory,
		groupSessions,
		type SessionSummary
	} from '$lib/odi/domain/sessionSummary';
	import SessionTopicCard from '$lib/odi/components/report/SessionTopicCard.svelte';
	import SessionHistoryTable from '$lib/odi/components/report/SessionHistoryTable.svelte';
	import Button from '$lib/odi/components/common/Button.svelte';
	import { figmaArrowForward, figmaLeaderboard, figmaModeHeat, figmaTemplateInterview, figmaTemplatePresentation, figmaTemplateSeminar, figmaSchedule, figmaGroup, figmaSearch, figmaChevronDown } from '$lib/odi/icons';
	let records = $state<OdiSession[]>([]),
		loading = $state(true),
		error = $state(''),
        deletingFailed = $state(false),
		tab = $state('topics'),
		selected = $state(''),
		query = $state(''),
		sort = $state('recent'),
		page = $derived.by(() => {
			tab;
			selected;
			query;
			sort;
			pages;
			return 1;
		}),
		deletingId = $state('');
	let topicScroller = $state<HTMLDivElement>();
	const rows = $derived(completedSummaries(records));
	const summary = $derived(summarizeHistory(rows));
	const elapsed = $derived.by(() => {
		const hours = Math.floor(summary.seconds / 3600);
		const minutes = Math.floor(summary.seconds / 60) % 60;
		const seconds = Math.floor(summary.seconds) % 60;
		const units = $locale === 'en' ? ['h', 'min', 's'] : ['시간', '분', '초'];
		return hours > 0
			? [{ value: hours, unit: units[0] }, { value: minutes, unit: units[1] }]
			: [{ value: minutes, unit: units[1] }, { value: seconds, unit: units[2] }];
	});
	const topics = $derived(groupSessions(rows));
	const active = $derived(topics.find((t) => t.id === selected) ?? topics[0]);
	const filtered = $derived(
		(tab === 'topics' ? (active?.items ?? []) : rows)
			.filter((r) => tab === 'topics' || r.title.toLowerCase().includes(query.toLowerCase()))
			.toSorted((a, b) =>
				tab === 'all' && sort === 'score'
					? (b.score ?? -1) - (a.score ?? -1) || b.date.localeCompare(a.date)
					: b.date.localeCompare(a.date)
			)
	);
	const pageSize = $derived(tab === 'all' ? 4 : 5);
	const pages = $derived(Math.max(1, Math.ceil(filtered.length / pageSize)));
	async function load() {
		loading = true;
        deletingFailed = false;
		error = '';
		try {
			records = await session.listAllSessions();
		} catch (e) {
			error = e instanceof Error ? e.message : $locale === 'en' ? 'Could not load reports.' : '기록을 불러오지 못했습니다.';
		} finally {
			loading = false;
		}
	}
	async function remove(row: SessionSummary) {
		if (!confirm($locale === "en" ? `Delete the report for “${sessionTitle($locale, row.title)}”? This cannot be undone.` : `“${row.title}” 리포트를 삭제할까요? 이 작업은 되돌릴 수 없습니다.`)) return;
		deletingId = row.id;
		try {
			await session.deleteSession(row.id);
			records = records.filter((r) => r.session_id !== row.id);
		} catch (e) {
			deletingFailed = true;
            error = e instanceof Error ? e.message : $locale === 'en' ? 'Could not delete the report.' : '삭제 실패';
		} finally {
			deletingId = '';
		}
	}
	onMount(load);
</script>

<svelte:head><title>{tr($siteLocale, "세션 리포트 | Re:hear")}</title></svelte:head>
<main class="odi-workspace report-index" class:all-sessions={tab === 'all'}>
	<header class="report-heading">
		<h1>{copy($locale, "세션 리포트")}</h1>
		<p class="report-intro">{$locale === 'en' ? 'Review completed sessions and find what to practice next.' : '완료한 수행 결과를 분석하고, 나에게 필요한 개선점을 확인해보세요.'}</p>
	</header>
	<div class="stat-grid">
		<article class="stat">
			<span class="stat-icon"><img src={figmaLeaderboard} alt="" /></span>
			<div class="stat-label">
				{copy($locale, "나의 평균 점수")}
				<p>{$locale === 'en' ? 'Best score' : '최고 점수'} {summary.best ?? '—'}{summary.best != null && $locale !== 'en' ? '점' : ''}</p>
			</div>
			<strong>{summary.average ?? '—'}{#if summary.average != null}<small>{$locale === 'en' ? ' pts' : '점'}</small>{/if}</strong>
		</article>
		<article class="stat">
			<span class="stat-icon"><img src={figmaModeHeat} alt="" /></span>
			<div class="stat-label">
				{copy($locale, "총 연습 시간")}
				<p>{copy($locale, "완료한 발표·면접 세션")}</p>
			</div>
			<strong class="time">
				{#each elapsed as part (part.unit)}<span>{part.value}<small>{part.unit}</small></span>{/each}
			</strong>
		</article>
	</div>
	<div class="tabs report-tabs" role="group" aria-label={copy($locale, '세션 리포트')}>
		<button type="button" aria-pressed={tab === 'topics'} class:active={tab === 'topics'} onclick={() => (tab = 'topics')}>{copy($locale, "세션 주제")}</button
		><button type="button" aria-pressed={tab === 'all'} class:active={tab === 'all'} onclick={() => (tab = 'all')}>{copy($locale, "전체 기록")}</button>
	</div>
	{#if error}<div class="state"><p class="error" role="alert">{$locale === "en" && /[가-힣]/.test(error) ? deletingFailed ? "Could not delete the report." : "Could not load reports. Check your sign-in status and try again." : error}</p>
		<Button onclick={load}>{copy($locale, "다시 시도")}</Button></div>
	{:else if loading}<p class="state" role="status">{copy($locale, "리포트를 불러오는 중…")}</p>{:else if !rows.length}<div class="state">
			<h2>{copy($locale, "아직 완료한 세션이 없어요")}</h2>
			<p>{copy($locale, "첫 발표를 완료하면 리포트를 확인할 수 있어요.")}</p>
			<Button href="/">{copy($locale, "홈으로")}</Button>
		</div>{:else}{#if tab === 'topics'}<div class="topic-carousel"><div class="topics" bind:this={topicScroller}>
				{#each topics as topic (topic.id)}<SessionTopicCard
						latest={topic.latest}
						count={topic.items.length}
						delta={topic.delta}
						selected={active?.id === topic.id}
						onselect={() => (selected = topic.id)}
					/>{/each}
			</div>
			{#if topics.length > 4}<button class="topic-next" type="button" aria-label={$locale === 'en' ? 'Show more topics' : '다른 세션 주제 보기'} onclick={() => topicScroller?.scrollBy({ left: topicScroller.clientWidth * 0.75 })}>
				<img src={figmaArrowForward} alt="" />
			</button>{/if}</div>
			{#if active}<div class="active-topic">
				<img src={active.latest.type === '면접' ? figmaTemplateInterview : active.latest.session.template?.environment?.place === '학회 발표장' ? figmaTemplatePresentation : figmaTemplateSeminar} alt="" />
				<div><h2><span class="topic-kind" class:interview={active.latest.type === '면접'}>{copy($locale, active.latest.type)}</span>{sessionTitle($locale, active.latest.title)}</h2>
					<p class="muted"><span><img src={figmaSchedule} alt="" />{$locale === 'ko' && active.latest.type === '발표' ? '발표 ' : ''}{active.latest.details}</span><span><img src={figmaGroup} alt="" />{$locale === 'en' ? `${active.latest.audience} people` : `${active.latest.type === '면접' ? '면접관' : '청중'} ${active.latest.audience}인`}</span></p></div>
			</div>{/if}{/if}
		{#if tab === 'all'}<div class="toolbar">
			<span class="sr-only" role="status">{$locale === 'en' ? `${filtered.length} ${filtered.length === 1 ? 'session' : 'sessions'}` : `총 ${filtered.length}개 기록`}</span>
			<div class="actions">
				<label class="search-control"><input
					bind:value={query}
					aria-label={copy($locale, "세션 이름 검색")}
					placeholder={copy($locale, "세션 이름 검색")}
				/><img src={figmaSearch} alt="" /></label><label class="sort-control"><select bind:value={sort} aria-label={copy($locale, "정렬")}
						><option value="recent">{copy($locale, "최신순")}</option><option value="score">{copy($locale, "점수 높은 순")}</option
						></select
					><img src={figmaChevronDown} alt="" /></label>
			</div>
		</div>{/if}
		{#if filtered.length}<SessionHistoryTable
				rows={filtered.slice((page - 1) * pageSize, page * pageSize)}
				ondelete={remove}
				{deletingId}
				rounds={tab === 'topics'}
				roundNumbers={Object.fromEntries(
					(active?.items ?? []).map((r, i) => [r.id, (active?.items.length ?? 0) - i])
				)}
				total={filtered.length}
				offset={(page - 1) * pageSize}
			/>{:else}<p class="state">{copy($locale, "검색 결과가 없어요.")}</p>{/if}
		{#if pages > 1}<nav class="pagination" aria-label={copy($locale, "페이지 이동")}>
			<button class="page-arrow previous" type="button" disabled={page <= 1} onclick={() => (page -= 1)} aria-label={copy($locale, '이전 페이지')}><img src={figmaArrowForward} alt="" /></button>
			{#each Array(pages) as _, i (i)}<button
					type="button"
					class:active={page === i + 1}
					aria-current={page === i + 1 ? 'page' : undefined}
					onclick={() => (page = i + 1)}>{i + 1}</button
				>{/each}
			<button class="page-arrow" type="button" disabled={page >= pages} onclick={() => (page += 1)} aria-label={copy($locale, '다음 페이지')}><img src={figmaArrowForward} alt="" /></button>
		</nav>{/if}{/if}
</main>

<style>
	.report-index { container: report-index / inline-size; }
	.report-heading { margin-bottom: 30px; }
	.report-heading h1 {
		margin: 0;
		font-family: 'Noto Sans KR', Pretendard, sans-serif;
		font-size: var(--odi-font-42, clamp(30px, 2.4vw, 42px));
		line-height: 1.3;
		letter-spacing: -0.01em;
		color: #030812;
	}
	.report-intro {
		margin-top: 8px;
		color: var(--text-secondary);
		font: 500 var(--odi-font-20, clamp(16px, 1.4vw, 20px))/1.45 'Noto Sans KR', Pretendard, sans-serif;
		letter-spacing: -.01em;
	}
	.report-index .stat-grid {
		gap: 16px;
	}
	.report-tabs {
		margin: 28px 4px 0;
		gap: 13px;
	}
	.report-index .report-tabs > button {
		flex: 1 1 0;
		min-height: 60px;
		border-bottom: 3px solid #dce0e8;
		font: 700 var(--odi-font-24, clamp(16px, 1.45vw, 24px))/1.2 Pretendard, sans-serif;
		letter-spacing: -.01em;
	}
	.report-index .report-tabs > button.active { border-color: #0033ff; }
	.topic-carousel {
		position: relative;
		margin: 45px 4px 64px;
	}
	.topic-carousel:has(.topic-next) { padding-inline-end: 68px; }
	.topics {
		display: flex;
		gap: 16px;
		overflow-x: auto;
		padding: 10px 4px 12px;
		margin: -10px -4px -12px;
		scrollbar-width: thin;
	}
	.topics :global(.topic) {
		flex: 0 0 max(238px, calc((100% - 44px) / 4 - 18px));
	}
	.topic-next {
		position: absolute;
		top: 50%;
		right: 0;
		display: grid;
		place-items: center;
		width: 60px;
		height: 60px;
		border-radius: 50%;
		background: white;
		box-shadow: 0 3px 14px #05063226;
		transform: translateY(-50%);
	}
	.topic-next img { width: 28px; height: 28px; }
	.active-topic {
		margin: 0 27px 12px;
		display: flex;
		align-items: center;
		gap: 22px;
	}
	.active-topic > img { width: 60px; height: 60px; }
	.active-topic h2 { display: flex; align-items: center; gap: 8px; margin: 0 0 8px; font: 700 var(--odi-font-24, 24px)/1.35 Pretendard, sans-serif; letter-spacing: -.01em; color: #353841; }
	.topic-kind { flex: 0 0 auto; border-radius: 999px; padding: 4px 9px; font: 500 var(--odi-font-17, 17px)/1.2 Pretendard, sans-serif; color: #4522c4; background: rgb(128 125 254 / 15%); }
	.topic-kind.interview { color: #9fe300; background: rgb(159 227 0 / 15%); }
	.active-topic p { display: flex; flex-wrap: wrap; gap: 16px; align-items: center; }
	.active-topic p span { display: flex; align-items: center; gap: 6px; font: 500 var(--odi-font-18, 18px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; }
	.active-topic p img { width: 20px; height: 20px; }
	.report-index .toolbar {
		margin: 32px 4px 20px;
		justify-content: flex-end;
	}
	@media (min-width: 1450px) {
		.topic-carousel { margin-bottom: 74px; }
		.active-topic > div { min-width: 0; }
	}
	.report-index .toolbar .actions { min-width: 0; }
	.report-index.all-sessions .toolbar { margin-top: 49px; margin-bottom: 7px; }
	.report-index .toolbar input, .report-index .toolbar select { min-height: 50px; font: 500 var(--odi-font-18, 18px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; padding: 0 44px 0 20px; border-color: #caced9; }
	.search-control, .sort-control { position: relative; display: flex; max-width: 100%; }
	.search-control input { width: 320px; max-width: 100%; }
	.sort-control select { width: 128px; appearance: none; color: #050632; font-weight: 400; }
	.search-control img, .sort-control img { position: absolute; width: 24px; height: 24px; inset: 13px 17px auto auto; pointer-events: none; }
	.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0,0,0,0); }
	.report-index .stat {
		min-height: 136px;
		justify-content: flex-start;
		gap: clamp(14px, 1.5vw, 28px);
		padding: 20px clamp(16px, 2.1vw, 40px);
		border-radius: 8px;
		background: linear-gradient(114.5deg, #807dfe -14.7%, #01033e 30.4%, #01033e 63.3%, #0308a4 104.5%);
	}
	.stat-icon {
		display: grid;
		width: 80px;
		height: 80px;
		flex: 0 0 auto;
		place-items: center;
		border-radius: 8px;
		background: transparent;
	}
	.stat-icon img { width: 80px; height: 80px; }
	.stat-label { flex: 1; font: 500 var(--odi-font-22, clamp(17px, 1.3vw, 22px))/1.35 '42dot Sans', Pretendard, sans-serif; letter-spacing: -0.01em; }
	.stat-label p { color: #caced9; margin: 4px 0 0; font-size: var(--odi-font-18, clamp(14px, 1vw, 18px)); line-height: 1.35; }
	.report-index .stat > strong {
		font-family: 'Archivo Black', Pretendard, sans-serif;
		font-size: var(--odi-font-64, clamp(28px, 3.35vw, 64px));
		font-weight: 400;
		line-height: 1.2;
		letter-spacing: -0.01em;
		white-space: nowrap;
	}
	.stat small {
		margin-left: 4px;
		color: white;
		font-family: Pretendard, sans-serif;
		font-size: var(--odi-font-24, clamp(13px, 1.3vw, 24px));
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}
	.report-index .stat .time { display: flex; gap: 14px; color: #e6ebff; font-size: var(--odi-font-64, clamp(23px, 3.35vw, 64px)); }
	.report-index .pagination { margin-top: 42px; gap: 16px; align-items: center; }
	.report-index .pagination button { width: 40px; height: 40px; font: 700 var(--odi-font-20, 20px)/1.2 Pretendard, sans-serif; color: #616678; background: transparent; }
	.report-index .pagination button.active { background: #d9e0ff; color: #0033ff; font-weight: 500; }
	.report-index .pagination .page-arrow { display: grid; place-items: center; width: 12px; }
	.page-arrow img { width: 22px; height: 22px; max-width: none; filter: grayscale(1); }
	.page-arrow.previous img { transform: rotate(180deg); }
	@media (min-width: 1500px) { .report-index { padding-bottom: 30px; } }
	@container report-index (max-width: 1050px) {
		.stat-icon { width: 46px; height: 46px; border-radius: 9px; }
		.stat-icon img { width: 46px; height: 46px; }
	}
	@container report-index (max-width: 700px) {
		.topic-carousel { margin-block: 24px 30px; }
		.topic-carousel:has(.topic-next) { padding-inline-end: 48px; }
		.topic-next { width: 40px; height: 40px; }
		.report-index .stat { min-height: 94px; }
	}
	@container report-index (max-width: 480px) {
		.report-index .stat {
			display: grid;
			grid-template-columns: 46px minmax(0, 1fr);
			grid-template-areas: 'icon label' 'icon value';
			gap: 8px 14px;
		}
		.stat-icon { grid-area: icon; }
		.stat-label { grid-area: label; min-width: 0; }
		.report-index .stat > strong { grid-area: value; }
		.report-index .stat .time { flex-wrap: wrap; gap: 6px 12px; }
		.active-topic { margin-inline: 0; gap: 12px; align-items: flex-start; }
		.active-topic > img { width: 48px; height: 48px; flex: 0 0 48px; }
		.active-topic > div { min-width: 0; }
		.active-topic h2 { flex-wrap: wrap; font-size: var(--odi-font-24, 20px); overflow-wrap: anywhere; }
	}

	@container report-index (max-width: 690px) {
		.report-index .stat-grid { grid-template-columns: minmax(0, 1fr); }
	}
	@media (min-width: 901px) and (max-width: 1499px) {
		.report-index { padding-top: clamp(22px, 3.33dvh, 36px); }
	}
	@container report-index (min-width: 1000px) and (max-width: 1450px) {
		.report-heading { margin-bottom: clamp(20px, 2.1cqw, 30px); }
		.report-heading h1 { font-size: var(--odi-font-42, clamp(30px, 2.9cqw, 42px)); }
		.report-intro { font-size: var(--odi-font-20, clamp(16px, 1.4cqw, 20px)); }
		.report-index .stat-grid { gap: 12px; }
		.report-index .stat {
			min-height: clamp(98px, 9.4cqw, 136px);
			gap: clamp(14px, 1.7cqw, 25px);
			padding: clamp(12px, 1.4cqw, 20px) clamp(18px, 2cqw, 30px);
		}
		.stat-icon, .stat-icon img {
			width: clamp(56px, 5.52cqw, 80px);
			height: clamp(56px, 5.52cqw, 80px);
		}
		.stat-label { font-size: var(--odi-font-22, clamp(16px, 1.5cqw, 22px)); }
		.stat-label p { font-size: var(--odi-font-18, clamp(13px, 1.2cqw, 18px)); }
		.report-index .stat > strong, .report-index .stat .time { font-size: var(--odi-font-64, clamp(40px, 4.1cqw, 60px)); }
		.stat small { font-size: var(--odi-font-24, clamp(15px, 1.5cqw, 22px)); }
		.report-index .stat .time { gap: 10px; }
		.report-tabs { margin-top: clamp(20px, 2cqw, 28px); gap: 10px; }
		.report-index .report-tabs > button {
			min-height: clamp(44px, 4.14cqw, 60px);
			font-size: var(--odi-font-24, clamp(18px, 1.65cqw, 24px));
		}
		.topic-carousel { margin-block: clamp(30px, 3.1cqw, 45px) clamp(38px, 4.4cqw, 64px); }
		.topic-carousel:has(.topic-next) { padding-inline-end: 52px; }
		.topics { gap: 12px; }
		.topics :global(.topic) { flex: 0 0 calc((100% - 84px) / 4); }
		.topic-next { width: 44px; height: 44px; }
		.topic-next img { width: 24px; height: 24px; }
		.active-topic { margin: 0 18px 8px; gap: 14px; }
		.active-topic > img { width: 44px; height: 44px; flex: 0 0 44px; }
		.active-topic > div { min-width: 0; }
		.active-topic h2 {
			flex-wrap: wrap;
			margin-bottom: 6px;
			font-size: var(--odi-font-24, clamp(18px, 1.66cqw, 24px));
			overflow-wrap: anywhere;
		}
		.topic-kind { padding: 3px 8px; font-size: var(--odi-font-17, 14px); }
		.active-topic p { gap: 12px; }
		.active-topic p span { font-size: var(--odi-font-18, 15px); }
		.active-topic p img { width: 16px; height: 16px; }
		.report-index.all-sessions .toolbar { margin-top: 32px; }
		.report-index .toolbar input, .report-index .toolbar select { min-height: 40px; font-size: var(--odi-font-18, 15px); padding-inline: 14px 36px; }
		.search-control img, .sort-control img { width: 20px; height: 20px; inset: 10px 12px auto auto; }
		.report-index .pagination { margin-top: 30px; gap: 12px; }
		.report-index .pagination button { width: 36px; height: 36px; font-size: var(--odi-font-20, 16px); }
	}
</style>
