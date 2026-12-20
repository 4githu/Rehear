<!-- src/lib/odi/components/login/OdiJoinCompleteStep.svelte -->
<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
 import { locale, copy } from "$lib/odi/i18n";
	import Button from "$lib/odi/components/common/Button.svelte";

	let {
		nickname,
		level = "새싹 보이스",
		onStartSession,
		onGoHome
	}: {
		nickname: string;
		level?: string;
		onStartSession?: () => void;
		onGoHome?: () => void;
	} = $props();
</script>

<div class="complete-page">
	<div class="glow" aria-hidden="true"></div>

	<section class="complete-content">
		<div class="title-group">
			<h1>{tr($siteLocale, "계정 설정이 완료되었어요")}<br />{tr($siteLocale, "Re:hear에 오신 걸 환영해요")}</h1>
			<p>{tr($siteLocale, "첫 세션을 시작하고 나만의 리포트와 훈련 기록을 쌓아보세요")}</p>
		</div>

		<div class="profile-card">
			<div class="profile-inner">
				<div class="profile-image">
					<img src="/rehear/seedling-profile.webp" alt="" />
				</div>

				<div class="level-badge">{level}</div>

				<strong>{nickname}</strong>

				<p>{tr($siteLocale, "첫 칭호를 획득했어요!")}<br />{tr($siteLocale, "앞으로의 성장을 응원해요")}</p>
			</div>
		</div>

		<div class="complete-actions">
			<Button variant="primary" size="lg" width="464px" onclick={onStartSession}>
				{tr($siteLocale, "첫 세션 만들기")}
			</Button>

			<Button variant="outline" size="lg" width="464px" onclick={onGoHome}>
				{copy($locale, "홈으로 이동하기")}
			</Button>
		</div>
	</section>
</div>

<style>
	.complete-page {
		position: relative;
		min-height: 100vh;
		display: flex;
		align-items: flex-start;
		justify-content: center;
		overflow: hidden;
		background: var(--surface);
	}

	.glow {
		position: absolute;
		width: 157.76%;
		height: 139.815vh;
		left: 50%;
		top: 0;
		transform: translateX(-50%);
		border-radius: var(--radius-full);
		background: url('/rehear/vr-session-glow.svg') center / 100% 100% no-repeat;
		pointer-events: none;
	}

	.complete-content {
		position: relative;
		z-index: 1;
		width: 100%;
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 40px;
		text-align: center;
		padding: 107px 0 98px;
	}

	.title-group {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: var(--space-4);
	}

	.title-group h1 {
		color: #030812;
		font-size: var(--odi-font-42, 42px);
		font-weight: var(--font-bold);
		line-height: var(--odi-font-53, 53px);
		letter-spacing: -0.01em;
	}

	.title-group p {
		color: var(--primary);
		font-size: var(--odi-font-26, 26px);
		font-weight: var(--font-medium);
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.profile-card {
		position: relative;
		isolation: isolate;
		width: min(370px, 100%);
		min-height: 500px;
		padding: 44px 16px;
		border: 1px solid transparent;
		border-radius: 16px;
		background: rgb(255 255 255 / 50%) padding-box;
	}

	.profile-card::before,
	.profile-card::after {
		content: '';
		position: absolute;
		inset: -1px;
		border-radius: inherit;
		pointer-events: none;
	}

	.profile-card::before {
		z-index: -1;
		background: rgb(255 255 255 / 40%);
		filter: blur(20px);
	}

	.profile-card::after {
		padding: 1px;
		background: linear-gradient(rgb(255 255 255 / 20%), #fff);
		mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0);
		mask-composite: exclude;
	}

	.profile-inner {
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 16px;
	}

	.profile-image {
		width: 203px;
		height: 203px;
		display: flex;
		align-items: center;
		justify-content: center;
		border-radius: var(--radius-full);
		background: rgba(255, 255, 255, 0.4);
		overflow: hidden;
		margin-bottom: 18px;
	}

	.profile-image img {
		width: 100%;
		height: 100%;
		object-fit: contain;
	}

	.level-badge {
		padding: 4px 16px;
		border-radius: var(--radius-full);
		background: rgba(255, 255, 255, 0.15);
		color: var(--primary);
		font-size: var(--odi-font-20, 20px);
		font-weight: var(--font-bold);
		line-height: 130%;
		letter-spacing: -0.01em;
	}

	.profile-inner strong {
		color: #030812;
		font-family: 'Noto Sans KR', var(--font-family);
		font-size: var(--odi-font-42, 42px);
		font-weight: var(--font-bold);
		line-height: 130%;
		letter-spacing: -0.01em;
		overflow-wrap: anywhere;
	}

	.profile-inner p {
		color: #353841;
		font-size: var(--odi-font-20, 20px);
		font-weight: var(--font-medium);
		line-height: 130%;
		letter-spacing: -0.01em;
	}

	.complete-actions {
		width: min(464px, 100%);
		display: flex;
		flex-direction: column;
		gap: var(--space-4);
	}
	.complete-actions :global(.outline) {
		background: #d9e0ff;
		border: 2px solid var(--primary);
	}
	.complete-actions :global(.outline:not(:focus-visible)) { outline: none; }
	.complete-actions :global(.text-button-start) {
		font-family: '42dot Sans', var(--font-family);
		font-weight: 500;
		line-height: 1.5;
		letter-spacing: -0.01em;
	}

	@media (max-width: 760px) {
		.complete-content { padding-block: 48px; }
		.title-group h1 { font-size: var(--odi-font-42, 30px); line-height: 1.25; }
		.title-group p { font-size: var(--odi-font-26, 20px); }
	}
</style>
