<script lang="ts">
	import { locale } from '$lib/odi/i18n';

	let { value }: { value: string | number } = $props();
</script>

<p class="legacy-value-hint" role="status">
	{#if $locale === 'ko'}
		저장된 값 ‘{value}’이 있어요. 다음 단계로 이동하려면 지원되는 옵션을 선택해 주세요.
	{:else}
		Previously saved value: ‘{value}’. Choose a supported option to continue.
	{/if}
</p>

<style>
	.legacy-value-hint {
		margin: 0;
		color: var(--text-secondary);
		font-size: var(--odi-font-13, 13px);
		line-height: 1.5;
		overflow-wrap: anywhere;
	}
</style>
