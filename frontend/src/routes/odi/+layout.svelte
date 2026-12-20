<!-- src/routes/odi/+layout.svelte -->
<script lang="ts">
	import '$lib/odi/workspace.css';
	import '$lib/odi/styles/globals.css';

	import { observeTypography } from '$lib/odi/styles/observeTypography';
	import type { Snippet } from 'svelte';
	import { onMount, tick } from 'svelte';
	import { goto } from '$app/navigation';
	import { initLocale, locale, message as t } from '$lib/odi/i18n';
	import { page } from '$app/state';

	import { auth } from '$lib/stores/mainauth';
	import { odiuser, template } from '$lib/odi/stores';
	import { API_BASE as API } from '$lib/config/api';

	import NavigationBar from '$lib/odi/components/navigation/NavigationBar.svelte';
	import SessionStartModal from '$lib/odi/components/session/SessionStartModal.svelte';
	import OdiGuestModal from '$lib/odi/components/login/OdiGuestModal.svelte';
	import LoginModal from '$lib/odi/components/login/LoginModal.svelte';
	import AccountModal from '$lib/odi/components/login/AccountModal.svelte';
	import ReportSettingsModal from '$lib/odi/components/login/ReportSettingsModal.svelte';
	import OdiJoinRequiredModal from '$lib/odi/components/login/OdiJoinRequiredModal.svelte';

	type SessionType = 'presentation' | 'interview';

	let {
		children
	}: {
		children: Snippet;
	} = $props();

	let showStartModal = $state(false);
	let showGuestModal = $state(false);
	let showLoginModal = $state(false);
	let showAccountModal = $state(false);
	let showReportSettingsModal = $state(false);
	let showJoinRequiredModal = $state(false);
	let checkingAccess = $state(true);
	let sidebarOpen = $state(true);
	let compactLayout = $state(false);
	let sidebarToggle = $state<HTMLButtonElement>();
	let sidebar = $state<HTMLDivElement>();

	let mainAuthName = $state('');
	let mainAuthEmail = $state('');

	const authPlacement = $derived(sidebarOpen && !compactLayout ? 'content' : 'viewport');
	const isAuthExceptionPage = $derived(/^\/(join|rehear-register|login)(\/|$)/.test(page.url.pathname));

	onMount(() => {
		const media = window.matchMedia('(max-width: 900px)');
		function syncSidebar() {
			compactLayout = media.matches;
			sidebarOpen = !compactLayout;
		}
		syncSidebar();
		media.addEventListener('change', syncSidebar);
		initLocale();
		void checkAccess();
		return () => media.removeEventListener('change', syncSidebar);
	});

	async function checkAccess() {
		if (isAuthExceptionPage) {
			checkingAccess = false;
			return;
		}

		try {
			const result = await odiuser.checkAccess();

			if (result.status === 'odi_authenticated') {
				showGuestModal = false;
				showJoinRequiredModal = false;
				return;
			}

			if (result.status === 'main_authenticated_needs_odi_join') {
				const payload = auth.get();

				mainAuthName = payload?.data?.name ?? '사용자';
				mainAuthEmail = payload?.data?.email ?? '';

				showJoinRequiredModal = true;
				return;
			}

			showGuestModal = true;
		} catch {
			// 백엔드가 잠시 응답하지 않아도 빈 화면에 멈추지 않고 로그인 UI를 표시합니다.
			showGuestModal = true;
		} finally {
			checkingAccess = false;
		}
	}

	async function openSidebar() {
		sidebarOpen = true;
		await tick();
		sidebar?.querySelector<HTMLElement>('.sidebar-close')?.focus();
	}

	async function closeSidebar(restoreFocus = true) {
		sidebarOpen = false;
		if (restoreFocus) {
			await tick();
			sidebarToggle?.focus();
		}
	}

	function handleEscape(event: KeyboardEvent) {
		if (!compactLayout || !sidebarOpen || event.key !== 'Escape' || event.defaultPrevented) return;
		event.preventDefault();
		void closeSidebar();
	}

	function openStartModal() {
		if (compactLayout) void closeSidebar(false);
		if (!odiuser.get()) {
			showGuestModal = true;
			return;
		}

		showStartModal = true;
	}

	async function closeStartModal() {
		showStartModal = false;
		if (compactLayout) {
			await tick();
			sidebarToggle?.focus();
		}
	}

	function selectSessionType(type: SessionType) {
		showStartModal = false;
		// 새 세션은 진행 중이던 draft와 최근 사용 설정을 물려받지 않습니다.
		template.clear();
		template.setDefault(type);

		if (type === 'presentation') {
			goto('/session/presentation');
			return;
		}

		goto('/session/interview');
	}

	function loadPreviousSession() {
		showStartModal = false;
		goto('/templates');
	}

	function closeGuestModal() {
		showGuestModal = false;
	}

	function openLoginModal() {
		showGuestModal = false;
		showLoginModal = true;
	}

	function closeLoginModal() {
		showLoginModal = false;
	}

	function openRegisterPage() {
		showGuestModal = false;
		goto('/rehear-register');
	}

	function handleLoginSuccess() {
		const payload = auth.get();

		mainAuthName = payload?.data?.name ?? '사용자';
		mainAuthEmail = payload?.data?.email ?? '';

		showGuestModal = false;
		showLoginModal = false;

		if (!odiuser.get()) {
			showJoinRequiredModal = true;
		}
	}

	function openAccountModal() {
		if (!odiuser.get()) {
			showGuestModal = false;
			showLoginModal = true;
			return;
		}

		showAccountModal = true;
		if (compactLayout) void closeSidebar(false);
	}

	function closeAccountModal() {
		showAccountModal = false;
	}

	function openReportSettingsModal() {
		if (!odiuser.get()) {
			showLoginModal = true;
			return;
		}

		showReportSettingsModal = true;
		if (compactLayout) void closeSidebar(false);
	}

	function closeReportSettingsModal() {
		showReportSettingsModal = false;
	}

	function goOdiJoin() {
		showJoinRequiredModal = false;
		goto('/join');
	}

	async function logoutMainAuth() {
		await Promise.all([
			fetch(`${API}/auth/logout`, {
				method: 'POST',
				credentials: 'include'
			}).catch(() => null),
			odiuser.logout().catch(() => null)
		]);

		auth.logout();
		odiuser.clear();

		showJoinRequiredModal = false;
		showGuestModal = true;
	}
</script>

<svelte:window onkeydown={handleEscape} />

<div class="layout odi-typography-layout" class:sidebar-expanded={sidebarOpen} class:registration-page={/^\/(join|rehear-register)(\/|$)/.test(page.url.pathname)} aria-busy={checkingAccess}>
	{#if !sidebarOpen}
		<button
			type="button"
			class="sidebar-open clickable"
			aria-label={t($locale, 'openSidebar')}
			aria-expanded={sidebarOpen}
			aria-controls="rehear-sidebar"
			bind:this={sidebarToggle}
			onclick={openSidebar}
		>
			<span></span><span></span><span></span>
		</button>
	{/if}

	{#if sidebarOpen}
		<button
			type="button"
			class="sidebar-backdrop"
			aria-label={t($locale, 'closeMenu')}
			tabindex="-1"
			onclick={() => closeSidebar()}
		></button>
	{/if}

	<div id="rehear-sidebar" bind:this={sidebar} class:open={sidebarOpen} class="sidebar" inert={!sidebarOpen}>
		<NavigationBar
			onNewSession={openStartModal}
			onOpenAccount={openAccountModal}
			onOpenSettings={openReportSettingsModal}
			onCloseMobile={() => closeSidebar()}
		/>
	</div>

	<div class="content" use:observeTypography inert={compactLayout && sidebarOpen}>
		{@render children()}
	</div>

	{#if showGuestModal && !checkingAccess && !isAuthExceptionPage}
		<OdiGuestModal {authPlacement} onClose={closeGuestModal} onRegister={openRegisterPage} onLogin={openLoginModal} />
	{/if}

	{#if showLoginModal}
		<LoginModal {authPlacement} onClose={closeLoginModal} onLoginSuccess={handleLoginSuccess} />
	{/if}

	{#if showStartModal}
		<SessionStartModal
			onclose={closeStartModal}
			onselect={selectSessionType}
			onload={loadPreviousSession}
		/>
	{/if}

	{#if showAccountModal}
		<AccountModal onClose={closeAccountModal} />
	{/if}

	{#if showReportSettingsModal}
		<ReportSettingsModal onClose={closeReportSettingsModal} />
	{/if}

	{#if showJoinRequiredModal && !checkingAccess && !isAuthExceptionPage}
		<OdiJoinRequiredModal
			userName={mainAuthName}
			userEmail={mainAuthEmail}
			onJoin={goOdiJoin}
			onLogout={logoutMainAuth}
		/>
	{/if}
</div>

<style>
	.layout {
		--sidebar-width: calc(clamp(220px, calc(100vw - 153.7037037dvh), 360px) * 0.9);
		display: grid;
		grid-template-columns: 0 minmax(0, 1fr);
		min-height: 100vh;
		background: var(--background);
	}

	.layout.sidebar-expanded {
		grid-template-columns: var(--sidebar-width) minmax(0, 1fr);
	}

	@media (min-width: 901px) {
		.layout.sidebar-expanded {
			--odi-overlay-sidebar: var(--sidebar-width);
			background: linear-gradient(to right, var(--brand-dark) var(--sidebar-width), var(--background) var(--sidebar-width));
		}
		.content {
			padding-inline: 5%;
		}
	}

	.sidebar {
		position: fixed;
		top: 0;
		left: 0;
		width: min(var(--sidebar-width), 100vw);
		height: 100vh;
		height: 100dvh;
		z-index: 100;
		transform: translateX(-100%);
		transition: transform 180ms ease;
	}

	.sidebar.open {
		transform: translateX(0);
	}

	.content {
		--odi-page-padding-inline: 0px;
		grid-column: 2;
		min-height: 100vh;
		min-width: 0;
		background: var(--surface);
	}

	.sidebar-open {
		position: fixed;
		top: 8px;
		left: 8px;
		z-index: 999;
		width: 34px;
		height: 34px;
		display: grid;
		place-content: center;
		gap: 5px;
		border: 1px solid var(--cool-grey-light-active);
		border-radius: 10px;
		background: var(--surface);
		box-shadow: var(--shadow-sm);
	}

	.sidebar-open span {
		width: 20px;
		height: 2px;
		border-radius: 2px;
		background: var(--brand-dark);
	}

	.sidebar-backdrop {
		display: none;
	}

	@media (max-width: 900px) {
		.layout,
		.layout.sidebar-expanded {
			--sidebar-width: min(260px, 100vw);
			grid-template-columns: minmax(0, 1fr);
		}

		.sidebar-open {
			top: 14px;
			left: 14px;
			width: 44px;
			height: 44px;
		}

		.layout.registration-page { position: relative; }
		.registration-page .sidebar-open { position: absolute; }

		.sidebar {
			z-index: 1001;
		}

		.sidebar-backdrop {
			position: fixed;
			inset: 0;
			z-index: 1000;
			display: block;
			background: rgba(3, 8, 18, 0.42);
		}

		.content {
			grid-column: 1;
			padding-top: 64px;
			padding-inline: clamp(20px, 3vw, 51px);
		}
	}

	@media (prefers-reduced-motion: reduce) {
		.sidebar {
			transition: none;
		}
	}
</style>
