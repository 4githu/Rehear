<script lang="ts">
	import { locale } from '$lib/odi/i18n';
	import { odiuser } from '$lib/odi/stores';
	import Modal from '$lib/odi/components/login/Modal.svelte';
	import Button from '$lib/odi/components/common/Button.svelte';

	let { current, onClose }: { current: number | null; onClose: () => void } = $props();
	const frequencies = [2, 3, 5] as const;
	let selected = $state<(typeof frequencies)[number] | null>(null);
	$effect.pre(() => {
		selected = frequencies.find((value) => value === current) ?? null;
	});
	let saving = $state(false);
	let failed = $state(false);
	async function save() {
		if (selected === null || saving) return;
		saving = true;
		failed = false;
		try {
			await odiuser.updateWeeklyGoal(selected);
			onClose();
		} catch {
			failed = true;
		} finally {
			saving = false;
		}
	}
</script>

<Modal labelledby="weekly-goal-title" minHeight="280px" {onClose}>
	<div class="editor">
		<h2 id="weekly-goal-title">{$locale === 'en' ? 'Weekly practice goal' : '주간 훈련 목표 설정'}</h2>
		<p>{$locale === 'en' ? 'How many presentation or interview sessions will you complete each week?' : '일주일에 발표 또는 면접 세션을 몇 회 마칠지 선택해 주세요.'}</p>
		<div class="choices">
			{#each frequencies as frequency (frequency)}
				<button type="button" class:selected={selected === frequency} aria-pressed={selected === frequency} onclick={() => (selected = frequency)}>{$locale === 'en' ? `${frequency} times / week` : `주 ${frequency}회`}</button>
			{/each}
		</div>
		{#if failed}<p role="alert">{$locale === 'en' ? 'Unable to save. Please try again.' : '목표를 저장하지 못했어요. 다시 시도해 주세요.'}</p>{/if}
		<Button block disabled={selected === null || saving} onclick={() => void save()}>{$locale === 'en' ? 'Save goal' : '목표 저장'}</Button>
	</div>
</Modal>

<style>
	.editor { display: grid; gap: 16px; padding: 24px; }
	.choices { display: flex; flex-wrap: wrap; gap: 8px; }
	.choices button { flex: 1; border: 1px solid #caced9; border-radius: 8px; padding: 12px; }
	.choices button.selected { border-color: var(--primary); color: var(--primary); }
</style>
