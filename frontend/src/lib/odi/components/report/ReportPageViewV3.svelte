<script lang="ts">
	import { englishFeedback } from './englishFeedback';
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import { locale, copy, duration } from "$lib/odi/i18n";
	import { goto } from '$app/navigation';
	import { API_BASE } from '$lib/config/api';
	import { availableTrainingIds, recommendations, trainingNames } from '$lib/odi/domain/sessionSummary';
	import ReportMetricCard from './ReportMetricCard.svelte';
	import { feedbackTone, indexReportEvidence, qaScore, qaMetricAverage, qaAssessmentStatus, qaAssessmentReason, questionEvidenceIds, localizeMetricText, displayReportWarnings, qaCompletionMessage } from './reportViewModel';
	import AudienceReactionCard from './AudienceReactionCard.svelte';
	import DetailAnalysisCard from './DetailAnalysisCard.svelte';
	import ReportEvidenceDisclosure from './ReportEvidenceDisclosure.svelte';
	import ScoreOverviewCard from './ScoreOverviewCard.svelte';
	import ReportScoreRing from './ReportScoreRing.svelte';
	import TimelineFeedbackCard from './TimelineFeedbackCard.svelte';
	import trainingSpeech from '$lib/odi/icons/report-v3/training-speech.svg';
	import trainingGaze from '$lib/odi/icons/report-v3/training-gaze.webp';
	import feedbackImprovement from '$lib/odi/icons/report-v3/feedback-improvement.svg';
	import qaAiLogo from '$lib/odi/icons/report-v3/qa-ai-logo.webp';
	import {
		reportBookmark,
		reportClarity,
		reportCoach,
		reportCredibility,
		reportEngagement,
		reportThumbUp,
		reportTraining,
		figmaArrowForward,
		Exclude,
		sms,
		sentiment_satisfied,
		figmaChevronDown,
		figmaReportCalendar,
		figmaReportDownload,
		figmaReportGroup,
		figmaReportSchedule
	} from '$lib/odi/icons';
	import { formatDateTime, formatKoreanDuration, formatSeconds, scoreGrade } from './reportUtils';
	import type { ReportFeedback, ReportQaQuestion, ReportSession } from './reportTypes';

	type TabId = 'summary' | 'timeline' | 'details' | 'qa' | 'training';
	type MetricKey = 'engagement' | 'clarity' | 'credibility';

	let {
		session,
		showTimelineVideo = true,
		onOpenPrevious,
		onDownload,
		onStartTraining,
		onRetryEvaluation, retryingEvaluation = false, retryEvaluationError = ''
	}: {
		session: ReportSession;
		showTimelineVideo?: boolean;
		onOpenPrevious?: () => void;
		onDownload?: () => void;
		onStartTraining?: () => void;
		onRetryEvaluation?: () => void;
		retryingEvaluation?: boolean;
		retryEvaluationError?: string;
	} = $props();

	let activeTab = $state<TabId>('summary');
	let timelineFilter = $state<'all' | 'E' | 'V' | 'C'>('all');
	let selectedTimelineTime = $state<number | null>(null);
	let selectedQuestionIndex = $state(0);
	let showOtherTrainings = $state(false);
	let tabPanel: HTMLElement;
	const reportId = $props.id();

	const source = $derived((session.feedback ?? {}) as ReportFeedback);
	let originalFor = $state<string | null>(null);
	const showOriginal = $derived(originalFor === session.session_id);
	const feedback = $derived($locale === 'en' && !showOriginal ? englishFeedback(source) : source);
	const hasKorean = $derived($locale === 'en' && /[가-힣]/.test(JSON.stringify([
		source.ai_insight, source.score_card?.descriptions, source.detail_analysis, source.qa_feedback,
		source.timeline, source.audience_analysis?.events, source.evidence?.map(e => e.evaluation_summary)
	])));
	const template = $derived(session.template ?? {});
	const environment = $derived(template.environment ?? {});
	const files = $derived(template.files ?? {});
	const title = $derived(String(environment.title ?? environment.company_name ?? tr($siteLocale, '세션 리포트')));
	const audienceCount = $derived(
		template.audience?.audience_count ?? environment.interviewer_count ?? '-'
	);
	const qaSeconds = $derived(feedback.duration?.qa_seconds);
	const actualSeconds = $derived(feedback.duration?.actual_seconds);
	const totalSeconds = $derived(
		actualSeconds == null || qaSeconds == null ? null : Math.max(actualSeconds + qaSeconds, ...((feedback.qa_feedback?.questions ?? []).map(q => q.answer_end_sec ?? 0)))
	);
	const unmeasured = $derived(copy($locale, '미측정'));
	const overall = $derived(feedback.score?.overall_score);
	const percentile = $derived(feedback.score?.presenter_percentile ?? (feedback.score?.presenter_percentile_reason ? null : feedback.score?.percentile));
	const previousDelta = $derived(
		session.comparison?.previous_session?.score_delta ?? feedback.score?.previous_session_delta
	);
	const scores = $derived(feedback.score_card?.scores ?? {});
	const descriptions = $derived(feedback.score_card?.descriptions ?? {});
	const warnings = $derived(feedback.generation?.warnings ?? []);
	const timeline = $derived(feedback.timeline ?? []);
	const qaFeedback = $derived(feedback.qa_feedback);
	const qaCompletionNotice = $derived(qaCompletionMessage(feedback, $locale));
	const qaQuestions: ReportQaQuestion[] = $derived(
		qaFeedback?.questions ?? feedback.qa_history ?? []
	);
	const selectedQuestion = $derived(qaQuestions[selectedQuestionIndex] ?? qaQuestions[0]);
	const questionIndex = $derived(selectedQuestion?.question_index ?? selectedQuestionIndex);
	const questionKey = $derived(selectedQuestion?.question_id ? `id:${selectedQuestion.question_id}` : `index:${questionIndex}`);
	let bookmarkKeys = $state<string[]>([]);
	let audioQuestionIndices = $state<number[]>([]);
	let exerciseCatalog = $state<{ id: string; available: boolean }[]>([]);
	let bookmarkAvailable = $state(false);
	let bookmarkBusy = $state(false);
	let practiceBusy = $state(false);
	let questionActionError = $state('');
	const bookmarked = $derived(bookmarkKeys.includes(questionKey));
	const canPracticeExact = $derived(session.state === 'completed' && feedback.version !== 'fixed-demo-v1' && Boolean(selectedQuestion?.question));
	$effect(() => {
		if (session.state !== 'completed') return;
		const controller = new AbortController();
		void fetch(`${API_BASE}/odi/coaching/practice`, { credentials: 'include', signal: controller.signal })
			.then(async (response) => { if (response.ok && !controller.signal.aborted) exerciseCatalog = (await response.json()).catalog ?? []; })
			.catch(() => undefined);
		return () => controller.abort();
	});
	$effect(() => {
		const id = session.session_id;
		const hasQuestions = qaQuestions.length > 0;
		bookmarkKeys = [];
		audioQuestionIndices = [];
		bookmarkAvailable = false;
		if (!hasQuestions || session.state !== 'completed') return;
		const controller = new AbortController();
		void fetch(`${API_BASE}/odi/db/sessions/${encodeURIComponent(id)}/qa-bookmarks`, { credentials: 'include', signal: controller.signal })
			.then(async (response) => {
				if (!response.ok || controller.signal.aborted) return;
				bookmarkKeys = (await response.json()).question_keys ?? [];
				bookmarkAvailable = true;
			})
			.catch(() => undefined);
		void fetch(`${API_BASE}/odi/db/sessions/${encodeURIComponent(id)}/qa-audio`, { credentials: 'include', signal: controller.signal })
			.then(async (response) => {
				if (!response.ok || controller.signal.aborted) return;
				audioQuestionIndices = (await response.json()).question_indices ?? [];
			}).catch(() => undefined);
		return () => controller.abort();
	});
	async function toggleQuestionBookmark() {
		if (!bookmarkAvailable || bookmarkBusy) return;
		const id = session.session_id;
		const index = questionIndex;
		bookmarkBusy = true;
		questionActionError = '';
		try {
			const response = await fetch(`${API_BASE}/odi/db/sessions/${encodeURIComponent(id)}/qa-bookmarks/${index}`, {
				method: bookmarked ? 'DELETE' : 'PUT', credentials: 'include'
			});
			if (!response.ok) throw new Error('Unable to save the question');
			const result = await response.json();
			if (session.session_id === id) {
				bookmarkKeys = result.bookmarked ? [...new Set([...bookmarkKeys, result.question_key])] : bookmarkKeys.filter((key) => key !== result.question_key);
			}
		} catch {
			questionActionError = $locale === 'en' ? 'Unable to update the bookmark.' : '질문 즐겨찾기를 저장하지 못했어요.';
		} finally {
			bookmarkBusy = false;
		}
	}
	async function practiceThisQuestion() {
		if (practiceBusy || !canPracticeExact) return;
		practiceBusy = true;
		questionActionError = '';
		try {
			const response = await fetch(`${API_BASE}/odi/coaching/practice/runs`, {
				method: 'POST', credentials: 'include', headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify({ metric_id: 'qa_answer_structure', source_session_id: session.session_id, source_question_index: questionIndex })
			});
			if (!response.ok) throw new Error('Unable to start question practice');
			const run = await response.json();
			await goto(`/practice?run=${encodeURIComponent(run.run_id)}`);
		} catch {
			questionActionError = $locale === 'en' ? 'Unable to start practice.' : '질문 연습을 시작하지 못했어요.';
		} finally {
			practiceBusy = false;
		}
	}
	const evaluation = $derived(feedback.evaluation);
	const selectedAssessment = $derived(qaAssessmentStatus(selectedQuestion));
	const assessedCount = $derived(evaluation?.evaluated_questions ?? qaQuestions.filter(q => qaAssessmentStatus(q) === 'evaluated').length);
	const answerStart = $derived(selectedQuestion?.answer_start_sec ?? selectedQuestion?.time_sec);
	const questionStart = $derived(selectedQuestion?.question_start_sec);
	const questionEnd = $derived(selectedQuestion?.question_end_sec);
	const estimatedAnswerTime = $derived(selectedQuestion?.answer_start_sec == null && selectedQuestion?.time_sec != null);
	const selectedEvidenceIds = $derived(questionEvidenceIds(selectedQuestion));
	const answerDuration = $derived(selectedQuestion?.answer_duration_sec);
	const answerEnd = $derived(
		selectedQuestion?.answer_end_sec ??
			(answerStart == null || answerDuration == null ? null : answerStart + answerDuration)
	);
	const averageAnswerSeconds = $derived(qaFeedback?.average_answer_seconds);
	const answerSpeedScore = $derived(qaFeedback?.answer_speed_score);
	const averageAnswerTime = $derived(
		averageAnswerSeconds == null
			? unmeasured
			: `${averageAnswerSeconds}${$locale === 'en' ? ' s' : '초'}`
	);
	const visibleTimelineSeries = $derived(
		timelineFilter === 'all' ? (['E', 'V', 'C'] as const) : [timelineFilter]
	);
	const evidenceById = $derived(indexReportEvidence(feedback));

	const fileNames = $derived(
		[
			files.slide?.original_name,
			files.script?.original_name ?? (files.script_content ? ($locale === 'en' ? 'Presentation script.txt' : '발표 스크립트.txt') : null),
			files.paper?.original_name
		].filter(Boolean) as string[]
	);

	const tabs: { id: TabId; label: string }[] = $derived([
		{ id: 'summary', label: copy($locale, "요약") },
		{ id: 'timeline', label: copy($locale, "발표 타임라인 분석") },
		{ id: 'details', label: copy($locale, "세부 요소 분석") },
		{ id: 'qa', label: copy($locale, "Q&A 피드백") },
		{ id: 'training', label: copy($locale, "맞춤 훈련") }
	]);

	const metrics: {
		key: MetricKey;
		icon: string;
		meaning: string;
	}[] = [
		{
			key: 'engagement',
			icon: reportEngagement,
			meaning: '청중이 발표 흐름에 관심을 유지하도록 이끈 정도예요.'
		},
		{
			key: 'credibility',
			icon: reportCredibility,
			meaning: '주장에 근거가 있고 발표 태도가 믿음을 주었는지 봐요.'
		},
		{
			key: 'clarity',
			icon: reportClarity,
			meaning: '핵심 메시지와 설명 순서를 쉽게 이해할 수 있었는지 봐요.'
		}
	];

	const keyFeedback = $derived.by(() => {
		const items = [
			...(feedback.ai_insight?.strengths ?? []).map((item) => ({ ...item, type: 'positive' })),
			...(feedback.ai_insight?.improvements ?? []).map((item) => ({ ...item, type: 'warning' }))
		];
		items.push(
			...timeline.slice(0, Math.max(0, 3 - items.length)).map((item) => ({
				type: 'highlight',
				title: item.title,
				description: item.description,
				action: '',
				evidence_ids:
					item.evidence_ids ?? (item.source_step == null ? [] : [`segment-${item.source_step}`])
			}))
		);

		if (items.length < 3 && feedback.ai_insight?.title) {
			items.push({
				type: 'positive',
				title: feedback.ai_insight.title,
				description: feedback.ai_insight.description ?? '',
				action: '',
				evidence_ids: []
			});
		}

		return items.map(item => ({...item, title: metricText(item.title), description: metricText(item.description), action: metricText(item.action)}));
	});

	const trainings = $derived.by(() => {
		const declared = (feedback.recommended_trainings ?? []).flatMap((item) => {
			if (!item.id) return [];
			const id = item.id.replace(/^training-/, '');
			const available = id === 'gaze' || (exerciseCatalog.find(exercise => exercise.id === id)?.available ?? availableTrainingIds.includes(id));
			const type = id === 'gaze' ? 'VR 훈련' : available ? '웹 음성 훈련' : item.type ?? 'VR 훈련';
			return [{
				id,
				title: item.title ?? trainingNames[id] ?? id,
				description: item.description ?? '',
				durationMinutes: available && item.type !== type ? undefined : item.duration_minutes,
				type,
				available,
				priority: Boolean(item.priority)
			}];
		}).sort((first, second) => Number(second.priority) - Number(first.priority));
		if (declared.length) return declared.filter((training, index) => declared.findIndex((item) => item.id === training.id) === index);
		return recommendations(session).map((id) => ({
			id, title: trainingNames[id], description: '짧은 음성 연습으로 한 가지 역량에 집중해 보세요.',
			durationMinutes: undefined, type: '웹 음성 훈련', available: true, priority: false
		}));
	});
	const trainingIds = $derived([...new Set([...trainings.filter((training) => training.available).map((training) => training.id), ...recommendations(session)])]);
	const qaMetrics = $derived([
		{ label: copy($locale, '질문 이해'), value: qaMetricAverage(qaQuestions, 'understanding') },
		{ label: copy($locale, '답변 명확성'), value: qaMetricAverage(qaQuestions, 'clarity') },
		{ label: copy($locale, '근거 활용'), value: qaMetricAverage(qaQuestions, 'evidence') },
		{ label: $locale === 'en' ? 'Answer speed score' : '답변 속도 평가', value: answerSpeedScore }
	]);

	function changeTab(tab: TabId, focusPanel = true) {
		activeTab = tab;
		if (focusPanel) window.requestAnimationFrame(() => tabPanel?.focus({ preventScroll: true }));
	}

	function onTabKey(event: KeyboardEvent, index: number) {
		let next: number;
		switch (event.key) {
			case 'ArrowLeft': next = (index + tabs.length - 1) % tabs.length; break;
			case 'ArrowRight': next = (index + 1) % tabs.length; break;
			case 'Home': next = 0; break;
			case 'End': next = tabs.length - 1; break;
			default: return;
		}
		event.preventDefault();
		changeTab(tabs[next].id, false);
		document.getElementById(`${reportId}-${tabs[next].id}`)?.focus();
	}

	function metricText(text: string) { return localizeMetricText(text, label => copy($locale, label)); }
	function assessmentLabel(question: ReportQaQuestion) {
		const status = qaAssessmentStatus(question);
		return copy($locale, status === 'unassessable' ? '평가 불가' : status === 'failed' ? '미평가' : '평가 완료');
	}
	function durationLabel(seconds: number | null | undefined) {
		if (seconds == null) return unmeasured;
		return $locale === 'ko' ? formatKoreanDuration(seconds) : duration($locale, seconds);
	}
</script>

<div class="report-v3" data-report-version="v3" data-active-tab={activeTab}>
	<button type="button" class="back-link clickable" onclick={onOpenPrevious}>
		{tr($siteLocale, "세션 목록으로 돌아가기")}
	</button>

	<header class="hero">
		<div class="hero-copy">
			<p>{copy($locale, "이번 세션 결과")}</p>
			<h1>{title}</h1>
			{#if hasKorean}
				<button type="button" class="text-action" aria-pressed={showOriginal}
					onclick={() => originalFor = showOriginal ? null : session.session_id}>
					{showOriginal ? 'Show English summary' : 'View original feedback'}
				</button>
			{/if}

			<div class="meta-row">
				<span
					><img src={figmaReportCalendar} alt="" />{formatDateTime(
						session.started_at ?? session.created_at, $locale
					)}</span
				>
				<span><img src={figmaReportGroup} alt="" />{audienceCount}{$locale === "en" ? " people" : "인"}</span>
				<span>
					<img src={figmaReportSchedule} alt="" />
					{$locale === 'en' ? 'Presentation ' : '발표 '}{durationLabel(actualSeconds)} ·
					Q&A {durationLabel(qaSeconds)} ·
					{$locale === 'en' ? 'Total ' : '총 '}{durationLabel(totalSeconds)}
				</span>
			</div>

			{#if fileNames.length > 0}
				<div class="file-row">
					<img src={figmaReportDownload} alt="" /><strong>{copy($locale, "첨부 자료")}</strong>
					{#each fileNames as fileName, index (index)}
						<span>{fileName}</span>{#if index < fileNames.length - 1}<i>·</i>{/if}
					{/each}
				</div>
			{/if}
		</div>

		<div class="hero-score" aria-label={copy($locale, "총점")}>
			<div><strong>{Number.isFinite(overall) ? overall : '--'}</strong><span>/100</span></div>
			{#if percentile !== null && percentile !== undefined}
				<em>{$locale === 'en' ? 'Top ' : '상위 '}{percentile}%</em>
			{:else if feedback.score?.presenter_percentile_reason === 'insufficient_comparison_data'}
				<p data-api-gap="report-presenter-percentile">{copy($locale, '비교 표본 부족')}</p>
			{/if}
			{#if previousDelta !== null && previousDelta !== undefined}
				<p>{tr($siteLocale, "지난 세션 대비")} <b>{previousDelta > 0 ? '+' : ''}{previousDelta}{$locale === "en" ? " pts" : "점"}</b></p>
			{/if}
		</div>
	</header>


	{#if evaluation && evaluation.status !== 'complete' || retryingEvaluation || retryEvaluationError}
		<section class="evaluation-notice" aria-live="polite" data-assessment-status={retryingEvaluation ? 'retrying' : evaluation?.status}>
			<div>
				<strong>{copy($locale, retryingEvaluation || evaluation?.status === 'retrying' ? 'AI 평가를 다시 진행하고 있습니다.' : evaluation?.status === 'unrecoverable' ? '일부 평가를 복구할 수 없습니다.' : '일부 AI 평가가 완료되지 않았습니다.')}</strong>
				<p>{$locale === 'en' ? `${assessedCount} of ${qaQuestions.length} questions assessed` : `${qaQuestions.length}개 중 ${assessedCount}개 문항 평가 완료`}{#if evaluation?.unassessable_questions} · {copy($locale, '평가 불가')} {evaluation.unassessable_questions}{/if}</p>
				{#if evaluation?.narrative_status === 'failed'}<p>{copy($locale, '발표 AI 서술 미완료')}</p>{:else if evaluation?.narrative_status === 'unrecoverable'}<p>{copy($locale, '발표 AI 서술 복구 불가')}</p>{/if}
				{#if retryEvaluationError}<p class="evaluation-error" role="alert">{retryEvaluationError}</p>{/if}
			</div>
			{#if evaluation?.retryable && session.report_retry_pin && onRetryEvaluation}
				<button type="button" class="evaluation-retry clickable" disabled={retryingEvaluation || evaluation.status === 'retrying'} onclick={onRetryEvaluation}>{copy($locale, retryingEvaluation || evaluation.status === 'retrying' ? '재평가 중' : '누락 평가 다시 시도')}</button>
			{/if}
		</section>
	{/if}

	<div class="report-tabs" role="tablist" aria-label={copy($locale, "결과 리포트 항목")}>
		{#each tabs as tab, index (tab.id)}
			<button
				type="button"
				class:active={activeTab === tab.id}
				id={`${reportId}-${tab.id}`}
				aria-controls={`${reportId}-panel`}
				aria-selected={activeTab === tab.id}
				tabindex={activeTab === tab.id ? 0 : -1}
				role="tab"
				onkeydown={(event) => onTabKey(event, index)}
				onclick={() => changeTab(tab.id, false)}>{tab.label}</button
			>
		{/each}
	</div>

	<div class="v3-tab-panel" bind:this={tabPanel} id={`${reportId}-panel`} role="tabpanel" tabindex="0" aria-labelledby={`${reportId}-${activeTab}`}>
		{#if activeTab === 'summary'}
			<div class="tab-heading compact">
				<h2>{copy($locale, "세션 점수")}</h2>
			</div>

			<div class="score-layout">
				<div class="score-overview">
					<ScoreOverviewCard {feedback} comparison={session.comparison} variant="v3" />
				</div>

				<div class="metric-cards">
					{#each metrics as metric, rowIndex1 (rowIndex1)}
						<ReportMetricCard
							{metric}
							score={scores[metric.key]}
							description={descriptions[metric.key]}
						/>
					{/each}
				</div>
			</div>

			<div class="insight-strip">
				<strong>{$locale === 'en' ? 'Overall feedback' : '한 줄 총평'}</strong>
				<span
					>{metricText(feedback.ai_insight?.description ??
						feedback.ai_insight?.title ?? tr($siteLocale, "발표의 핵심 결과를 분석했어요."))}</span
				>
			</div>

			{#if feedback.ai_insight?.title || keyFeedback.length > 0}
				<section class="summary-section">
					<div class="section-title">
						<h2>{copy($locale, "핵심 피드백")}</h2>
					</div>
					<div class="feedback-grid">
						{#each keyFeedback as item, rowIndex2 (rowIndex2)}
							<article class={`feedback-card ${item.type === 'highlight' ? 'highlight' : feedbackTone(item.type)}`}>
								<div class="feedback-kind">
									<i class={item.type === 'positive' ? 'positive' : item.type === 'highlight' ? 'highlight' : 'improvement'}>
										<img src={item.type === 'positive' ? reportThumbUp : item.type === 'highlight' ? reportTraining : feedbackImprovement} alt="" />
									</i>
									<span>{item.type === 'positive' ? ($locale === 'en' ? 'Top strength' : '가장 잘한 점') : item.type === 'highlight' ? ($locale === 'en' ? 'Highlight' : '핵심 하이라이트') : ($locale === 'en' ? 'Top improvement' : '가장 개선해야 할 점')}</span>
								</div>
								<h3>{item.title}</h3>
								<p>{item.description}</p>
								{#if item.action || item.evidence_ids?.length}
									<div class="feedback-extra">
										{#if item.action}
											<details class="feedback-action"><summary>{copy($locale, "다음 행동")}</summary><p>{item.action}</p></details>
										{/if}
										<ReportEvidenceDisclosure evidenceIds={item.evidence_ids} {evidenceById} />
									</div>
								{/if}
							</article>
						{/each}
					</div>
				</section>
			{/if}

			<section class="summary-section summary-timeline">
				<div class="timeline-titlebar">
					<div class="section-title"><h2>{copy($locale, "발표 타임라인")}</h2></div>
					{@render timelineFilters()}
				</div>
				<div class="timeline-summary">{metricText(feedback.ai_insight?.description ?? tr($siteLocale, '발표 흐름과 청중 반응이 달라진 지점을 함께 살펴보세요.'))}</div>
				<div class="surface-card timeline-chart timeline-detail-chart"><AudienceReactionCard {feedback} variant="timeline" visibleSeries={[...visibleTimelineSeries]} showHeader={false} selectedTime={selectedTimelineTime} /></div>
				<TimelineFeedbackCard
					{feedback}
					sessionId={session.session_id}
					showMedia={showTimelineVideo}
					maxItems={4}
					onSelectedTime={(time) => (selectedTimelineTime = time)}
					variant="figma"
				/>
			</section>

			{#if qaCompletionNotice && qaQuestions.length === 0}
				<section class="summary-section summary-qa-section">
					<div class="section-title"><h2>{copy($locale, "Q&A 피드백")}</h2></div>
					<p class="qa-completion-notice" role="status">{qaCompletionNotice}</p>
				</section>
			{/if}
			{#if qaQuestions.length > 0}
				<section class="summary-section summary-qa-section">
					<div class="section-title with-action">
						<h2>{copy($locale, "Q&A 피드백")}</h2>
						<button type="button" class="text-action" onclick={() => changeTab('qa')}
							>{copy($locale, "자세히 보기")} <span class="inline-arrow"><img src={figmaArrowForward} alt="" /></span
							></button
						>
					</div>
					{#if qaCompletionNotice}<p class="qa-completion-notice" role="status">{qaCompletionNotice}</p>{/if}
					<article class="summary-qa-card">
						<ReportScoreRing score={qaFeedback?.score} grade={qaFeedback?.score != null ? scoreGrade(qaFeedback.score) : undefined} variant="qa" />
						<div class="qa-summary-copy">
							<h3>{qaFeedback?.summary ?? tr($siteLocale, "질문과 답변 기록이 연결되었습니다.")}</h3>
							{@render qaSummaryFacts()}
						</div>
						<dl class="summary-qa-metrics">
							{#each qaMetrics as metric, index (metric.label)}
								<div data-api-gap={index === 3 && metric.value == null ? 'report-qa-answer-speed-score' : undefined}>
									<dt>{metric.label}</dt><dd>{metric.value ?? unmeasured}{#if metric.value != null}<small>/100</small>{/if}</dd>
								{#if index === 3 && metric.value == null && qaFeedback?.answer_speed_reason}<small class="answer-speed-reason">{qaFeedback.answer_speed_reason === 'insufficient_timing_data' ? ($locale === 'en' ? 'Speech timing unavailable' : '발화 시간 정보 부족') : copy($locale, '평가 기준 준비 중')}</small>{/if}</div>
							{/each}
						</dl>
					</article>
				</section>
			{/if}

			<section class="summary-section summary-training">
				<div class="section-title">
					<h2>{copy($locale, "다음 발표를 위한 훈련 추천")}</h2>
				</div>
				{#if trainings[0]}{@render trainingCard(trainings[0], true, true)}{/if}
			</section>
		{:else if activeTab === 'timeline'}
			<div class="timeline-titlebar">
				<div class="tab-heading"><h2>{copy($locale, "발표 타임라인")}</h2></div>
				{@render timelineFilters()}
			</div>
			<div class="timeline-summary">
				{metricText(feedback.ai_insight?.description ?? tr($siteLocale, "발표 흐름과 청중 반응이 달라진 지점을 함께 살펴보세요."))}
			</div>
			<div class="surface-card timeline-chart timeline-detail-chart">
				<AudienceReactionCard
					{feedback}
					variant="timeline"
					visibleSeries={[...visibleTimelineSeries]}
					showHeader={false}
					selectedTime={selectedTimelineTime}
				/>
			</div>
			<TimelineFeedbackCard
				{feedback}
				sessionId={session.session_id}
				showMedia={showTimelineVideo}
				maxItems={8}
				onSelectedTime={(time) => (selectedTimelineTime = time)}
				variant="figma"
			/>
		{:else if activeTab === 'details'}
			<div class="tab-heading">
				<h2>{copy($locale, "세부 평가 요소")}</h2>
			</div>
			<DetailAnalysisCard {feedback} variant="v3" />
		{:else if activeTab === 'qa'}
			<div class="tab-heading">
				<h2>{copy($locale, "Q&A 피드백")}</h2>
				<p>
					{tr($siteLocale, "발표 후 진행된 Q&A의 답변을 분석하여 개선점을 확인하고, AI와 함께 더 나은 답변을 연습해보세요.")}
				</p>
			</div>

			{#if qaCompletionNotice && qaQuestions.length > 0}
				<p class="qa-completion-notice" role="status">{qaCompletionNotice}</p>
			{/if}
			{#if qaQuestions.length === 0}
				<div class="empty-card">
					<img class="empty-icon" src={reportCoach} alt="" />
					<strong>{qaCompletionNotice ?? copy($locale, "질문별 Q&A 분석을 준비하고 있어요.")}</strong>
					{#if !qaCompletionNotice}<p>
						{tr($siteLocale, "기존 리포트의 총점과 발표 분석은 정상적으로 볼 수 있습니다. Q&A 데이터가 연결되면 문항별 답변과 개선 예시가 이곳에 표시됩니다.")}
					</p>{/if}
				</div>
			{:else}
				<div class="qa-workspace">
				<div class="qa-main">
				<div class="qa-summary surface-card">
					<ReportScoreRing score={qaFeedback?.score} grade={qaFeedback?.score != null ? scoreGrade(qaFeedback.score) : undefined} variant="qa" />
					<div class="qa-summary-copy">
						<h3>{qaFeedback?.summary ?? tr($siteLocale, "질문과 답변 기록을 바탕으로 응답 내용을 확인했어요.")}</h3>
						<p class="qa-assessment-count">{$locale === 'en' ? `${assessedCount} of ${qaQuestions.length} questions assessed` : `${qaQuestions.length}개 중 ${assessedCount}개 문항 평가 완료`}</p>
						{@render qaSummaryFacts()}
					</div>
					<div class="qa-summary-metrics">
						{#each [{ label: copy($locale, "질문 이해"), value: qaMetricAverage(qaQuestions, 'understanding') }, { label: copy($locale, "답변 명확성"), value: qaMetricAverage(qaQuestions, 'clarity') }, { label: copy($locale, "근거 활용"), value: qaMetricAverage(qaQuestions, 'evidence') }] as metric (metric.label)}
							<div>
								<span>{metric.label}</span><strong
									>{metric.value ?? unmeasured}{#if metric.value != null}<small>/100</small>{/if}</strong
								>
							</div>
						{/each}
						<div data-api-gap={answerSpeedScore == null ? 'report-qa-answer-speed-score' : undefined}>
							<span>{$locale === 'en' ? 'Answer speed score' : '답변 속도 평가'}</span><strong>{answerSpeedScore ?? unmeasured}{#if answerSpeedScore != null}<small>/100</small>{/if}</strong>
							{#if answerSpeedScore == null && qaFeedback?.answer_speed_reason}<small class="answer-speed-reason">{qaFeedback.answer_speed_reason === 'insufficient_timing_data' ? ($locale === 'en' ? 'Speech timing unavailable' : '발화 시간 정보 부족') : copy($locale, '평가 기준 준비 중')}</small>{:else if qaFeedback?.answer_speed_measured_count}<small class="answer-speed-reason">{qaFeedback.answer_speed_measured_count}/{qaQuestions.length} {$locale === 'en' ? 'answers measured' : '문항 측정'}</small>{/if}
						</div>
					</div>
				</div>

				<div class="qa-question-tabs" role="group" aria-label={tr($siteLocale, "Q&A 질문 선택")}>
					{#each qaQuestions as question, index (index)}
						{@const score = qaScore(question)}
						<button
							type="button"
							class:active={selectedQuestionIndex === index}
							aria-pressed={selectedQuestionIndex === index}
							onclick={() => (selectedQuestionIndex = index)}
							><span>Q{index + 1}</span><strong>{question.question}</strong><small class:medium={score !== null && score >= 65 && score < 80} class:low={score !== null && score < 65} class:unmeasured={score === null}
								>{score === null
									? assessmentLabel(question)
									: copy($locale, scoreGrade(score))}</small
							></button
						>
					{/each}
				</div>

					<article class="qa-detail-card">
						<div class="qa-question-group">
							<header>
								<span>Q{selectedQuestionIndex + 1}</span>
								<h3>{selectedQuestion?.question}</h3>
								{#if questionStart != null}<time>{formatSeconds(questionStart)}{#if questionEnd != null}–{formatSeconds(questionEnd)}{/if}</time>{:else}<time>{copy($locale, '질문 시간 미측정')}</time>{/if}
								<button class="qa-bookmark" type="button" data-testid="report-qa-bookmark" disabled={!bookmarkAvailable || bookmarkBusy} aria-pressed={bookmarked} data-api-gap={!bookmarkAvailable ? 'report-qa-bookmark' : undefined} aria-label={bookmarked ? ($locale === 'en' ? 'Remove question bookmark' : '질문 즐겨찾기 해제') : ($locale === 'en' ? 'Bookmark question' : '질문 즐겨찾기 추가')} onclick={toggleQuestionBookmark}><img src={reportBookmark} alt="" /></button>
							</header>
							<div class="question-intent">
								<strong>{copy($locale, "질문 의도")}</strong>
								<span>{selectedQuestion?.intent ?? tr($siteLocale, "질문 의도 분석 데이터가 아직 제공되지 않았습니다.")}</span>
							</div>
						</div>
						<div class="qa-answer-group">
							<div class="answer-title">
								<strong>{copy($locale, "내 답변")}</strong>
								<span>
									{#if answerStart != null && answerEnd != null}
										{#if estimatedAnswerTime}{copy($locale, '추정')} {/if}{formatSeconds(answerStart)}–{formatSeconds(answerEnd)} ·
									{/if}
									{durationLabel(answerDuration)}
									{#if selectedQuestion?.answer_speech_rate_sps != null} · {selectedQuestion.answer_speech_rate_sps} {$locale === 'en' ? 'syllables/s' : '음절/초'}{/if}
								</span>
							</div>
							{#if audioQuestionIndices.includes(questionIndex)}
								{#key `${session.session_id}:${questionIndex}`}
									<audio controls preload="metadata" src={`${API_BASE}/odi/db/sessions/${encodeURIComponent(session.session_id)}/qa-audio/${questionIndex}`} aria-label={$locale === 'en' ? 'Original answer recording' : '내 답변 녹음'}></audio>
								{/key}
							{:else}<p class="qa-availability" data-api-gap="report-qa-audio">{$locale === 'en' ? 'Audio for this answer is unavailable.' : '이 답변의 음성은 재생할 수 없습니다.'}</p>{/if}
							<div class="answer-content">
								<p class="answer-transcript">{selectedQuestion?.answer}</p>
								{#key selectedQuestion}<ReportEvidenceDisclosure evidenceIds={selectedEvidenceIds} {evidenceById} />{#if selectedEvidenceIds.length === 0}<p class="qa-assessment-reason">{copy($locale, '검증된 답변 인용이 없습니다.')}</p>{/if}{/key}
							</div>
						</div>
						<div class="qa-feedback-group">
							<h4>{copy($locale, 'AI 피드백')}</h4>
							{#if selectedAssessment !== 'evaluated'}<p class="qa-assessment-reason" data-assessment-status={selectedAssessment}>{copy($locale, qaAssessmentReason(selectedQuestion))}</p>{/if}
							<div class="qa-feedback-grid">
								<div>
									<i class="positive"><img src={reportThumbUp} alt="" /></i>
									<div class="qa-feedback-copy">
										<strong>{copy($locale, "잘한 점")}</strong>
										<p>{selectedQuestion?.strength ?? tr($siteLocale, "이 문항의 강점 분석 데이터가 아직 제공되지 않았습니다.")}</p>
									</div>
								</div>
								<div>
									<i class="improvement"><img src={feedbackImprovement} alt="" /></i>
									<div class="qa-feedback-copy">
										<strong>{copy($locale, "개선 포인트")}</strong>
										<p>{selectedQuestion?.improvement ?? tr($siteLocale, "이 문항의 개선 분석 데이터가 아직 제공되지 않았습니다.")}</p>
									</div>
								</div>
							</div>
							<div class="question-scores">
								{#each [{ label: copy($locale, "질문 이해"), value: selectedQuestion?.scores?.understanding }, { label: copy($locale, "답변 명확성"), value: selectedQuestion?.scores?.clarity }, { label: copy($locale, "근거 활용"), value: selectedQuestion?.scores?.evidence }] as metric (metric.label)}
									<div>
										<span>{metric.label}</span>
										<strong>{metric.value ?? unmeasured}{#if metric.value != null}<small>/100</small>{/if}</strong>
									</div>
								{/each}
								<button type="button" class="primary-action" onclick={() => goto(`/practice?training=${trainingIds[0]}`)}>
									{copy($locale, "추천 훈련 시작하기")} <img src={figmaArrowForward} alt="" />
								</button>
							</div>
						</div>
					</article>
					{#each qaQuestions as question, index (index)}
						{@const score = qaScore(question)}
						{#if index !== selectedQuestionIndex}
							<button class="qa-closed-question" type="button" onclick={() => (selectedQuestionIndex = index)}>
								<span class="question-number">Q{index + 1}</span>
								<strong>{question.question}</strong>
								{#if question.question_start_sec != null}<time>{formatSeconds(question.question_start_sec)}</time>{:else if question.time_sec != null}<time>{copy($locale, "추정")} {formatSeconds(question.time_sec)}</time>{/if}
								<small class:medium={score !== null && score >= 65 && score < 80} class:low={score !== null && score < 65} class:unmeasured={score === null}>{score === null ? assessmentLabel(question) : copy($locale, scoreGrade(score))}</small>
								<img src={figmaChevronDown} alt="" />
							</button>
						{/if}
					{/each}
					</div>
					<aside class="qa-detail-card qa-availability" data-api-gap="report-qa-conversation">
						<h3><img src={qaAiLogo} alt="" />Re:hear AI</h3>
						<p>{$locale === 'en' ? 'AI chat is unavailable. You can review the suggested answer and practice this question again.' : 'AI 대화는 아직 제공되지 않아요. 답변 예시를 확인하고 이 질문으로 다시 연습할 수 있어요.'}</p>
						{#if selectedQuestion?.suggested_answer}
							<section class="suggested-answer">
								<h4>{copy($locale, "개선된 답변 예시")}</h4>
								<p>{selectedQuestion.suggested_answer}</p>
								<button class="unavailable-practice" type="button" data-testid="report-qa-exact-practice" disabled={!canPracticeExact || practiceBusy} onclick={practiceThisQuestion}>{$locale === 'en' ? 'Practice this question again' : '이 질문으로 연습하기'}</button>
							</section>
						{:else}
							<button class="unavailable-practice" type="button" data-testid="report-qa-exact-practice" disabled={!canPracticeExact || practiceBusy} onclick={practiceThisQuestion}>{$locale === 'en' ? 'Practice this question again' : '이 질문으로 연습하기'}</button>
						{/if}
						{#if questionActionError}<p role="alert">{questionActionError}</p>{/if}
						<div class="qa-chat-composer">
							<textarea disabled aria-label={$locale === 'en' ? 'AI chat unavailable' : 'AI 대화 미제공'} placeholder={$locale === 'en' ? 'AI chat is unavailable' : 'AI 대화 미제공'}></textarea>
							<button type="button" disabled aria-label={$locale === 'en' ? 'Send unavailable' : '메시지 전송 미제공'}><img src={figmaArrowForward} alt="" /></button>
						</div>
					</aside>
				</div>
			{/if}
		{:else}
			<div class="tab-heading">
				<h2>{copy($locale, "맞춤 훈련")}</h2>
				<p>{tr($siteLocale, "다음 발표를 위해 이번 세션에서 가장 먼저 개선하면 좋은 영역이에요.")}</p>
			</div>
			{#if trainings[0]}{@render trainingCard(trainings[0], true)}{/if}
			{#if trainings.length > 1}
				<button type="button" class="more-training-toggle" aria-expanded={showOtherTrainings} aria-controls={`${reportId}-other-training`} onclick={() => (showOtherTrainings = !showOtherTrainings)}>
					{$locale === 'en' ? `Other recommended exercises (${trainings.length - 1})` : `다른 추천 훈련 ${trainings.length - 1}개 더 보기`}
					<span class="training-toggle-icon" class:expanded={showOtherTrainings}><img src={figmaChevronDown} alt="" /></span>
				</button>
				<div class="training-list" id={`${reportId}-other-training`} hidden={!showOtherTrainings}>
					<h3 class="other-training-title">{$locale === 'en' ? 'Other recommended exercises' : '다른 추천 훈련'}</h3>
					{#each trainings.slice(1) as training (training.id)}{@render trainingCard(training, false)}{/each}
				</div>
			{/if}
			<aside class="training-more-info">
				<p>{$locale === 'en' ? 'See all exercises and practice in the training menu.' : '모든 훈련은 ‘훈련하기’ 메뉴에서 더 자세히 확인하고 연습할 수 있어요.'}</p>
				<a href="/practice">{$locale === 'en' ? 'Go to practice' : '훈련하기로 이동'} <img src={figmaArrowForward} alt="" /></a>
			</aside>
		{/if}
	</div>

	<footer class="report-footer">
		<button type="button" class="download-action clickable" onclick={onDownload}
			><img src={figmaReportDownload} alt="" />{copy($locale, "리포트 다운로드")}</button
		>
	</footer>

	{#if warnings.length > 0}
		<div class="generation-notice" role="status">
			<strong>{tr($siteLocale, "일부 입력이 제한된 상태로 분석되었습니다.")}</strong>
			<span>{displayReportWarnings(warnings, label => copy($locale, label)).join(', ')}</span>
		</div>
	{/if}
</div>

{#snippet timelineFilters()}
	<div class="timeline-filters" role="group" aria-label={copy($locale, "청중 반응 범례")}>
		{#each [{ id: 'all', label: copy($locale, "전체"), color: '#0033ff', icon: null }, { id: 'E', label: copy($locale, "시선 응시"), color: '#d9e0ff', icon: Exclude }, { id: 'V', label: copy($locale, "질문 생성"), color: '#e8e6ff', icon: sms }, { id: 'C', label: copy($locale, "긍정 반응"), color: '#effbd4', icon: sentiment_satisfied }] as filter (filter.id)}
			<button type="button" class:active={timelineFilter === filter.id} aria-pressed={timelineFilter === filter.id} onclick={() => (timelineFilter = filter.id as typeof timelineFilter)}>
				<i aria-hidden="true" style:background={filter.color}>{#if filter.icon}<img src={filter.icon} alt="" />{:else}ALL{/if}</i>{filter.label}
			</button>
		{/each}
	</div>
{/snippet}

{#snippet qaSummaryFacts()}
	{@const evidenceScore = qaMetricAverage(qaQuestions, 'evidence')}
	{@const answered = qaQuestions.filter((question) => question.answer?.trim()).length}
	<ul>
		<li>{$locale === 'en' ? `${answered} of ${qaQuestions.length} questions answered` : `총 ${answered}개의 질문에 답변했어요.`}</li>
		<li>{copy($locale, '평균 답변 녹음 시간')} {averageAnswerTime}</li>
		<li>{copy($locale, '근거 활용')} {evidenceScore ?? unmeasured}{#if evidenceScore != null}/100{/if}</li>
	</ul>
{/snippet}

{#snippet trainingCard(training: (typeof trainings)[number], priority: boolean, summaryMode = false)}
	<article class="training-card" class:priority data-api-gap={!training.available ? 'report-training-unavailable' : undefined}>
		<div class="training-symbol" class:illustration={training.id === 'gaze'} class:speech={training.id === 'speech_rate'}>
			<img src={training.id === 'gaze' ? trainingGaze : training.id === 'speech_rate' ? trainingSpeech : reportTraining} alt="" />
		</div>
		<div class="training-copy">
			{#if priority}<small>{copy($locale, '가장 먼저 연습해보세요')}</small>{/if}
			<h3>{copy($locale, training.title)}</h3>
			<p>{copy($locale, training.description)}</p>
			<div>
				{#if training.durationMinutes != null}<span>{duration($locale, training.durationMinutes * 60)}</span>{/if}
				<span>{copy($locale, training.type)}</span>
			</div>
		</div>
		{#if training.available}
			<a class="primary-action" class:secondary={!priority} href={training.id === 'gaze' ? '/session/presentation?training=gaze' : `/practice?training=${training.id}`}>
				{copy($locale, '훈련 시작하기')} <span class="inline-arrow" aria-hidden="true"><svg width="28" height="24" viewBox="0 0 28 24" fill="none"><path d="M3 12H25 M25 12L16 3 M25 12L16 21" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg></span>
			</a>
		{:else}
			<button class="primary-action" type="button" disabled>{$locale === 'en' ? 'Unavailable on web' : '웹 훈련 미제공'}</button>
		{/if}
		{#if summaryMode && trainings.length > 1}
			<button class="summary-other-training" type="button" onclick={() => changeTab('training')}>
				{$locale === 'en' ? `Other recommended exercises (${trainings.length - 1})` : `다른 추천 훈련 ${trainings.length - 1}개 보기`} <img src={figmaChevronDown} alt="" />
			</button>
		{/if}
	</article>
{/snippet}

<style>
	.qa-completion-notice { line-height: 1.6; margin: 12px 0; }
	.answer-speed-reason { display: block; color: var(--text-secondary); font-size: var(--odi-font-12, 12px); line-height: 1.4; }
	.evaluation-notice { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 12px; padding: 16px 20px; background: #fff; border: 1px solid #dce2f0; border-radius: 12px; margin-bottom: 20px; }
	.evaluation-notice strong { color: var(--text-primary); font-size: var(--odi-font-16, 16px); }
	.evaluation-notice p, .qa-assessment-reason, .qa-assessment-count { font-size: var(--odi-font-14, 14px); color: var(--text-secondary); margin: 6px 0 0; overflow-wrap: anywhere; }
	.evaluation-retry { border: 0; border-radius: 8px; background: var(--primary); color: #fff; padding: 10px 16px; min-height: 44px; cursor: pointer; }
	.evaluation-retry:disabled { opacity: .6; cursor: wait; }
	.evaluation-notice .evaluation-error { color: #a82424; }

	.summary-qa-metrics { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; align-self: end; }
	.summary-qa-metrics > div { display: grid; align-content: center; min-height: 138px; padding: 18px 20px; border: 1px solid #caced9; border-radius: 16px; gap: 10px; }
	.summary-qa-metrics dt { color: #000; font: 400 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; }
	.summary-qa-metrics dd { margin: 0; color: #000; font: 600 var(--odi-font-36, 36px)/1.35 Pretendard, sans-serif; white-space: nowrap; }
	.summary-qa-metrics dd small { color: #7f7f7f; font: 400 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; }
	.qa-availability { color: var(--text-secondary); font-size: var(--odi-font-14, 14px); line-height: 1.6; }
	.training-card .primary-action:disabled { background: #caced9; color: #fff; cursor: default; }
	.training-list[hidden] { display: none; }
	@media (prefers-reduced-motion: reduce) { .training-toggle-icon img { transition: none; } }
	.report-v3 {
		width: 100%;
		min-width: 0;
		margin: 0 auto;
		display: grid;
		gap: 0;
		container-type: inline-size;
		color: var(--brand-black);
	}

	.back-link {
		width: max-content;
		display: inline-flex;
		align-items: center;
		gap: 6px;
		color: var(--primary);
		margin: 0 0 22px 18px;
		font-family: 'Noto Sans KR', Pretendard, sans-serif;
		font-size: var(--odi-font-20, 20px);
		font-weight: var(--font-medium);
		line-height: var(--odi-font-29, 29px);
	}

	.inline-arrow {
		display: inline-grid;
		width: 24px;
		height: 24px;
		place-items: center;
		flex: 0 0 24px;
	}
	.inline-arrow img {
		display: block;
		width: 24px;
		height: 24px;
		object-fit: contain;
	}

	.hero {
		position: relative;
		isolation: isolate;
		min-width: 0;
		min-height: 368px;
		padding: 44px clamp(28px, 3vw, 54px);
		display: grid;
		grid-template-columns: minmax(0, 1.04fr) minmax(200px, 1fr);
		gap: 30px;
		align-items: start;
		border-radius: 34px;
		background: #050632;
		color: #fff;
		overflow: hidden;
	}
	.hero::before {
		position: absolute;
		inset: 0;
		z-index: -1;
		background: radial-gradient(ellipse 53.58% 70.24% at 24.79% 52.85%, rgb(0 63 250 / 37.5%), rgb(0 63 250 / 0%));
		mix-blend-mode: color-dodge;
		content: '';
	}

	.hero-copy,
	.hero-score {
		min-width: 0;
	}

	.hero-copy > p {
		margin-left: 5px;
		margin-bottom: 7px;
		color: #807dfe;
		font-family: 'Noto Sans KR', Pretendard, sans-serif;
		font-size: var(--odi-font-20, 20px);
		font-weight: var(--font-medium);
		line-height: var(--odi-font-29, 29px);
	}

	.hero h1 {
		max-width: 534px;
		font-size: var(--odi-font-44, clamp(28px, 3.1vw, 44px));
		font-weight: var(--font-bold);
		line-height: 1.3;
		letter-spacing: -0.01em;
		word-break: keep-all;
		overflow-wrap: anywhere;
	}

	.report-v3[data-active-tab='timeline'] { --report-attachment-size: var(--odi-font-16); }

	.meta-row,
	.file-row {
		margin-top: 23px;
		margin-left: -3px;
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: 10px 31px;
		color: #caced9;
		font-size: var(--odi-font-20, 20px);
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.meta-row > span {
		display: inline-flex;
		align-items: center;
		gap: 8px;
		font-weight: var(--font-medium);
	}

	.meta-row img {
		width: 24px;
		height: 24px;
	}

	.file-row > img {
		width: 24px;
		height: 24px;
		margin-right: 8px;
		flex: 0 0 24px;
	}

	.file-row {
		margin-top: 36px;
		color: #b0c9ff;
		gap: 8px;
		font-size: var(--report-attachment-size, var(--odi-font-18, 18px));
	}

	.file-row strong {
		margin-right: 32px;
		font-weight: var(--font-medium);
	}

	.file-row span {
		text-decoration: underline;
		text-underline-offset: 3px;
	}

	.file-row i {
		font-style: normal;
	}

	.hero-score {
		display: grid;
		justify-items: start;
		margin-top: -8px;
		gap: 4px;
	}

	.hero-score > div {
		display: flex;
		align-items: flex-end;
		gap: 24px;
	}

	.hero-score strong {
		color: #cfff5e;
		font-size: var(--odi-font-150, clamp(86px, 9vw, 150px));
		font-weight: var(--font-bold);
		line-height: 1.15;
		letter-spacing: -0.01em;
	}

	.hero-score span {
		padding-bottom: 13px;
		color: #c5c5c5;
		font-size: var(--odi-font-32, 32px);
		font-weight: var(--font-bold);
	}

	.hero-score em {
		padding: 5px 28px 6px;
		border-radius: 999px;
		background: #7920e6;
		font-style: normal;
		font-size: var(--odi-font-20, 20px);
		line-height: var(--odi-font-27, 27px);
	}

	.hero-score p {
		margin-top: 19px;
		color: #fff;
		font-size: var(--odi-font-20, 20px);
		font-weight: var(--font-medium);
		line-height: 1.35;
	}

	.hero-score b {
		margin-left: 10px;
		color: #fff;
		font-weight: inherit;
	}

	.report-tabs {
		display: grid;
		grid-template-columns: repeat(5, minmax(0, 1fr));
		gap: 6px;
		margin: 37px 13px 0 12px;
	}
	.report-v3:is([data-active-tab='timeline'], [data-active-tab='details']) .report-tabs { margin-inline: 0; }
	.report-v3[data-active-tab='qa'] .report-tabs { margin-inline: 13px 14px; }
	.report-v3[data-active-tab='training'] .report-tabs { margin-inline: 13px 22px; }

	.report-tabs button {
		min-width: 0;
		min-height: 60px;
		padding: 10px 12px;
		border-bottom: 3px solid #e2e4eb;
		color: #616678;
		font-size: var(--odi-font-24, clamp(15px, 1.4vw, 24px));
		font-weight: var(--font-medium);
		line-height: 1.35;
		letter-spacing: -0.01em;
		word-break: keep-all;
	}

	.report-tabs button:hover,
	.report-tabs button.active {
		border-color: var(--primary);
		color: var(--primary);
	}

	@container (min-width: 1101px) {
		.hero {
			grid-template-columns: minmax(0, 1.042fr) minmax(200px, 1fr);
		}
		.meta-row {
			column-gap: 0;
		}
		.meta-row > span:first-child { min-width: 264px; }
		.meta-row > span:nth-child(2) { min-width: 99px; }
		.meta-row > span:nth-child(n+2) { gap: 9px; }
		.hero-score > div {
			align-items: start;
			gap: 26px;
		}
		.hero-score strong { line-height: 1.35; }
		.hero-score span { margin-top: 117px; padding: 0; line-height: 1.35; }
		.hero-score em { margin: -31px 0 0 13px; }
		.hero-score p { margin-left: 23px; }
	}

	.generation-notice {
		padding: 12px 16px;
		display: flex;
		flex-wrap: wrap;
		gap: 8px 16px;
		border-radius: 8px;
		background: #fff8df;
		color: var(--text-secondary);
		font-size: var(--odi-font-14, 14px);
	}

	.v3-tab-panel {
		min-width: 0;
		display: grid;
		gap: 36px;
		margin: 30px 13px 0;
	}
	.v3-tab-panel:focus-visible { outline: 2px solid var(--primary); outline-offset: 4px; }
	.report-v3:is([data-active-tab='qa'], [data-active-tab='training']) .tab-heading { margin-left: 10px; }
	.report-v3[data-active-tab='training'] .v3-tab-panel { gap: 36px; }
	.report-v3[data-active-tab='training'] .tab-heading {
		margin: 0 0 4px;
	}
	.report-v3[data-active-tab='training'] .tab-heading h2 { font: 600 var(--odi-font-48, clamp(28px, 4vw, 48px))/1.35 Pretendard, sans-serif; letter-spacing: -.01em; }
	.report-v3[data-active-tab='training'] .tab-heading p { font: 400 var(--odi-font-28, clamp(18px, 2vw, 28px))/1.35 Pretendard, sans-serif; color: #000; letter-spacing: -.01em; }
	@container (min-width: 1450px) {
		.report-v3[data-active-tab='training'] .v3-tab-panel { margin-inline: 23px 12px; margin-top: 37px; }
	}

	.tab-heading h2,
	.section-title h2 {
		font-size: var(--odi-font-40, clamp(28px, 3vw, 40px));
		font-weight: var(--font-bold);
		line-height: 1.3;
	}

	@container (min-width: 1450px) {
		.report-v3[data-active-tab='details'] .v3-tab-panel {
			margin-top: 35px;
			gap: 47px;
		}

		.report-v3[data-active-tab='details'] .tab-heading h2 {
			font: 600 var(--odi-font-40, 40px)/1.35 Pretendard, sans-serif;
			letter-spacing: -0.01em;
		}
	}

	.tab-heading p,
	.section-title p {
		margin-top: 6px;
		color: var(--text-secondary);
		font-size: var(--odi-font-17, 17px);
		line-height: 1.5;
	}

	.report-v3[data-active-tab='qa'] .tab-heading h2 { font-size: var(--odi-font-48, clamp(28px, 3vw, 40px)); }
	.report-v3[data-active-tab='qa'] .tab-heading p { font-size: var(--odi-font-28, 17px); }

	.tab-heading.compact h2 {
		font-size: var(--odi-font-48, clamp(30px, 3vw, 48px));
		font-weight: 600;
	}

	.surface-card,
	.feedback-card,
	.training-card,
	.empty-card {
		min-width: 0;
		border: 1px solid #eceef3;
		border-radius: 16px;
		background: #fff;
		box-shadow: 0 2px 10px rgba(5, 6, 50, 0.08);
	}

	.surface-card {
		padding: clamp(18px, 2.5vw, 30px);
	}

	.score-overview {
		padding: 0;
		box-shadow: none;
	}

	.score-overview :global(.report-card) {
		box-shadow: none;
	}

	.score-layout {
		display: grid;
		gap: 20px;
	}

	.metric-cards {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 24px;
	}
	@container (min-width: 1450px) {
		.insight-strip { margin-top: -8px; }
	}

	.insight-strip {
		min-height: 70px;
		padding: 0;
		display: flex;
		align-items: center;
		gap: 24px;
		border-radius: 8px;
		background: transparent;
		font-size: var(--odi-font-20, 20px);
		line-height: 1.5;
	}

	.timeline-summary {
		margin-top: -22px;
		padding: 11px 18px;
		border: 1px solid #e2e4eb;
		border-radius: 8px;
		background: #f2f2ff;
		color: var(--primary);
		text-align: center;
		font-size: var(--odi-font-20, clamp(15px, 1.3vw, 20px));
		line-height: var(--odi-font-23, 23px);
	}

	.timeline-titlebar {
		display: flex;
		min-height: 69px;
		flex-wrap: wrap;
		justify-content: space-between;
		align-items: start;
		gap: 10px;
	}
	.timeline-filters {
		display: flex;
		justify-content: flex-end;
		flex-wrap: wrap;
		gap: 10px;
		margin-top: 25px;
	}

	.timeline-filters button {
		min-height: 44px;
		display: inline-flex;
		align-items: center;
		gap: 8px;
		padding: 6px 9px;
		border: 1px solid #d4d6e2;
		border-radius: 8px;
		color: #030812;
		font: 600 var(--odi-font-20, 18px)/1.35 Pretendard, sans-serif;
	}
	.timeline-filters i { width: 28px; height: 28px; border-radius: 50%; display: grid; place-items: center; font: 700 var(--odi-font-10, 10px)/1 Pretendard, sans-serif; color: #fff; }
	.timeline-filters i img { width: 18px; height: 18px; }

	.timeline-filters button.active {
		border-color: var(--primary);
		background: #f3f5ff;
		color: #030812;
	}

	.timeline-chart {
		padding: 8px 28px 12px;
		border: 0;
		box-shadow: none;
	}
	.timeline-detail-chart { padding: 6px 16px 0 0; }
	.report-v3[data-active-tab='timeline'] :global(.timeline-figma-report-card) { margin-top: -24px; }
	@container (min-width: 1450px) {
		.report-v3[data-active-tab='timeline'] .v3-tab-panel {
			margin-top: 35px;
		}
		.report-v3[data-active-tab='timeline'] .timeline-titlebar { min-height: 64px; }
		.report-v3[data-active-tab='timeline'] .timeline-titlebar h2 { font: 600 var(--odi-font-40, 40px)/1.35 Pretendard, sans-serif; }
		.report-v3[data-active-tab='timeline'] .timeline-filters { margin-top: 20px; }
		.timeline-filters button { min-width: 130px; font: 500 var(--odi-font-20, 20px)/1.2 Pretendard, sans-serif; }
		.timeline-filters button:first-child { min-width: 92px; }
		.timeline-detail-chart { padding-right: 30px; }
	}

	.insight-strip strong {
		width: 251px;
		height: 70px;
		display: grid;
		place-items: center;
		border-radius: 8px;
		background: #807dfe;
		color: #fff;
		font: 600 var(--odi-font-28, 28px)/1.35 Pretendard, sans-serif;
		white-space: nowrap;
	}
	.insight-strip span {
		min-height: 70px;
		flex: 1;
		display: flex;
		align-items: center;
		padding: 0 31px;
		border-radius: 8px;
		background: #f2f2ff;
		border: 1px solid #dfe2eb;
		justify-content: center;
		font: 400 var(--odi-font-28, 28px)/1.35 Pretendard, sans-serif;
	}

	.summary-section {
		display: grid;
		gap: 20px;
	}

	.section-title.with-action {
		display: flex;
		align-items: flex-end;
		justify-content: space-between;
		gap: 20px;
	}

	.section-title h2 {
		font: 600 var(--odi-font-40, clamp(28px, 3vw, 40px))/1.35 Pretendard, sans-serif;
	}
	.summary-timeline { gap: 20px; --scene-right-padding: 32px; }
	.summary-timeline :global(.timeline-figma-report-card) { margin-top: -6px; }

	.text-action {
		flex: 0 0 auto;
		color: var(--primary);
		font-size: var(--odi-font-15, 15px);
		font-weight: var(--font-medium);
	}

	.feedback-grid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 32px;
	}

	.feedback-card {
		min-width: 0;
		min-height: 311px;
		padding: clamp(20px, 2.3vw, 40px);
		display: grid;
		align-content: start;
		gap: 18px;
		border: 0;
		background: #f4f5f7;
		box-shadow: 0 2px 10px rgb(5 6 50 / 8%);
		overflow-wrap: anywhere;
	}

	.feedback-kind {
		display: flex;
		align-items: center;
		gap: 8px;
	}
	.feedback-kind i, .qa-feedback-grid i { display: grid; place-items: center; width: 36px; height: 36px; flex: 0 0 36px; border-radius: 50%; }
	.feedback-kind i.positive, .qa-feedback-grid i.positive { background: #8624ff; }
	.feedback-kind i.improvement, .qa-feedback-grid i.improvement { background: #ff4343; }
	.feedback-kind i.highlight { background: #cfff5e; }

	.feedback-kind img {
		width: 28px;
		height: 28px;
	}

	.feedback-kind span {
		color: #0033ff;
		font: 600 var(--odi-font-24, 24px)/1.35 Pretendard, sans-serif;
	}

	.feedback-card h3 {
		max-width: 325px;
		font: 600 var(--odi-font-32, 32px)/1.35 Pretendard, sans-serif;
	}

	.feedback-card p {
		max-width: 355px;
		color: #616678;
		font: 400 var(--odi-font-24, 24px)/1.35 Pretendard, sans-serif;
	}

	.feedback-extra {
		display: flex;
		align-items: baseline;
		flex-wrap: wrap;
		gap: 8px 16px;
	}
	.feedback-extra :global(details[open]) { flex-basis: 100%; }
	.feedback-extra :global(summary) {
		min-height: 28px;
		padding: 4px 0;
		color: var(--primary);
		font-size: var(--odi-font-14, 14px);
		font-weight: 600;
		cursor: pointer;
	}
	.feedback-card .feedback-action p {
		max-width: none;
		margin-top: 4px;
		color: var(--text-primary);
		font-size: var(--odi-font-16, 16px);
	}
	@container (min-width: 1450px) {
		.feedback-card { padding-top: 45px; gap: 20px; }
	}

	.training-list {
		display: grid;
		gap: 10px;
	}

	.training-card {
		min-height: 266px;
		padding: 26px 24px 26px clamp(20px, 3vw, 45px);
		display: grid;
		grid-template-columns: minmax(96px, 178px) minmax(0, 1fr) minmax(180px, 373px);
		gap: clamp(20px, 3vw, 40px);
		align-items: center;
		position: relative;
		background: #e1e1e2;
		border: 1px solid #f4f5f7;
		border-radius: 16px;
		box-shadow: -4px -4px 10px rgb(0 0 0 / 6%), 4px 4px 4px rgb(0 0 0 / 8%);
	}

	.training-card.priority {
		border-color: #f4f5f7;
	}
	.training-card:has(.illustration) { padding-block: 15px; }

	.training-symbol {
		width: clamp(76px, 12cqi, 178px);
		aspect-ratio: 1;
		display: grid;
		place-items: center;
		border-radius: 50%;
		background: #ece9ff;
		color: #6f43ff;
		font-size: var(--odi-font-38, 38px);
		font-weight: var(--font-bold);
		letter-spacing: var(--odi-font-3, 3px);
	}

	.training-symbol img {
		width: 55%;
		height: 55%;
		object-fit: contain;
	}
	.training-symbol.speech { background: transparent; }
	.training-symbol.illustration { background: #fff; border-radius: 0; }
	.training-symbol.speech img, .training-symbol.illustration img { width: 100%; height: 100%; }
	@container (min-width: 1450px) {
		.training-symbol.illustration { width: 233px; margin-left: -32px; }
	}

	.training-copy {
		min-width: 0;
		display: grid;
		gap: 7px;
	}

	.training-copy small {
		color: var(--primary);
		font: 500 var(--odi-font-18, 18px)/1.35 Pretendard, sans-serif;
	}
	.training-copy small + h3 { margin-top: -7px; }

	.training-copy h3 {
		font: 600 var(--odi-font-32, clamp(22px, 2.1vw, 32px))/1.35 Pretendard, sans-serif;
		letter-spacing: -.03em;
	}

	.training-copy p {
		max-width: 400px;
		color: #000;
		font: 400 var(--odi-font-20, clamp(15px, 1.2vw, 20px))/1.35 Pretendard, sans-serif;
		word-break: keep-all;
		white-space: pre-line;
	}

	.training-copy > div {
		display: flex;
		gap: 12px;
		margin-top: 16px;
	}

	.training-copy > div span {
		padding: 4px 12px;
		border-radius: 8px;
		background: #cfff5e;
		color: #485921;
		font-size: var(--odi-font-20, clamp(13px, 1.15vw, 20px));
	}

	.training-copy > div span:last-child {
		background: #d9e0ff;
		color: #001f99;
	}
	.training-card .primary-action {
		min-height: 68px;
		justify-content: center;
		position: relative;
		font: 700 var(--odi-font-24, clamp(17px, 1.5vw, 24px))/1.35 Pretendard, sans-serif;
	}
	@container (min-width: 1450px) {
		.training-card { padding-inline: 44px 23px; }
		.training-card.priority .training-copy { align-self: start; margin-top: 4px; }
		.training-card:not(.priority) .training-copy { transform: translateY(-6px); }
		.training-card.priority .training-symbol.speech, .training-card .primary-action { transform: translateY(-8px); }
		.training-list { gap: 12px; }
		.training-more-info { margin-top: 12px; }
	}
	.summary-other-training { position: absolute; bottom: 24px; right: 32px; display: flex; align-items: center; gap: 18px; color: #030812; font: 500 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; }
	.summary-other-training img { width: 24px; height: 24px; }
	.training-card .inline-arrow { position: absolute; right: 45px; }
	.training-more-info {
		min-height: 79px;
		border-radius: 16px;
		background: #e1e1e2;
		box-shadow: -4px -4px 10px rgb(0 0 0 / 6%), 4px 4px 4px rgb(0 0 0 / 8%);
		padding: 20px clamp(20px, 4vw, 76px);
		display: flex;
		align-items: center;
		justify-content: space-between;
		flex-wrap: wrap;
		gap: 14px;
		color: #4b4f5c;
		font: 500 var(--odi-font-24, clamp(16px, 2vw, 24px))/1.35 Pretendard, sans-serif;
	}
	.training-more-info a { color: #0033ff; display: inline-flex; align-items: center; gap: 12px; }
	.training-more-info a img { width: 28px; height: 28px; }

	.primary-action {
		min-height: 54px;
		padding: 0 24px;
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 20px;
		border-radius: 6px;
		background: var(--primary);
		color: #fff;
		font-size: var(--odi-font-16, 16px);
		font-weight: var(--font-bold);
	}

	.empty-card {
		min-height: 300px;
		padding: 40px;
		display: grid;
		place-content: center;
		gap: 8px;
		text-align: center;
	}

	.empty-card strong {
		font-size: var(--odi-font-20, 20px);
	}

	.empty-card p {
		max-width: 660px;
		color: var(--text-secondary);
		line-height: 1.6;
	}

	.empty-icon {
		width: 52px;
		height: 52px;
		margin: 0 auto 10px;
	}

	.qa-summary, .summary-qa-card {
		--qa-ring-proportional-width: calc(278 * var(--odi-font-unit));
	}
	.qa-summary {
		display: grid;
		grid-template-columns: minmax(126px, 0.9fr) minmax(0, 1.1fr) minmax(265px, 1fr);
		min-height: 385px;
		align-items: center;
		gap: 28px;
		border: 0;
		background: #e1e1e2;
	}
	.qa-summary :global(.score-ring) {
		width: min(100%, var(--qa-ring-proportional-width, 278px));
	}
	@container (min-width: 1450px) {
		.qa-summary { margin-inline: 0; padding: 27px 29px 27px 27px; grid-template-columns: var(--qa-ring-proportional-width, 278px) minmax(0, 1fr) 338px; gap: 0; border-radius: 16px; }
		.qa-summary :global(.score-ring.qa) { transform: translateY(6px); }
		.qa-summary-copy { margin-inline: 32px 22px; transform: translateY(6px); }
		.qa-summary-metrics { transform: translateY(6.5px); }
	}
	.qa-main { min-width: 0; display: grid; gap: 24px; }

	.qa-summary h3 {
		font: 500 var(--odi-font-26, 26px)/1.35 Pretendard, sans-serif;
		letter-spacing: -0.05em;
	}

	.qa-summary p {
		margin-top: 8px;
		color: var(--text-secondary);
		line-height: 1.5;
	}

	.qa-summary-copy ul {
		margin-top: 36px;
		display: grid;
		gap: 22px;
		color: #000;
		font: 400 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif;
		list-style: none;
		padding: 0;
	}
	.qa-summary-copy li { display: grid; grid-template-columns: 24px minmax(0, 1fr); gap: 10px; letter-spacing: -0.01em; }
	.qa-summary-copy li::before { content: '✓'; color: #0033ff; font-size: var(--odi-font-24, 24px); font-weight: 700; }
	.qa-summary-metrics {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 12px;
	}
	.qa-summary-metrics > div,
	.question-scores > div {
		min-height: 110px;
		padding: 14px;
		display: grid;
		align-content: center;
		gap: 8px;
		border: 1px solid #dfe2eb;
		border-radius: 14px;
	}
	.qa-summary-metrics > div { background: #fff; min-height: 138px; padding: 20px; gap: 12px; border-color: #caced9; border-radius: 16px; }
	.qa-summary-metrics span,
	.question-scores span {
		color: #000;
		font: 400 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif;
	}
	.qa-summary-metrics strong,
	.question-scores strong {
		font: 600 var(--odi-font-36, 36px)/1.35 Pretendard, sans-serif;
		letter-spacing: -0.01em;
	}
	.qa-summary-metrics small,
	.question-scores small {
		margin-left: 2px;
		color: #7f7f7f;
		font: 400 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif;
	}
	.qa-question-tabs {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 20px;
	}
	.qa-question-tabs button {
		min-height: 94px;
		padding: 12px 23px;
		display: grid;
		grid-template-columns: 50px minmax(0, 1fr);
		gap: 8px 16px;
		align-content: center;
		align-items: start;
		border: 0;
		border-radius: 16px;
		background: #e1e1e2;
		color: #030812;
		text-align: left;
		box-shadow: inset 0 0 0 1px #caced9, -4px -4px 10px rgb(0 0 0 / 6%), 4px 4px 4px rgb(0 0 0 / 8%);
	}
	.qa-question-tabs button > span {
		width: 50px;
		height: 50px;
		display: grid;
		place-items: center;
		border-radius: 50%;
		background: #0033ff;
		color: #fff;
		font: 500 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif;
		letter-spacing: -0.01em;
	}
	.qa-question-tabs button strong {
		font: 500 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif;
		letter-spacing: -0.01em;
		color: #000;
		overflow-wrap: anywhere;
	}
	.qa-question-tabs button small {
		grid-column: 2;
		width: max-content;
		padding: 2px 12px;
		min-width: 90px;
		text-align: center;
		border-radius: 8px;
		background: #d4e9e2;
		color: #44c699;
		font: 500 var(--odi-font-18, 18px)/1.35 Pretendard, sans-serif;
	}
	.qa-question-tabs button small.medium, .qa-closed-question small.medium { color: #a87700; background: #fff5d5; }
	.qa-question-tabs button small.low, .qa-closed-question small.low { color: #c43535; background: #ffe1e1; }
	.qa-question-tabs button small.unmeasured, .qa-closed-question small.unmeasured { color: #616678; background: #f4f5f7; }
	.qa-workspace {
		display: grid;
		grid-template-columns: minmax(0, 1fr) minmax(230px, 25%);
		gap: 26px;
		align-items: start;
	}
	.qa-detail-card {
		padding: 32px;
		display: grid;
		gap: 24px;
		border: 0;
		border-radius: 16px;
		background: #e1e1e2;
		box-shadow: inset 0 0 0 1px #f4f5f7, -4px -4px 10px rgb(0 0 0 / 6%), 4px 4px 4px rgb(0 0 0 / 8%);
	}
	.qa-question-group, .qa-answer-group, .qa-feedback-group { display: grid; gap: 12px; min-width: 0; }
	.qa-workspace > aside {
		background: #e0e1e7;
		display: flex;
		flex-direction: column;
		align-items: stretch;
	}
	.qa-workspace > aside h3 { color: #0033ff; font: 600 var(--odi-font-24, 24px)/1.35 Pretendard, sans-serif; display: flex; align-items: center; gap: 16px; }
	.qa-workspace > aside h3 img { width: 37px; height: 37px; }
	.qa-workspace > aside > p { color: #000; font: 400 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; }
	.qa-workspace > aside .suggested-answer { background: #e8eaff; text-align: left; }
	.qa-workspace > aside .suggested-answer p { color: #000; font: 400 var(--odi-font-20, 20px)/1.6 Pretendard, sans-serif; letter-spacing: -0.06em; }
	.suggested-answer h4 { color: #030812; font: 500 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; }
	.unavailable-practice { min-height: 60px; color: #616678; background: #fff; border: 1px solid #caced9; border-radius: 8px; font: 500 var(--odi-font-20, 18px)/1.35 Pretendard, sans-serif; cursor: default; }
	.qa-chat-composer { margin-top: auto; min-height: 153px; padding: 18px; border: 1px solid #caced9; border-radius: 20px; display: grid; justify-items: end; gap: 8px; }
	.qa-chat-composer textarea { min-height: 63px; padding: 0; width: 100%; border: 0; background: transparent; resize: none; color: #616678; font: 500 var(--odi-font-19, 18px)/1.35 Pretendard, sans-serif; }
	.qa-chat-composer button { width: 44px; height: 44px; border-radius: 50%; display: grid; place-items: center; background: #caced9; cursor: default; }
	.qa-chat-composer button img { width: 24px; height: 24px; }
	@container (min-width: 1101px) {
		.report-v3[data-active-tab='qa'] .tab-heading {
			min-height: 132px;
			margin-top: 7px;
		}
		.report-v3[data-active-tab='qa'] .tab-heading h2 { font: 600 var(--odi-font-48, 48px)/1.35 Pretendard, sans-serif; letter-spacing: -.01em; }
		.report-v3[data-active-tab='qa'] .tab-heading p { font: 400 var(--odi-font-28, 28px)/1.35 Pretendard, sans-serif; letter-spacing: -.01em; color: #000; }
		.qa-workspace {
			grid-template-columns: minmax(0, 1fr) minmax(230px, 25.13%);
			gap: 44px;
		}
		.qa-main { gap: 28px; }
		.qa-question-tabs { margin-inline: 3px 4px; }
		.qa-question-tabs button { min-height: 156px; }
		.qa-question-tabs button:first-child strong { max-width: 212px; }
		.qa-question-tabs button strong { max-width: 234px; }
		.qa-main > .qa-detail-card {
			min-height: 819px;
			margin-top: 22px;
			align-content: start;
			padding: 42px 35px 33px 36px;
			gap: 56px;
		}
		.qa-answer-group .answer-content { margin-top: 18px; }
		.qa-feedback-group .question-scores { margin-top: 12px; padding-inline-start: 13px; }
		.qa-feedback-grid { margin-inline-end: 9px; }
		.qa-closed-question { margin-top: -8px; }
		.qa-workspace > aside {
			align-self: stretch;
			margin-top: -7px;
			padding: 36px 18px 25px 19px;
		}
		.qa-workspace > aside > h3, .qa-workspace > aside > p { margin-inline: 12px 18px; }
		.qa-workspace > aside .suggested-answer { margin-top: auto; min-height: 472px; padding: 24px 19px 20px; align-content: start; }
		.qa-workspace > aside .suggested-answer + .qa-chat-composer { margin-top: 60px; }
		.qa-workspace > aside .unavailable-practice { width: min(100%, 302px); }
		.answer-content :global(details:not([open])) { position: absolute; inset-block-start: 100%; inset-inline-end: 12px; }
	}
	.qa-question-group > header {
		display: grid;
		grid-template-columns: 40px minmax(0, 1fr) auto 24px;
		gap: 12px;
		align-items: center;
	}
	.qa-question-group > header > span {
		width: 40px;
		height: 40px;
		display: grid;
		place-items: center;
		border-radius: 50%;
		background: #0033ff;
		color: #fff;
		font: 500 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif;
		letter-spacing: -0.05em;
	}
	.qa-question-group > header h3 {
		min-width: 0;
		overflow-wrap: anywhere;
		word-break: keep-all;
		font: 500 var(--odi-font-26, 26px)/1.35 Pretendard, sans-serif;
		letter-spacing: -0.05em;
		color: #000;
	}
	.qa-question-group > header time {
		color: #7c8292;
		font: 400 var(--odi-font-18, 18px)/1.35 Pretendard, sans-serif;
		letter-spacing: -0.05em;
	}
	.qa-question-group > header .qa-bookmark {
		grid-column: 4;
		width: 22px;
		height: 22px;
		cursor: default;
	}
	.qa-question-group > header .qa-bookmark img { width: 22px; height: 22px; }
	.qa-question-group > header .qa-bookmark:enabled, .unavailable-practice:enabled { cursor: pointer; }
	.unavailable-practice:enabled { color: var(--primary); border-color: var(--primary); }
	.qa-question-group > header .qa-bookmark[aria-pressed="true"] { background: var(--blue-light, #e9efff); outline: 2px solid var(--primary); border-radius: 4px; }
	.question-intent {
		padding: 18px 21px;
		min-height: 62px;
		display: flex;
		gap: 28px;
		border-radius: 8px;
		background: #e6ebff;
		font: 400 var(--odi-font-18, 18px)/1.35 Pretendard, sans-serif;
		letter-spacing: -0.05em;
		color: #000;
	}
	.question-intent { overflow-wrap: anywhere; }
	.question-intent strong {
		color: #0033ff;
		white-space: nowrap;
	}
	.answer-title {
		display: flex;
		align-items: center;
		gap: 10px;
		font: 600 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif;
		letter-spacing: -0.05em;
	}
	.answer-title span {
		color: #696969;
		font: 400 var(--odi-font-18, 18px)/1.35 Pretendard, sans-serif;
	}
	.answer-transcript {
		padding: 0 12px;
		max-width: 904px;
		color: #000;
		font: 400 var(--odi-font-24, 24px)/1.35 Pretendard, sans-serif;
		letter-spacing: -0.02em;
		text-align: left;
		overflow-wrap: anywhere;
		white-space: pre-wrap;
	}
	.answer-content { position: relative; display: grid; gap: 8px; }
	.qa-feedback-grid > div {
		display: grid;
		grid-template-columns: 30px minmax(0, 1fr);
		gap: 12px;
		align-items: start;
	}
	.qa-feedback-grid i { width: 30px; height: 30px; }
	.qa-feedback-grid img {
		width: 22px;
		height: 22px;
	}
	.qa-feedback-copy { display: grid; gap: 8px; }
	.qa-feedback-grid p {
		text-align: left;
	}
	.question-scores {
		display: grid;
		grid-template-columns: repeat(3, minmax(100px, 145px)) minmax(200px, 1fr);
		gap: 12px;
		align-items: stretch;
	}
	.question-scores > div { min-height: 113px; padding: 16px 28px; gap: 4px; border-color: #caced9; border-radius: 12px; }
	.question-scores span, .question-scores small { font-size: var(--odi-font-18, 18px); letter-spacing: -0.01em; }
	.question-scores strong { font-size: var(--odi-font-32, 32px); }
	.question-scores .primary-action { justify-self: end; align-self: end; width: min(100%, 302px); min-height: 60px; font: 600 var(--odi-font-20, 20px)/1.6 Pretendard, sans-serif; letter-spacing: -0.03em; border-radius: 10px; }
	.qa-feedback-group > h4 { font: 600 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; letter-spacing: -0.05em; }
	.qa-answer-group audio { display: block; width: 100%; max-width: 100%; min-width: 0; }
	.qa-detail-card [data-api-gap='report-qa-audio'] { min-height: 71px; padding: 20px; border-radius: 8px; background: #fff; font-size: var(--odi-font-18, 18px); display: grid; align-content: center; }
	.qa-closed-question { display: flex; min-height: 82px; align-items: center; gap: 12px; text-align: left; padding: 18px 36px; border: 0; border-radius: 16px; background: #e1e1e2; box-shadow: inset 0 0 0 1px #f4f5f7, -4px -4px 10px rgb(0 0 0 / 6%), 4px 4px 4px rgb(0 0 0 / 8%); }
	.qa-closed-question .question-number { display: grid; width: 40px; height: 40px; flex: 0 0 40px; place-items: center; border-radius: 50%; background: #0033ff; color: #fff; font: 500 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; letter-spacing: -0.05em; }
	.qa-closed-question strong { flex: 1; min-width: 0; overflow-wrap: anywhere; font: 500 var(--odi-font-26, clamp(16px, 1.5vw, 26px))/1.35 Pretendard, sans-serif; letter-spacing: -0.05em; color: #000; }
	.qa-closed-question time { color: #696969; white-space: nowrap; font: 400 var(--odi-font-18, 18px)/1.35 Pretendard, sans-serif; letter-spacing: -0.05em; }
	.qa-closed-question small { min-width: 90px; text-align: center; border-radius: 8px; padding: 2px 12px; color: #44c699; background: #d4e9e2; white-space: nowrap; font: 500 var(--odi-font-18, 18px)/1.35 Pretendard, sans-serif; }
	.qa-closed-question img { width: 28px; height: 28px; }
	.question-scores .primary-action img {
		width: 24px;
		height: 24px;
		filter: brightness(0) invert(1);
	}
	.suggested-answer {
		padding: 18px 14px;
		display: grid;
		gap: 12px;
		border-radius: 10px;
		background: #fff;
		text-align: center;
	}
	.suggested-answer p {
		color: #3d4150;
		font-size: var(--odi-font-13, 13px);
		line-height: 1.6;
	}
	.summary-qa-card {
		padding: 52px 40px 52px 29px;
		display: grid;
		grid-template-columns: minmax(140px, var(--qa-ring-proportional-width, 278px)) minmax(0, 403px) minmax(0, 1fr);
		gap: 32px;
		align-items: center;
		min-height: 385px;
		border: 1px solid #eceef3;
		border-radius: 16px;
		background: #e1e1e2;
		box-shadow: -4px -4px 10px rgb(0 0 0 / 6%), 4px 4px 4px rgb(0 0 0 / 8%);
	}
	.summary-qa-card :global(.score-ring) { width: min(100%, var(--qa-ring-proportional-width, 278px)); }
	.summary-qa-card h3 { font: 500 var(--odi-font-28, 28px)/1.35 Pretendard, sans-serif; }
	.more-training-toggle {
		min-height: 27px;
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 10px;
		color: #0033ff;
		font: 500 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif;
		margin: 8px 0 -10px;
	}
	.more-training-toggle::before, .more-training-toggle::after { content: ''; flex: 1; height: 1px; background: #dfe2eb; }
	@container (min-width: 1450px) {
		.more-training-toggle { margin-inline: 13px 0; }
		.more-training-toggle::after { flex: 1.07; }
	}
	.training-toggle-icon {
		display: grid;
		width: 24px;
		height: 24px;
		place-items: center;
	}
	.training-toggle-icon img {
		display: block;
		width: 24px;
		height: 24px;
		object-fit: contain;
		transition: transform 0.2s ease;
		transform-origin: center;
	}
	.training-toggle-icon.expanded img {
		transform: rotate(180deg);
	}
	.other-training-title {
		font: 500 var(--odi-font-32, clamp(24px, 2vw, 32px))/1.35 Pretendard, sans-serif;
		letter-spacing: -.01em;
	}
	.primary-action.secondary {
		border: 1px solid #0033ff;
		background: #fff;
		color: #0033ff;
	}

	.qa-feedback-grid {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 24px;
	}

	.qa-feedback-grid > div {
		min-height: 138px;
		padding: 25px 37px 30px 27px;
		border-radius: 18px;
		background: #f2f2ff;
		box-shadow: 0 2px 10px rgb(5 6 50 / 8%);
	}

	.qa-feedback-grid strong {
		font: 600 var(--odi-font-18, 18px)/1.35 Pretendard, sans-serif;
		letter-spacing: -0.05em;
	}

	.qa-feedback-grid p {
		margin: 0;
		color: #030812;
		font: 400 var(--odi-font-18, 18px)/1.4 Pretendard, sans-serif;
		letter-spacing: -0.05em;
	}

	.report-footer {
		padding-top: 10px;
		display: flex;
		justify-content: flex-end;
	}

	.download-action {
		min-height: 48px;
		padding: 0 22px;
		border: 1px solid var(--cool-grey-light-active);
		border-radius: 8px;
		color: var(--text-secondary);
		font-weight: var(--font-medium);
		display: inline-flex;
		align-items: center;
		gap: 8px;
	}

	.download-action img {
		width: 20px;
		height: 20px;
	}

	@container (max-width: 1100px) {
		.metric-cards {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}

		.training-card {
			grid-template-columns: 96px minmax(0, 1fr);
		}

		.training-card .primary-action {
			grid-column: 2;
		}
		.training-card .inline-arrow { position: static; }
		.summary-other-training { position: static; grid-column: 2; justify-self: end; }
		.summary-qa-card { grid-template-columns: minmax(140px, var(--qa-ring-proportional-width, 278px)) minmax(0, 1fr); padding: 26px; }
		.summary-qa-metrics { grid-column: 1 / -1; }

		.qa-summary {
			grid-template-columns: var(--qa-ring-proportional-width, 140px) minmax(0, 1fr);
			min-height: 0;
			gap: 20px;
		}
		.qa-summary-copy ul { margin-top: 18px; gap: 12px; }
		.qa-summary-copy li { font-size: var(--odi-font-20, 17px); }
		.qa-summary h3 { font-size: var(--odi-font-26, 22px); }
		.qa-summary-metrics {
			grid-column: 1 / -1;
		}
		.qa-workspace {
			grid-template-columns: 1fr;
		}
		.question-scores {
			grid-template-columns: repeat(3, minmax(0, 1fr));
		}
		.question-scores .primary-action {
			grid-column: 1 / -1;
		}
	}

	@container (max-width: 760px) {
		.hero {
			grid-template-columns: 1fr;
		}

		.hero-score {
			grid-template-columns: auto auto;
			align-items: center;
		}

		.hero-score p {
			grid-column: 1 / -1;
		}

		.report-tabs {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}

		.metric-cards,
		.feedback-grid,
		.qa-feedback-grid {
			grid-template-columns: 1fr;
		}

		.insight-strip {
			align-items: flex-start;
			flex-direction: column;
			gap: 4px;
		}

		.section-title.with-action {
			align-items: flex-start;
			flex-direction: column;
		}

		.training-card {
			grid-template-columns: 1fr;
		}

		.training-card .primary-action {
			grid-column: 1;
		}
		.summary-other-training { grid-column: 1; }
		.summary-qa-metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
		.summary-qa-metrics dd { font-size: var(--odi-font-36, 28px); }
		.summary-qa-metrics dt, .summary-qa-metrics dd small { font-size: var(--odi-font-20, 16px); }

		.qa-summary {
			grid-template-columns: 1fr;
		}

		.qa-question-tabs,
		.summary-qa-card {
			grid-template-columns: 1fr;
		}
		.qa-summary :global(.score-ring), .summary-qa-card :global(.score-ring) { justify-self: center; }
		.qa-closed-question { padding: 12px; gap: 8px; flex-wrap: wrap; }
		.qa-closed-question strong { flex-basis: calc(100% - 50px); }
		.question-scores strong { font-size: var(--odi-font-32, 24px); }
		.question-scores span, .question-scores small { font-size: var(--odi-font-18, 14px); }
	}

	@container (max-width: 480px) {
		.back-link { width: auto; max-width: calc(100% - 18px); }
		.hero {
			min-height: 0;
			padding: 20px 16px;
			gap: 18px;
			border-radius: 18px;
		}
		.hero-copy > p { font-size: var(--odi-font-20, 16px); line-height: 1.35; }
		.hero-score {
			grid-template-columns: minmax(0, 1fr) minmax(0, 45%);
			align-items: center;
			gap: 6px 8px;
			margin-top: 0;
		}
		.hero-score > div { grid-row: span 2; align-items: baseline; gap: 6px; }
		.hero-score strong { font-size: var(--odi-font-150, clamp(48px, 17cqi, 70px)); }
		.hero-score span { font-size: var(--odi-font-32, 20px); padding-bottom: 0; }
		.hero-score em, .hero-score p { grid-column: 2; margin: 0; font-size: var(--odi-font-20, 14px); }
		.hero-score em { padding: 4px 12px; line-height: 1.35; }
		.hero-score p { overflow-wrap: anywhere; }
		.hero-score b { margin-left: 4px; }

		.meta-row,
		.file-row {
			align-items: flex-start;
			flex-direction: column;
		}

		.meta-row {
			flex-direction: row;
			align-items: center;
			margin-top: 12px;
			gap: 8px 12px;
			font-size: var(--odi-font-20, 15px);
		}
		.meta-row > span:last-child { flex-basis: 100%; }
		.meta-row img { width: 18px; height: 18px; }
		.file-row { margin-top: 12px; font-size: var(--report-attachment-size, var(--odi-font-18, 14px)); overflow-wrap: anywhere; }

		.file-row strong {
			margin-right: 0;
		}

		.file-row i {
			display: none;
		}

		.report-tabs {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.report-tabs button { min-height: 48px; overflow-wrap: anywhere; }
		.report-tabs button:last-child:nth-child(odd) { grid-column: 1 / -1; }

		.training-symbol {
			width: 76px;
			height: 76px;
		}
		.training-copy > div { flex-wrap: wrap; }
		.training-card .primary-action { padding-inline: 12px; gap: 10px; }
		.summary-qa-card, .qa-summary { padding: 16px; gap: 22px; }
		.qa-summary :global(.score-ring), .summary-qa-card :global(.score-ring) { max-width: 220px; }
		.summary-qa-metrics > div, .qa-summary-metrics > div { padding: 12px; min-height: 104px; }
		.summary-qa-metrics dd { white-space: normal; overflow-wrap: anywhere; }
		.qa-summary-metrics strong { font-size: var(--odi-font-36, 28px); }
		.qa-summary-metrics span, .qa-summary-metrics small { font-size: var(--odi-font-20, 16px); }
		.qa-detail-card { min-width: 0; padding: 16px; }
		.qa-question-group > header {
			grid-template-columns: 40px minmax(0, 1fr) 24px;
			gap: 8px;
		}
		.qa-question-group > header > span { grid-column: 1; grid-row: 1; }
		.qa-question-group > header h3 { grid-column: 2; grid-row: 1; font-size: var(--odi-font-26, 20px); word-break: keep-all; overflow-wrap: anywhere; }
		.qa-question-group > header time { grid-column: 2; grid-row: 2; font-size: var(--odi-font-18, 16px); }
		.qa-question-group > header .qa-bookmark { grid-column: 3; grid-row: 1; }
		.question-intent { flex-direction: column; gap: 8px; padding: 14px; }
		.answer-title { flex-wrap: wrap; }
		.answer-transcript { padding-inline: 0; font-size: var(--odi-font-24, 18px); }
		.question-scores { grid-template-columns: minmax(0, 1fr); }
		.question-scores > div { min-height: 80px; padding: 14px; }
	}

	@media (max-height: 850px) and (min-width: 641px) {
		.back-link { margin-bottom: 12px; font-size: var(--odi-font-20, 16px); }
		.hero { min-height: 0; padding: 24px clamp(20px, 3vw, 44px); gap: 20px; border-radius: 24px; }
		.hero-copy > p { margin-bottom: 4px; font-size: var(--odi-font-20, 16px); line-height: 1.35; }
		.hero h1 { font-size: var(--odi-font-44, clamp(24px, 2.6vw, 36px)); }
		.meta-row { margin-top: 12px; gap: 8px 20px; font-size: var(--odi-font-20, 16px); }
		.meta-row > span:first-child, .meta-row > span:nth-child(2) { min-width: 0; }
		.file-row { margin-top: 15px; font-size: var(--report-attachment-size, var(--odi-font-18, 15px)); overflow-wrap: anywhere; }
		.file-row strong { margin-right: 8px; }
		.hero-score { margin-top: 0; }
		.hero-score > div { align-items: baseline; gap: 12px; }
		.hero-score strong { font-size: var(--odi-font-150, clamp(62px, 7vw, 108px)); line-height: 1.1; }
		.hero-score span { margin-top: 0; padding-bottom: 0; font-size: var(--odi-font-32, 24px); }
		.hero-score em { margin: 4px 0 0; padding: 4px 16px; font-size: var(--odi-font-20, 16px); line-height: 1.35; }
		.hero-score p { margin: 8px 0 0; font-size: var(--odi-font-20, 16px); }
		.evaluation-notice { padding: 12px 16px; margin-bottom: 8px; }
		.report-tabs { margin-top: 16px; }
		.report-tabs button { min-height: 48px; padding: 8px; }
		.v3-tab-panel { margin-top: 20px; gap: 24px; }
	}

	@media (max-width: 900px) {
		.report-v3[data-active-tab] .report-tabs { margin-inline-start: 52px; }
		.back-link {
			margin-inline-start: 52px;
			width: fit-content;
			max-width: calc(100% - 52px);
			overflow-wrap: anywhere;
		}
	}

	@media print {
		.back-link,
		.report-tabs,
		.report-footer,
		.text-action,
		.primary-action {
			display: none;
		}

		.report-v3 {
			width: 100%;
		}
	}
	@container (min-width: 1000px) and (max-width: 1100px) {
		.metric-cards { grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 16px; }
		.training-card {
			min-height: 194px;
			grid-template-columns: minmax(96px, 130px) minmax(0, 1fr) minmax(200px, 27%);
			gap: 20px;
			padding: 20px 24px;
		}
		.training-card .primary-action { grid-column: 3; min-height: 52px; padding-inline: 12px; }
		.training-card .inline-arrow { position: static; }
		.training-copy > div { flex-wrap: wrap; margin-top: 8px; gap: 8px; }
		.summary-other-training { grid-column: 2 / 4; justify-self: end; font-size: var(--odi-font-20, 16px); gap: 8px; }
		.summary-qa-card {
			grid-template-columns: minmax(120px, var(--qa-ring-proportional-width, 17%)) minmax(0, 1fr) minmax(0, 49%);
			min-height: 270px;
			padding: 22px;
			gap: 16px;
		}
		.summary-qa-card h3 { font-size: var(--odi-font-28, 20px); }
		.summary-qa-metrics { grid-column: auto; gap: 8px; align-self: center; }
		.summary-qa-metrics > div { min-height: 102px; gap: 6px; padding: 10px; }
		.summary-qa-metrics dt, .summary-qa-metrics dd small { font-size: var(--odi-font-20, 14px); }
		.summary-qa-metrics dd { font-size: var(--odi-font-36, 24px); white-space: normal; overflow-wrap: anywhere; }
		.qa-workspace { grid-template-columns: minmax(0, 1fr) minmax(220px, 24%); gap: 18px; }
		.qa-workspace > aside { min-width: 0; padding: 16px; }
		.qa-workspace > aside h3 { font-size: var(--odi-font-24, 20px); gap: 8px; }
		.qa-workspace > aside h3 img { width: 27px; height: 27px; flex: 0 0 27px; }
		.qa-workspace > aside > p, .qa-workspace > aside .suggested-answer p { font-size: var(--odi-font-20, 16px); overflow-wrap: anywhere; }
		.qa-question-tabs { gap: 12px; }
		.qa-question-tabs button { padding: 12px; grid-template-columns: 36px minmax(0, 1fr); gap: 6px 10px; }
		.qa-question-tabs button > span { width: 36px; height: 36px; font-size: var(--odi-font-20, 16px); }
		.qa-question-tabs button strong { font-size: var(--odi-font-20, 16px); }
		.qa-question-tabs button small { min-width: 0; font-size: var(--odi-font-18, 13px); max-width: 100%; }
		.qa-detail-card { padding: 20px; gap: 18px; }
		.qa-feedback-grid { gap: 12px; }
		.qa-feedback-grid > div { padding: 16px; }
		.qa-feedback-grid p { font-size: var(--odi-font-18, 16px); }
		.question-scores > div { padding: 12px; }
	}
</style>
