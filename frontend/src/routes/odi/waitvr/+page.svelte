<script lang="ts">
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import Button from '$lib/odi/components/common/Button.svelte';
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
			help: 'VR에서 세션을 진행해 주세요'
		},
		queued: {
			title: '리포트 생성 대기 중입니다',
			help: '분석이 시작되면 이 화면이 자동으로 갱신됩니다.'
		},
		generating: {
			title: '결과 리포트를 생성하고 있습니다',
			help: '완료되면 이 화면에서 리포트를 열 수 있습니다.'
		},
		ready: { title: '리포트 생성이 완료되었습니다' },
		failed: { title: '리포트를 생성하지 못했어요' },
		expired: { title: 'PIN이 만료되었습니다.' },
		cancelled: { title: '세션이 취소되었습니다.' }
	} satisfies Record<string, { title: string; help?: string }>;

	let mounted = false;
	let isExperienceSession = $state(false);
	let isStarting = $state(false);
	let isRetryingReport = $state(false);
	let startError = $state('');
	let retryError = $state('');
	let pollingError = $state('');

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
	const message = $derived(statusCopy[status]);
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
		if (!mounted || !targetPin) return;
		pollingError = '';

		try {
			await session.pollUntilFinished(targetPin);
		} catch (error) {
			if (mounted && session.get().pin_code === targetPin) {
				pollingError = error instanceof Error ? error.message : '세션 상태를 확인하지 못했습니다.';
			}
		}
	}

	async function startSession(regenerate = false) {
		if (isStarting) return;
		isStarting = true;
		startError = '';
		pollingError = '';
		retryError = '';

		try {
			if (regenerate) {
				session.clear();
			} else {
				const requestedMode = page.url.searchParams.get('mode');
				const payload = await auth.check();
				if (!mounted) return;
				const email = payload?.data?.email?.trim().toLowerCase() ?? '';
				isExperienceSession = requestedMode === 'experience' && email === EXPERIENCE_ACCOUNT_EMAIL;
			}

			if (isExperienceSession) {
				await session.startExperiencePresentation();
			} else {
				await session.startFromCurrentTemplate();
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
			await startPolling();
		} catch (error) {
			retryError = error instanceof Error ? error.message : '리포트 생성 재시도에 실패했습니다.';
		} finally {
			isRetryingReport = false;
		}
	}
</script>

<main class="ready-page">
	<div class="glow" aria-hidden="true"></div>

	<section class="ready-content">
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
					<img class="session-image" src="/rehear/vr-session-illustration.png" alt="" />
					{#if status === 'queued' || status === 'generating' || isRetryingReport}
						<span class="image-overlay" aria-hidden="true"><span class="spinner"></span></span>
					{/if}
				</div>
				<div class="session-info">
					<span class="session-badge">{copy($locale, isInterview ? '면접' : '발표')}</span>
					<h2>
						{snapshot?.type === 'interview'
							? snapshot.environment?.company_name || copy($locale, '면접')
							: presentation?.environment?.title || copy($locale, '발표 세션')}
					</h2>
					<div class="session-facts">
						{#if snapshot?.environment?.duration_minutes != null}
							<div>
								<span>{copy($locale, isInterview ? '면접 시간' : '발표 시간')}</span>
								<strong
									>{snapshot.environment.duration_minutes}
									{copy($locale, '분')}</strong
								>
							</div>
						{/if}
						{#if presentation?.audience?.audience_count != null}
							<div>
								<span>{copy($locale, '청중 규모')}</span>
								<strong
									>{presentation.audience.audience_count}
									{copy($locale, '명')}</strong
								>
							</div>
						{/if}
						{#if presentation?.environment?.place}
							<div>
								<span>{copy($locale, '발표 환경')}</span>
								<strong>{copy($locale, presentation.environment.place)}</strong>
							</div>
						{/if}
						{#if presentation?.audience?.audience_type}
							<div>
								<span>{copy($locale, '청중 유형')}</span>
								<strong>{copy($locale, presentation.audience.audience_type)}</strong>
							</div>
						{/if}
					</div>
				</div>
			</div>
		{/if}

		<div class="ready-actions" class:result-actions={showSession}>
			{#if status === 'ready' && preSession?.session_id}
				<Button size="lg" block href={'/report/' + preSession.session_id}>
					{copy($locale, '결과 리포트 보기')}
				</Button>
			{:else if status === 'failed' && !pollingError}
				<Button size="lg" block disabled={isRetryingReport} onclick={retryReport}>
					{copy($locale, isRetryingReport ? '리포트 재생성 중...' : '리포트 생성 다시 시도')}
				</Button>
			{:else if status === 'waiting' || status === 'expired' || status === 'cancelled'}
				<Button
					variant="soft"
					size="lg"
					block
					disabled={isStarting}
					onclick={() => void startSession(true)}
				>
					{copy($locale, 'PIN 번호 다시 생성하기')}
				</Button>
			{:else if status === 'startFailed'}
				<Button size="lg" block disabled={isStarting} onclick={() => void startSession()}>
					{copy($locale, '다시 시도하기')}
				</Button>
			{/if}

			{#if (startError && startError !== message.title) || retryError}
				<p class="action-error" role="alert">
					{copy($locale, startError || retryError)}
				</p>
			{/if}
			{#if pollingError}
				<p class="action-error" role="alert">{copy($locale, pollingError)}</p>
				<Button variant="secondary" size="lg" block onclick={startPolling}>
					{copy($locale, '상태 다시 확인')}
				</Button>
			{/if}
		</div>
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

	.session-result {
		width: min(760px, 100%);
		margin-top: clamp(48px, 8vh, 90px);
		padding: 14px;
		display: flex;
		gap: 18px;
		text-align: left;
		border: 1px solid #e6e8f1;
		border-radius: 12px;
		background: #fff;
		box-shadow: 0 3px 8px #05063214;
		align-items: stretch;
	}

	.session-image-wrap {
		position: relative;
		width: 31%;
		min-width: 0;
		align-self: stretch;
	}

	.session-image {
		display: block;
		width: 100%;
		height: 100%;
		min-height: 135px;
		object-fit: cover;
		border-radius: 6px;
	}

	.image-overlay {
		position: absolute;
		inset: 0;
		display: grid;
		place-items: center;
		background: #0003;
		border-radius: 6px;
	}

	.spinner {
		width: 40px;
		height: 40px;
		border: 5px solid #ffffff66;
		border-top-color: white;
		border-radius: 50%;
		animation: spin 1s linear infinite;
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
		padding: 3px 0;
	}

	.session-info h2 {
		font-size: 20px;
		line-height: 1.35;
		margin: 10px 0 14px;
		overflow-wrap: anywhere;
	}

	.session-badge {
		font-size: 12px;
		color: #493fe0;
		background: #eeedff;
		border-radius: 6px;
		padding: 4px 8px;
	}

	.session-facts {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 6px;
	}

	.session-facts div {
		display: flex;
		justify-content: space-between;
		gap: 8px;
		padding: 8px 10px;
		border-radius: 5px;
		background: #f2f2f5;
		font-size: 12px;
		color: #686e81;
	}

	.session-facts strong {
		color: #505669;
		text-align: right;
		overflow-wrap: anywhere;
	}

	.result-actions {
		margin-top: 36px;
	}

	.action-error {
		margin: 0;
		color: var(--accent);
	}

	@media (max-width: 600px) {
		.ready-title-group h1 {
			font-size: 24px;
			line-height: 1.35;
			word-break: keep-all;
		}

		.pin-help {
			font-size: 14px;
		}
		.session-result {
			flex-direction: column;
		}
		.session-image-wrap {
			width: 100%;
			height: 150px;
		}

		.session-facts div {
			flex-wrap: wrap;
		}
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
