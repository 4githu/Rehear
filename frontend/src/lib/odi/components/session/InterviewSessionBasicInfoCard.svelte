<script lang="ts">
	import SurfaceCard from "$lib/odi/components/common/SurfaceCard.svelte";

	import CompanyInfoSection from "$lib/odi/components/session/InterviewCompanyInfoSection.svelte";
	import InterviewInfoSection from "$lib/odi/components/session/InterviewInfoSection.svelte";

	let {
		company = $bindable(""),
		department = $bindable(""),
		position = $bindable(""),
		jobDetail = $bindable(""),

		interviewTime = $bindable(0),
		interviewSituation = $bindable(""),
		language = $bindable(""),
		interviewerCount = $bindable("0"),
		answerOrder = $bindable("")
	}: {
		company?: string;
		department?: string;
		position?: string;
		jobDetail?: string;

		interviewTime?: number;
		interviewSituation?: string;
		language?: string;
		interviewerCount?: string;
		answerOrder?: string;
	} = $props();
</script>

<SurfaceCard padding="43px 36px 36px" minHeight="609px">
	<div class="basic-info-content">
		<CompanyInfoSection
			bind:company
			bind:department
			bind:position
			bind:jobDetail
		/>

		<InterviewInfoSection
			bind:interviewTime
			bind:interviewSituation
			bind:language
			bind:interviewerCount
			bind:answerOrder
		/>
	</div>
</SurfaceCard>

<style>
	.basic-info-content {
		display: flex;
		flex-direction: column;
		gap: 81px;
	}

	@media (max-width: 1400px) {
		.basic-info-content {
			gap: 48px;
		}
	}

	@media (max-width: 640px) {
		.basic-info-content {
			gap: 32px;
		}
	}
	@media (max-height: 850px) {
		.basic-info-content { gap: 32px; }
	}
</style>
