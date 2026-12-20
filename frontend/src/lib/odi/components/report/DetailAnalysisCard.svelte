<script lang="ts">
	import { localizeMetricText } from './reportViewModel';
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import MetricBadge from './MetricBadge.svelte';
	import ReportEvidenceDisclosure from './ReportEvidenceDisclosure.svelte';
	import {
		contentMetricLabel,
		deliveryMetricLabel,
		scoreGrade,
		scoreGradeType
	} from './reportUtils';
	import type { ReportDetailMetric, ReportFeedback } from './reportTypes';
	import { indexReportEvidence } from './reportViewModel';
	import { practiceIcon } from '$lib/odi/icons/practice';
	import detailChevron from '$lib/odi/icons/report-v3/detail-chevron.svg';
	import {
		reportDetailCoaching,
		reportDetailEvidence,
		reportDetailInterpretation,
		figmaChevronDown
	} from '$lib/odi/icons';

	let { feedback, variant = 'default' }: { feedback: ReportFeedback; variant?: 'default' | 'v3' } = $props();

	const detail = $derived(feedback.detail_analysis ?? {});
	const evidenceById = $derived(indexReportEvidence(feedback));
	let expanded = $state<Record<string, boolean>>({});

	const legacyContentKeys = [
		'central_message',
		'organization',
		'supporting_material',
		'cer_validity',
		'language_clarity'
	];
	const legacyDeliveryKeys = [
		'gaze_delivery',
		'vocal_delivery',
		'pronunciation',
		'filler_words',
		'time_management'
	];
	const labels: Record<string, string> = {
		message_clarity: '메시지 명확성',
		structure_flow: '발표 구조와 흐름',
		evidence_use: '근거와 자료 활용',
		claim_evidence_link: '주장 - 근거 연결성',
		vocabulary_expression: '어휘 및 표현 적절성',
		gaze: '시선 처리',
		speech_rate: '발화 속도',
		central_message: '메시지 명확성',
		organization: '발표 구조와 흐름',
		supporting_material: '근거와 자료 활용',
		cer_validity: '주장 - 근거 연결성',
		language_clarity: '어휘 및 표현 적절성',
		gaze_delivery: '시선 처리',
		vocal_delivery: '발화 속도',
		pronunciation: '발음 정확도',
		filler_words: '습관어 사용',
		time_management: '시간 운영'
	};

	function legacyMetrics(
		keys: string[],
		source: Record<string, number> = {}
	): ReportDetailMetric[] {
		return keys.map((key) => ({
			id: key,
			label:
				labels[key] ??
				(source === detail.content_analysis ? contentMetricLabel(key) : deliveryMetricLabel(key)),
			score: Number.isFinite(source[key]) ? source[key] : null,
			status: Number.isFinite(source[key]) ? 'available' : 'unavailable'
		}));
	}

	function metricLabel(metric: ReportDetailMetric) {
		return metric.label && metric.label !== metric.id ? metric.label : labels[metric.id] ?? metric.id;
	}

	function evidenceSummary(metric: ReportDetailMetric) {
		const summaries = (metric.evidence_ids ?? []).flatMap((id) => {
			const evidence = evidenceById.get(id);
			return evidence?.kind === 'presentation' && evidence.segment.evaluation_summary
				? [evidence.segment.evaluation_summary] : [];
		});
		return [...new Set(summaries)].join(' ');
	}

	const contentMetrics = $derived(
		detail.content_metrics?.length
			? detail.content_metrics
			: legacyMetrics(legacyContentKeys, detail.content_analysis)
	);
	const deliveryMetrics = $derived(
		detail.delivery_metrics?.length
			? detail.delivery_metrics
			: legacyMetrics(legacyDeliveryKeys, detail.delivery_analysis)
	);

	function toggle(key: string) {
		expanded = { ...expanded, [key]: !expanded[key] };
	}

	function rowFlag(id: string) {
		const legacyExerciseIds: Record<string, string> = {
			central_message: 'message_clarity', organization: 'structure_flow',
			supporting_material: 'evidence_use', cer_validity: 'claim_evidence_link',
			language_clarity: 'vocabulary_expression', gaze_delivery: 'gaze', vocal_delivery: 'speech_rate'
		};
		return practiceIcon(legacyExerciseIds[id] ?? id);
	}
</script>

<div class="detail-analysis">
	{#if contentMetrics.length === 0 && deliveryMetrics.length === 0}
		<div class="analysis-empty">{tr($siteLocale, "세부 분석 데이터가 아직 생성되지 않았습니다.")}</div>
	{:else}
		<div class="analysis-columns">
			{#each [{ title: tr($siteLocale, "내용 구성"), metrics: contentMetrics }, { title: tr($siteLocale, "전달 방식"), metrics: deliveryMetrics }] as group}
				<section>
					<h3>{group.title}</h3>
					<div class="metric-list">
						{#each group.metrics as metric (metric.id)}
							<article
								class:open={expanded[metric.id]}
								class:unavailable={metric.score === null || metric.score === undefined}
								class="metric-item"
							>
								<button
									class="metric-row"
									type="button"
									aria-expanded={Boolean(expanded[metric.id])}
									onclick={() => toggle(metric.id)}
								>
									<img class="row-flag" src={rowFlag(metric.id)} alt="" />
									<strong class="metric-name">{tr($siteLocale, metricLabel(metric))}</strong>
									<span class="metric-score"
										>{metric.score ?? '—'}<small
											>{metric.score !== null && metric.score !== undefined ? '/100' : ''}</small
										></span
									>
									<span class="progress" aria-hidden="true"><i style:width={`${Math.max(0, Math.min(100, metric.score ?? 0))}%`}></i></span>
									{#if metric.score !== null && metric.score !== undefined}
										<MetricBadge
											label={tr($siteLocale, scoreGrade(metric.score))}
											type={scoreGradeType(metric.score)}
										/>
									{:else}
										<span class="unavailable-badge">{tr($siteLocale, "평가 불가")}</span>
									{/if}
									<span class="chevron" aria-hidden="true"
										><img src={variant === 'v3' ? detailChevron : figmaChevronDown} alt="" /></span
									>
								</button>

								{#if expanded[metric.id]}
									<div class="metric-detail">
										<div>
											<img src={reportDetailInterpretation} alt="" /><strong>{tr($siteLocale, "종합 해석")}</strong>
											<p>
												{localizeMetricText(metric.reason ?? metric.summary ??
													(metric.score === null || metric.score === undefined
														? tr($siteLocale, "현재 입력으로 평가할 수 없습니다.")
														: `${scoreGrade(metric.score)} 수준으로 평가된 항목입니다.`), label => tr($siteLocale, label))}
											</p>
										</div>
										<div>
											<img src={reportDetailEvidence} alt="" /><strong>{tr($siteLocale, "평가 근거")}</strong>
											{#if metric.evidence_ids?.length}
												<div class="metric-evidence">
													<ReportEvidenceDisclosure
														evidenceIds={metric.evidence_ids}
														{evidenceById}
															summaryText={evidenceSummary(metric)}
													/>
												</div>
											{:else}
												<p>{tr($siteLocale, '연결된 근거가 없습니다.')}</p>
											{/if}
										</div>
										<div>
											<img src={reportDetailCoaching} alt="" /><strong>{tr($siteLocale, "코칭 제안")}</strong>
											<p class="coaching">
												{localizeMetricText(metric.coaching ?? tr($siteLocale, "평가 가능한 근거가 수집된 뒤 코칭 제안을 제공합니다."), label => tr($siteLocale, label))}
											</p>
										</div>
									</div>
								{/if}
							</article>
						{/each}
					</div>
				</section>
			{/each}
		</div>
	{/if}
</div>

<style>
	.progress i { transform-origin: left center; animation: detail-score 350ms ease-out; transition: width 350ms ease-out; }
	@keyframes detail-score { from { transform: scaleX(0); } }
	@media (prefers-reduced-motion: reduce) {
		.progress i { animation: none; transition: none; }
		.chevron img { transition: none; }
	}
	.detail-analysis {
		width: 100%;
	}
	.analysis-columns {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 36px;
	}
	.analysis-columns section {
		min-width: 0;
		display: grid;
		align-content: start;
		gap: 24px;
	}
	h3 {
		color: #030812;
		font-size: var(--odi-font-28, 28px);
		font-weight: 700;
		letter-spacing: -0.01em;
	}
	.metric-list {
		display: grid;
		gap: 14px;
	}
	.metric-item {
		overflow: hidden;
		border: 1px solid #caced9;
		border-radius: 10px;
		background: #fff;
	}
	.metric-row {
		width: 100%;
		min-height: 74px;
		padding: 16px 18px;
		display: grid;
		grid-template-columns: 30px minmax(150px, 1fr) 74px minmax(80px, 150px) auto 22px;
		gap: 12px;
		align-items: center;
		color: #030812;
		text-align: left;
	}
	.row-flag {
		width: 28px;
		height: 28px;
		object-fit: contain;
	}
	.metric-name {
		min-width: 0;
		font-size: var(--odi-font-18, 18px);
		font-weight: 700;
	}
	.metric-score {
		font-size: var(--odi-font-20, 20px);
		font-weight: 700;
		white-space: nowrap;
	}
	.metric-score small {
		margin-left: 4px;
		color: #81838f;
		font-size: var(--odi-font-13, 13px);
		font-weight: 500;
	}
	.progress {
		height: 4px;
		overflow: hidden;
		border-radius: 999px;
		background: #e2e4eb;
	}
	.progress i {
		display: block;
		height: 100%;
		border-radius: inherit;
		background: #0033ff;
	}
	.unavailable-badge {
		padding: 5px 9px;
		border-radius: 999px;
		background: #f4f5f7;
		color: #81838f;
		font-size: var(--odi-font-12, 12px);
		white-space: nowrap;
	}
	.chevron {
		display: grid;
		width: 24px;
		height: 24px;
		place-items: center;
	}
	.chevron img {
		display: block;
		width: 24px;
		height: 24px;
		object-fit: contain;
		transition: transform 0.2s ease;
		transform-origin: center;
	}
	.metric-item.open .chevron img {
		transform: rotate(180deg);
	}
	.metric-item.open .metric-row {
		border-bottom: 1px solid #e2e4eb;
	}
	.metric-item.unavailable .progress {
		opacity: 0.45;
	}
	.metric-detail {
		padding: 26px 34px 30px 40px;
		display: grid;
		gap: 22px;
		background: #fff;
	}
	.metric-detail > div {
		display: grid;
		grid-template-columns: 28px 112px minmax(0, 1fr);
		gap: 16px;
		align-items: start;
	}
	.metric-detail img {
		width: 28px;
		height: 28px;
		object-fit: contain;
	}
	.metric-detail strong {
		color: #030812;
		font-size: var(--odi-font-16, 16px);
		line-height: var(--odi-font-28, 28px);
	}
	.metric-detail p {
		min-width: 0;
		overflow-wrap: anywhere;
		color: #81838f;
		font-size: var(--odi-font-15, 15px);
		line-height: 1.55;
		white-space: pre-line;
	}
	.metric-detail p.coaching {
		color: #0033ff;
		font-weight: 600;
	}
	.analysis-empty {
		min-height: 260px;
		display: grid;
		place-items: center;
		border: 1px dashed #caced9;
		border-radius: 10px;
		color: #616678;
	}
	:global(.report-v3) h3 { font-size: var(--odi-font-32, 28px); }
	:global(.report-v3) .metric-name { font-size: var(--odi-font-24, 18px); }
	:global(.report-v3) .metric-score { font-size: var(--odi-font-28-48, 20px); }
	:global(.report-v3) .metric-score small { font-size: var(--odi-font-19-94, 13px); }
	:global(.report-v3) .metric-row :global(.badge) { font-size: var(--odi-font-19-94, 14px); }
	:global(.report-v3) .metric-detail strong { font-size: var(--odi-font-20, 16px); }
	:global(.report-v3) .metric-detail p { font-size: var(--odi-font-20, 15px); }
	:global(.report-v3) .metric-detail .metric-evidence :global(.summary-text) { font-size: var(--odi-font-20, 15px); }

	@container (min-width: 1450px) {
		:global(.report-v3) .analysis-columns {
			margin-inline-start: 3px;
			gap: 28px;
		}
		:global(.report-v3) .analysis-columns section { gap: 16px; }
		:global(.report-v3) h3 { margin-inline-start: 4px; font: 700 var(--odi-font-32, 32px)/1.35 Pretendard, sans-serif; }
		:global(.report-v3) .metric-list { gap: 11px; }
		:global(.report-v3) .metric-item { border-color: #d4d6e2; border-radius: 11.4px; }
		:global(.report-v3) .metric-row {
			min-height: 75px;
			padding: 10px 33px 10px 27px;
			grid-template-columns: 40px minmax(0, 1fr) 84px minmax(0, 196.5px) minmax(60px, auto) 22px;
			gap: 16px;
		}
		:global(.report-v3) .row-flag { width: 40px; height: 40px; }
		:global(.report-v3) .metric-name { font: 700 var(--odi-font-24, 24px)/1.2 Pretendard, sans-serif; letter-spacing: -0.01em; }
		:global(.report-v3) .metric-score { font: 600 var(--odi-font-28-48, 28.48px)/1.2 Pretendard, sans-serif; letter-spacing: -0.01em; }
		:global(.report-v3) .metric-score small { font-size: var(--odi-font-19-94, 19.94px); line-height: 1.2; }
		:global(.report-v3) .metric-row :global(.badge) { height: 34.18px; min-width: 59.81px; font: 500 var(--odi-font-19-94, 19.94px)/1.2 Pretendard, sans-serif; letter-spacing: -0.01em; margin-left: 2px; }
		:global(.report-v3) .chevron { position: relative; transform: translateX(3px); }
		:global(.report-v3) .chevron img { position: absolute; inset: 50% auto auto 50%; translate: -50% -50%; width: 24.207px; height: 14.24px; max-width: none; }
		:global(.report-v3) .metric-detail { padding: 22px 21px 30px 40px; gap: 24px; }
		:global(.report-v3) .metric-detail > div { grid-template-columns: 28px 97px minmax(0, 1fr); }
		:global(.report-v3) .metric-detail strong { font: 700 var(--odi-font-20, 20px)/1.2 Pretendard, sans-serif; letter-spacing: -0.01em; margin-top: 2px; }
		:global(.report-v3) .metric-detail p { font: 500 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; letter-spacing: -0.01em; }
		:global(.report-v3) .metric-detail .metric-evidence :global(.summary-text) { font: 500 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; letter-spacing: -0.01em; }
	}
	@container (max-width: 980px) {
		.analysis-columns {
			grid-template-columns: 1fr;
		}
	}
	@container (max-width: 650px) {
		.metric-row {
			grid-template-columns: 28px minmax(0, 1fr) auto 20px;
		}
		.progress,
		.metric-row :global(.badge),
		.metric-item.unavailable .metric-score {
			display: none;
		}
		.metric-detail > div {
			grid-template-columns: 24px 1fr;
		}
		.metric-detail p,
		.metric-evidence {
			grid-column: 2;
		}
	}
</style>
