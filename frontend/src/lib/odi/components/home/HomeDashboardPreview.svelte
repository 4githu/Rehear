<script lang="ts">
	import { locale, copy } from '$lib/odi/i18n';
	import { leaderboard, wand_stars, mode_heat, goal } from '$lib/odi/icons';
	import RecentPractice from './RecentPractice.svelte';
	import HomeLevelCard from './HomeLevelCard.svelte';
	import GrowthCard from './GrowthCard.svelte';
	import TrainingRecommendations from './TrainingRecommendations.svelte';
	import AnimatedProgress from '../common/AnimatedProgress.svelte';

	const exampleSessions = [
		{ id: 'roadmap', title: '제품 로드맵 발표 및 Q&A', date: '2026-07-16T14:00:00+09:00', audience: 6, type: '발표', place: '세미나실', seconds: 810, score: 84 },
		{ id: 'quarter', title: '분기 실적 리뷰 발표', date: '2026-07-09T18:00:00+09:00', audience: 10, type: '발표', place: '강의실', seconds: 600, score: 78 },
		{ id: 'pitch', title: '신제품 아이디어 피칭', date: '2026-06-26T14:00:00+09:00', audience: 6, type: '발표', place: '학회 발표장', seconds: 540, score: 75 }
	];
	const exampleChartCoordinates = [
		[484, 500.57, 484.19], [484, 500.57, 484.19], [476.9, 516.56, 467.81],
		[469.2, 500.57, 484.19], [476.9, 516.56, 499.99], [484, 517.16, 467.81],
		[484, 517.16, 467.81], [469.2, 500.57, 451.43], [452.62, 500.57, 467.81],
		[469.2, 485.77, 469.57], [484, 500.57, 467.81], [484, 483.99, 451.43], [469.2, 485.77, 451.43]
	];
	const exampleScore = (coordinate: number) => Math.round((588 - coordinate) / 153 * 10000) / 100;
	const points = exampleChartCoordinates.map(([engagement, credibility, clarity], index) => ({
		id: String(index),
		date: new Date(Date.UTC(2026, 5, 8 + Math.round(index * 4 / 3), 3)).toISOString(),
		evc: { engagement: exampleScore(engagement), credibility: exampleScore(credibility), clarity: exampleScore(clarity) }
	})).reverse();
	const stats = [
		{ label: '나의 평균 점수', value: '81점', detail: '지난 2주간 평균', icon: leaderboard, color: '#eff9d5' },
		{ label: '나의 강점 스킬', value: '시선 분배', detail: '우수(상위 11%)', icon: wand_stars, color: '#ebe8ff' },
		{ label: '연속 연습', value: '5일', detail: '연속 기록 갱신 중!', icon: mode_heat, color: '#fff2c0' }
	];
	const localizedSessions = $derived(exampleSessions.map(row => ({ ...row, title: copy($locale, row.title) })));
</script>

<section class="guest-preview" aria-label={$locale === 'en' ? 'Example dashboard' : '예시 대시보드'}>
	<dl class="example-stats">
		<div>
			<HomeLevelCard preview />
		</div>
		{#each stats as stat (stat.label)}
			<div>
				<span class="stat-icon" style:background={stat.color}><img src={stat.icon} alt="" /></span>
				<div>
					<dt>{copy($locale, stat.label)}</dt>
					<dd class="stat-value">{copy($locale, stat.value)}</dd>
					<dd>{copy($locale, stat.detail)}</dd>
				</div>
			</div>
		{/each}
	</dl>
	<div class="example-dashboard">
		<RecentPractice rows={localizedSessions} preview />
		<GrowthCard rows={points} sample />
		<aside class="example-insight surface">
			<h2>{copy($locale, '오늘의 인사이트')}</h2>
			<div class="advice">
				<p>{copy($locale, '설득은 말하는 사람의 신뢰에서 시작된다.')}</p>
				<p>— Aristotle</p>
				<p>{copy($locale, '좋은 발표는 청중이 믿고 따라올 수 있는 흐름을 만드는 것입니다.')}</p>
			</div>
			<div class="goal">
				<h3>{copy($locale, '이번 주 목표')}</h3>
				<div class="goal-content">
					<p><img src={goal} alt="" />{copy($locale, '연속 5회 평균 점수 85점 달성')}</p>
					<AnimatedProgress max={5} value={1} label={$locale === 'en' ? 'Example weekly goal progress' : '예시 주간 목표 진행률'} height="22px" radius="8px" />
					<p>{copy($locale, '현재 86점 · 남은 세션 4회')}</p>
				</div>
			</div>
		</aside>
	</div>
	<TrainingRecommendations ids={['filler_words', 'speech_rate', 'structure_flow']} sample />
</section>

<style>
	.guest-preview { margin-bottom: 72px; }
	.example-stats {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 18px;
		margin-bottom: 26px;
	}
	.example-stats > div {
		min-height: 136px;
		display: flex;
		align-items: center;
		gap: 28px;
		padding: 18px 19px;
		border: 1px solid #caced9;
		border-radius: 8px;
	}
	.example-stats > div > div { flex: 1; min-width: 0; }
	.example-stats dt { color: #050632; font-size: var(--odi-font-18, 18px); }
	.example-stats dd { color: #5f6578; font-size: var(--odi-font-18, 18px); }
	.example-stats dd.stat-value { color: #030812; font-size: var(--odi-font-24, 24px); font-weight: 700; margin: 3px 0; }
	.stat-icon { display: grid; place-items: center; width: 48px; height: 48px; border-radius: 8px; flex-shrink: 0; }
	.stat-icon img { width: 29px; height: 29px; object-fit: contain; }
	.example-dashboard {
		display: grid;
		grid-template-columns: minmax(0, 538fr) minmax(0, 685fr) minmax(0, 297fr);
		gap: 20px;
		margin-bottom: 22px;
	}
	.example-dashboard :global(.surface) {
		border: 0;
		border-radius: 16px;
		box-shadow: 0 0 12px rgb(0 0 0 / 13%);
	}
	.example-dashboard .example-insight { min-height: 486px; display: flex; flex-direction: column; padding: 22px 18px; }
	.example-insight h2 { font: 700 var(--odi-font-20, 20px)/1.2 Pretendard, sans-serif; letter-spacing: -0.01em; margin: 0 0 48px; }
	.advice p { color: var(--primary); font-size: var(--odi-font-18, 18px); font-weight: 500; line-height: 1.4; letter-spacing: -0.01em; }
	.advice p:first-child { max-width: 198px; font-size: var(--odi-font-24, 24px); font-weight: 700; }
	.advice p:nth-child(2) { margin-top: 4px; }
	.advice p:last-child { color: #616678; margin-top: 16px; }
	.goal { margin-top: auto; padding-top: 24px; }
	.goal h3 { font: 700 var(--odi-font-18, 18px)/1.2 Pretendard, sans-serif; letter-spacing: -0.01em; }
	.goal-content { border: 1px solid #caced9; border-radius: 8px; margin-top: 8px; margin-inline: -5px; padding: 14px; min-height: 118px; }
	.goal-content p { display: flex; align-items: center; gap: 8px; }
	.goal-content p:first-child { font: 500 var(--odi-font-16, 16px)/1.2 Pretendard, sans-serif; color: #050632; letter-spacing: -0.01em; }
	.goal-content img { width: 24px; flex-shrink: 0; }
	.goal-content p:last-child { color: #616678; font-size: var(--odi-font-14, 14px); font-weight: 500; line-height: 1.4; letter-spacing: -0.01em; }
	.guest-preview :global(.animated-progress) { margin: 6px 0; }
	.goal-content :global(.animated-progress) { margin-top: 12px; }
	@container home (width < 1000px) {
		.example-dashboard { grid-template-columns: repeat(2, minmax(0, 1fr)); }
		.example-insight { grid-column: 1 / -1; min-height: auto; }
	}
	@container home (width < 1000px) {
		.example-stats { grid-template-columns: repeat(2, minmax(0, 1fr)); }
	}
	@container home (max-width: 800px) {
		.example-dashboard { grid-template-columns: minmax(0, 1fr); }
	}
	@container home (max-width: 550px) {
		.example-stats { grid-template-columns: 1fr; }
		.example-stats > div { min-height: 108px; gap: 18px; }
	}

	@container home (1000px <= width <= 1300px) {
		.example-stats { gap: 12px; margin-bottom: 18px; }
		.example-stats > div { min-height: 98px; padding: 11px 12px; gap: 12px; min-width: 0; }
		.example-stats dt { font-size: var(--odi-font-18, 15px); }
		.example-stats dd { font-size: var(--odi-font-18, 14px); }
		.example-stats dd.stat-value { font-size: var(--odi-font-24, 20px); margin: 4px 0; }
		.stat-icon { width: 36px; height: 36px; }
		.stat-icon img { width: 24px; height: 24px; }
		.example-dashboard { gap: 14px; margin-bottom: 16px; }
		.example-dashboard .example-insight { min-height: 0; padding: 15px 13px; }
		.example-insight h2 { font-size: var(--odi-font-20, 17px); margin-bottom: 22px; }
		.advice p { font-size: var(--odi-font-18, 14px); }
		.advice p:first-child { font-size: var(--odi-font-24, 19px); }
		.goal h3 { font-size: var(--odi-font-18, 15px); }
		.goal-content { padding: 8px; }
		.goal-content p:first-child { font-size: var(--odi-font-16, 12px); }
		.goal-content p:last-child { font-size: var(--odi-font-14, 12px); }
	}
</style>
