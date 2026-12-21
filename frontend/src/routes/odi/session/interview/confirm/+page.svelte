<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
 import { locale, copy } from "$lib/odi/i18n";
	import TemplateSaveBar from '$lib/odi/components/session/TemplateSaveBar.svelte';

	import Button from '$lib/odi/components/common/Button.svelte';
	import SurfaceCard from '$lib/odi/components/common/SurfaceCard.svelte';
	import SessionConfirmCard from '$lib/odi/components/session/SessionConfirmCard.svelte';
	import interviewPreview from '$lib/odi/assets/session-interview-preview.webp';
	import { goggle } from '$lib/odi/icons';
	import sessiontime from '$lib/odi/icons/figma-ui/session-summary-voice.svg';
	import audiencenum from '$lib/odi/icons/figma-ui/session-summary-audience.svg';
	import audiencepersona from '$lib/odi/icons/figma-ui/session-summary-persona.svg';
	import interviewFormat from '$lib/odi/icons/figma-ui/session-summary-interview.svg';

	import { template } from '$lib/odi/stores';
	const draft = $derived($template?.type === 'interview' ? $template : null);
	const applicationInfo = $derived({
		company: draft?.environment.company_name ?? '',
		department: draft?.environment.department ?? '',
		position: draft?.environment.position ?? ''
	});
	const sessionSummary = $derived([
		{ label: '면접 시간', icon: sessiontime, value: `${draft?.environment.duration_minutes ?? 0}분` },
		{
			label: '면접 형식',
			icon: interviewFormat,
			value: `${draft?.environment.interview_context ?? ''}, ${draft?.environment.interviewer_count ?? 0}명`
		},
		{
			label: '면접관 페르소나',
			icon: audiencenum,
			value:
				(
					{ hr: '인사담당자', practical: '실무자', executive: '임원', mixed: '혼합' } as Record<
						string,
						string
					>
				)[draft?.audience.interviewer_persona ?? ''] ??
				draft?.audience.interviewer_persona ??
				''
		},
		{
			label: '면접 스타일',
			icon: audiencepersona,
			value:
				(
					{ friendly: '친근한', neutral: '일반적', critical: '비판적', pressure: '압박' } as Record<
						string,
						string
					>
				)[draft?.audience.interview_style ?? ''] ??
				draft?.audience.interview_style ??
				''
		}
	]);
</script>

<main class="session-page setup-page interview-confirm">
	<header class="page-header">
		<p class="text-caption-main eyebrow">Session Setup</p>

		<div class="title-group">
			<h1 class="text-title-main">Ready for Re:hear 🌟</h1>

			<p class="text-caption-main description">
				{$siteLocale === 'en' ? 'Save your interview settings for when VR interview practice becomes available.' : '면접 환경을 저장해 두고 VR 면접 연습이 출시되면 이용할 수 있습니다.'}
			</p>
		</div>
	</header>

	<SurfaceCard padding="11px" minHeight="111px">
		<div class="application-card">
			<p class="text-body-medium label">{tr($siteLocale, "면접 정보")}</p>

			<div class="application-values">
				<p>{applicationInfo.company}</p>
				<span>·</span>
				<p>{applicationInfo.department}</p>
				<span>·</span>
				<p>{applicationInfo.position}</p>
			</div>
		</div>
	</SurfaceCard>

	<SessionConfirmCard previewImage={interviewPreview} previewAlt={copy($locale, "면접 세션 미리보기")} items={sessionSummary} />

	<div class="start-area">
		<Button width="464px" size="lg" leadingIcon={goggle} iconSize={36} disabled={true}
			>{$siteLocale === 'en' ? 'Coming soon' : '준비 중'}</Button
		>

		<p class="text-body-medium start-helper">
			{$siteLocale === 'en' ? 'VR interview practice is coming soon.' : 'VR 면접 연습은 준비 중입니다.'}
		</p>
	</div>
	<a class="edit-environment" href="/session/interview">{copy($locale, "환경 수정하기")}</a>
	<TemplateSaveBar />
</main>

<style>
	.edit-environment {
		padding: 12px 24px;
		border: 1px solid var(--primary);
		border-radius: var(--radius-sm);
		color: var(--primary);
		text-decoration: none;
		text-align: center;
		align-self: center;
		margin-top: 52px;
	}

	.interview-confirm :global(.surface-card:has(.confirm-card)) {
		margin-top: 22px;
	}
	.session-page {
		width: 100%;
		min-height: 100vh;
		padding: var(--odi-page-padding-top) var(--odi-page-padding-inline)
			var(--odi-page-padding-bottom);

		display: flex;
		flex-direction: column;

		gap: var(--space-5);
		background: var(--surface);
	}

	.page-header {
		display: flex;
		flex-direction: column;

		gap: var(--space-6);
	}

	.eyebrow {
		color: var(--primary);
	}

	.title-group {
		display: flex;
		flex-direction: column;

		gap: var(--space-2);
	}

	.description {
		color: var(--text-secondary);
	}

	.application-card {
		width: 100%;
		min-height: 89px;

		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;

		gap: 14px;
	}

	.label {
		color: var(--text-primary);
	}

	.application-values {
		display: flex;
		align-items: center;
		justify-content: center;

		gap: 14px;

		color: var(--text-primary);

		font-family: var(--font-family);
		font-size: var(--odi-font-22, 22px);
		font-weight: var(--font-bold);
		line-height: 140%;

		text-align: center;
		flex-wrap: wrap;
		word-break: keep-all;
	}

	.start-area {
		display: flex;
		flex-direction: column;
		align-items: center;

		gap: var(--space-4);

		margin-top: 49px;
	}

	.start-area :global(.button) {
		max-width: 100%;
	}

	.start-area :global(.text-button-start) {
		font-family: '42dot Sans', var(--font-family);
		font-size: var(--odi-font-22, 22px);
		font-weight: 500;
		line-height: 1.5;
		letter-spacing: -0.01em;
	}

	.start-helper {
		color: #81838f;
		text-align: center;
		font-size: var(--odi-font-18, 18px);
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	@media (max-width: 640px) {
		.session-page {
			padding-block: 24px 32px;
		}

		.application-card {
			align-items: flex-start;
			padding: 16px;
		}

		.application-values {
			align-items: flex-start;
			justify-content: flex-start;
			font-size: var(--odi-font-22, 18px);
			text-align: left;
		}
	}
</style>
