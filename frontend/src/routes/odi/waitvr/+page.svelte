<script lang="ts">
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import Button from '$lib/odi/components/common/Button.svelte';
	import { figmaClose } from '$lib/odi/icons';
	import { copy, locale } from '$lib/odi/i18n';
	import { session } from '$lib/odi/stores';
	import { auth } from '$lib/stores/mainauth';

	const EXPERIENCE_ACCOUNT_EMAIL = 'xrealrehear@gmail.com';
	const statusCopy = {
		preparing: {
			title: '세션을 준비하고 있습니다',
			help: '잠시만 기다려 주세요'
		},
		startFailed: { title: '세션을 시작하지 못했습니다.' },
		waiting: {
			title: '설정한 세션이 준비되었습니다',
			help: '생성된 PIN 번호를 가상 환경에서 입력하여 준비된 세션을 진행하세요'
		},
		running: {
			title: 'VR 세션을 진행 중입니다',
			help: '세션이 완료되면 자동으로 리포트 생성 화면으로 이동합니다.'
		},
		queued: {
			title: '리포트 생성 대기 중입니다',
			help: '분석이 시작되면 이 화면이 자동으로 갱신됩니다.'
		},
		generating: {
			title: '결과 리포트를 생성하고 있습니다',
			help: 'VR 세션을 완료했습니다. 발표와 Q&A를 분석 중입니다.'
		},
		ready: {
			title: '리포트 생성이 완료되었습니다!',
			help: '리포트가 저장되었습니다. 평가 진행 상태와 피드백을 확인해 보세요.'
		},
		failed: { title: '리포트를 생성하지 못했어요' },
		expired: { title: 'PIN이 만료되었습니다.' },
		cancelled: { title: '세션이 취소되었습니다.' }
	} satisfies Record<string, { title: string; help?: string }>;

	let mounted = false;
	let isExperienceSession = $state(false);
	let isStarting = $state(false);
	let retryRegeneration = $state(false);
	let isRetryingReport = $state(false);
	let startError = $state('');
	let retryError = $state('');
	let pollingError = $state('');
	let pollAttempt = 0;
	let assistanceDialog = $state<HTMLDialogElement>();
	let assistance = $state<'connection' | 'delay' | 'failed'>('connection');
	let assistanceOpen = $state(false);

	const assistanceCopy = {
		connection: {
			title: 'VR 연결이 지연되고 있습니다',
			help: 'VR에서 입력한 PIN이 이 화면과 같은지 확인해 주세요.'
		},
		delay: {
			label: '리포트 분석 중',
			title: '결과 분석이 지연되고 있습니다',
			help: '분석에 예상보다 시간이 걸리고 있어요.\nVR 세션은 저장되어 있으니 다시 진행하지 않아도 됩니다.'
		},
		failed: {
			label: '리포트 생성 실패',
			title: '리포트를 생성하지 못했습니다',
			help: '결과 처리 중 문제가 발생했어요. 걱정하지 마세요!\nVR 세션 기록은 안전하게 저장되어 있습니다.'
		}
	};

	const pinCode = $derived($session.pin_code);
	const preSession = $derived($session.pre_session);
	const status = $derived.by(() => {
		if (!pinCode || !preSession) return startError ? 'startFailed' : 'preparing';
		if (preSession.state === 'expired' || preSession.state === 'cancelled') return preSession.state;
		const reportStatus = preSession.report_status;
		if (reportStatus === 'queued' || reportStatus === 'generating' || reportStatus === 'failed') {
			return reportStatus;
		}
		if (reportStatus === 'ready' || preSession.state === 'finished') {
			return preSession.session_id ? 'ready' : 'generating';
		}
		return preSession.state;
	});
	const showingFailureDialog = $derived(status === 'failed' && assistance === 'failed' && assistanceOpen);
	const initialPinWaiting = $derived(status === 'waiting' && $session.pinOrigin === 'initial');
	const reportPending = $derived(status === 'queued' || status === 'generating' || showingFailureDialog);
	const message = $derived(statusCopy[showingFailureDialog ? 'generating' : status]);
	const snapshot = $derived(preSession?.template_snapshot);
	const presentation = $derived(snapshot?.type === 'interview' ? null : snapshot);
	const isInterview = $derived(snapshot?.type === 'interview');
	const showSession = $derived(
		status === 'running' ||
			status === 'queued' ||
			status === 'generating' ||
			status === 'ready' ||
			status === 'failed'
	);

	$effect(() => {
		const relevant =
			(assistance === 'connection' && (status === 'waiting' || status === 'running')) ||
			(assistance === 'delay' && (status === 'queued' || status === 'generating')) ||
			(assistance === 'failed' && status === 'failed');
		if (!relevant && assistanceDialog?.open) assistanceDialog.close();
	});

	onMount(() => {
		mounted = true;
		if (session.get().pin_code) {
			isExperienceSession = page.url.searchParams.get('mode') === 'experience';
			void startPolling();
		} else {
			void startSession();
		}
		return () => {
			mounted = false;
			session.stopPolling();
		};
	});

	async function startPolling() {
		const targetPin = session.get().pin_code;
		if (!mounted || !targetPin || session.get().polling) return;
		const attempt = ++pollAttempt;
		pollingError = '';

		try {
			await session.pollUntilFinished(targetPin);
		} catch (error) {
			if (mounted && attempt === pollAttempt && session.get().pin_code === targetPin) {
				pollingError = error instanceof Error ? error.message : '세션 상태를 확인하지 못했습니다.';
			}
		}
	}

	async function startSession(regenerate = false) {
		if (isStarting) return;
		isStarting = true;
		retryRegeneration = regenerate;
		startError = '';
		pollingError = '';
		retryError = '';

		try {
			if (regenerate) {
				await session.regeneratePin(isExperienceSession);
			} else {
				const requestedMode = page.url.searchParams.get('mode');
				const payload = await auth.check();
				if (!mounted) return;
				const email = payload?.data?.email?.trim().toLowerCase() ?? '';
				isExperienceSession = requestedMode === 'experience' && email === EXPERIENCE_ACCOUNT_EMAIL;
				if (!(await session.restorePreparedPin())) {
					if (isExperienceSession) await session.startExperiencePresentation();
					else await session.startFromCurrentTemplate();
				}
			}
			void startPolling();
		} catch (error) {
			startError = error instanceof Error ? error.message : '세션을 시작하지 못했습니다.';
		} finally {
			isStarting = false;
		}
	}

	async function retryReport() {
		if (!pinCode || isRetryingReport) return;
		isRetryingReport = true;
		retryError = '';

		try {
			await session.retryReport(pinCode);
			if (mounted) void startPolling();
		} catch (error) {
			retryError = error instanceof Error ? error.message : '리포트 생성 재시도에 실패했습니다.';
		} finally {
			isRetryingReport = false;
		}
	}

	function showAssistance(kind: typeof assistance) {
		if (!assistanceDialog) return;
		assistance = kind;
		assistanceDialog.showModal();
		assistanceOpen = true;
	}

	function confirmAssistance() {
		assistanceDialog?.close();
		if (assistance === 'failed') void retryReport();
		else {
			session.stopPolling();
			void startPolling();
		}
	}
</script>

<main class="ready-page" class:report-ready={status === 'ready'}>
	<div class="glow" aria-hidden="true"></div>

	<section class="ready-content" class:pin-waiting={status === 'waiting'} class:initial-pin={initialPinWaiting} class:result-ready={status === 'ready'} class:report-analysis={reportPending} class:vr-running={status === 'running'}>
		<div class="ready-title-group" aria-live="polite" aria-atomic="true">
			<h1 class="text-title-main">{copy($locale, message.title)}</h1>
			{#if 'help' in message && message.help}
				<p class="pin-help text-title-middle">{copy($locale, message.help)}</p>
			{/if}
		</div>

		{#if status === 'waiting'}
			{#if isExperienceSession}
				<p class="experience-chip">{copy($locale, '체험 세션')}</p>
			{/if}
			<p class="pin-code" class:demo-pin={isExperienceSession}>{pinCode}</p>
		{:else if showSession}
			<div class="session-result">
				<div class="session-image-wrap">
					<img class="session-image" src="/rehear/vr-session-illustration.webp" alt="" />
					{#if reportPending || isRetryingReport}
						<span class="image-overlay" aria-hidden="true">
							<svg class="spinner card-spinner" viewBox="0 0 69 69" fill="none">
								<circle cx="34.5" cy="34.5" r="30.375" stroke="white" stroke-opacity=".2" stroke-width="8.25" />
								<path d="M34.5 5a29.5 29.5 0 1 1-29.5 29.5" stroke="white" stroke-opacity=".8" stroke-width="10" stroke-linecap="round" />
							</svg>
						</span>
					{/if}
				</div>
				<div class="session-info">
					<div class="session-tag">
						<span class="session-badge">{copy($locale, isInterview ? '면접' : '발표')}</span>
						{#if presentation?.environment?.purpose}
							<span>{copy($locale, presentation.environment.purpose)}</span>
						{/if}
					</div>
					<h2>
						{snapshot?.type === 'interview'
							? snapshot.environment?.company_name || copy($locale, '면접')
							: presentation?.environment?.title || copy($locale, '발표 세션')}
					</h2>
					<div class="session-facts">
						{#if snapshot?.environment?.duration_minutes != null}
							<div>
								<span>{copy($locale, isInterview ? '면접 시간' : '발표 시간')}</span>
								<strong>{snapshot.environment.duration_minutes + ($locale === 'en' ? ' ' : '') + copy($locale, '분')}</strong>
							</div>
						{/if}
						{#if presentation?.audience?.audience_count != null}
							<div>
								<span>{copy($locale, '청중 규모')}</span>
								<strong>{presentation.audience.audience_count + ($locale === 'en' ? ' ' : '') + copy($locale, '명')}</strong>
							</div>
						{/if}
						{#if presentation?.environment?.place}
							<div>
								<span>{copy($locale, '발표 환경')}</span>
								<strong>{copy($locale, presentation.environment.place)}</strong>
							</div>
						{/if}
						{#if presentation?.audience?.expertise_level || presentation?.audience?.interest_level || presentation?.audience?.audience_type}
							<div>
								{#if presentation.audience.expertise_level || presentation.audience.interest_level}
									<span>{copy($locale, '청중 페르소나')}</span>
									<strong>
										{#if presentation.audience.expertise_level}{copy($locale, '전문성')} {copy($locale, presentation.audience.expertise_level)}{/if}
										{#if presentation.audience.expertise_level && presentation.audience.interest_level} + {/if}
										{#if presentation.audience.interest_level}{copy($locale, '관심도')} {copy($locale, presentation.audience.interest_level)}{/if}
									</strong>
								{:else}
									<span>{copy($locale, '청중 유형')}</span>
									<strong>{copy($locale, presentation.audience.audience_type)}</strong>
								{/if}
							</div>
						{/if}
					</div>
				</div>
			</div>
		{/if}

		<div class="ready-actions" class:result-actions={showSession} class:report-pending={reportPending}>
			{#if status === 'ready' && preSession?.session_id}
				<Button size="lg" block href={'/report/' + preSession.session_id}>
					{copy($locale, '리포트 보러가기')}
				</Button>
				<p class="action-help">{copy($locale, '기다려주셔서 감사합니다!')}</p>
				<p class="action-help">{copy($locale, '피드백을 확인하고, 맞춤 훈련으로 성장을 이어가세요.')}</p>
			{:else if status === 'running'}
				<Button size="lg" block disabled><span class="running-label"><span class="spinner running-spinner" aria-hidden="true"></span>{copy($locale, 'VR 세션 진행 중...')}</span></Button>
				<p class="action-help">{copy($locale, '세션이 완료되면 결과 리포트 화면으로 자동 이동합니다')}</p>
			{:else if reportPending}
				<Button size="lg" block disabled>{copy($locale, '리포트 보러가기')}</Button>
				<p class="action-help">{copy($locale, '리포트 생성이 완료되면 버튼이 활성화됩니다.')}</p>
				<button class="help-link" type="button" onclick={() => showAssistance('delay')}>
					{copy($locale, '버튼이 활성화되지 않나요?')}
				</button>
			{:else if status === 'failed' && !pollingError}
				<Button size="lg" block disabled={isRetryingReport || $session.polling} onclick={() => showAssistance('failed')}>
					{copy($locale, isRetryingReport ? '리포트 재생성 중...' : '리포트 생성 다시 시도')}
				</Button>
			{:else if status === 'waiting' || status === 'expired' || status === 'cancelled'}
				<Button
					variant="secondary"
					size="lg"
					block
					disabled={isStarting}
					onclick={() => void startSession(true)}
				>
					{copy($locale, 'PIN 번호 다시 생성하기')}
				</Button>
				{#if initialPinWaiting}
					<Button size="lg" block disabled>{copy($locale, '리포트 보러가기')}</Button>
					<p class="action-help">{copy($locale, '세션이 완료되면 버튼이 활성화됩니다.')}</p>
				{:else if status === 'waiting'}
					<p class="action-help">{copy($locale, '해당 세션이 시작되면 다음 화면으로 자동 이동합니다')}</p>
				{/if}
			{:else if status === 'startFailed'}
				<Button size="lg" block disabled={isStarting} onclick={() => void startSession(retryRegeneration)}>
					{copy($locale, '다시 시도하기')}
				</Button>
			{/if}
			{#if (status === 'waiting' && !initialPinWaiting) || status === 'running'}
				<button class="help-link" type="button" onclick={() => showAssistance('connection')}>
					{copy($locale, '다음 화면으로 이동하지 않나요?')}
				</button>
			{/if}

			{#if (startError && startError !== message.title) || retryError}
				<p class="action-error" role="alert">
					{copy($locale, startError || retryError)}
				</p>
			{/if}
			{#if pollingError}
				<p class="action-error" role="alert">{copy($locale, pollingError)}</p>
				<Button variant="secondary" size="lg" block disabled={$session.polling} onclick={startPolling}>
					{copy($locale, '상태 다시 확인')}
				</Button>
			{/if}
		</div>
	</section>
</main>

<dialog bind:this={assistanceDialog} class:report-assistance={assistance !== 'connection'} aria-labelledby="vr-help-title" aria-describedby="vr-help-message" onclose={() => assistanceOpen = false}>
	<button class="dialog-close" type="button" aria-label={copy($locale, '안내 닫기')} onclick={() => assistanceDialog?.close()}>
		<img src={figmaClose} alt="" />
	</button>
	{#if assistance !== 'connection'}
		<img class="dialog-status" src="/rehear/vr-report-analysis.webp" width="124" height="124" alt="" />
		<p class="dialog-label">{copy($locale, assistanceCopy[assistance].label)}</p>
	{/if}
	<h2 id="vr-help-title">{copy($locale, assistanceCopy[assistance].title)}</h2>
	<p id="vr-help-message">{copy($locale, assistanceCopy[assistance].help)}</p>
	<div class="dialog-actions">
		<Button variant="secondary" block onclick={() => assistanceDialog?.close()}>{copy($locale, '닫기')}</Button>
		<Button block onclick={confirmAssistance}>
			{copy($locale, assistance === 'connection' ? '상태 다시 확인' : '다시 시도하기')}
		</Button>
	</div>
</dialog>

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
		inset-inline: 0;
		width: 100%;
		height: 139.81vh;
		top: -74.5vh;
		background: url('/rehear/vr-session-glow.svg') center / 157.76% 100% no-repeat;
		pointer-events: none;
	}

	.report-ready::before {
		content: '';
		position: absolute;
		inset-block-start: clamp(360px, 57.96vh, 626px);
		inset-inline-start: 50%;
		width: min(1848px, 100%);
		height: 105px;
		transform: translateX(-50%);
		border-radius: 50%;
		background: radial-gradient(circle, rgb(0 63 250 / 20%), transparent 924px);
		pointer-events: none;
	}

	.ready-content {
		position: relative;
		z-index: 1;
		width: 100%;
		padding: clamp(56px, 12.315vh, 133px) var(--odi-page-padding-inline) 64px;
		display: flex;
		flex-direction: column;
		align-items: center;
		text-align: center;
	}

	.ready-title-group {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 16px;
		font-family: 'Noto Sans KR', var(--font-family);
	}

	.pin-waiting .pin-help,
	.vr-running .pin-help {
		font-family: var(--font-family);
	}

	.ready-title-group h1 {
		margin: 0;
		font-family: inherit;
		font-size: var(--odi-font-42, clamp(24px, 3vw, 42px));
		line-height: 1.3;
		letter-spacing: -0.01em;
		color: #030812;
		overflow-wrap: anywhere;
	}

	.pin-help {
		margin: 0;
		font-family: inherit;
		font-size: var(--odi-font-26, clamp(14px, 1.8vw, 26px));
		line-height: 1.2;
		letter-spacing: -0.01em;
		color: var(--primary);
		font-weight: var(--font-medium);
	}

	.pin-code {
		margin-top: clamp(38px, 14.93vh, 161px);
		color: var(--brand-dark);
		font-family: var(--font-family);
		font-size: var(--odi-font-190, clamp(64px, 14vw, 190px));
		font-weight: var(--font-medium);
		line-height: 1.2;
		letter-spacing: var(--odi-font-7-6, clamp(2px, 0.55vw, 7.6px));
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
		font-size: var(--odi-font-14, 14px);
		font-weight: var(--font-bold);
	}

	.ready-actions {
		margin-top: clamp(48px, 7vh, 86px);
		width: 464px;
		max-width: 100%;
		display: flex;
		flex-direction: column;
		align-items: stretch;
		gap: 4px;
	}

	.pin-waiting .ready-actions {
		margin-top: clamp(36px, 14.81vh, 160px);
	}

	.pin-waiting .ready-actions :global(.secondary:not(:disabled)) {
		background: #fff;
		border: 1px solid #d4d6e2;
		border-radius: 8px;
		color: #616678;
	}

	.pin-waiting .ready-actions :global(.text-button-start) {
		font-family: '42dot Sans', var(--font-family);
	}

	.initial-pin .pin-code {
		margin-top: clamp(38px, 11.48vh, 124px);
	}

	.initial-pin .ready-actions {
		margin-top: clamp(36px, 10.93vh, 118px);
	}

	.initial-pin .ready-actions :global(.secondary:not(:disabled)) {
		border-color: transparent;
		background: #d9e0ff;
		color: #0033ff;
	}

	.initial-pin .ready-actions :global(.primary:disabled) {
		margin-top: 14px;
	}

	.initial-pin .action-help {
		line-height: 1.2;
	}

	.session-result {
		width: min(1390px, 100%);
		margin-top: clamp(32px, 12.13vh, 131px);
		padding: clamp(14px, 2vw, 24px);
		display: flex;
		gap: clamp(16px, 2vw, 32px);
		text-align: left;
		border-radius: 16px;
		background: #fff;
		box-shadow: 0 0 8px rgb(0 0 0 / 3%);
		align-items: stretch;
	}

	@media (min-width: 1510px) {
		.pin-waiting .pin-code {
			width: min(calc(458 * var(--odi-font-unit, 1px)), 100%);
			text-align: start;
		}

		.pin-waiting .ready-title-group,
		.vr-running .ready-title-group {
			width: min(calc(689 * var(--odi-font-unit, 1px)), 100%);
		}

		.pin-waiting .pin-help,
		.vr-running .pin-help {
			width: 100%;
		}

		.ready-title-group h1 {
			width: 100%;
		}

		.report-analysis .ready-title-group {
			width: min(calc(689 * var(--odi-font-unit, 1px)), 100%);
		}

		:global(html[lang='ko']) .report-analysis .pin-help {
			width: min(calc(585 * var(--odi-font-unit, 1px)), 100%);
			white-space: nowrap;
		}

		:global(html[lang='ko']) .result-ready .ready-title-group {
			width: min(calc(617 * var(--odi-font-unit, 1px)), 100%);
		}

		:global(html[lang='ko']) .result-ready .pin-help {
			width: 100%;
			white-space: nowrap;
		}
	}

	.session-image-wrap {
		position: relative;
		width: 31.81818%;
		min-width: 0;
		align-self: stretch;
	}

	.session-image {
		display: block;
		width: 100%;
		height: 100%;
		min-height: 135px;
		aspect-ratio: 427 / 240;
		object-fit: cover;
		border-radius: 8px;
	}

	.image-overlay {
		position: absolute;
		inset: 0;
		display: grid;
		place-items: center;
		background: #0003;
		border-radius: 8px;
	}

	.spinner {
		width: 64px;
		height: 64px;
		border: 7px solid #ffffff66;
		border-top-color: white;
		border-radius: 50%;
		animation: spin 1s linear infinite;
	}

	.card-spinner {
		width: 69px;
		height: 69px;
		border: 0;
	}

	.running-label {
		display: inline-flex;
		align-items: center;
		gap: 20px;
	}

	.running-spinner {
		width: 23px;
		height: 23px;
		border-width: 3px;
		border-color: #697dff;
		border-top-color: #fff;
		flex: none;
	}

	@keyframes spin {
		to {
			transform: rotate(360deg);
		}
	}

	@media (prefers-reduced-motion: reduce) {
		.spinner {
			animation: none;
		}
	}

	.session-info {
		min-width: 0;
		flex: 1;
		padding: 8px 0 0;
	}

	.session-info h2 {
		font-size: var(--odi-font-32, clamp(20px, 2vw, 32px));
		font-weight: var(--font-bold);
		line-height: 1.35;
		letter-spacing: -0.01em;
		color: #030812;
		margin: 19px 0 12px;
		overflow-wrap: anywhere;
	}

	.session-badge {
		min-width: 61.7px;
		min-height: 36px;
		display: inline-grid;
		place-items: center;
		color: #4522c4;
		background: rgb(128 125 254 / 15%);
		border-radius: var(--radius-full);
		padding: 2.57px 10.29px;
	}

	.session-tag {
		display: flex;
		align-items: center;
		gap: 8px;
		color: #81838f;
		font-size: var(--odi-font-21-86, clamp(14px, 1.4vw, 21.857px));
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.session-facts {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 8px;
	}

	.session-facts div {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px;
		min-height: 53px;
		padding: 8px clamp(10px, 1.5vw, 24px);
		border-radius: 8px;
		background: rgb(129 131 143 / 15%);
		font-size: var(--odi-font-20, clamp(12px, 1.28vw, 20px));
		font-weight: 500;
		line-height: 1.35;
		letter-spacing: -0.01em;
		color: #81838f;
	}

	.session-facts strong {
		text-align: right;
		overflow-wrap: anywhere;
	}

	.result-actions {
		margin-top: clamp(32px, 12.04vh, 130px);
	}

	.result-ready .session-result {
		margin-top: clamp(32px, 10.74vh, 116px);
	}

	.result-ready .result-actions {
		margin-top: clamp(32px, 13.43vh, 145px);
	}

	.action-help,
	.help-link {
		margin: 0;
		color: #81838f;
		font-size: var(--odi-font-18, clamp(14px, 1.4vw, 18px));
		font-weight: 500;
		line-height: 1.45;
		letter-spacing: -0.01em;
	}

	.action-help:first-of-type {
		margin-top: 8px;
	}

	.help-link {
		align-self: center;
		max-width: 100%;
		min-height: 26px;
		font-weight: 700;
		background: none;
		text-decoration: underline;
	}

	.report-pending,
	.pin-waiting .ready-actions,
	.vr-running .ready-actions,
	.result-ready .ready-actions {
		gap: 2px;
	}

	.report-pending .action-help:first-of-type,
	.pin-waiting .action-help:first-of-type,
	.vr-running .action-help:first-of-type,
	.result-ready .action-help:first-of-type {
		margin-top: 14px;
	}

	.ready-actions :global(.button .text-button-start) {
		font-weight: 500;
		line-height: 1.5;
		letter-spacing: -0.01em;
	}

	.vr-running .ready-actions :global(.button:disabled) {
		border-radius: 999px;
		background: #d9e0ff;
		color: #76a1ff;
	}

	.vr-running .ready-actions :global(.button .text-button-start) {
		line-height: 1.2;
	}

	.result-ready .ready-actions :global(.button) {
		border-radius: 8px;
	}

	dialog {
		width: min(536px, calc(100% - 32px));
		max-height: calc(100% - 32px);
		margin: auto;
		padding: 28px 26px 20px;
		border: 0;
		border-radius: 16px;
		background: var(--surface);
		color: var(--text-primary);
		box-shadow: 0 0 16px rgb(0 0 0 / 15%);
	}

	dialog::backdrop {
		background: rgb(8 8 41 / 34%);
	}

	@media (min-width: 901px) {
		.glow { background-size: 182.47% 100%; }
		dialog {
			--overlay-gutter: calc((100% - var(--odi-overlay-sidebar, 0px)) * 0.05);
			inset-inline-start: calc(var(--odi-overlay-sidebar, 0px) + var(--overlay-gutter));
			inset-inline-end: var(--overlay-gutter);
			inset-block-start: 25px;
			width: min(536px, calc((100% - var(--odi-overlay-sidebar, 0px)) * 0.9));
		}
	}

	dialog h2 {
		margin: 6px 0 16px;
		font-size: var(--odi-font-24, 24px);
	}

	dialog p {
		margin: 0;
		line-height: 1.55;
		overflow-wrap: anywhere;
		white-space: pre-line;
	}

	.dialog-close {
		position: absolute;
		inset-block-start: 16px;
		inset-inline-end: 16px;
		display: grid;
		place-items: center;
		width: 32px;
		height: 32px;
		border-radius: 8px;
	}

	.dialog-close img {
		width: 24px;
		height: 24px;
	}

	.report-assistance {
		padding: 47.5px 18px 20px;
		text-align: center;
	}

	.dialog-status {
		margin: 0 auto 13.5px;
	}

	.report-assistance .dialog-label {
		width: min(484px, 100%);
		margin-inline: auto;
		color: #0033ff;
		font-size: var(--odi-font-18, 18px);
		font-weight: 500;
		line-height: 1.35;
		letter-spacing: 0;
	}

	.report-assistance h2 {
		width: min(484px, 100%);
		margin: 4px auto 0;
		color: #0a0b24;
		font-size: var(--odi-font-24, 24px);
		font-weight: 700;
		line-height: 1.35;
		letter-spacing: 0;
	}

	.report-assistance #vr-help-message {
		width: min(460px, 100%);
		min-height: 50px;
		margin: 32px auto 0;
		color: #696e8a;
		font-size: var(--odi-font-16, 16px);
		font-weight: 500;
		line-height: 1.45;
		letter-spacing: 0;
	}

	.dialog-actions {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 12px;
		margin-top: clamp(20px, 4vh, 40px);
	}

	.report-assistance .dialog-actions {
		margin-top: 46px;
	}

	.report-assistance .dialog-actions :global(.button) {
		border-radius: 8px;
	}

	.report-assistance .dialog-actions :global(.text-button) {
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.report-assistance .dialog-actions :global(.button.secondary:not(:disabled)) {
		color: #616678;
		border-color: #caced9;
	}

	.action-error {
		margin: 0;
		color: var(--accent);
	}

	@media (max-width: 760px) {
		.ready-content {
			padding-block: 32px 48px;
		}

		.ready-title-group {
			gap: 12px;
		}

		.ready-title-group h1 {
			font-size: var(--odi-font-42, 24px);
			line-height: 1.35;
			word-break: keep-all;
		}

		.pin-help {
			font-size: var(--odi-font-26, 14px);
		}

		.pin-code,
		.initial-pin .pin-code {
			margin-top: clamp(36px, 8vh, 68px);
		}

		.ready-actions,
		.pin-waiting .ready-actions,
		.initial-pin .ready-actions,
		.result-ready .result-actions {
			margin-top: clamp(32px, 6vh, 56px);
		}

		.session-result {
			margin-top: clamp(28px, 6vh, 48px);
			flex-direction: column;
		}

		.result-ready .session-result {
			margin-top: clamp(28px, 6vh, 48px);
		}
		.session-image-wrap {
			width: 100%;
			height: auto;
		}

		.session-image {
			height: auto;
		}

		.session-facts div {
			flex-wrap: wrap;
		}
	}

	@media (max-width: 370px) {
		.session-facts {
			grid-template-columns: 1fr;
		}
	}

	@media (max-height: 850px) and (min-width: 641px) {
		.ready-content { padding-block: clamp(24px, 5vh, 48px) 32px; }
		.ready-title-group { gap: 10px; }
		.ready-title-group h1 { font-size: var(--odi-font-42, clamp(24px, 4.5vh, 36px)); }
		.pin-code, .initial-pin .pin-code {
			margin-top: clamp(20px, 5vh, 40px);
			font-size: var(--odi-font-190, clamp(76px, 14vh, 130px));
		}
		.ready-actions, .pin-waiting .ready-actions, .initial-pin .ready-actions, .result-ready .result-actions {
			margin-top: clamp(18px, 5vh, 36px);
		}
		.session-result, .result-ready .session-result { margin-top: clamp(18px, 4vh, 36px); }
		.experience-chip { margin: 16px 0 0; }
	}
	@media (max-height: 620px) {
		.report-assistance { padding-top: 40px; }
		.report-assistance #vr-help-message { margin-top: 18px; min-height: 0; }
		.report-assistance .dialog-actions { margin-top: 20px; }
	}
	@media (max-width: 430px) {
		.dialog-actions { grid-template-columns: minmax(0, 1fr); }
	}
</style>
