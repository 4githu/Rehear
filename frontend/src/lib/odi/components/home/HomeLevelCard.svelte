<script lang="ts">
	import { locale, copy } from '$lib/odi/i18n';
	import { formatProfileLevel } from '$lib/odi/domain/accountDisplay';
	import type { OdiExperience } from '$lib/odi/stores/odiuser';
	import AnimatedProgress from '../common/AnimatedProgress.svelte';

	let {
		profileImage,
		title = '새싹 보이스',
		experience,
		preview = false,
		loading = false
	}: {
		profileImage?: string;
		title?: string;
		experience?: OdiExperience;
		preview?: boolean;
		loading?: boolean;
	} = $props();

	const progress = $derived(preview
		? { value: 20, max: 100, remaining: 56 }
		: experience && Number.isFinite(experience.current_exp) && experience.current_exp >= 0
			&& Number.isFinite(experience.next_level_exp) && experience.next_level_exp > 0
			? {
				value: experience.current_exp,
				max: experience.next_level_exp,
				remaining: Math.max(0, experience.next_level_exp - experience.current_exp)
			}
			: null);
	const level = $derived(formatProfileLevel(copy($locale, title), experience?.level));
</script>

<img class="level-icon" src={profileImage || '/rehear/seedling-profile.webp'} alt="" />
<div class="level-copy" data-api-gap={!progress ? 'home-xp-progress' : undefined}>
	<dt>{$locale === 'en' ? 'Level' : '호칭'}</dt>
	<dd>{level}</dd>
	{#if progress}
		<AnimatedProgress max={progress.max} value={progress.value} label={preview
			? ($locale === 'en' ? 'Example level progress' : '예시 레벨 진행률')
			: ($locale === 'en' ? 'Level progress' : '레벨 진행률')} height="22px" radius="8px" />
		<span class="level-detail">{$locale === 'en' ? progress.remaining + ' points to the next level' : '다음 레벨업까지 ' + progress.remaining + ' Point'}</span>
	{:else}
		<div class="level-track-unavailable" aria-hidden="true"></div>
		<span class="level-detail" role="status">{loading
			? ($locale === 'en' ? 'Loading XP…' : 'XP 진행률을 불러오는 중…')
			: ($locale === 'en' ? 'Could not load XP progress' : 'XP 진행률을 불러오지 못했어요.')}</span>
	{/if}
</div>

<style>
	.level-icon { width: 72px; height: 72px; flex-shrink: 0; border-radius: 50%; object-fit: cover; }
	.level-copy { flex: 1; min-width: 0; word-break: keep-all; overflow-wrap: anywhere; }
	.level-copy dt, .level-copy dd { display: inline; font-size: var(--odi-font-18, 18px); font-weight: 400; line-height: 1.3; }
	.level-copy dt { color: #050632; }
	.level-copy dd { color: var(--primary); }
	.level-copy :global(.animated-progress), .level-track-unavailable { margin: 6px 0; }
	.level-track-unavailable { height: 22px; width: 100%; border-radius: 8px; background: #caced9; }
	.level-detail { display: block; color: #5f6578; font-size: var(--odi-font-18, 18px); }

	@container home (1000px <= width <= 1300px) {
		.level-icon { width: 48px; height: 48px; }
		.level-copy dt, .level-copy dd { font-size: var(--odi-font-18, 15px); }
		.level-detail { font-size: var(--odi-font-18, 14px); line-height: 1.3; }
	}
</style>
