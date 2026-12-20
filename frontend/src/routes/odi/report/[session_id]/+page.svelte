<!-- src/routes/report/[session_id]/+page.svelte -->

<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import { locale, copy } from "$lib/odi/i18n";
	import { goto } from '$app/navigation';
	import { page } from '$app/state';
	import { odiuser, session } from '$lib/odi/stores';
	import ReportPageView from '$lib/odi/components/report/ReportPageView.svelte';
	import ReportPageViewV1 from '$lib/odi/components/report/ReportPageViewV1.svelte';
	import ReportPageViewV3 from '$lib/odi/components/report/ReportPageViewV3.svelte';
	import {
		resolveReportViewVersion,
		resolveTimelineVideoPreference
	} from '$lib/odi/components/report/reportPreferences';

	import type { ReportSession } from '$lib/odi/components/report/reportTypes';

	let reportSession = $state(null as ReportSession | null);
	let loading = $state(true);
	let errorMessage = $state('');
	let retryingEvaluation = $state(false);
	let retryEvaluationError = $state('');
	let retryRequestId: string | undefined;

	const sessionId = $derived(page.params.session_id ?? '');
	const reportViewVersion = $derived(
		resolveReportViewVersion($odiuser?.config?.preferences?.report_view_version)
	);
	const showTimelineVideo = $derived(
		resolveTimelineVideoPreference($odiuser?.config?.preferences?.show_timeline_video)
	);
	let requestVersion = 0;
	const sessionIdPattern = /^[A-Za-z0-9_-]{1,128}$/;

	async function loadReport(targetSessionId = sessionId) {
		const version = ++requestVersion;
		reportSession = null;
		loading = true;
		errorMessage = '';
		retryingEvaluation = false;
		retryEvaluationError = '';
		retryRequestId = undefined;

		try {
			if (!targetSessionId) throw new Error('세션 ID가 없습니다.');
			if (!sessionIdPattern.test(targetSessionId)) {
				throw new Error('올바르지 않은 세션 주소입니다. 이전 리포트 목록에서 다시 선택해 주세요.');
			}
			const result = await session.getReport(targetSessionId);
			if (version !== requestVersion) return;
			reportSession = result as unknown as ReportSession;
			if (reportSession.feedback?.evaluation?.status === 'retrying') void waitForEvaluation(targetSessionId, version);
		} catch (error) {
			if (version !== requestVersion) return;
			errorMessage = error instanceof Error ? error.message : '리포트를 불러오지 못했습니다.';
		} finally {
			if (version === requestVersion) loading = false;
		}
	}


	async function refreshEvaluation(target: string, version: number) {
		const updated = await session.getReport(target) as unknown as ReportSession;
		if (version === requestVersion) reportSession = updated;
		return updated.feedback?.evaluation;
	}

	async function waitForEvaluation(target: string, version: number) {
		retryingEvaluation = true;
		try {
			for (let attempt = 0; attempt < 60 && version === requestVersion; attempt++) {
				await new Promise(resolve => setTimeout(resolve, 2000));
				if (version !== requestVersion) return;
				const evaluation = await refreshEvaluation(target, version);
				if (evaluation?.status !== 'retrying') { retryRequestId = undefined; return; }
			}
		} catch {
			if (version === requestVersion) retryEvaluationError = copy($locale, '재평가 상태를 불러오지 못했습니다.');
		} finally {
			if (version === requestVersion) retryingEvaluation = false;
		}
	}

	async function retryEvaluation() {
		const target = reportSession;
		if (!target?.report_retry_pin || retryingEvaluation) return;
		const version = requestVersion;
		retryingEvaluation = true;
		retryEvaluationError = '';
		retryRequestId ??= crypto.randomUUID();
		try {
			await session.retryReport(target.report_retry_pin, 0, 0, retryRequestId);
			retryRequestId = undefined;
		} catch {
			if (version !== requestVersion) return;
			retryEvaluationError = copy($locale, '재평가 요청을 완료하지 못했습니다. 다시 시도해 주세요.');
		}
		if (version !== requestVersion) return;
		try {
			const evaluation = await refreshEvaluation(target.session_id, version);
			if (evaluation?.status === 'retrying') {
				retryEvaluationError = '';
				await waitForEvaluation(target.session_id, version);
			} else if (evaluation?.status === 'complete') {
				retryEvaluationError = '';
				retryRequestId = undefined;
			}
		} catch {
			if (version === requestVersion) retryEvaluationError = copy($locale, '재평가 상태를 불러오지 못했습니다.');
		} finally {
			if (version === requestVersion) retryingEvaluation = false;
		}
	}

	$effect(() => {
		const targetSessionId = sessionId;
		void loadReport(targetSessionId);

		return () => {
			requestVersion += 1;
		};
	});

	function openPreviousReports() {
		goto('/report');
	}

	function downloadReport() {
		window.print();
	}

	function startTraining() {
		goto('/practice');
	}
</script>

<main class="report-page">
	{#if loading}
		<div class="state-card">
			<p class="text-caption-main">{copy($locale, "리포트를 불러오는 중입니다.")}</p>
		</div>
	{:else if errorMessage}
		<div class="state-card error">
			<p class="text-caption-main">{errorMessage}</p>

			<div class="state-actions">
				<button type="button" class="retry-button clickable" onclick={() => void loadReport()}
					>{copy($locale, "다시 시도")}</button
				>
				<button type="button" class="back-button clickable" onclick={() => goto('/')}
					>{copy($locale, "홈으로 이동하기")}</button
				>
			</div>
		</div>
	{:else if reportSession}
		{#if reportSession.feedback?.version === 'fixed-demo-v1'}
			<p class="demo-report-note" role="status">
				<strong>{copy($locale, "체험 시연 리포트")}</strong> {tr($siteLocale, "· 고정된 예시 피드백입니다. 실제 AI 분석 사건으로 연습을 만들거나 평가 변화의 근거로 사용하지 마세요.")}
			</p>
		{/if}
		{#if reportViewVersion === 'v1'}
			<ReportPageViewV1
				session={reportSession}
				{showTimelineVideo}
				onOpenPrevious={openPreviousReports}
				onDownload={downloadReport}
				onStartTraining={startTraining}
			/>
		{:else if reportViewVersion === 'v2'}
			<ReportPageView
				session={reportSession}
				{showTimelineVideo}
				onOpenPrevious={openPreviousReports}
				onDownload={downloadReport}
				onStartTraining={startTraining}
			/>
		{:else}
			<ReportPageViewV3
				session={reportSession}
				{showTimelineVideo}
				onOpenPrevious={openPreviousReports}
				onDownload={downloadReport}
				onStartTraining={startTraining}
				onRetryEvaluation={retryEvaluation}
				{retryingEvaluation}
				{retryEvaluationError}
			/>
		{/if}
	{/if}
</main>

<style>
	.report-page {
		width: 100%;
		min-width: 0;
		min-height: 100vh;
		padding: var(--odi-page-padding-top) var(--odi-page-padding-inline)
			var(--odi-page-padding-bottom);
		background: var(--surface);
	}

	.report-page:has(:global([data-report-version='v3'])) {
		padding: 51px calc(clamp(18px, 2.865vw, 55px) + 1px) 48px clamp(18px, 2.865vw, 55px);
	}

	.demo-report-note {
		max-width: 1100px;
		margin: 0 auto var(--space-5);
		padding: var(--space-4) var(--space-5);
		border: 1px solid var(--text-secondary);
		border-radius: var(--radius-sm);
		background: var(--surface);
		color: var(--text-secondary);
		line-height: 1.5;
	}

	.demo-report-note strong {
		color: var(--text-primary);
	}

	.state-card {
		min-height: 300px;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: var(--space-5);
		border-radius: var(--radius-md);
		background: var(--surface);
		box-shadow: var(--shadow-sm);
		color: var(--text-secondary);
	}

	.state-card.error {
		color: var(--accent);
	}

	.back-button {
		height: 50px;
		padding: 0 var(--space-6);
		border-radius: var(--radius-sm);
		background: var(--primary);
		color: var(--text-on-primary);
		font-size: 18px;
		font-weight: var(--font-medium);
	}

	.state-actions {
		display: flex;
		flex-wrap: wrap;
		justify-content: center;
		gap: var(--space-3);
	}
	.retry-button {
		height: 50px;
		padding: 0 var(--space-6);
		border: 1px solid var(--primary);
		border-radius: var(--radius-sm);
		background: var(--surface);
		color: var(--primary);
		font-size: 18px;
		font-weight: var(--font-medium);
	}

	@media (max-width: 640px) {
		.report-page,
		.report-page:has(:global([data-report-version='v3'])) {
			padding: 20px 12px 32px;
		}
	}
</style>
