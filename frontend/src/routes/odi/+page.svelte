<script lang="ts">
	import { locale, copy } from '$lib/odi/i18n';
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { odiuser, session, template, type OdiSession } from '$lib/odi/stores';
	import { API_BASE } from '$lib/config/api';
	import HomeHero from '$lib/odi/components/home/HomeHero.svelte';
	import HomeDashboardPreview from '$lib/odi/components/home/HomeDashboardPreview.svelte';
	import RecentPractice from '$lib/odi/components/home/RecentPractice.svelte';
	import GrowthCard from '$lib/odi/components/home/GrowthCard.svelte';
	import TrainingRecommendations from '$lib/odi/components/home/TrainingRecommendations.svelte';
	import DashboardActivity from '$lib/odi/components/home/DashboardActivity.svelte';
	import WeeklyGoalEditor from '$lib/odi/components/home/WeeklyGoalEditor.svelte';
	import Button from '$lib/odi/components/common/Button.svelte';
	import AnimatedProgress from '$lib/odi/components/common/AnimatedProgress.svelte';
	import { calendar_month, notifications, leaderboard, wand_stars, mode_heat, goal } from '$lib/odi/icons';
	import type { ReportFeedback } from '$lib/odi/components/report/reportTypes';
	import {
		completedSummaries,
		recommendations,
		summarizeHistory,
		summarizeWeek,
		type SessionSummary
	} from '$lib/odi/domain/sessionSummary';
	import setup from '$lib/odi/assets/home-202609/step-setup.png';
	import present from '$lib/odi/assets/home-202609/step-present.png';
	import report from '$lib/odi/assets/home-202609/step-report.png';
	let sessions = $state<OdiSession[]>([]),
		loading = $state(false),
		error = $state(''),
		busy = $state(false);
	let appleError = $state('');
	let activityMode = $state<'schedule' | 'notifications' | null>(null);
	let editingGoal = $state(false);
	const rows = $derived(completedSummaries(sessions));
	const twoWeeks = $derived.by(() => {
		const now = Date.now();
		return rows.filter((row) => Date.parse(row.date) >= now - 14 * 86_400_000 && Date.parse(row.date) <= now);
	});
	const average = $derived(summarizeHistory(twoWeeks).average);
	const streak = $derived.by(() => {
		const dateKey = new Intl.DateTimeFormat('en-CA', { dateStyle: 'short', timeZone: 'Asia/Seoul' });
		const now = Date.now();
		const dayMs = 86_400_000;
		const dates = new Set(sessions.flatMap((session) => {
			const date = Date.parse(session.ended_at ?? session.created_at);
			return session.state === 'completed' && Number.isFinite(date) && date <= now ? [dateKey.format(date)] : [];
		}));
		const today = dates.has(dateKey.format(now)) ? now : now - dayMs;
		let days = 0;
		while (dates.has(dateKey.format(today - days * dayMs))) days++;
		return days;
	});
	const strength = $derived.by(() => {
		const scores = rows[0]?.evc;
		if (!scores) return null;
		return [
			{ name: '몰입도', score: scores.engagement },
			{ name: '신뢰도', score: scores.credibility },
			{ name: '명확도', score: scores.clarity }
		].filter(({ score }) => score !== null).sort((a, b) => (b.score ?? 0) - (a.score ?? 0))[0];
	});
	const trainings = $derived(recommendations(rows[0]?.session));
	const recommendedTrainings = $derived((rows[0]?.session.feedback as ReportFeedback | undefined)?.recommended_trainings ?? []);
	const name = $derived($odiuser?.config?.profile?.nickname || ($locale === 'en' ? 'Re:hear' : '리히어'));
	const profile = $derived($odiuser?.config?.profile);
	const experience = $derived($odiuser?.experience ?? profile);
	const level = $derived(profile?.level || '새싹 보이스');
	const hasLevelProgress = $derived(Number(experience?.next_level_exp) > 0 && experience?.current_exp != null && experience.current_exp !== '' && Number.isFinite(Number(experience.current_exp)));
	const goalProgress = $derived($odiuser?.config?.current_goal);
	const goalSessions = $derived(Number(goalProgress?.practice_frequency));
	const hasGoalSessions = $derived(Number.isFinite(goalSessions) && goalSessions > 0);
	const weeklyProgress = $derived(summarizeWeek(sessions));
	const goalRemaining = $derived(hasGoalSessions ? Math.max(0, goalSessions - weeklyProgress.count) : null);
	const insight = $derived($odiuser?.config?.today_insight);
	const insightLines = $derived.by(() => {
		const title = String(insight?.title || rows[0]?.summary || '');
		const author = title.match(/\n(—[^\n]+)$/)?.[1];
		return { quote: author ? title.slice(0, -(author.length + 1)) : title, author };
	});
	const dashboardConfig = $derived($odiuser?.config?.dashboard);
	const recordedSkill = $derived(Number(dashboardConfig?.best_skill_score) > 0 ? dashboardConfig?.best_skill : null);
	const hour = new Date().getHours();
	const greeting = hour < 12 ? '좋은 아침이에요' : hour < 18 ? '좋은 오후예요' : '좋은 저녁이에요';
	onMount(() => {
		if (odiuser.get()?.user_id) void odiuser.refresh();
		appleError = new URL(location.href).searchParams.get('apple_error') ?? '';
		let generation = 0,
			lastId: string | undefined;
		const unsubscribe = odiuser.subscribe((user) => {
			const id = user?.user_id;
			if (id === lastId) return;
			lastId = id;
			activityMode = null;
			editingGoal = false;
			const n = ++generation;
			sessions = [];
			loading = Boolean(id);
			error = '';
			if (id)
				void session
					.listAllSessions()
					.then((r) => {
						if (n === generation) sessions = r;
					})
					.catch((e) => {
						if (n === generation) error = e.message;
					})
					.finally(() => {
						if (n === generation) loading = false;
					});
		});
		return () => {
			generation++;
			unsubscribe();
		};
	});

	function start() {
		template.setDefault('presentation');
		void goto('/session/presentation');
	}
	async function repeat(row: SessionSummary) {
		if (busy) return;
		busy = true;
		error = '';
		try {
			if (row.templateId) {
				const res = await fetch(`${API_BASE}/odi/db/templates/${row.templateId}`, {
					credentials: 'include'
				});
				if (!res.ok)
					throw new Error('원본 환경을 불러오지 못했습니다. 템플릿 목록에서 확인해 주세요.');
				const saved = (await res.json()).template;
				template.loadSaved(saved.template);
				template.set({
					...row.session.template,
					id: row.templateId,
					version: saved.version
				} as any);
			} else {
				template.set({ ...row.session.template, id: undefined } as any);
			}
			await goto(`/session/${row.session.template.type ?? 'presentation'}/confirm`);
		} catch (e) {
			error = e instanceof Error ? e.message : '환경 불러오기 실패';
		} finally {
			busy = false;
		}
	}
	const steps = $derived([
		{
			title: copy($locale, "세션 설정"),
			description: copy($locale, "발표 주제와 자료를 업로드하고 연습 환경을 설정해요."),
			image: setup
		},
		{
			title: copy($locale, "AI 청중과 발표"),
			description: copy($locale, "다양한 상황의 AI 청중 앞에서 실전처럼 발표를 진행해요."),
			image: present
		},
		{
			title: copy($locale, "결과 확인"),
			description: copy($locale, "발표가 끝나면 상세한 피드백으로 다음 목표를 정해요."),
			image: report
		}
	]);
</script>

<svelte:head><title>Home | Re:hear</title></svelte:head>
<main class="odi-workspace rehear-home">
	{#if appleError}
		<p class="error" role="alert">{appleError === 'account_link_required'
			? ($locale === 'en' ? 'Sign in to your existing account and link Apple in account settings.' : '기존 계정으로 로그인한 후 계정 설정에서 Apple을 연결해 주세요.')
			: ($locale === 'en' ? 'Apple sign-in could not be completed.' : 'Apple 로그인을 완료하지 못했어요.')}</p>
	{/if}
	<header class="dashboard-header">
		<div>
			{#if $odiuser?.user_id}
				<h1>{$locale === 'en' ? `Hello, ${name} ✋` : `${greeting}, ${name}님 ✋`}</h1>
				<p class="muted">{copy($locale, "꾸준한 연습이 자신감을 만듭니다. 오늘도 한 걸음 더 성장해요!")}</p>
			{:else}
				<h1>{$locale === 'en' ? 'You’re not signed in yet' : '아직 로그인하지 않은 상태예요'}</h1>
				<p class="muted">{$locale === 'en' ? 'Sign in or sign up to use all of Re:hear.' : '회원가입 또는 로그인을 하면 Re:hear의 모든 기능을 이용할 수 있어요!'}</p>
			{/if}
		</div>
		<div class="dashboard-tools">
			<div class="actions">
				<Button width="212px" variant="outline" leadingIcon={calendar_month} iconSize={20} disabled={!$odiuser?.user_id} onclick={() => (activityMode = 'schedule')}>{$locale === 'en' ? 'My schedule' : '나의 일정'}</Button>
				<Button width="212px" variant="outline" leadingIcon={notifications} disabled={!$odiuser?.user_id} onclick={() => (activityMode = 'notifications')}>{$locale === 'en' ? 'Notifications' : '알림'}</Button>
			</div>
		</div>
	</header>
	{#if activityMode}<DashboardActivity mode={activityMode} onClose={() => (activityMode = null)} />{/if}
	{#if editingGoal}<WeeklyGoalEditor current={hasGoalSessions ? goalSessions : null} onClose={() => (editingGoal = false)} />{/if}
	{#if error}<p role="alert" class="error">{error}</p>{/if}{#if loading}<p class="state">
			{copy($locale, "연습 기록을 불러오는 중…")}
		</p>{:else if error && !rows.length}<p class="state">
			{copy($locale, "기록을 불러오지 못했습니다. 잠시 후 페이지를 새로고침해 주세요.")}
		</p>{:else if rows.length}
			<dl class="dashboard-stats">
				<div class="surface">
					<img class="level-icon" src={profile?.profile_image || '/rehear/seedling-profile.webp'} alt="" />
					<div class="level-copy" data-api-gap={!hasLevelProgress ? 'home-xp-progress' : undefined}>
						<dt>{$locale === 'en' ? 'Level' : '호칭'}</dt>
						<dd>{copy($locale, level)} {#if $odiuser?.experience}Lv. {$odiuser.experience.level}{/if}</dd>
						{#if hasLevelProgress}
							<AnimatedProgress max={Number(experience.next_level_exp)} value={Number(experience.current_exp)} label={$locale === 'en' ? 'Level progress' : '레벨 진행률'} height="22px" radius="8px" />
							<span>{$locale === 'en' ? 'Points to next level' : '다음 레벨업까지'} {Math.max(0, experience.next_level_exp - experience.current_exp)}</span>
						{:else}
							<span class="level-unavailable">{$locale === 'en' ? 'XP progress unavailable' : 'XP 진행률 미제공'}</span>
						{/if}
					</div>
				</div>
				<div class="surface">
					<span class="stat-icon score-icon"><img src={leaderboard} alt="" /></span>
					<div><dt>{copy($locale, '나의 평균 점수')}</dt><dd>{average === null ? '—' : average + ($locale === 'ko' ? '점' : '')}</dd><span>{$locale === 'en' ? 'Last two weeks' : '지난 2주간 평균'}</span></div>
				</div>
				<div class="surface">
					<span class="stat-icon skill-icon"><img src={wand_stars} alt="" /></span>
					<div><dt>{$locale === 'en' ? 'Strongest skill' : '나의 강점 스킬'}</dt><dd>{recordedSkill ? copy($locale, String(recordedSkill)) : strength ? copy($locale, strength.name) : '—'}</dd>
						<span>{recordedSkill && Number(dashboardConfig?.best_skill_percentile) > 0
							? ($locale === 'en' ? `Top ${dashboardConfig.best_skill_percentile}%` : `우수(상위 ${dashboardConfig.best_skill_percentile}%)`)
							: $locale === 'en' ? 'Latest session' : '최근 세션 기준'}</span></div>
				</div>
				<div class="surface">
					<span class="stat-icon streak-icon"><img src={mode_heat} alt="" /></span>
					<div><dt>{$locale === 'en' ? 'Practice streak' : '연속 연습'}</dt><dd>{$locale === 'en' ? `${streak} days` : `${streak}일`}</dd><span>{streak > 0 ? copy($locale, '연속 기록 갱신 중!') : $locale === 'en' ? 'Completed VR sessions' : '완료한 VR 세션 기준'}</span></div>
				</div>
			</dl>
			<div class="dashboard">
				<RecentPractice {rows} onrepeat={() => repeat(rows[0])} {busy} />
				<GrowthCard rows={twoWeeks} />
				<aside class="surface dashboard-insight">
					<h2>{$locale === 'en' ? 'Today’s insight' : '오늘의 인사이트'}</h2>
					<div class="insight-copy">
						<p class="quote">{insightLines.quote}</p>
						{#if insightLines.author}<p class="author">{insightLines.author}</p>{/if}
						{#if insight?.description}<p class="insight-description">{insight.description}</p>{/if}
					</div>
					<div class="weekly-goal">
						<h3>{$locale === 'en' ? 'This week’s goal' : '이번 주 목표'}</h3>
						{#if goalProgress?.title}
							<div class="goal-summary">
								<strong><img src={goal} alt="" />{goalProgress.title}</strong>
								{#if goalRemaining !== null}
									<AnimatedProgress
										max={goalSessions}
										value={Math.max(0, goalSessions - goalRemaining)}
										label={$locale === 'en' ? 'Weekly practice sessions completed' : '주간 목표 세션 진행률'}
										height="22px"
										radius="8px"
									/>
								{:else}
									<p>{$locale === 'en' ? 'Weekly session target unavailable' : '주간 목표 횟수 미제공'}</p>
								{/if}
								{#if hasGoalSessions || weeklyProgress.average !== null}
									<p>
										{$locale === 'en' ? 'Current score' : '현재'} {weeklyProgress.average ?? '—'}{$locale === 'ko' && weeklyProgress.average !== null ? '점' : ''}
										{#if goalRemaining !== null}
											· {$locale === 'en' ? 'Sessions remaining' : '남은 세션'} {goalRemaining}{$locale === 'ko' ? '회' : ''}
										{/if}
									</p>
								{/if}
							</div>
						{:else}
							<div class="goal-summary"><p>{$locale === 'en' ? 'A weekly practice goal has not been set yet.' : '아직 설정된 주간 훈련 목표가 없어요.'}</p></div>
						{/if}
						<Button variant="outline" size="sm" onclick={() => (editingGoal = true)}>{$locale === 'en' ? 'Edit weekly goal' : '주간 목표 수정'}</Button>
					</div>
				</aside>
			</div>
			<TrainingRecommendations ids={trainings} recommended={recommendedTrainings} />
		{:else}
			{#if !$odiuser?.user_id}<HomeDashboardPreview />{/if}
			{#if $odiuser?.user_id}
				{#if $odiuser.experience}
					<section class="surface level-copy">
						<h2>{copy($locale, level)} Lv. {$odiuser.experience.level}</h2>
						<AnimatedProgress max={$odiuser.experience.next_level_exp} value={$odiuser.experience.current_exp} label={$locale === 'en' ? 'Level progress' : '레벨 진행률'} height="22px" radius="8px" />
						<span>{$locale === 'en' ? 'Points to next level' : '다음 레벨업까지'} {$odiuser.experience.next_level_exp - $odiuser.experience.current_exp}</span>
					</section>
				{/if}
				<section class="surface">
					<h2>{$locale === 'en' ? 'This week’s goal' : '이번 주 목표'}</h2>
					<p>{hasGoalSessions ? ($locale === 'en' ? `${weeklyProgress.count} / ${goalSessions} completed` : `${weeklyProgress.count} / ${goalSessions}회 완료`) : ($locale === 'en' ? 'No weekly practice goal set.' : '아직 설정된 주간 훈련 목표가 없어요.')}</p>
					<Button variant="outline" size="sm" onclick={() => (editingGoal = true)}>{$locale === 'en' ? 'Edit weekly goal' : '주간 목표 수정'}</Button>
				</section>
			{/if}
			<HomeHero first onstart={start} />
			<section>
				<h2>{copy($locale, "어떻게 진행되나요?")}</h2>
				<p class="muted">{copy($locale, "간단한 3단계로, 누구나 쉽게 시작할 수 있어요.")}</p>
				<div class="onboarding">
					{#each steps as step, i (i)}<article class="surface">
							<span class="chip">0{i + 1}</span>
							<h3>{step.title}</h3>
							<p>{step.description}</p>
							<img src={step.image} alt={step.title} />
						</article>{/each}
				</div>
				<div class="promise">
					<strong>{copy($locale, "Re:hear와 함께하면, 이런 점이 달라져요.")}</strong>
					<p>{copy($locale, "실전과 유사한 연습 환경 · AI 기반 피드백 · 나에게 맞는 훈련 추천")}</p>
				</div>
			</section>
		{/if}
</main>

<style>
	header p {
		margin: 0;
	}
	.dashboard-header {
		display: flex;
		align-items: flex-start;
		justify-content: space-between;
		flex-wrap: wrap;
		gap: 16px;
		margin-bottom: 15px;
	}
	.dashboard-header h1 {
		font-family: 'Noto Sans KR', var(--font-family);
		color: #030812;
		line-height: 1.3;
		letter-spacing: -0.01em;
		margin: 0 0 8px;
	}
	.dashboard-header p {
		font: 500 clamp(16px, 1.2vw, 20px) / 1.45 'Noto Sans KR', var(--font-family);
		letter-spacing: -0.01em;
	}
	.dashboard-tools .actions { gap: 12px; }
	.dashboard-tools :global(button:disabled) {
		justify-content: space-between;
		padding-inline: 16px;
		color: #616678;
		background: #fff;
		border: 1px solid #caced9;
		outline: none;
		opacity: 1;
	}
	.dashboard-tools :global(button .text-button) { font: 500 18px/1.2 Pretendard, sans-serif; letter-spacing: -0.01em; }
	.dashboard-stats {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 18px;
		margin: 0 0 26px;
	}
	.dashboard-stats .surface {
		min-height: 136px;
		border: 1px solid #caced9;
		border-radius: 8px;
		padding: 18px 19px;
		display: flex;
		align-items: center;
		gap: 28px;
	}
	.stat-icon { display: grid; place-items: center; width: 48px; height: 48px; flex-shrink: 0; border-radius: 8px; }
	.stat-icon img { width: 29px; height: 29px; object-fit: contain; }
	.score-icon { background: #eff9d5; }
	.skill-icon { background: #ebe8ff; }
	.streak-icon { background: #fff2c0; }
	.level-icon { width: 72px; height: 72px; flex-shrink: 0; border-radius: 50%; object-fit: cover; }
	.dashboard-stats dt { font-size: 18px; color: #050632; line-height: 1.3; }
	.level-copy { width: 100%; }
	:global(.rehear-home .animated-progress) { margin: 4px 0 5px; }
	.dashboard-stats dd {
		margin: 5px 0;
		color: var(--brand-black);
		font-size: 24px;
		font-weight: 700;
		overflow-wrap: anywhere;
	}
	.level-copy dt, .level-copy dd { display: inline; font-size: 18px; font-weight: 400; }
	.level-copy dd { color: var(--primary); }
	.level-copy .level-unavailable { display: block; margin-top: 6px; }
	.dashboard-stats span {
		color: var(--text-secondary);
		font-size: 18px;
	}
	.dashboard {
		display: grid;
		grid-template-columns: minmax(0, 538fr) minmax(0, 685fr) minmax(0, 297fr);
		gap: 20px;
		margin-bottom: 22px;
	}
	.dashboard :global(.surface) {
		border: 0;
		border-radius: 16px;
		box-shadow: 0 0 12px rgb(0 0 0 / 13%);
	}
	.dashboard-insight {
		overflow-wrap: anywhere;
		display: flex;
		flex-direction: column;
		min-height: 486px;
		padding: 22px 18px;
	}
	.dashboard aside.dashboard-insight { padding: 22px 18px; }
	.dashboard-insight h2 { font: 700 20px/1.2 Pretendard, sans-serif; letter-spacing: -0.01em; margin: 0 0 48px; }
	.insight-copy p { font-size: 18px; color: #616678; font-weight: 500; line-height: 1.4; letter-spacing: -0.01em; }
	.insight-copy .quote { color: var(--primary); max-width: 198px; font-size: 24px; font-weight: 700; white-space: pre-line; }
	.insight-copy .author { color: var(--primary); margin-top: 4px; }
	.insight-copy .insight-description { margin-top: 16px; }
	.weekly-goal { margin-top: auto; padding-top: 24px; }
	.weekly-goal h3 { font: 700 18px/1.2 Pretendard, sans-serif; letter-spacing: -0.01em; }
	.goal-summary {
		border: 1px solid #caced9;
		border-radius: 8px;
		margin-top: 8px;
		margin-inline: -5px;
		padding: 14px;
		min-height: 118px;
	}
	.goal-summary strong { display: flex; align-items: center; gap: 8px; font: 500 16px/1.2 Pretendard, sans-serif; color: #050632; letter-spacing: -0.01em; }
	.goal-summary img { width: 24px; flex-shrink: 0; }
	.goal-summary :global(.animated-progress) { margin-top: 12px; }
	.goal-summary p { color: #616678; font: 500 14px/1.4 Pretendard, sans-serif; letter-spacing: -0.01em; margin-top: 7px; }
	@media (min-width: 1451px) {
		.dashboard-stats { margin-inline: 1px -1px; }
		.dashboard { margin-inline: 1px -3px; }
	}
	.onboarding {
		display: grid;
		grid-template-columns: repeat(3, 1fr);
		gap: 20px;
	}
	.onboarding h3 {
		margin-top: 14px;
	}
	.onboarding p {
		font-size: 15px;
		color: #616678;
	}
	.onboarding img {
		width: 100%;
		height: 150px;
		object-fit: cover;
		border-radius: 8px;
	}
	.promise {
		padding: 22px 30px;
		background: #e6ebff;
		margin-top: 20px;
		border-radius: 10px;
	}
	.promise p {
		font-size: 14px;
	}
	@media (max-width: 1450px) {
		.dashboard {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.dashboard-insight {
			grid-column: 1 / -1;
			min-height: auto;
		}
		.dashboard-insight h2 { margin-bottom: 24px; }
		.insight-copy .quote { max-width: none; }
	}
	@media (max-width: 1300px) {
		.dashboard-stats {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
	}
	@media (max-width: 1080px) {
		.dashboard {
			grid-template-columns: minmax(0, 1fr);
		}
	}
	@media (max-width: 700px) {
		.onboarding {
			grid-template-columns: 1fr;
		}
	}
	@media (max-width: 550px) {
		.dashboard-stats { grid-template-columns: minmax(0, 1fr); }
		.dashboard-stats .surface { min-height: 108px; }
	}
	@media (max-width: 430px) {
		.dashboard-header h1 { font-size: 24px; word-break: keep-all; overflow-wrap: anywhere; }
		.dashboard-header p { word-break: keep-all; overflow-wrap: anywhere; }
		.dashboard-tools { width: 100%; }
		.dashboard-tools .actions { display: grid; grid-template-columns: minmax(0, 1fr); }
		.dashboard-tools :global(button) { width: 100% !important; }
		.dashboard-stats .surface {
			padding: 14px;
			gap: 18px;
		}
	}
</style>
