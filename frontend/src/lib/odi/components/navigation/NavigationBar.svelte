<!-- src/lib/odi/components/navigation/NavigationBar.svelte -->
<script lang="ts">

	import { goto } from '$app/navigation';
	import { locale, copy, message as t } from '$lib/odi/i18n';
	import { page } from '$app/state';
	import { onMount } from 'svelte';
	import { auth } from '$lib/stores/mainauth';
	import { odiuser } from '$lib/odi/stores';
	import { resolveDisplayName, formatProfileLevel } from '$lib/odi/domain/accountDisplay';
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
		userName,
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
		resolveDisplayName($odiuser?.config?.profile?.nickname, $auth?.data?.name, userName?.trim() || t($locale, 'user'))
	);
	const displayLevel = $derived(formatProfileLevel(copy($locale, $odiuser?.config?.profile?.level || planName), $odiuser?.experience?.level));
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
			<Button width="100%" leadingIcon={Add} iconSize={26} onclick={onNewSession}>{t($locale, 'newSession')}</Button>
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

	<div class="bottom">

		<button
			type="button"
			class="my-page clickable"
			aria-expanded={showProfile}
			onclick={toggleProfile}
		>
			<div class="my-page-left">
				<img class="profile-icon" src={displayProfileImage} alt="" />
				<span class="account-copy">
					<strong class="text-body-medium" title={isLoggedIn ? displayName : undefined}>{isLoggedIn ? displayName : ($locale === 'ko' ? '마이페이지' : 'My Page')}</strong>
					<small class="text-caption-nav">{isLoggedIn ? displayLevel : t($locale, 'signInHint')}</small>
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
		--nav-x-unit: calc(var(--sidebar-width, 260px) / 260);
		--nav-unit: min(var(--nav-x-unit), calc(100dvh / 1080));
		--nav-item-width: calc(212 * var(--nav-x-unit));
		--nav-profile-width: calc(240 * var(--nav-x-unit));
		--nav-row-height: clamp(44px, calc(50 * var(--nav-unit)), 64px);
		--nav-label-size: clamp(15px, calc(18 * var(--nav-unit)), 22px);
		--nav-icon-size: clamp(20px, calc(24 * var(--nav-unit)), 30px);
		--nav-avatar-size: clamp(28px, calc(32 * var(--nav-unit)), 42px);
		--nav-dropdown-row-height: clamp(36px, calc(40 * var(--nav-unit)), 52px);
		--nav-item-padding: clamp(8px, calc(12 * var(--nav-x-unit)), 16px);
		--nav-item-gap: clamp(8px, calc(10 * var(--nav-unit)), 14px);
		--nav-radius: clamp(6px, calc(8 * var(--nav-unit)), 10px);
		display: flex;
		flex-direction: column;
		justify-content: space-between;
		box-sizing: border-box;
		width: 100%;
		height: 100vh;
		height: 100dvh;
		overflow-y: auto;
		padding: clamp(20px, calc(38 * var(--nav-unit)), 48px) calc(17 * var(--nav-x-unit)) clamp(10px, calc(18 * var(--nav-unit)), 24px) calc(20 * var(--nav-x-unit));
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
		width: min(calc(222 * var(--nav-x-unit)), 100%);
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		gap: clamp(6px, calc(8 * var(--nav-unit)), 10px);
	}

	.logo {
		width: clamp(126px, calc(150 * var(--nav-unit)), 200px);
		height: auto;
		aspect-ratio: 150 / 38.43;
		object-fit: contain;
	}

	.slogan {
		width: 100%;
		min-height: calc(19 * var(--nav-unit));
		color: var(--surface);
		font-size: clamp(12px, calc(14 * var(--nav-unit)), 18px);
		font-weight: 400;
		line-height: 1.2;
		letter-spacing: -0.01em;
		white-space: normal;
	}

	.new-session {
		width: min(var(--nav-item-width), 100%);
		margin-top: clamp(12px, calc(28 * var(--nav-unit)), 36px);
	}

	.menu {
		width: min(var(--nav-item-width), 100%);
		display: flex;
		flex-direction: column;
		gap: clamp(4px, calc(8 * var(--nav-unit)), 12px);
		margin-top: clamp(10px, calc(22 * var(--nav-unit)), 30px);
	}

	.new-session :global(button) {
		background: #807dfe;
		height: var(--nav-row-height);
		min-height: var(--nav-row-height);
		padding: 0 var(--nav-item-padding);
		gap: clamp(8px, calc(12 * var(--nav-unit)), 16px);
		border-radius: var(--nav-radius);
	}

	.new-session :global(.icon) {
		width: clamp(20px, calc(26 * var(--nav-unit)), 34px) !important;
		height: clamp(20px, calc(26 * var(--nav-unit)), 34px) !important;
		flex-shrink: 0;
	}

	.new-session :global(.text-button) {
		font-size: var(--nav-label-size);
		font-weight: 400;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.bottom {
		position: relative;
		margin-inline: calc(-10 * var(--nav-x-unit));
	}

	.my-page {
		width: min(var(--nav-profile-width), 100%);
		height: var(--nav-row-height);
		padding: 0 calc(4 * var(--nav-x-unit)) 0 0;
		display: flex;
		align-items: center;
		justify-content: space-between;
		border-radius: var(--nav-radius);
		color: var(--surface);
	}

	.my-page:hover {
		background: rgb(from var(--surface) r g b / 8%);
	}

	.my-page-left {
		display: flex;
		align-items: center;
		min-width: 0;
		gap: var(--nav-item-gap);
	}
	.account-copy {
		display: grid;
		min-width: 0;
		gap: 2px;
		text-align: left;
	}
	.account-copy strong,
	.account-copy small {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
	.account-copy strong {
		color: var(--surface);
		font-size: clamp(14px, calc(16 * var(--nav-unit)), 20px);
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}
	.account-copy small {
		color: #7371e5;
		font-size: clamp(12px, calc(14 * var(--nav-unit)), 18px);
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.profile-icon {
		flex-shrink: 0;
		width: var(--nav-avatar-size);
		height: var(--nav-avatar-size);
		border-radius: 50%;
		object-fit: cover;
	}

	.arrow,
	.desktop-mark,
	.mobile-mark {
		display: grid;
		flex-shrink: 0;
		width: var(--nav-icon-size);
		height: var(--nav-icon-size);
		place-items: center;
	}
	.arrow img,
	.desktop-mark img,
	.mobile-mark img {
		display: block;
		width: var(--nav-icon-size);
		height: var(--nav-icon-size);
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
		bottom: calc(var(--nav-row-height) + clamp(8px, calc(14 * var(--nav-unit)), 18px));
		--nav-dropdown-width: 100%;
		width: min(calc(228 * var(--nav-x-unit)), 100%);
		max-height: calc(100dvh - var(--nav-row-height) - 34px);
		overflow-y: auto;
		overscroll-behavior: contain;
		z-index: 10;
	}

	.sidebar-close {
		position: absolute;
		top: clamp(8px, calc(12 * var(--nav-unit)), 16px);
		right: calc(10 * var(--nav-x-unit));
		width: clamp(34px, calc(34 * var(--nav-unit)), 44px);
		height: clamp(34px, calc(34 * var(--nav-unit)), 44px);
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
			padding-inline: calc(17 * var(--nav-x-unit));
		}

		.desktop-mark {
			display: none;
		}

		.mobile-mark {
			display: inline;
		}
	}
    @media (max-height: 620px) {
      .navigation { padding-top: 20px; padding-bottom: 10px; gap: 16px; }
      .top, .bottom { flex-shrink: 0; }
      .new-session { margin-top: 12px; }
      .menu { margin-top: 10px; gap: 2px; }
    }
</style>
