<!-- src/routes/odi/session/presentation/ready/+page.svelte -->
<script lang="ts">
	import { goto } from '$app/navigation';
	import { locale, copy } from '$lib/odi/i18n';
	import { page } from '$app/state';
	import { onDestroy, onMount } from 'svelte';

	import { session } from '$lib/odi/stores';

	import { auth } from '$lib/stores/mainauth';
	import Button from '$lib/odi/components/common/Button.svelte';

	const sessionStore = session as any;

	let pinCode = $state('');
	let preSessionState = $state('waiting');
	let sessionId = $state(null as string | null);
	let isRegenerating = $state(false);
	let sessionMode = $state<'waiting' | 'experience' | 'regular'>('waiting');
	let isExperienceStarting = $state(false);
	let isRegularStarting = $state(false);
	let experienceError = $state('');
	let pollingError = $state('');
	let reportStatus = $state('not_started');
	let sessionDetails = $state<any>(null);
	let provisional = $state<any>(null);
	let provisionalScores = $state<{ source_segment_count: number; overall_score: number; engagement: number; clarity: number; credibility: number } | null>(null);
	let isRetryingReport = $state(false);
	const isExperienceSession = $derived(sessionMode === 'experience');
	const EXPERIENCE_ACCOUNT_EMAIL = 'xrealrehear@gmail.com';


	function syncFromSessionStore(value: any = sessionStore) {
		const preSession = value.pre_session ?? value.preSession ?? {};

		pinCode = value.pin_code ?? value.pinCode ?? '';
		preSessionState = preSession.state ?? 'waiting';
		sessionId = preSession.session_id ?? preSession.sessionId ?? null;
		reportStatus = preSession.report_status ?? 'not_started';
		sessionDetails = preSession.template_snapshot ?? null;
		provisional = preSession.provisional_scores ?? null;
		provisionalScores = preSession.provisional_scores ?? null;
	}

	onMount(() => {
		syncFromSessionStore();

		if (pinCode) {
			sessionMode = page.url.searchParams.get('mode') === 'experience' ? 'experience' : 'regular';
			void startPolling();
		} else {
			void startRequestedSession();
		}
		const unsubscribe = sessionStore.subscribe?.((value: any) => {
			syncFromSessionStore(value);
		});

		return () => {
			if (typeof unsubscribe === 'function') {
				unsubscribe();
			}
		};
	});

	onDestroy(() => {
		sessionStore.stopPolling?.();
	});

	const canOpenReport = $derived(preSessionState === 'finished' && !!sessionId && reportStatus !== 'queued' && reportStatus !== 'generating' && reportStatus !== 'failed');


	async function startPolling() {
		pollingError = '';

		try {
			await sessionStore.pollUntilFinished?.();
		} catch (error) {
			pollingError = error instanceof Error ? error.message : '세션 상태를 확인하지 못했습니다.';
		}
	}

	async function startRequestedSession() {
		try {
			const requestedMode = page.url.searchParams.get('mode');
			// 체험 권한은 메모리에 남은 계정값이 아니라 현재 인증 쿠키로 매번 확인합니다.
			const payload = await auth.check();
			const email = payload?.data?.email?.trim().toLowerCase() ?? '';
			const canUseExperience = email === EXPERIENCE_ACCOUNT_EMAIL;

			sessionStore.clear?.();

			if (requestedMode === 'experience' && canUseExperience) {
				await startExperienceSession();
				return;
			}

			await startRegularSession();
		} catch (error) {
			sessionMode = 'waiting';
			experienceError = error instanceof Error ? error.message : '세션을 시작하지 못했습니다.';
		}
	}

	async function startExperienceSession() {
		if (isExperienceStarting || isRegularStarting) return;

		isExperienceStarting = true;
		experienceError = '';
		sessionMode = 'experience';

		try {
			await sessionStore.startExperiencePresentation?.();
			syncFromSessionStore(sessionStore.get?.());
			void startPolling();
		} catch (error) {
			sessionMode = 'waiting';
			experienceError = error instanceof Error ? error.message : '체험 세션을 시작하지 못했습니다.';
		} finally {
			isExperienceStarting = false;
		}
	}

	async function startRegularSession() {
		if (isExperienceStarting || isRegularStarting) return;

		isRegularStarting = true;
		experienceError = '';
		sessionMode = 'regular';

		try {
			pollingError = '';
			await sessionStore.startFromCurrentTemplate?.();
			syncFromSessionStore(sessionStore.get?.());
			void startPolling();
		} catch (error) {
			sessionMode = 'waiting';
			experienceError = error instanceof Error ? error.message : '일반 세션을 시작하지 못했습니다.';
		} finally {
			isRegularStarting = false;
		}
	}

	async function regeneratePin() {
		if (isRegenerating) return;

		isRegenerating = true;

		try {
			const modeToRestart = sessionMode;
			sessionStore.clear?.();

			if (modeToRestart === 'experience') {
				await startExperienceSession();
			} else {
				await startRegularSession();
			}
			return;
		} finally {
			isRegenerating = false;
		}
	}

	async function openReport() {
		if (!canOpenReport || !sessionId) return;

		await goto(`/report/${sessionId}`);
	}
	async function retryReport() {
		if (!pinCode || isRetryingReport) return;
		isRetryingReport = true;
		experienceError = '';
		try {
			await sessionStore.retryReport?.(pinCode);
			await sessionStore.refreshPreSession?.(pinCode);
			void startPolling();
		} catch (error) {
			experienceError =
				error instanceof Error ? error.message : '리포트 생성 재시도에 실패했습니다.';
		} finally {
			isRetryingReport = false;
		}
	}
</script>

<main class="ready-page">
	<div class="glow" aria-hidden="true"></div>

	<section class="ready-content">
		{#if preSessionState === 'running' || preSessionState === 'finished'}
			<div class="ready-title-group" aria-live="polite">
				<h1 class="text-title-main">
					{copy($locale, preSessionState === 'running' && reportStatus === 'not_started' ? 'VR 세션을 진행 중입니다' : reportStatus === 'ready' ? '리포트 생성이 완료되었습니다' : reportStatus === 'failed' ? '리포트를 생성하지 못했어요' : '결과 리포트를 생성하고 있습니다')}
				</h1>
				<p class="pin-help text-title-middle">
					{preSessionState === 'running' && reportStatus === 'not_started'
						? copy($locale, 'VR에서 세션을 진행해 주세요')
						: reportStatus === 'ready'
							? copy($locale, '분석이 완료되었습니다')
							: copy($locale, '발표 결과를 확인해 주세요')}
				</p>
			</div>
			<div class="session-result" aria-live="polite">
                <img class="session-image" src="/rehear/vr-session-illustration.png" alt="" />
                <div class="session-info">
                    <span class="session-badge">{copy($locale, "발표")}</span>
                    <h2>{sessionDetails?.environment?.title || copy($locale, "발표 세션")}</h2>
                    <div class="session-facts">
                        {#if sessionDetails?.environment?.duration_minutes != null}<div><span>{copy($locale, "발표 시간")}</span><strong>{sessionDetails.environment.duration_minutes} {copy($locale, "분")}</strong></div>{/if}
                        {#if sessionDetails?.audience?.audience_count != null}<div><span>{copy($locale, "청중 규모")}</span><strong>{sessionDetails.audience.audience_count} {copy($locale, "명")}</strong></div>{/if}
                        {#if sessionDetails?.environment?.place}<div><span>{copy($locale, "발표 환경")}</span><strong>{copy($locale, sessionDetails.environment.place)}</strong></div>{/if}
                        {#if sessionDetails?.audience?.audience_type}<div><span>{copy($locale, "청중 유형")}</span><strong>{copy($locale, sessionDetails.audience.audience_type)}</strong></div>{/if}
                    </div>
                </div>
            </div>
            {#if provisional && (reportStatus === 'queued' || reportStatus === 'generating')}
                <div class="provisional-scores" aria-label={copy($locale, "잠정 점수")}><p>{copy($locale, "현재까지 분석한 발표 기준 · 최종 결과와 달라질 수 있습니다")}</p><div><span>{copy($locale, "몰입도")} <strong>{provisional.engagement}</strong></span><span>{copy($locale, "명확도")} <strong>{provisional.clarity}</strong></span><span>{copy($locale, "신뢰도")} <strong>{provisional.credibility}</strong></span></div></div>
            {/if}
			<div class="ready-actions result-actions">
				{#if canOpenReport}
					<Button variant="primary" size="lg" width="464px" onclick={openReport}
						>{copy($locale, "결과 리포트 보기")}</Button
					>
				{:else}
					<Button variant="primary" size="lg" width="464px" disabled
						>{copy($locale, "발표가 완료되면 볼 수 있습니다")}</Button
					>
				{/if}
				{#if reportStatus === 'queued' || reportStatus === 'generating'}
					<p class="report-help">{copy($locale, "리포트의 일부 항목은 분석 완료 후 표시됩니다.")}</p>
				{/if}
				{#if reportStatus === 'failed'}
					<Button
						variant="soft"
						size="lg"
						width="464px"
						disabled={isRetryingReport}
						onclick={retryReport}
					>
						{copy($locale, isRetryingReport ? '리포트 재생성 중...' : '리포트 생성 다시 시도')}
					</Button>
				{/if}
				{#if experienceError}<p class="experience-error" role="alert">{experienceError}</p>{/if}
				{#if pollingError}
					<div class="polling-error" role="alert">
						<p>{pollingError}</p>
						<button type="button" class="retry-button clickable" onclick={startPolling}
							>{copy($locale, "상태 다시 확인")}</button
						>
					</div>
				{/if}
			</div>
		{:else}
			<div class="ready-title-group">
				<h1 class="text-title-main">
					{copy($locale, sessionMode === 'waiting' ? '세션을 준비하고 있습니다' : '설정한 세션이 준비되었습니다')}
				</h1>
				<p class="pin-help text-title-middle">
					{copy($locale, sessionMode === 'waiting' ? '잠시만 기다려 주세요' : '생성된 PIN 번호를 가상 환경에서 입력하여 준비된 세션을 진행하세요')}
				</p>
			</div>

			{#if isExperienceSession}
				<p class="experience-chip">{copy($locale, "체험 세션")}</p>
			{/if}
			<p class="pin-code" class:demo-pin={isExperienceSession}>{pinCode || '----'}</p>

			<div class="ready-actions">
				{#if sessionMode === 'waiting'}
					<Button
						variant="primary"
						size="lg"
						width="464px"
						disabled={!experienceError || isExperienceStarting || isRegularStarting}
						onclick={startRequestedSession}
					>
						{copy($locale, experienceError ? '다시 시도하기' : '세션 준비 중...')}
					</Button>
				{:else}
					<Button
						variant="soft"
						size="lg"
						width="464px"
						disabled={isRegenerating}
						onclick={regeneratePin}>{copy($locale, "PIN 번호 다시 생성하기")}</Button
					>
				{/if}

				{#if canOpenReport}
					<Button variant="primary" size="lg" width="464px" onclick={openReport}>
						{copy($locale, "결과 리포트 보기")}
					</Button>
				{:else}
					<Button variant="primary" size="lg" width="464px" disabled>
						{copy($locale, "발표가 완료되면 볼 수 있습니다")}
					</Button>
				{/if}

				{#if reportStatus === 'failed'}
					<Button
						variant="soft"
						size="lg"
						width="464px"
						disabled={isRetryingReport}
						onclick={retryReport}
					>
						{copy($locale, isRetryingReport ? '리포트 재생성 중...' : '리포트 생성 다시 시도')}
					</Button>
				{/if}

				<p class="report-help text-caption-medium">
					{copy($locale, reportStatus === 'generating' || reportStatus === 'queued'
						? '전체 발표를 분석하고 있어요. 잠시만 기다려 주세요.'
						: reportStatus === 'failed'
							? '리포트 생성에 실패했습니다. 발표 데이터는 보존되어 있습니다.'
							: canOpenReport
								? '세션이 완료되었습니다. 리포트를 확인할 수 있습니다.'
								: '발표가 끝나고 분석이 완료되면 리포트를 확인할 수 있습니다.')}
				</p>

				{#if experienceError}
					<p class="experience-error" role="alert">{experienceError}</p>
				{/if}

				{#if pollingError}
					<div class="polling-error" role="alert">
						<p>{pollingError}</p>
						<button type="button" class="retry-button clickable" onclick={startPolling}
							>{copy($locale, "상태 다시 확인")}</button
						>
					</div>
				{/if}
			</div>
		{/if}
	</section>
</main>

<style>
	.ready-page {
		position: relative;
		width: 100%;
		min-height: 100vh;
		display: flex;
		justify-content: center;
		background: var(--surface);
		overflow: hidden;
	}

	.glow {
		position: absolute;
		width: 160vw;
		height: 120vh;
		left: 50%;
		top: -70vh;
		transform: translateX(-50%);
		border-radius: var(--radius-full);
		background: radial-gradient(
			ellipse at center,
			rgba(0, 51, 255, 0.28) 0%,
			rgba(0, 51, 255, 0) 68%
		);
		pointer-events: none;
	}

	.ready-content {
		position: relative;
		z-index: 1;
		width: min(900px, 100%);
		padding: clamp(72px, 10vh, 120px) clamp(16px, 3vw, 40px) 64px;
		display: flex;
		flex-direction: column;
		align-items: center;
		text-align: center;
	}

	.ready-title-group {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: var(--space-4);
	}

	.pin-help {
		color: var(--primary);
		font-weight: var(--font-medium);
	}

	.pin-code {
		margin-top: clamp(48px, 8vh, 96px);
		color: var(--brand-dark);
		font-family: var(--font-family);
		font-size: clamp(84px, 14vw, 190px);
		font-weight: var(--font-medium);
		line-height: 1;
		letter-spacing: clamp(2px, 0.55vw, 7.6px);
	}

	.pin-code.demo-pin {
		color: var(--primary);
	}

	.experience-chip {
		margin: 46px 0 -74px;
		padding: 6px 12px;
		border-radius: var(--radius-full);
		background: rgba(0, 51, 255, 0.08);
		color: var(--primary);
		font-size: 14px;
		font-weight: var(--font-bold);
	}

	.ready-actions {
		margin-top: clamp(48px, 7vh, 86px);
		width: 464px;
		max-width: 100%;
		display: flex;
		flex-direction: column;
		align-items: stretch;
		gap: var(--space-4);
	}

	.session-result {width:min(760px,100%);margin-top:clamp(48px,8vh,90px);padding:14px;display:flex;gap:18px;text-align:left;border:1px solid #e6e8f1;border-radius:12px;background:#fff;box-shadow:0 3px 8px #05063214;align-items:stretch}
    .session-image{width:31%;min-width:0;object-fit:cover;border-radius:6px}
    .session-info{min-width:0;flex:1;padding:3px 0}.session-info h2{font-size:20px;line-height:1.35;margin:10px 0 14px;overflow-wrap:anywhere}.session-badge{font-size:12px;color:#493fe0;background:#eeedff;border-radius:6px;padding:4px 8px}.session-facts{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:6px}.session-facts div{display:flex;justify-content:space-between;gap:8px;padding:8px 10px;border-radius:5px;background:#f2f2f5;font-size:12px;color:#858898}.session-facts strong{color:#505669;text-align:right;overflow-wrap:anywhere}.provisional-scores{width:min(760px,100%);margin-top:20px;padding:16px;border-radius:12px;background:#fff;box-shadow:0 3px 8px #05063214}.provisional-scores p{font-size:12px;color:#777e90}.provisional-scores div{display:flex;justify-content:space-around;gap:10px}.provisional-scores span{display:grid;gap:4px;font-size:12px;color:#777e90}.provisional-scores strong{font-size:22px;color:#0033ff}@media(max-width:600px){.ready-title-group h1{font-size:24px;line-height:1.35;word-break:keep-all}.pin-help{font-size:14px}.session-result{flex-direction:column}.session-image{width:100%;height:150px}.session-facts{grid-template-columns:1fr 1fr}}

	.result-actions {
		margin-top: 36px;
	}

	.report-help {
		color: var(--text-disabled);
	}

	.experience-error {
		margin: 0;
		color: var(--accent);
	}

	.polling-error {
		display: grid;
		gap: var(--space-2);
		justify-items: center;
		color: var(--accent);
	}
	.polling-error p {
		margin: 0;
	}
	.retry-button {
		padding: 8px 14px;
		border: 1px solid currentColor;
		border-radius: var(--radius-sm);
		background: var(--surface);
		color: var(--primary);
		font-weight: var(--font-medium);
	}

	@media (max-height: 760px) and (min-width: 641px) {
		.ready-content {
			padding-top: 48px;
		}

		.pin-code {
			margin-top: 30px;
			font-size: 118px;
		}

		.ready-actions {
			margin-top: 34px;
		}
	}
</style>
