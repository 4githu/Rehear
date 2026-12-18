<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import SurfaceCard from "$lib/odi/components/common/SurfaceCard.svelte";
	import SegmentedControl from "$lib/odi/components/session/SegmentedControl.svelte";
	import LegacyInterviewValueHint from '$lib/odi/components/session/LegacyInterviewValueHint.svelte';
	import { interviewChoices, isInterviewChoice } from '$lib/odi/domain/interviewSettings';

	import ArOnYou from '$lib/odi/icons/figma-ui/session-audience-persona.svg';
	import PermContactCalendar from '$lib/odi/icons/figma-ui/session-audience-type.svg';
	import Person from '$lib/odi/icons/figma-ui/session-persona-person.svg';
	import Business from '$lib/odi/icons/figma-ui/session-persona-business.svg';
	import Crown from '$lib/odi/icons/figma-ui/session-persona-crown.svg';
	import Group from '$lib/odi/icons/figma-ui/session-persona-group.svg';
	import Friendly from '$lib/odi/icons/figma-ui/session-style-friendly.svg';
	import Neutral from '$lib/odi/icons/figma-ui/session-style-neutral.svg';
	import Critical from '$lib/odi/icons/figma-ui/session-style-critical.svg';
	import Pressure from '$lib/odi/icons/figma-ui/session-style-pressure.svg';

	let {
		interviewerPersona = $bindable(""),
		interviewStyle = $bindable("")
	}: {
		interviewerPersona?: string;
		interviewStyle?: string;
	} = $props();

	const personaItems = $derived([
		{
			value: "hr",
			icon: Person,
			label: tr($siteLocale, "인사담당자(HR)"),
			description: tr($siteLocale, "조직 적합성과 성장 가능성\n중심으로 평가합니다.")
		},
		{
			value: "practical",
			icon: Business,
			label: tr($siteLocale, "실무자(Practical)"),
			description: tr($siteLocale, "직무 역량과 실무 적합성을\n중심으로 평가합니다.")
		},
		{
			value: "executive",
			icon: Crown,
			label: tr($siteLocale, "임원(Executive)"),
			description: tr($siteLocale, "전략적 사고와 리더십 역량을\n중심으로 평가합니다.")
		},
		{
			value: "mixed",
			icon: Group,
			label: tr($siteLocale, "혼합(Mixed)"),
			description: tr($siteLocale, "다양한 관점에서 다각도로\n평가받을 수 있습니다.")
		}
	]);

	const styleItems = $derived([
		{
			value: "friendly",
			icon: Friendly,
			label: tr($siteLocale, "우호적(Friendly)"),
			description: tr($siteLocale, "편안하고 긍정적인 분위기에서\n대화를 이끌어갑니다.")
		},
		{
			value: "neutral",
			icon: Neutral,
			label: tr($siteLocale, "일반적(Neutral)"),
			description: tr($siteLocale, "균형 잡힌 태도로 공정하고\n객관적인 질문을 합니다.")
		},
		{
			value: "critical",
			icon: Critical,
			label: tr($siteLocale, "비판적(Critical)"),
			description: tr($siteLocale, "날카로운 질문으로 깊이 있는\n답변을 요구합니다.")
		},
		{
			value: "pressure",
			icon: Pressure,
			label: tr($siteLocale, "압박형(Pressure)"),
			description: tr($siteLocale, "빠른 판단과 강한 압박 속에서\n역량을 테스트합니다.")
		}
	]);
</script>

<SurfaceCard padding="43px 36px" minHeight="609px">
	<div class="interviewer-setting-content">
		<section class="setting-section">
			<div class="section-title">
				<div class="title-icon">
					<img src={PermContactCalendar} alt="" />
				</div>

				<h2 class="text-title-middle">
					{tr($siteLocale, "면접관 페르소나")}
				</h2>
			</div>

			<SegmentedControl
				variant="card"
				stretch
				label={tr($siteLocale, '면접관 페르소나')}
				items={personaItems}
				bind:selected={interviewerPersona}
			/>
			{#if interviewerPersona && !isInterviewChoice(interviewerPersona, interviewChoices.persona)}
				<LegacyInterviewValueHint value={interviewerPersona} />
			{/if}
		</section>

		<section class="setting-section">
			<div class="section-title">
				<div class="title-icon">
					<img src={ArOnYou} alt="" />
				</div>

				<h2 class="text-title-middle">
					{tr($siteLocale, "면접 스타일")}
				</h2>
			</div>

			<SegmentedControl
				variant="card"
				stretch
				label={tr($siteLocale, '면접 스타일')}
				items={styleItems}
				bind:selected={interviewStyle}
			/>
			{#if interviewStyle && !isInterviewChoice(interviewStyle, interviewChoices.style)}
				<LegacyInterviewValueHint value={interviewStyle} />
			{/if}
		</section>
	</div>
</SurfaceCard>

<style>
	.interviewer-setting-content {
		--segment-card-height: 180px;
		--segment-card-gap: 14px;
		--segment-description-gap: 14px;
		--segment-icon-color: #81838f;
		display: flex;
		flex-direction: column;
		container-type: inline-size;
		container-name: session-personas;

		gap: 40px;
	}

	.setting-section {
		display: flex;
		flex-direction: column;

		gap: var(--space-6);
	}

	.section-title {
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

	.section-title h2 {
		color: #030812;
		line-height: 1.2;
	}
</style>
