<script lang="ts">
	import { locale, copy } from "$lib/odi/i18n";
	import SurfaceCard from '$lib/odi/components/common/SurfaceCard.svelte';

	import SegmentedControl from '$lib/odi/components/session/SegmentedControl.svelte';
	import SessionSlider from '$lib/odi/components/session/SessionSlider.svelte';
	import { audienceCountMin, audienceCountMax, audienceCounts, isAudienceCount } from '$lib/odi/domain/audienceCount';

	import AudienceType from '$lib/odi/icons/figma-ui/session-audience-type.svg';
	import AudiencePersona from '$lib/odi/icons/figma-ui/session-audience-persona.svg';
	import Person from '$lib/odi/icons/figma-ui/session-persona-person.svg';
	import School from '$lib/odi/icons/figma-ui/session-persona-school.svg';
	import Crown from '$lib/odi/icons/figma-ui/session-persona-crown.svg';
	import Group from '$lib/odi/icons/figma-ui/session-persona-group.svg';

	type PersonaType = '' | 'general' | 'student' | 'judge' | 'mixed';

	const recommendedLevels = {
		general: { expertise: 1, interest: 2 },
		student: { expertise: 2, interest: 3 },
		judge: { expertise: 3, interest: 2 },
		mixed: { expertise: 2, interest: 2 }
	} satisfies Record<Exclude<PersonaType, ''>, { expertise: number; interest: number }>;

	function applyRecommendedLevels(value: string) {
		if (value !== 'general' && value !== 'student' && value !== 'judge' && value !== 'mixed') return;
		expertiseLevel = recommendedLevels[value].expertise;
		interestLevel = recommendedLevels[value].interest;
	}

	let {
		personaType = $bindable(''),
		audienceSize = $bindable(6),
		expertiseLevel = $bindable(2),
		interestLevel = $bindable(2)
	}: {
		personaType?: PersonaType;
		audienceSize?: number;
		expertiseLevel?: number;
		interestLevel?: number;
	} = $props();

	const personaItems = $derived([
		{
			value: 'general',
			icon: Person,
			label: copy($locale, "일반 청중"),
			description: copy($locale, "비전공자")
		},
		{
			value: 'student',
			icon: School,
			label: copy($locale, "학생 중심"),
			description: copy($locale, "관련 전공생")
		},
		{
			value: 'judge',
			icon: Crown,
			label: copy($locale, "심사위원 중심"),
			description: copy($locale, "교수 및 평가위원")
		},
		{
			value: 'mixed',
			icon: Group,
			label: copy($locale, "혼합"),
			description: copy($locale, "다양한 청중")
		}
	]);

	const audienceSizeTicks = $derived(audienceCounts.map((value) => ({
		value,
		label: `${value}${$locale === 'ko' ? '명' : ''}`
	})));

	const levelTicks = $derived([
		{ value: '1', label: copy($locale, "낮음") },
		{ value: '2', label: copy($locale, "중간") },
		{ value: '3', label: copy($locale, "높음") }
	]);
</script>

<SurfaceCard padding="43px 36px 36px" minHeight="609px">
	<div class="interviewer-content">
		<section class="persona-section">
			<div class="section-header">
				<div class="title-row">
					<div class="title-icon">
						<img src={AudienceType} alt="" />
					</div>

					<h2 class="text-title-middle">{copy($locale, "청중 유형")}</h2>
				</div>

				<p class="helper text-caption-medium">{copy($locale, "청중 유형을 선택하면 추천 설정이 자동 적용됩니다.")}</p>
				<p class="helper text-caption-medium">{$locale === 'en' ? 'Persona-specific question and reaction policies are coming soon. Expertise and interest settings currently apply.' : '페르소나별 질문·반응 정책은 준비 중입니다. 현재는 전문성과 관심도 설정이 적용됩니다.'}</p>
			</div>

			<SegmentedControl
				variant="card"
				stretch
				items={personaItems}
				label={copy($locale, "청중 유형")}
				bind:selected={personaType}
				onselect={applyRecommendedLevels}
			/>
		</section>

		<section class="audience-section">
			<div class="section-header">
				<div class="title-row">
					<div class="title-icon">
						<img src={AudiencePersona} alt="" />
					</div>

					<h2 class="text-title-middle">{copy($locale, "청중 페르소나")}</h2>
				</div>
			</div>

			<div class="audience-slider">
				{#if !isAudienceCount(audienceSize)}
					<label for="audience-reselection" class="text-title-small">{copy($locale, '청중 규모')}</label>
					<select id="audience-reselection" bind:value={audienceSize}>
						<option value={0} disabled>{copy($locale, '인원 다시 선택')}</option>
						{#each audienceCounts as count}<option value={count}>{count}{copy($locale, '명')}</option>{/each}
					</select>
				{:else}
				<SessionSlider
					label={copy($locale, "청중 규모")}
					mode="range"
					min={audienceCountMin}
					max={audienceCountMax}
					step={1}
					majorTicks={audienceSizeTicks}
					showValue
					valueDigits={2}
					valueSuffix={$locale === "en" ? "" : "명"}
					bind:value={audienceSize}
				/>
				{/if}
			</div>
		</section>

		<section class="level-row">
			<div class="level-field">
				<div class="level-header">
					<h3 class="text-title-small">{copy($locale, "전문성 수준")}</h3>
				</div>

				<SegmentedControl
					items={levelTicks}
					itemWidth="158px"
					gap="12px"
					stretch
					label={copy($locale, "전문성 수준")}
					bind:selected={() => String(expertiseLevel), (value) => (expertiseLevel = Number(value))}
				/>
			</div>

			<div class="level-field">
				<div class="level-header">
					<h3 class="text-title-small">{copy($locale, "관심도 수준")}</h3>
				</div>

				<SegmentedControl
					items={levelTicks}
					itemWidth="158px"
					gap="12px"
					stretch
					label={copy($locale, "관심도 수준")}
					bind:selected={() => String(interestLevel), (value) => (interestLevel = Number(value))}
				/>
			</div>
		</section>
	</div>
</SurfaceCard>

<style>
	.interviewer-content {
		display: flex;
		flex-direction: column;
		container-type: inline-size;
		container-name: session-personas;
	}

	.persona-section {
		display: flex;
		flex-direction: column;
		gap: 24px;
	}

	.section-header {
		display: flex;
		align-items: center;
		flex-wrap: wrap;
		gap: 24px;
	}

	.section-header h2 {
		color: #030812;
		line-height: 1.2;
	}

	.title-row {
		display: flex;
		align-items: center;
		gap: var(--space-2);
	}

	.title-icon {
		width: 36px;
		height: 36px;

		display: flex;
		align-items: center;
		justify-content: center;

		border-radius: var(--radius-full);

		background: rgba(0, 80, 255, 0.15);
	}

	.title-icon img {
		width: 36px;
		height: 36px;
	}

	.helper {
		color: #909090;
		font-size: var(--odi-font-18, 18px);
		font-weight: 400;
		line-height: 1.3;
		letter-spacing: -0.01em;
	}

	.audience-section {
		display: flex;
		flex-direction: column;
		gap: var(--space-5);

		margin-top: 36px;
	}

	.audience-slider {
		--slider-inline-start: 20px;
		--slider-inline-end: 16px;
		--slider-outset: 12px;
		--slider-label-gap: 3px;
		--slider-first-label-shift: -95%;
		--slider-last-label-shift: -50%;
		width: 100%;
	}

	.level-row {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 32px;

		margin-top: 44px;
		margin-inline-end: 12px;
	}

	.level-field {
		display: flex;
		flex-direction: column;
		gap: 16px;
	}

	.level-header {
		display: flex;
		flex-direction: column;
		gap: var(--space-1);
	}

	@media (max-width: 760px) {
		.audience-slider,
		.level-row {
			width: 100%;
			margin-left: 0;
			padding-left: 0;
		}

		.level-row {
			grid-template-columns: 1fr;
		}
	}

	@container session-personas (max-width: 560px) {
		.section-header {
			gap: 12px;
		}

		.level-row {
			grid-template-columns: 1fr;
			gap: 20px;
			margin-top: 30px;
			margin-inline-end: 0;
		}
	}
</style>
