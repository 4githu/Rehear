<script lang="ts">
	import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import { odiuser, session, template } from '$lib/odi/stores';
	import {
		recommendations,
		completedSummaries,
		trainingNames
	} from '$lib/odi/domain/sessionSummary';
	import { onMount } from 'svelte';
	import { page } from '$app/state';
	import { goto } from '$app/navigation';
	import { API_BASE } from '$lib/config/api';
	import { practiceAxisLabels, practiceDifficultyLabels, type PracticeData, type PracticeExercise } from '$lib/odi/domain/practice';
	import PracticeCard from '$lib/odi/components/practice/PracticeCard.svelte';
	import CarouselControls from '$lib/odi/components/practice/CarouselControls.svelte';
	import PracticeIA from '$lib/odi/components/practice/PracticeIA.svelte';
	import PracticeRecorder from '$lib/odi/components/practice/PracticeRecorder.svelte';
	import Button from '$lib/odi/components/common/Button.svelte';
	import AnimatedProgress from '$lib/odi/components/common/AnimatedProgress.svelte';
	import { practiceIcon } from '$lib/odi/icons/practice';
	import { puplegoal } from '$lib/odi/icons';
	import { formatKoreanDuration } from '$lib/odi/components/report/reportUtils';
	import type { ReportTraining } from '$lib/odi/components/report/reportTypes';
	import ProgressSparkle from '$lib/odi/components/practice/progress-sparkle.svg';
	import ProgressCheck from '$lib/odi/components/practice/progress-check.svg';
	import ProgressChevron from '$lib/odi/components/practice/progress-chevron.svg';
	let data = $state<PracticeData | null>(null),
		loading = $state(true),
		error = $state(''),
		selected = $state<PracticeExercise | null>(null),
		activeId = $state(''),
		runId = $state(''),
		runStage = $state(''),
		restartFailed = $state(false),
		disposed = false,
		poll: ReturnType<typeof setTimeout> | undefined;
	let recommended = $state<string[]>(recommendations());
	let declaredRecommendations = $state<ReportTraining[]>([]);
	let hasRecentSession = $state(false);
	let hasApiRecommendations = $state(false);
	let iaView = $state('home');
	let recommendationStrip = $state<HTMLDivElement | null>(null);
	let exerciseStrips = $state<Record<string, HTMLDivElement>>({});
	let recommendationAtEnd = $state(false);
	const active = $derived(data?.attempts.find((a) => a.attempt_id === activeId) ?? null);
	const pending = $derived(
		data?.attempts.some((a) => ['queued', 'analyzing'].includes(a.state)) ?? false
	);
	const weeklyProgress = $derived(
		data?.progress.weekly_target
			? Math.min(100, Math.round((data.progress.weekly_successes / data.progress.weekly_target) * 100))
			: 0
	);
	const suggestedExercises = $derived(recommended.flatMap((id) => {
		const exercise = data?.catalog.find((item) => item.id === id && item.available);
		const declared = declaredRecommendations.find((item) => item.id?.replace(/^training-/, '') === id);
		return exercise ? [{ exercise, title: declared?.title ?? trainingNames[id] ?? exercise.title, task: declared?.description ?? exercise.task }] : [];
	}).slice(0, 3));
	$effect(() => {
		const strip = recommendationStrip;
		if (!strip || !suggestedExercises.length) return;
		const update = () => {
			recommendationAtEnd = strip.scrollLeft + strip.clientWidth >= strip.scrollWidth - 1;
		};
		const observer = new ResizeObserver(update);
		observer.observe(strip);
		strip.addEventListener('scroll', update, { passive: true });
		update();
		return () => {
			observer.disconnect();
			strip.removeEventListener('scroll', update);
		};
	});
	const seoulDay = new Intl.DateTimeFormat('en-CA', { dateStyle: 'short', timeZone: 'Asia/Seoul' });
	const seoulCalendar = new Intl.DateTimeFormat('en-CA', { year: 'numeric', month: 'numeric', day: 'numeric', timeZone: 'Asia/Seoul' });
	const seoulWeekday = new Intl.DateTimeFormat('en', { weekday: 'short', timeZone: 'Asia/Seoul' });
	const weekdayKeys = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
	const weekdays = ['월', '화', '수', '목', '금', '토', '일'];
	const weekdayInitials = ['M', 'T', 'W', 'T', 'F', 'S', 'S'];
	const week = $derived.by(() => {
		const dayMs = 86_400_000;
		const today = Date.now();
		const monday = today - weekdayKeys.indexOf(seoulWeekday.format(today)) * dayMs;
		const completed = (data?.attempts ?? []).flatMap((attempt) => {
			const time = Date.parse(attempt.completed_at ?? '');
			return attempt.state === 'completed' && Number.isFinite(time) && time <= today
				? [{ key: seoulDay.format(time), seconds: attempt.duration_seconds }]
				: [];
		});
		const days = weekdays.map((label, index) => {
			const key = seoulDay.format(monday + index * dayMs);
			return { label, abbreviation: weekdayInitials[index], key, trained: completed.some((attempt) => attempt.key === key) };
		});
		const keys = new Set(days.map((day) => day.key));
		const attempts = completed.filter((attempt) => keys.has(attempt.key));
		const completedDays = new Set(completed.map(attempt => attempt.key));
		let streakDate = completedDays.has(seoulDay.format(today)) ? today : today - dayMs;
		let streak = 0;
		while (completedDays.has(seoulDay.format(streakDate))) {
			streak += 1;
			streakDate -= dayMs;
		}
		const parts = Object.fromEntries(seoulCalendar.formatToParts(today).map(part => [part.type, Number(part.value)]));
		const firstWeekday = (new Date(Date.UTC(parts.year, parts.month - 1, 1)).getUTCDay() + 6) % 7;
		const weekOfMonth = Math.floor((parts.day - 1 + firstWeekday) / 7) + 1;
		return { days, count: attempts.length, seconds: attempts.reduce((sum, attempt) => sum + attempt.seconds, 0), streak, month: parts.month, weekOfMonth };
	});
	function selectExercise(exercise: PracticeExercise) {
		if (exercise.execution_mode === 'xr') {
			template.setDefault('presentation');
			void goto('/session/presentation?training=gaze');
			return;
		}
		selected = exercise;
		activeId = '';
		runId = '';
		runStage = '';
		restartFailed = false;
	}
	async function load(initial = false) {
		try {
			await odiuser.requireUser();
			if (disposed) return;
			const res = await fetch(`${API_BASE}/odi/coaching/practice`, { credentials: 'include' });
			if (res.status === 401) throw new Error('훈련 기록을 불러오지 못했습니다. 로그인 상태를 확인해 주세요.');
			if (!res.ok) throw new Error('훈련 기록을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.');
			const result = await res.json();
			if (disposed) return;
			data = result;
			error = '';
			if (initial) {
				const id = page.url.searchParams.get('training');
				selected = data?.catalog.find((e) => e.id === id && e.available) ?? null;
			}
			if (result.attempts.some((a: { state: string }) => ['queued', 'analyzing'].includes(a.state)))
				poll = setTimeout(() => load(), 1800);
		} catch (e) {
			if (!disposed) error = e instanceof Error ? e.message : '불러오기 실패';
		} finally {
			if (!disposed) loading = false;
		}
	}
	function created(id: string) {
		activeId = id;
		clearTimeout(poll);
		void load();
	}
	onMount(() => {
		void session
			.listAllSessions()
			.then((rows) => {
				if (disposed) return;
				const recent = completedSummaries(rows)[0]?.session;
				hasRecentSession = Boolean(recent);
				declaredRecommendations = (recent?.feedback as { recommended_trainings?: ReportTraining[] } | undefined)?.recommended_trainings ?? [];
				const ids = declaredRecommendations.flatMap((item) => item.id ? [item.id.replace(/^training-/, '')] : []);
				hasApiRecommendations = ids.length > 0;
				recommended = [...new Set([...ids, ...recommendations(recent)])];
			})
			.catch(() => {});
		void load(true);
		return () => {
			disposed = true;
			clearTimeout(poll);
		};
	});
</script>

<svelte:head><title>My Practice | Re:hear</title></svelte:head>
<main class="odi-workspace practice-workspace">
	<header class="practice-heading">
		<h1>My Practice</h1>
		<p class="muted">{tr($siteLocale, '영역별 훈련을 선택하고 단계적으로 말하기 역량을 키워보세요')}</p>
	</header>
	{#if error}<p role="alert" class="error">{tr($siteLocale, error ?? '')}</p>
		<Button onclick={() => load()}>{tr($siteLocale, '다시 시도')}</Button>{/if}{#if loading}<p class="state">
			{tr($siteLocale, '훈련 기록을 불러오는 중…')}
		</p>{:else if data}{#if iaView === 'home'}<div class="practice-overview">
			<section class="practice-recommendations surface" class:recommendation-at-end={recommendationAtEnd}>
				<div class="carousel-heading"><h2>{#if hasApiRecommendations}<span class="recommendation-badge"><img src={ProgressSparkle} alt="" />AI</span>{/if}{tr($siteLocale, hasRecentSession ? '최근 세션 기반 훈련' : '추천 훈련')}</h2><CarouselControls strip={recommendationStrip} label={tr($siteLocale, "추천 훈련")} /></div>
				<div class="practice-recommendation-grid" role="list" bind:this={recommendationStrip}>
					{#each suggestedExercises as { exercise, title, task } (exercise.id)}
						<article class="practice-recommendation" role="listitem">
							<img src={practiceIcon(exercise.id)} alt="" />
							<div>
								<h3>{tr($siteLocale, title)}</h3>
								<p title={tr($siteLocale, task)}>{tr($siteLocale, task)}</p>
								<div class="recommendation-action">
									<span class="recommendation-category" class:green={exercise.axis === 'clarity'} class:violet={exercise.axis === 'credibility'}>{exercise.axis ? practiceAxisLabels[exercise.axis] : exercise.group === 'content' ? '내용 구성' : exercise.group === 'qa' ? '질의응답' : '전달 방식'}</span>
									<span class="recommendation-difficulty" data-api-gap={exercise.difficulty ? undefined : 'practice-recommendation-difficulty'}>{tr($siteLocale, exercise.difficulty ? practiceDifficultyLabels[exercise.difficulty] : '난이도 미제공')}</span>
									<Button size="sm" variant="secondary" onclick={() => selectExercise(exercise)}>{tr($siteLocale, '훈련 시작')}</Button>
								</div>
							</div>
						</article>
					{:else}<p class="muted">{tr($siteLocale, '추천할 수 있는 훈련이 없습니다.')}</p>{/each}
				</div>
			</section>
			<section class="my-progress surface">
				<h2>My Progress <small class="week-heading">{week.month}월 {week.weekOfMonth}주차</small><a href="#practice-history" class="progress-history-link" aria-label="훈련 기록 보기"><img src={ProgressChevron} alt="" /></a></h2>
				<ul class="practice-week" aria-label="이번 주 훈련 기록">
					{#each week.days as day (day.key)}
						<li class:trained={day.trained} aria-label={`${day.label}요일 ${day.trained ? '훈련 완료' : '기록 없음'}`}><span aria-hidden="true">{day.abbreviation}</span><i aria-hidden="true">{#if day.trained}<img src={ProgressCheck} alt="" />{/if}</i></li>
					{/each}
				</ul>
				<div class="practice-week-totals">
					<strong><small>{tr($siteLocale, '이번 주 훈련')}</small>{week.count}{$siteLocale === 'en' ? '' : '회'}</strong>
					<strong><small>{tr($siteLocale, '연습 시간')}</small>{$siteLocale === 'en' ? Math.floor(week.seconds / 60) + ' min ' + week.seconds % 60 + ' s' : formatKoreanDuration(week.seconds)}</strong>
					<strong><small>{tr($siteLocale, '연속 기록')}</small>{week.streak}{$siteLocale === 'en' ? ' days' : '일차'}</strong>
				</div>
			</section>
		</div>{/if}
		{#if iaView === 'home'}
		{#each [{ id: 'content', label: '내용 구성' }, { id: 'delivery', label: '전달 방식' }] as group, rowIndex1 (rowIndex1)}<section
				class="exercise-section"
			>
				<div class="carousel-heading"><h2>{tr($siteLocale, group.label)}</h2><CarouselControls strip={exerciseStrips[group.id]} label={tr($siteLocale, group.label)} /></div>
				<div class="exercise-grid" bind:this={exerciseStrips[group.id]}>
					{#each data.catalog.filter((e) => e.group === group.id) as exercise, rowIndex2 (rowIndex2)}<PracticeCard
							{exercise}
							level={data.progress.metrics[exercise.id]?.level ?? 0}
							progress={data.progress.metrics[exercise.id]?.next_progress ?? 0}
							onselect={() => selectExercise(exercise)}
						/>{/each}
				</div>
			</section>{/each}
		<section class="surface practice-goal">
			<div class="goal-title">
				<div class="goal-icon" aria-hidden="true"><span style:mask-image={`url("${puplegoal}")`}></span></div>
				<div><h2>{tr($siteLocale, '이번 주 훈련 목표')}</h2><p>{tr($siteLocale, '80점 이상 달성')}</p></div>
			</div>
			<div class="goal-progress">
				<AnimatedProgress value={weeklyProgress} max={100} label="이번 주 80점 이상 달성 진행률" height="10px" radius="999px" />
				<strong>{weeklyProgress}%</strong>
				<p class="muted">{data.progress.weekly_successes} / {data.progress.weekly_target}회</p>
			</div>
		</section>
		<section class="surface history" aria-label="맞춤 미션">
			<h2>맞춤 미션</h2>
			{#each data.missions?.current ?? [] as mission (mission.metric_id)}
				<div class="mission-row">
					<strong>{mission.title}</strong>
					{#if mission.state === 'completed'}<span>완료</span>{:else}
						<Button variant="outline" size="sm" onclick={() => { const exercise = data?.catalog.find((item) => item.id === mission.metric_id); if (exercise) selectExercise(exercise); }}>연습하기</Button>
					{/if}
				</div>
			{:else}<p class="muted">최근 보고서의 추천 훈련에서 맞춤 미션이 생성돼요.</p>{/each}
			{#if data.missions?.history.length}
				<details><summary>이전 미션</summary>
					{#each data.missions.history as mission (`${mission.session_id}:${mission.metric_id}`)}
						<p>{mission.title} · {mission.state === 'completed' ? '완료' : '기간 종료'}</p>
					{/each}
				</details>
			{/if}
		</section>
		{/if}
		<PracticeIA {data} {active} initialRunId={page.url.searchParams.get('run') ?? ''} onviewchange={(view) => (iaView = view)} onselect={(exercise, id, stage, restart = false) => { selected = exercise; activeId = ''; runId = id; runStage = stage; restartFailed = restart; }} />
		{#if selected && (iaView === 'home' || iaView === 'session')}{#key `${selected.id}:${runId}:${runStage}:${restartFailed}`}<PracticeRecorder
					exercise={selected}
					{runId}
					stage={runStage}
					{restartFailed}
					attempt={active?.metric_id === selected.id ? active : null}
					oncreated={created}
					onclose={() => {
						selected = null;
						activeId = '';
						runId = '';
						runStage = '';
					}}
				/>{/key}{/if}
		{#if iaView === 'home'}
		<section id="practice-history" class="surface history">
			<h2>{tr($siteLocale, '나의 훈련 기록')}</h2>
			{#if pending}<p role="status">
					{tr($siteLocale, '녹음을 분석하고 있어요. 완료되면 진도가 갱신됩니다.')}
				</p>{/if}{#each data.attempts as attempt (attempt.attempt_id)}<details>
					<summary
						><span>{tr($siteLocale, (data.catalog.find((e) => e.id === attempt.metric_id)?.title) ?? '')}</span><span
							>{new Date(attempt.created_at).toLocaleDateString($siteLocale === 'en' ? 'en-US' : 'ko-KR')}</span
						><strong
							>{attempt.state === 'completed'
								? `${attempt.score}${$siteLocale === 'en' ? ' pts' : '점'}`
								: attempt.state === 'failed'
									? tr($siteLocale, '분석 실패')
									: tr($siteLocale, '분석 중')}</strong
						></summary
					>{#if attempt.state === 'completed'}<p>{attempt.feedback?.feedback}</p>
						<blockquote>{attempt.feedback?.evidence}</blockquote>
						<p class="muted">{attempt.transcript}</p>{:else if attempt.error}<p class="error">
							{tr($siteLocale, attempt.error ?? '')}
						</p>{/if}
				</details>{:else}<p class="muted">{tr($siteLocale, '첫 훈련을 완료하면 나의 변화가 여기에 기록돼요.')}</p>{/each}
		</section>{/if}{/if}
</main>

<style>
	.practice-workspace { container: practice / inline-size; }
	.carousel-heading { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
	.practice-heading { margin-bottom: 30px; }
	.practice-heading h1 {
		margin: 0;
		font: 700 var(--odi-font-42, clamp(30px, 2.4vw, 42px))/1.3 'Noto Sans KR', Pretendard, sans-serif;
		letter-spacing: -0.01em;
		color: #030812;
	}
	.practice-heading p {
		margin-top: 8px;
		font: 500 var(--odi-font-20, clamp(16px, 1.4vw, 20px))/1.45 'Noto Sans KR', Pretendard, sans-serif;
		letter-spacing: -.01em;
		color: #616678;
	}
	.practice-overview {
		display: grid;
		grid-template-columns: minmax(0, 1031fr) minmax(0, 514fr);
		gap: 16px;
		margin-bottom: 32px;
	}
	.surface.practice-recommendations,
	.surface.my-progress {
		min-width: 0;
		min-height: 266px;
		padding: 22px 19px 24px;
		border: 0;
		border-radius: 16px;
		background: #050632;
		color: #fff;
		box-shadow: 0 0 8px rgb(0 0 0 / 15%);
	}
	.practice-overview h2 { margin: 0 0 17px; font: 700 var(--odi-font-24, 24px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; display: flex; align-items: center; gap: 16px; }
	.recommendation-badge {
		display: inline-flex;
		flex-shrink: 0;
		align-items: center;
		justify-content: center;
		gap: 2px;
		width: 50px;
		height: 26px;
		color: #0033ff;
		font: 700 var(--odi-font-14, 14px)/1.2 Pretendard, sans-serif;
		letter-spacing: -.01em;
		border-radius: 999px;
		border: 1px solid #0033ff;
		background: #fff;
	}
	.recommendation-badge img { width: 18px; height: 18px; }
	.practice-recommendations { position: relative; overflow: hidden; }
	.practice-recommendation-grid {
		display: grid;
		grid-auto-flow: column;
		grid-auto-columns: min(460px, calc((100% - 16px) / 2));
		gap: 16px;
		overflow-x: auto;
		scrollbar-width: thin;
		width: calc(100% + 19px);
		padding-inline-end: 19px;
	}
	.practice-recommendations::after {
		content: '';
		position: absolute;
		inset: 0 0 0 auto;
		width: min(122px, 15%);
		background: linear-gradient(to left, #01033e, rgb(1 3 62 / 0%));
		pointer-events: none;
	}
	.practice-recommendations.recommendation-at-end::after {
		opacity: 0;
	}
	.practice-recommendation {
		display: grid;
		grid-template-columns: 48px minmax(0, 1fr);
		align-content: start;
		min-height: 174px;
		gap: 22px;
		padding: 14px 16px 16px;
		background: rgb(255 255 255 / 20%);
		border-radius: 8px;
	}
	.practice-recommendation > div { min-width: 0; overflow-wrap: anywhere; }
	.practice-recommendation img { width: 48px; height: 48px; }
	.practice-recommendation h3 { margin: 0; font: 700 var(--odi-font-22, 22px)/1.35 Pretendard, sans-serif; color: white; letter-spacing: -.01em; }
	.practice-recommendation p {
		margin: 4px 0 0;
		font: 500 var(--odi-font-18, 18px)/1.35 Pretendard, sans-serif;
		color: #caced9;
		letter-spacing: -.01em;
		min-height: 48px;
		max-width: 260px;
		display: -webkit-box;
		-webkit-box-orient: vertical;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		overflow: hidden;
	}
	.recommendation-action { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; margin-top: 26px; }
	.recommendation-category, .recommendation-difficulty { display: inline-grid; place-items: center; min-height: 35px; font: 500 var(--odi-font-16, 16px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; padding: 7px 12px; border-radius: 999px; background: #fff; color: #0033ff; }
	.recommendation-category { min-width: 105px; }
	.recommendation-category.green { color: #9fe300; }
	.recommendation-category.violet { color: #4522c4; }
	.recommendation-difficulty { min-width: 113px; }
	.recommendation-difficulty { color: #616678; }
	.recommendation-action :global(.button) { margin-inline-start: auto; width: 100px; min-height: 35px; padding: 5px 14px; border-color: #0033ff; background: rgb(255 255 255 / 80%); }
	.recommendation-action :global(.text-button) { font: 500 var(--odi-font-18, 18px)/1.2 '42dot Sans', Pretendard, sans-serif; letter-spacing: -.01em; }
	.surface.my-progress { padding-bottom: 21.5px; }
	.my-progress h2 { font: 700 var(--odi-font-22, 22px)/1.2 Pretendard, sans-serif; color: #fafaf8; gap: 12px; margin-bottom: 24px; }
	.progress-history-link { display: grid; place-items: center; margin-inline-start: auto; margin-inline-end: -2px; min-width: 24px; min-height: 26px; border-radius: 5px; }
	.progress-history-link:focus-visible { outline: 2px solid #fff; outline-offset: 2px; }
	.progress-history-link img { width: 10px; height: 17px; }
	.practice-week {
		display: grid;
		grid-template-columns: repeat(7, minmax(0, 1fr));
		padding: 0;
		gap: 0;
		list-style: none;
		margin: 0 auto 30px;
		max-width: 420px;
	}
	.practice-week li {
		display: grid;
		place-items: center;
		gap: 8px;
		color: #caced9;
		font: 500 var(--odi-font-16, 16px)/1.2 Pretendard, sans-serif;
		letter-spacing: -.01em;
	}
	.practice-week i {
		display: grid;
		place-items: center;
		width: min(39.6px, 7vw);
		aspect-ratio: 1;
		border-radius: 50%;
		background: #caced9;
		font-size: var(--odi-font-20, 20px);
		font-style: normal;
	}
	.practice-week li.trained i {
		color: white;
		background: var(--primary);
		font-weight: 700;
	}
	.practice-week i img { width: 21.6px; height: 21.6px; }
	.practice-week-totals {
		display: grid;
		grid-template-columns: 40% 40% 20%;
		gap: 0;
		border-top: 1.5px solid rgb(202 206 217 / 60%);
		padding: 23px 10px 0;
	}
	.my-progress strong {
		font: 700 var(--odi-font-20, 20px)/1.2 Pretendard, sans-serif;
		color: #fafaf8;
		letter-spacing: -.01em;
	}
	.my-progress small {
		display: block;
		font: 500 var(--odi-font-16, 16px)/1.2 Pretendard, sans-serif;
		color: #caced9;
		margin-bottom: 8px;
	}
	.my-progress .week-heading { font: 500 var(--odi-font-18, 18px)/1.2 Pretendard, sans-serif; color: #b0c9ff; margin: 0; white-space: nowrap; }
	.surface.practice-goal {
		position: sticky;
		bottom: 38px;
		z-index: 1;
		display: grid;
		grid-template-columns: minmax(230px, 1fr) minmax(0, 2fr);
		gap: 16px;
		align-items: center;
		min-height: 147px;
		padding: 16px 28px;
		margin: 8px 0 22px;
		border: 1px solid transparent;
		border-radius: 8px;
		box-shadow: 0 0 40px rgb(0 0 0 / 20%);
	}
	.goal-title { display: flex; gap: 26px; align-items: center; }
	.goal-title h2 { margin: 0 0 8px; color: #030812; font: 700 var(--odi-font-26, clamp(18px, 1.5vw, 26px))/1.2 Pretendard, sans-serif; letter-spacing: -.01em; }
	.goal-title p { margin: 0; color: var(--primary); font: 500 var(--odi-font-22, clamp(16px, 1.4vw, 22px))/1.2 Pretendard, sans-serif; letter-spacing: -.01em; }
	.goal-icon { display: grid; place-items: center; width: 80px; height: 80px; flex: 0 0 auto; border-radius: 50%; color: #03f; background: rgb(0 51 255 / 5%); font-size: var(--odi-font-44, 44px); }
	.goal-icon span { width: 48px; height: 48px; mask-position: center; mask-size: contain; mask-repeat: no-repeat; background: #0033ff; }
	.goal-progress { display: grid; grid-template-columns: minmax(0, 1fr) auto; align-items: center; gap: 1px 31px; }
	.goal-progress p { grid-column: 1 / -1; color: #616678; font: 500 var(--odi-font-22, clamp(16px, 1.4vw, 22px))/1.4 Pretendard, sans-serif; letter-spacing: -.01em; }
	.goal-progress strong { font: 700 var(--odi-font-22, 22px)/1.4 Pretendard, sans-serif; color: #030812; letter-spacing: -.01em; }
	@media (min-width: 1500px) {
		.surface.practice-goal { grid-template-columns: minmax(0, 489px) minmax(0, 1fr); gap: 19px; padding-right: 65px; }
		.goal-title { gap: 46px; }
		.goal-progress { grid-template-columns: minmax(0, 1fr) 76px; }
	}
	.exercise-section {
		margin: 32px 0 0;
	}
	.exercise-section + .exercise-section { margin-top: 47px; }
	.exercise-section h2 { color: #030812; font: 700 var(--odi-font-26, 26px)/1.2 'Noto Sans KR', Pretendard, sans-serif; letter-spacing: -.01em; }
	.exercise-grid {
		display: grid;
		grid-auto-flow: column;
		grid-auto-columns: min(364px, calc((100% - 48px) / 4));
		gap: 16px;
		overflow-x: auto;
		scrollbar-width: thin;
		mask-image: linear-gradient(to right, #000 calc(100% - 45px), transparent 100%);
	}
	.exercise-grid :global(.practice-card) { min-height: 174px; }
	.mission-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		flex-wrap: wrap;
		gap: 12px;
		padding: 14px 0;
		border-bottom: 1px solid #e0e4ec;
	}
	.mission-row strong { flex: 1 1 12rem; min-width: 0; overflow-wrap: anywhere; }
	.history summary {
		display: flex;
		gap: 20px;
		justify-content: space-between;
		cursor: pointer;
		padding: 18px 0;
	}
	.history details {
		border-bottom: 1px solid #e0e4ec;
	}
	.history summary span:first-child {
		flex: 1;
	}
	.history summary strong {
		color: #03f;
	}
	.history p,
	.history blockquote {
		font-size: var(--odi-font-14, 14px);
	}
	.exercise-section:has(:global(.carousel-controls[data-at-end='true'])) .exercise-grid { mask-image: none; }
	@media (min-width: 901px) {
		.practice-workspace { padding-top: clamp(22px, 3.33dvh, 36px); }
	}
	@container practice (1000px <= width <= 1300px) {
		.practice-heading { margin-bottom: 20px; }
		.practice-heading h1 { font-size: var(--odi-font-42, clamp(28px, 3.1cqw, 37px)); }
		.practice-heading p { margin-top: 6px; font-size: var(--odi-font-20, 16px); }
		.practice-overview { gap: 12px; margin-bottom: 22px; }
		.surface.practice-recommendations,
		.surface.my-progress { min-height: 190px; padding: 14px; border-radius: 12px; }
		.carousel-heading { margin-bottom: 10px; }
		.carousel-heading h2 { min-width: 0; margin-bottom: 0; }
		.practice-overview h2 { font-size: var(--odi-font-24, 18px); gap: 8px; }
		.recommendation-badge { width: 40px; height: 22px; font-size: var(--odi-font-14, 11px); }
		.recommendation-badge img { width: 14px; height: 14px; }
		.practice-recommendation-grid {
			grid-auto-columns: calc((100% - 10px) / 2);
			gap: 10px;
			width: 100%;
			padding-inline-end: 0;
			overflow-anchor: none;
		}
		.practice-recommendations::after { display: none; }
		.practice-recommendation {
			grid-template-columns: 34px minmax(0, 1fr);
			min-height: 125px;
			gap: 12px;
			padding: 10px 12px;
		}
		.practice-recommendation img { width: 34px; height: 34px; }
		.practice-recommendation h3 { font-size: var(--odi-font-22, 16px); }
		.practice-recommendation p { min-height: 36px; font-size: var(--odi-font-18, 14px); }
		.recommendation-action { gap: 5px; margin-top: 12px; }
		.recommendation-category, .recommendation-difficulty {
			min-width: 0;
			min-height: 26px;
			padding: 4px 7px;
			font-size: var(--odi-font-16, 12px);
		}
		.recommendation-action :global(.button) { width: auto; min-height: 32px; padding: 4px 7px; }
		.recommendation-action :global(.text-button) { font-size: var(--odi-font-18, 14px); }
		.my-progress h2 { font-size: var(--odi-font-22, 17px); gap: 6px; margin-bottom: 16px; }
		.my-progress .week-heading { font-size: var(--odi-font-18, 13px); }
		.progress-history-link { min-height: 24px; }
		.progress-history-link img { width: 8px; height: 13px; }
		.practice-week { margin-bottom: 18px; }
		.practice-week li { gap: 6px; font-size: var(--odi-font-16, 12px); }
		.practice-week i { width: min(28px, 100%); }
		.practice-week i img { width: 15px; height: 15px; }
		.practice-week-totals {
			grid-template-columns: minmax(0, 1.15fr) minmax(0, 1.25fr) minmax(0, .6fr);
			gap: 4px;
			padding: 14px 4px 0;
		}
		.my-progress strong { font-size: var(--odi-font-20, 15px); overflow-wrap: anywhere; }
		.my-progress small { font-size: var(--odi-font-16, 12px); margin-bottom: 5px; }
		.exercise-section { margin: 22px 0 0; }
		.exercise-section + .exercise-section { margin-top: 28px; }
		.exercise-section h2 { font-size: var(--odi-font-26, 19px); }
		.exercise-grid {
			grid-auto-columns: calc((100% - 33px) / 4);
			gap: 11px;
			mask-image: none;
			scroll-snap-type: x proximity;
			scroll-padding-inline: 2px;
		}
		.exercise-grid :global(.practice-card) { min-height: 124px; scroll-snap-align: start; }
		.surface.practice-goal {
			position: static;
			min-height: 98px;
			grid-template-columns: minmax(0, 1fr) minmax(0, 2fr);
			margin: 8px 0 18px;
			padding: 12px 18px;
		}
		.goal-title { gap: 16px; }
		.goal-title h2 { margin-bottom: 6px; font-size: var(--odi-font-26, 19px); }
		.goal-title p { font-size: var(--odi-font-22, 15px); }
		.goal-icon { width: 56px; height: 56px; }
		.goal-icon span { width: 32px; height: 32px; }
		.goal-progress { grid-template-columns: minmax(0, 1fr) auto; gap: 1px 16px; }
		.goal-progress p { font-size: var(--odi-font-22, 14px); }
		.goal-progress strong { font-size: var(--odi-font-22, 16px); }
	}
	@container practice (1300px < width <= 1504px) {
		.practice-recommendations::after { display: none; }
		.exercise-grid { mask-image: none; }
	}
	@container practice (width < 1000px) {
		.practice-overview { grid-template-columns: minmax(0, 1fr); }
		.carousel-heading { margin-bottom: 12px; }
		.carousel-heading h2 { margin-bottom: 0; }
		.practice-recommendation-grid { width: 100%; padding-inline-end: 0; grid-auto-columns: min(100%, 460px); }
		.practice-recommendations::after { display: none; }
		.practice-recommendation { gap: 14px; }
		.recommendation-action { margin-top: 14px; }
		.exercise-grid { mask-image: none; grid-auto-columns: min(100%, 364px); }
		.practice-recommendation-grid { overflow-anchor: none; }
		.exercise-grid { scroll-snap-type: x proximity; scroll-padding-inline: 2px; }
		.exercise-grid :global(.practice-card) { scroll-snap-align: start; }
		.surface.practice-goal { position: static; }
	}
	@container practice (700px <= width < 1000px) {
		.practice-recommendation-grid { grid-auto-columns: calc((100% - 16px) / 2); }
		.exercise-grid { grid-auto-columns: clamp(280px, calc((100% - 32px) / 3), 364px); }
	}
	@container practice (max-width: 750px) {
		.practice-overview {
			grid-template-columns: 1fr;
		}
		.surface.practice-goal { position: static; }
	}
	@media (max-height: 800px) {
		.surface.practice-goal { position: static; }
	}
	@container practice (max-width: 690px) {
		.surface.practice-goal { grid-template-columns: 1fr; margin-left: 0; padding: 16px; }
		.goal-icon { width: 54px; height: 54px; font-size: var(--odi-font-44, 34px); }
		.goal-icon span { width: 30px; height: 30px; }
		.exercise-section { margin-left: 0; }
		.exercise-grid { mask-image: none; }
		.history summary {
			flex-wrap: wrap;
			font-size: var(--odi-font-16, 13px);
		}
	}
	@container practice (max-width: 480px) {
		.practice-overview h2 { font-size: var(--odi-font-24, 20px); gap: 8px; word-break: keep-all; }
		.practice-recommendation {
			grid-template-columns: 36px minmax(0, 1fr);
			gap: 12px;
			padding: 12px;
		}
		.practice-recommendation img { width: 36px; height: 36px; }
		.practice-recommendation h3 { font-size: var(--odi-font-22, 20px); word-break: keep-all; overflow-wrap: anywhere; }
		.practice-recommendation p {
			display: block;
			min-height: 0;
			font-size: var(--odi-font-18, 16px);
			overflow: visible;
			-webkit-line-clamp: unset;
			line-clamp: unset;
		}
		.practice-recommendations::after { width: 18px; }
		.recommendation-action { margin-top: 16px; }
		.my-progress .week-heading { font-size: var(--odi-font-18, 16px); }
		.practice-week-totals { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; padding-inline: 0; }
		.my-progress strong { font-size: var(--odi-font-20, 18px); }
		.my-progress small { font-size: var(--odi-font-16, 14px); }
	}
</style>
