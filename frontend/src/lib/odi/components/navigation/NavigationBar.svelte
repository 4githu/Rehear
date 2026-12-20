<!-- src/lib/odi/components/navigation/NavigationBar.svelte -->
<script lang="ts">

	import { goto } from '$app/navigation';
	import { locale, copy, message as t } from '$lib/odi/i18n';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { auth } from '$lib/stores/mainauth';
	import { odiuser } from '$lib/odi/stores';
	import { API_BASE as API } from '$lib/config/api';

	import Button from '$lib/odi/components/common/Button.svelte';
	import NavigationItem from './NavigationItem.svelte';
	import ProfileDropdown from './ProfileDropdown.svelte';

	import Logo from '$lib/odi/icons/LOGO.svg';
	import AccountCircle from '$lib/odi/icons/figma-ui/sidebar-avatar.svg';
	import Add from '$lib/odi/icons/figma-ui/sidebar-plus.svg';
	import Home from '$lib/odi/icons/figma-ui/sidebar-home.svg';
	import HomeSelected from '$lib/odi/icons/figma-ui/sidebar-home-selected.svg';
	import Favorites from '$lib/odi/icons/figma-ui/sidebar-favorites.svg';
	import FavoritesSelected from '$lib/odi/icons/figma-ui/sidebar-favorites-selected.svg';
	import Report from '$lib/odi/icons/figma-ui/sidebar-report.svg';
	import ReportSelected from '$lib/odi/icons/figma-ui/sidebar-report-selected.svg';
	import MyPractice from '$lib/odi/icons/figma-ui/sidebar-practice.svg';
	import MyPracticeSelected from '$lib/odi/icons/figma-ui/sidebar-practice-selected.svg';

	import {
		figmaArrowForward,
		figmaClose
	} from '$lib/odi/icons';

	let {
		userName = '사용자',
		planName = '새싹 보이스',
		onNewSession,
		onOpenAccount,
		onOpenSettings,
		onCloseMobile
	}: {
		userName?: string;
		planName?: string;
		onNewSession?: () => void;
		onOpenAccount?: () => void;
		onOpenSettings?: () => void;
		onCloseMobile?: () => void;
	} = $props();

	let showProfile = $state(false);
	let navigation: HTMLElement;

	const displayName = $derived(
		$odiuser?.config?.profile?.nickname ?? $auth?.data?.name ?? userName
	);
	const displayLevel = $derived($odiuser?.config?.profile?.level || planName);
	const displayProfileImage = $derived($odiuser?.config?.profile?.profile_image || AccountCircle);
	const isLoggedIn = $derived(Boolean($odiuser));

	const currentPage = $derived.by(() => {
		const pathname = page.url.pathname;

		if (pathname.startsWith('/report')) return 'report';
		if (pathname.startsWith('/practice')) return 'practice';
		if (pathname.startsWith('/templates')) return 'favorites';
		if (pathname == '/') return 'home';

		return null;
	});

	function toggleProfile(event: MouseEvent) {
		event.stopPropagation();
		showProfile = !showProfile;
	}

	async function logout() {
		await Promise.all([
			fetch(`${API}/auth/logout`, {
				method: 'POST',
				credentials: 'include'
			}).catch(() => null),
			odiuser.logout().catch(() => null)
		]);

		auth.logout();
		showProfile = false;
		goto('/');
	}

	function openAccount() {
		showProfile = false;
		onOpenAccount?.();
	}

	function openSettings() {
		showProfile = false;
		onOpenSettings?.();
	}

	function closeMobileAfterNavigation(event: MouseEvent) {
		if (!event.ctrlKey && !event.metaKey && !event.shiftKey && !event.altKey &&
			window.matchMedia('(max-width: 900px)').matches) {
			onCloseMobile?.();
		}
	}

	function trackNavigation(node: HTMLElement) {
		navigation = node;
	}
	onMount(() => {
		function handleOutside(event: MouseEvent) {
			if (showProfile && navigation && !navigation.contains(event.target as Node)) {
				showProfile = false;
			}
		}

		document.addEventListener('click', handleOutside);

		return () => {
			document.removeEventListener('click', handleOutside);
		};
	});
</script>

<aside class="navigation" {@attach trackNavigation}>
	<button
		type="button"
		class="sidebar-close clickable"
		aria-label={t($locale, 'closeSidebar')}
		onclick={onCloseMobile}
	>
		<span class="desktop-mark"><img src={figmaArrowForward} alt="" /></span><span
			class="mobile-mark"><img src={figmaClose} alt="" /></span
		>
	</button>
	<div class="top">
		<div class="logo-area">
			<img class="logo" src={Logo} alt="Re:hear" />
			<p class="text-caption slogan">Practice. Feedback. Real Growth.</p>
		</div>

		<div class="new-session">
			<Button width="212px" leadingIcon={Add} iconSize={26} onclick={onNewSession}>{t($locale, 'newSession')}</Button>
		</div>

		<nav class="menu" aria-label="Re:hear">
			<NavigationItem
				label={t($locale, 'home')}
				icon={currentPage === 'home' ? HomeSelected : Home}
				selected={currentPage === 'home'}
				href="/"
				onclick={closeMobileAfterNavigation}
			/>
			<NavigationItem
				label={t($locale, 'templates')}
				icon={currentPage === 'favorites' ? FavoritesSelected : Favorites}
				selected={currentPage === 'favorites'}
				href="/templates"
				onclick={closeMobileAfterNavigation}
			/>
			<NavigationItem
				label={t($locale, 'reports')}
				icon={currentPage === 'report' ? ReportSelected : Report}
				selected={currentPage === 'report'}
				href="/report"
				onclick={closeMobileAfterNavigation}
			/>
			<NavigationItem
				label={t($locale, 'practice')}
				icon={currentPage === 'practice' ? MyPracticeSelected : MyPractice}
				selected={currentPage === 'practice'}
				href="/practice"
				onclick={closeMobileAfterNavigation}
			/>
		</nav>
	</div>

	<div class="bottom" class:home-account={currentPage === 'home'}>

		<button
			type="button"
			class="my-page clickable"
			aria-expanded={showProfile}
			onclick={toggleProfile}
		>
			<div class="my-page-left">
				<img class="profile-icon" src={displayProfileImage} alt="" />
				<span class="account-copy">
					<strong class="text-body-medium">{isLoggedIn ? displayName : ($locale === 'ko' ? '마이페이지' : 'My Page')}</strong>
					<small class="text-caption-nav">{isLoggedIn ? copy($locale, displayLevel) : t($locale, 'signInHint')}{#if $odiuser?.experience} Lv. {$odiuser.experience.level}{/if}</small>
				</span>
			</div>

			<span class="arrow"><img src={figmaArrowForward} alt="" /></span>
		</button>

		{#if showProfile}
			<div class="profile-dropdown">
				<ProfileDropdown
					userName={isLoggedIn ? displayName : t($locale, 'signIn')}
                    loggedIn={isLoggedIn}
					planName={displayLevel}
					profileImage={displayProfileImage}
					onOpenAccount={openAccount}
					onOpenSettings={openSettings}
					onLogout={logout}
				/>
			</div>
		{/if}
	</div>
</aside>

<!---->

<style>

	.navigation {
		display: flex;
		flex-direction: column;
		justify-content: space-between;
		box-sizing: border-box;
		width: min(260px, 100vw);
		height: 100vh;
		height: 100dvh;
		overflow-y: auto;
		padding: 38px 17px 18px 20px;
		background: var(--brand-dark);
		position: relative;
		flex-shrink: 0;
	}

	.top {
		width: 100%;
		display: flex;
		flex-direction: column;
		align-items: center;
		gap: 0;
	}

	.logo-area {
		width: min(222px, 100%);
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: 8px;
	}

	.logo {
		width: 150px;
		height: 38.43px;
		object-fit: contain;
	}

	.slogan {
		width: 100%;
		min-height: 19px;
		color: var(--surface);
		font-size: 14px;
		font-weight: 400;
		line-height: 1.2;
		letter-spacing: -0.01em;
		white-space: nowrap;
	}

	.new-session {
		margin-top: 28px;
	}

	.menu {
		width: min(212px, 100%);
		display: flex;
		flex-direction: column;
		gap: 8px;
		margin-top: 22px;
	}

	.new-session :global(button) {
		background: #807dfe;
		gap: 12px;
		border-radius: 8px;
	}

	.new-session :global(.text-button) {
		font-size: 18px;
		font-weight: 400;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.bottom {
		position: relative;
		margin-left: 1px;
	}

	.home-account {
		margin-inline: -10px -10px;
	}

	.home-account .my-page {
		width: min(240px, 100%);
	}

	.my-page {
		width: min(212px, 100%);
		height: 50px;
		padding: 0 4px 0 0;
		display: flex;
		align-items: center;
		justify-content: space-between;
		border-radius: var(--radius-sm);
		color: var(--surface);
	}

	.my-page:hover {
		background: rgb(from var(--surface) r g b / 8%);
	}

	.my-page-left {
		display: flex;
		align-items: center;
		gap: 10px;
	}
	.account-copy {
		display: grid;
		gap: 2px;
		text-align: left;
	}
	.account-copy strong {
		color: var(--surface);
		font-size: 16px;
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}
	.account-copy small {
		color: #7371e5;
		font-size: 14px;
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.profile-icon {
		width: 32px;
		height: 32px;
		border-radius: 50%;
		object-fit: cover;
	}

	.arrow,
	.desktop-mark,
	.mobile-mark {
		display: grid;
		width: 24px;
		height: 24px;
		place-items: center;
	}
	.arrow img,
	.desktop-mark img,
	.mobile-mark img {
		display: block;
		width: 24px;
		height: 24px;
		object-fit: contain;
	}
	.desktop-mark img {
		transform: rotate(180deg);
		transform-origin: center;
		filter: brightness(0) invert(1);
	}
	.arrow img {
		filter: brightness(0) invert(1);
	}

	.profile-dropdown {
		position: absolute;
		left: 0;
		bottom: 64px;
		z-index: 10;
	}

	.sidebar-close {
		position: absolute;
		top: 12px;
		right: 10px;
		width: 34px;
		height: 34px;
		display: grid;
		place-items: center;
		border-radius: 8px;
		color: var(--surface);
		font-size: 30px;
		line-height: 1;
	}

	.sidebar-close:hover {
		background: rgb(from var(--surface) r g b / 10%);
	}

	.navigation :global(:focus-visible) {
		outline-color: var(--surface);
	}

	@media (min-width: 901px) {
		.sidebar-close {
			display: none;
		}
	}

	.mobile-mark {
		display: none;
	}

	@media (max-width: 900px) {
	.navigation {
			padding-inline: 17px;
		}

		.desktop-mark {
			display: none;
		}

		.mobile-mark {
			display: inline;
		}
	}
    @media (max-height: 620px) {
      .navigation { padding-top: 20px; padding-bottom: 10px; }
      .new-session { margin-top: 12px; }
      .menu { margin-top: 10px; gap: 2px; }
    }
</style>
