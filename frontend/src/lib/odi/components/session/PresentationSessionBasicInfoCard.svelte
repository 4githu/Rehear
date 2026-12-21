<!-- src/lib/odi/components/session/PresentationSessionBasicInfoCard.svelte -->
<script lang="ts">
	import { locale, copy } from "$lib/odi/i18n";
	import SurfaceCard from "$lib/odi/components/common/SurfaceCard.svelte";
	import TextInput from "$lib/odi/components/common/TextInput.svelte";
	import SessionSelect from "$lib/odi/components/session/SessionSelect.svelte";
	import SegmentedControl from "$lib/odi/components/session/SegmentedControl.svelte";
	import SessionSlider from "$lib/odi/components/session/SessionSlider.svelte";
	import {
		formatDurationInput,
		minutesToSeconds,
		roundDuration,
		secondsToMinutes,
		type DurationUnit
	} from "$lib/odi/utils/duration";
	import {
		podium as 세미나실콘,
		school as 학회장콘,
		chair_alt as 강의실콘,
		alarm as 알람콘

	} from "$lib/odi/icons";

	//console.log(알람콘);

	let {
		title = $bindable(""),
		purpose = $bindable(""),
		language = $bindable(""),
		place = $bindable(""),
		durationMinutes = $bindable(0),
		questionCount = $bindable(0)
	}: {
		title?: string;
		purpose?: string;
		language?: string;
		place?: string;
		durationMinutes?: number;
		questionCount?: number;
	} = $props();

	const purposeItems = $derived([
		{ label: copy($locale, "정보 전달"), value: "정보 전달" },
		{ label: copy($locale, "설득"), value: "설득" },
		{ label: copy($locale, "연구 결과 공유"), value: "연구 결과 공유" },
		{ label: copy($locale, "성과 보고"), value: "성과 보고" },
		{ label: copy($locale, "아이디어 제안"), value: "아이디어 제안" },
		{ label: copy($locale, "프로젝트 목적"), value: "프로젝트 목적" },
		{ label: copy($locale, "프로젝트 발표"), value: "프로젝트 발표" },
		{ label: copy($locale, "사업 제안"), value: "사업 제안" },
		{ label: copy($locale, "수업 발표"), value: "수업 발표" }
	]);

	const languageItems = $derived([
		{ label: copy($locale, "한국어"), value: "한국어" },
		{ label: copy($locale, "영어"), value: "영어" }
	]);

	const durationItems = $derived([
		{ label: copy($locale, "5분"), value: "5" },
		{ label: copy($locale, "10분"), value: "10" },
		{ label: copy($locale, "15분"), value: "15" },
		{ label: copy($locale, "2분"), value: "2" },
		{ label: copy($locale, "20분"), value: "20" },
		{ label: copy($locale, "30분"), value: "30" },
		{ label: copy($locale, "직접 입력"), value: "custom" }
	]);
	const presetDurations = new Set([2, 5, 10, 15, 20, 30]);
	let customDuration = $state(false);
	let customUnit = $state<DurationUnit>('minutes');
	let customValue = $state('2');
	let customSeconds = $state(120);

	const durationSelectValue = $derived(
		customDuration || !presetDurations.has(durationMinutes) ? 'custom' : String(durationMinutes)
	);

	$effect(() => {
		if (!customDuration && durationMinutes > 0 && !presetDurations.has(durationMinutes)) {
			customSeconds = durationMinutes * 60;
			customValue = formatDurationInput(durationMinutes);
		}
	});

	function selectDuration(event: Event) {
		const value = (event.currentTarget as HTMLSelectElement).value;
		if (value === 'custom') {
			customDuration = true;
			customUnit = 'minutes';
			customSeconds = durationMinutes > 0 ? durationMinutes * 60 : 120;
			customValue = formatDurationInput(customSeconds / 60);
			applyCustomDuration();
			return;
		}

		customDuration = false;
		durationMinutes = Number(value);
	}

	function applyCustomDuration() {
		const numericValue = Number(customValue);
		if (!Number.isFinite(numericValue) || numericValue <= 0) {
			durationMinutes = 0;
			return;
		}

		const roundedValue = roundDuration(numericValue);
		customValue = formatDurationInput(roundedValue);
		customSeconds = customUnit === 'minutes' ? roundedValue * 60 : roundedValue;
		// 기존 JSON의 duration_minutes 필드를 그대로 사용해 이전 코드와 호환합니다.
		durationMinutes = customSeconds / 60;
	}

	function changeCustomUnit(event: Event) {
		const nextUnit = (event.currentTarget as HTMLSelectElement).value as DurationUnit;
		customUnit = nextUnit;
		customValue = formatDurationInput(
			nextUnit === 'minutes' ? secondsToMinutes(customSeconds) : minutesToSeconds(customSeconds / 60)
		);
	}

	const placeItems = $derived([
		{ label: `${copy($locale, "강의실")} · ${$locale === 'en' ? 'Coming soon' : '준비 중'}`, value: "강의실", icon: 강의실콘, disabled: true },
		{ label: copy($locale, "세미나실"), value: "세미나실", icon: 세미나실콘 },
		{ label: `${copy($locale, "학회 발표장")} · ${$locale === 'en' ? 'Coming soon' : '준비 중'}`, value: "학회 발표장", icon: 학회장콘, disabled: true }
	]);

	const questionTicks = $derived([0, 1, 2, 3, 4, 5].map((value) => ({ value, label: value === 0 ? ($locale === 'ko' ? '0개' : '0') : copy($locale, `${value}개`) })));
</script>

<SurfaceCard padding="43px 36px 36px" minHeight="609px">
	<div class="presentation-basic-card">
		<section class="form-section">
			<h2 class="text-title-middle">{copy($locale, "발표 기본 정보")}</h2>

		<div class="top-grid">
			<TextInput
				label={copy($locale, "발표 제목")}
				required
				placeholder={copy($locale, "입력해주세요")}
				width="100%"
				bind:value={title}
			/>

			<div class="field">
				<div class="label text-body-active">
					<span>{copy($locale, "발표 목적")}</span>
					<span class="required">*</span>
				</div>

				<SessionSelect
					label={copy($locale, "발표 목적")}
					items={purposeItems}
					width="100%"
					placeholder={copy($locale, "발표 목적 선택")}
					bind:value={purpose}
				/>
			</div>

			<div class="field">
				<div class="label text-body-active">{copy($locale, "사용 언어")}</div>

				<SessionSelect
					label={copy($locale, "사용 언어")}
					items={languageItems}
					width="100%"
					bind:value={language}
				/>
			</div>
		</div>
		</section>

		<section class="form-section environment">
			<h2 class="text-title-middle">{copy($locale, "발표 환경 정보")}</h2>
			<div class="environment-grid">
			<div class="left-column">
				<div class="field">
					<div class="label text-body-active">
						<span>{copy($locale, "발표 시간")}</span>
						<span class="required">*</span>
					</div>

					<SessionSelect
						label={copy($locale, "발표 시간")}
						items={durationItems}
						value={durationSelectValue}
						visibleOptions={3}
						width="100%"
						icon={알람콘}
						onchange={selectDuration}
					/>

					{#if durationSelectValue === 'custom'}
						<div class="custom-duration-row">
							<input
								class="custom-duration-input text-body-medium"
								type="number"
								inputmode="decimal"
								min="0.01"
								step="0.01"
								aria-label={copy($locale, "직접 입력 발표 시간")}
								bind:value={customValue}
								oninput={applyCustomDuration}
							/>
							<select
								class="custom-duration-unit text-body-medium"
								aria-label={copy($locale, "발표 시간 단위")}
								value={customUnit}
								onchange={changeCustomUnit}
							>
								<option value="minutes">{copy($locale, "분")}</option>
								<option value="seconds">{copy($locale, "초")}</option>
							</select>
						</div>
						<p class="duration-help text-caption-medium">{copy($locale, "소수점 둘째 자리까지 입력할 수 있어요.")}</p>
					{/if}
				</div>

				<div class="field question-field">
					<SessionSlider
						label={copy($locale, "질의 응답 개수")}
						describedBy="presentation-question-help"
						mode="node"
						min={0}
						max={5}
						step={1}
						majorTicks={questionTicks}
						showCurrentTick
						showValue
						valueDigits={questionCount ? 2 : 1}
						valueSuffix={$locale === 'ko' ? '개' : ''}
						bind:value={questionCount}
					/>
					<p id="presentation-question-help" class="duration-help text-caption-medium">
						{copy($locale, "발표가 끝나면 발표 내용을 바탕으로 질문합니다. 0개를 선택하면 질의응답을 건너뜁니다.")}
					</p>
				</div>
			</div>

			<div class="right-column">
				<div class="field">
					<div class="label text-title-small">
						<span>{copy($locale, "발표 환경")}</span>
						<span class="required">*</span>
					</div>

					<SegmentedControl
						items={placeItems}
						itemWidth="calc((100% - 40px) / 3)"
						bind:selected={place}
					/>
					<p class="text-caption-medium">{$locale === 'en' ? 'The seminar room is currently available. Other environments are coming soon.' : '현재 회의실 환경(세미나실)에서 발표를 연습할 수 있습니다.'}</p>
				</div>
			</div>
			</div>
		</section>
	</div>
</SurfaceCard>

<style>
	.presentation-basic-card {
		container-type: inline-size;
		display: flex;
		flex-direction: column;
		gap: 74px;
	}

	.form-section {
		display: grid;
		gap: 24px;
	}

	.form-section h2 {
		color: #030812;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}

	.environment {
		gap: 24px;
	}

	.top-grid {
		display: grid;
		grid-template-columns: minmax(0, 739fr) repeat(2, minmax(0, 343fr));
		gap: 26px;
		align-items: start;
		padding-inline-end: 15px;
	}

	.top-grid > :global(.text-input) {
		margin-inline-end: 13px;
		max-width: calc(100% - 13px);
		gap: 10px;
	}

	.top-grid :global(.text-input input::placeholder) {
		color: #969cac;
		font-family: var(--font-family);
		font-size: var(--odi-font-18, 18px);
		font-weight: 400;
		line-height: 1.3;
		letter-spacing: -0.01em;
	}

	.top-grid :global(.text-input input) {
		border-color: #caced9;
		font-size: var(--odi-font-18, 18px);
		font-weight: 400;
		line-height: 1.3;
		letter-spacing: -0.01em;
		color: #030812;
		padding-inline-start: 19px;
	}

	.top-grid :global(.text-input input:not(:placeholder-shown)) {
		font-family: '42dot Sans', var(--font-family);
		font-weight: 500;
		line-height: 1.35;
	}

	.top-grid :global(.text-input .label),
	.top-grid > :last-child .label {
		font-family: '42dot Sans', var(--font-family);
		font-weight: 500;
		line-height: 1.5;
		letter-spacing: -0.01em;
		color: #030812;
	}

	.top-grid > :nth-child(2) .label,
	.left-column > :first-child .label {
		font-family: 'Noto Sans KR', var(--font-family);
		font-weight: 700;
		line-height: 1.2;
	}

	.top-grid > :nth-child(2) {
		padding-block-start: 3px;
		gap: 16px;
	}

	.top-grid > :last-child {
		gap: 16px;
	}

	.top-grid > :last-child .label {
		line-height: 1.5;
	}

	.top-grid :global(.text-input .required),
	.top-grid > :nth-child(2) .required,
	.left-column > :first-child .required {
		color: #030812;
	}

	.environment-grid {
		display: grid;
		grid-template-columns: minmax(0, 728fr) minmax(0, 727fr);
		gap: 37px;
		align-items: start;
	}

	.left-column,
	.right-column,
	.field {
		display: flex;
		flex-direction: column;
		gap: 13px;
	}

	.left-column {
		gap: 41px;
	}

	.left-column > :first-child {
		gap: 16px;
	}

	.question-field {
		--slider-outset: 14px;
		--slider-label-gap: 5px;
	}

	.question-field :global(.slider .header) {
		transform: translateY(6px);
	}

	@container (min-width: 981px) {
		.right-column {
			margin-block-start: -12px;
		}

		.right-column .field {
			gap: 24px;
			max-width: calc(100% - 6px);
		}
	}

	.question-field:not(:focus-within) .duration-help {
		position: absolute;
		width: 1px;
		height: 1px;
		clip-path: inset(50%);
		overflow: hidden;
	}

	.label {
		display: flex;
		align-items: center;
		gap: 4px;
		color: #030812;
		line-height: var(--odi-font-25, 25px);
		letter-spacing: -0.01em;
	}

	.required {
		color: var(--purple);
	}

	.left-column > :first-child .required {
		font-size: var(--odi-font-20, var(--body-size));
	}

	.custom-duration-row {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 112px;
		gap: var(--space-3);
	}

	.custom-duration-input,
	.custom-duration-unit {
		width: 100%;
		height: 52px;
		padding: 0 var(--space-4);
		border: 1px solid var(--border);
		border-radius: var(--radius-sm);
		background: var(--surface);
		color: var(--text-primary);
	}

	.duration-help {
		margin-top: calc(var(--space-2) * -1);
		color: var(--text-secondary);
	}

	@container (max-width: 980px) {
		.presentation-basic-card {
			gap: 32px;
		}

		.top-grid,
		.environment-grid {
			grid-template-columns: 1fr;
		}

		.top-grid > :global(.text-input) {
			margin-inline-end: 0;
			max-width: 100%;
		}
		.top-grid {
			padding-inline-end: 0;
		}
	}
	@media (max-height: 850px), (max-width: 640px) {
		.presentation-basic-card { gap: 28px; }
		.form-section, .environment { gap: 16px; }
		.left-column { gap: 24px; }
		.top-grid, .environment-grid { gap: 16px; }
	}
</style>
