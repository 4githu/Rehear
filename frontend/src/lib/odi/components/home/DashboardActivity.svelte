<script lang="ts">
	import { onMount } from 'svelte';
	import { API_BASE } from '$lib/config/api';
	import { locale } from '$lib/odi/i18n';
	import Modal from '$lib/odi/components/login/Modal.svelte';
	import Button from '$lib/odi/components/common/Button.svelte';

	type Schedule = { pin_code: string; state: 'waiting' | 'running'; created_at: string; expires_at: string; title: string | null };
	type Notification = { id: string; session_id: string | null; status: 'ready' | 'failed'; created_at: string; title: string | null };
	let { mode, onClose }: { mode: 'schedule' | 'notifications'; onClose: () => void } = $props();
	let data = $state<{ schedule: Schedule[]; notifications: Notification[] } | null>(null);
	let failed = $state(false);
	let loading = $state(false);
	const title = $derived(mode === 'schedule' ? ($locale === 'en' ? 'My schedule' : '나의 일정') : ($locale === 'en' ? 'Notifications' : '알림'));

	async function load(signal?: AbortSignal) {
		loading = true;
		failed = false;
		try {
			const response = await fetch(`${API_BASE}/odi/db/me/dashboard-activity`, { credentials: 'include', signal });
			if (!response.ok) throw new Error('Failed to load dashboard activity');
			data = await response.json();
		} catch {
			if (!signal?.aborted) failed = true;
		} finally {
			loading = false;
		}
	}
	onMount(() => {
		const controller = new AbortController();
		void load(controller.signal);
		return () => controller.abort();
	});
	function date(value: string) {
		const normalized = value.includes('T') ? value : `${value.replace(' ', 'T')}Z`;
		return new Date(normalized).toLocaleString($locale === 'en' ? 'en-US' : 'ko-KR');
	}
</script>

<Modal labelledby="dashboard-activity-title" minHeight="280px" {onClose}>
	<div class="activity">
		<h2 id="dashboard-activity-title">{title}</h2>
		{#if loading}
			<p role="status">{$locale === 'en' ? 'Loading…' : '불러오는 중…'}</p>
		{:else if failed}
			<p role="alert">{$locale === 'en' ? 'Unable to load the information.' : '정보를 불러오지 못했어요.'}</p>
			<Button variant="outline" onclick={() => void load()}>{$locale === 'en' ? 'Try again' : '다시 시도'}</Button>
		{:else if mode === 'schedule'}
			{#if !data?.schedule.length}
				<p>{$locale === 'en' ? 'No prepared VR sessions.' : '준비된 VR 세션이 없어요.'}</p>
			{:else}
				<ul data-testid="dashboard-schedule">
					{#each data.schedule as item (item.pin_code)}
						<li><strong>{item.title || ($locale === 'en' ? 'Untitled session' : '제목 없는 세션')}</strong>
							<span>{item.state === 'waiting' ? ($locale === 'en' ? 'Waiting for VR' : 'VR 연결 대기') : ($locale === 'en' ? 'In progress' : 'VR 진행 중')}</span>
							{#if item.state === 'waiting'}<span>{$locale === 'en' ? 'Expires' : '만료'} {date(item.expires_at)}</span>{/if}
						</li>
					{/each}
				</ul>
			{/if}
		{:else if !data?.notifications.length}
			<p>{$locale === 'en' ? 'No report notifications.' : '리포트 알림이 없어요.'}</p>
		{:else}
			<ul data-testid="dashboard-notifications">
				{#each data.notifications as item (item.id)}
					<li><strong>{item.status === 'ready' ? ($locale === 'en' ? 'Report ready' : '리포트 생성 완료') : ($locale === 'en' ? 'Report generation failed' : '리포트 생성 실패')}</strong>
						{#if item.title}<span>{item.title}</span>{/if}
						<span>{date(item.created_at)}</span>
						{#if item.session_id}<a href={`/report/${encodeURIComponent(item.session_id)}`} onclick={onClose}>{$locale === 'en' ? 'View report' : '리포트 보기'}</a>{/if}
					</li>
				{/each}
			</ul>
		{/if}
		<Button block onclick={onClose}>{$locale === 'en' ? 'Close' : '닫기'}</Button>
	</div>
</Modal>

<style>
	.activity { display: grid; gap: 16px; padding: 24px; }
	ul { display: grid; gap: 12px; list-style: none; margin: 0; padding: 0; }
	li { display: grid; gap: 4px; padding: 12px 0; border-bottom: 1px solid var(--line, #caced9); overflow-wrap: anywhere; }
	li span { color: var(--muted, #616678); }
	a { color: var(--primary); }
</style>
