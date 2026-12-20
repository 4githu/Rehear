<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
 import { locale, copy } from "$lib/odi/i18n";
	import ReportCard from './ReportCard.svelte';
	import { resolveReportMedia } from './reportMedia';
	import { formatSeconds } from './reportUtils';
	import { session as sessionStore } from '$lib/odi/stores';
	import { figmaArrowForward, figmaChevronDown, reportAudience, reportPlay, reportDetailInterpretation, Exclude, sms } from '$lib/odi/icons';
	import type { ReportFeedback, ReportMedia, ReportTimelineItem } from './reportTypes';

	let {
		feedback,
		sessionId,
		showMedia = true,
		maxItems = 4,
		onSelectedTime,
		variant = 'default'
	}: {
		feedback: ReportFeedback;
		sessionId: string;
		showMedia?: boolean;
		maxItems?: number;
		onSelectedTime?: (time: number | null) => void;
		variant?: 'default' | 'figma';
	} = $props();

	let expanded = $derived.by(() => {
		feedback;
		sessionId;
		return false;
	});
	let selectedIndex = $derived.by((): number | null => {
		feedback;
		sessionId;
		return variant === 'figma' && selectableItems.length > 0 ? 0 : null;
	});
	let videoElement = $state<HTMLVideoElement>();
	let fileInput = $state<HTMLInputElement>();
	let isPlaying = $derived.by(() => {
		feedback;
		sessionId;
		return false;
	});
	let uploading = $state(false);
	let uploadError = $derived.by(() => {
		feedback;
		sessionId;
		return '';
	});
	let uploadedMedia = $derived.by((): ReportMedia | undefined => {
		feedback;
		sessionId;
		return undefined;
	});

	const allItems = $derived(feedback.timeline ?? []);
	const problemItems = $derived.by(() => {
		const filtered = allItems.filter((item) => item.type === 'warning' || item.type === 'negative');
		return filtered.length > 0 ? filtered : allItems;
	});
	const selectableItems = $derived(variant === 'figma' ? allItems : problemItems);
	const visibleItems = $derived(expanded ? selectableItems : selectableItems.slice(0, maxItems));
	const resolvedMedia = $derived(resolveReportMedia(uploadedMedia ?? feedback.media, sessionId));
	const videoUrl = $derived(resolvedMedia.videoUrl);
	const videoTitle = $derived(resolvedMedia.title);
	const hasMediaPane = $derived(showMedia);
	const selectedItem = $derived(selectedIndex === null ? null : selectableItems[selectedIndex]);
	const selectedQuestionIntents = $derived(selectedItem?.source_step == null ? [] : [...new Set(
		(feedback.qa_feedback?.questions ?? feedback.qa_history ?? [])
			.filter((question) => question.source_steps?.includes(selectedItem!.source_step!) && question.intent?.trim())
			.map((question) => question.intent!.trim())
	)]);
	$effect(() => onSelectedTime?.(selectedItem?.time_sec ?? null));
	const selectedEvidence = $derived(
		selectedItem
			? (feedback.evidence ?? []).find((item) =>
					(selectedItem?.evidence_ids ?? [`segment-${selectedItem?.source_step}`]).includes(
						item.evidence_id
					)
				)
			: undefined
	);
	const selectedReactions = $derived(
		selectedItem
			? (feedback.reaction_trace ?? []).filter((item) =>
					(selectedItem?.reaction_ids ?? []).includes(item.reaction_id)
				)
			: []
	);
	const playbackLabel = $derived(
		$locale === 'en' ? (!videoUrl ? 'No video linked' : isPlaying ? 'Playing' : selectedItem ? 'Paused' : 'No selection') : !videoUrl ? '영상 미연결' : isPlaying ? '재생 중' : selectedItem ? '일시정지' : '선택 전'
	);

	function itemType(type: string) {
		if (type === 'positive') return 'positive';
		if (type === 'warning') return 'warning';
		return 'negative';
	}

	function segmentEnd(item: ReportTimelineItem) {
		return item.end_sec && item.end_sec > item.time_sec ? item.end_sec : item.time_sec + 8;
	}

	function impact(value: number | undefined) {
		if (!Number.isFinite(value)) return '—';
		const points = Math.round((value ?? 0) * 100);
		return `${points > 0 ? '+' : ''}${points}`;
	}

	async function selectItem(item: ReportTimelineItem, index: number) {
		selectedIndex = index;
		if (!videoUrl || !videoElement) return;

		videoElement.currentTime = Math.max(0, item.time_sec);

		try {
			await videoElement.play();
		} catch {
			isPlaying = false;
		}
	}

	function selectAdjacent(offset: number) {
		const nextIndex = (selectedIndex ?? 0) + offset;
		const next = selectableItems[nextIndex];
		if (!next) return;
		if (nextIndex >= visibleItems.length) expanded = true;
		void selectItem(next, nextIndex);
	}

	function handleTimeUpdate() {
		if (!videoElement || !selectedItem) return;
		if (videoElement.currentTime >= segmentEnd(selectedItem)) videoElement.pause();
	}

	async function uploadVideo(file: File | undefined) {
		if (!file || uploading) return;
		if (file.size > 300 * 1024 * 1024) {
			uploadError = copy($locale, '영상은 300MB 이하만 업로드할 수 있습니다.');
			return;
		}

		uploading = true;
		uploadError = '';
		try {
			const updated = await sessionStore.uploadSessionVideo(sessionId, file);
			uploadedMedia = (updated.feedback?.media ?? undefined) as ReportMedia | undefined;
		} catch (error) {
			uploadError = error instanceof Error ? error.message : copy($locale, '영상을 업로드하지 못했습니다.');
		} finally {
			uploading = false;
			if (fileInput) fileInput.value = '';
		}
	}
</script>

<ReportCard className={variant === 'figma' ? 'timeline-figma-report-card' : ''} padding={variant === 'figma' ? '0' : '24px'} minHeight="0">
	<div class:figma={variant === 'figma'} class="timeline-card">
		{#if variant !== 'figma'}<div class="timeline-heading">
			<div>
				<h2>{tr($siteLocale, "대표 문제 구간")}</h2>
				<p>
					{videoUrl
						? tr($siteLocale, "개선 구간을 선택하면 영상이 해당 시점부터 재생되고, 구간 끝에서 멈춰요.")
						: hasMediaPane
							? tr($siteLocale, "현재 세션의 동영상을 업로드하면 문제 구간과 연결해 볼 수 있어요.")
							: tr($siteLocale, "발표 흐름에서 우선 확인할 개선 구간을 시간순으로 정리했어요.")}
				</p>
			</div>
			<span class="count-chip">{$locale === 'en' ? 'Segments: ' : ''}{selectableItems.length}{$locale === 'en' ? '' : '개 구간'}</span>
		</div>{/if}

		<div class="timeline-layout" class:timeline-only={!hasMediaPane} class:media-empty={!videoUrl}>
			<section class="feedback-pane" aria-label={tr($siteLocale, "개선 구간 목록")}>
				{#if visibleItems.length === 0}
					<div class="timeline-empty">{tr($siteLocale, "분석된 개선 구간이 아직 없습니다.")}</div>
				{:else}
					<div class="timeline-list">
						{#each visibleItems as item, index (index)}
							<button
								type="button"
								class="timeline-item clickable"
								class:selected={selectedItem === item}
								aria-pressed={selectedItem === item}
								onclick={() => selectItem(item, index)}
							>
								<span class={`timeline-icon ${itemType(item.type)}`}></span>

								<span class="timeline-text">
									<span class="timeline-meta">
										<time>{formatSeconds(item.time_sec)}{variant !== 'figma' ? `–${formatSeconds(segmentEnd(item))}` : ''}</time>
										{#if variant !== 'figma'}<span>{item.type === 'positive' ? tr($siteLocale, "강점 구간") : tr($siteLocale, "개선 구간")}</span>{/if}
									</span>
									<strong>{item.title}</strong>
									<span class="description" title={item.description}>{item.description}</span>
								</span>
							</button>
						{/each}
					</div>
				{/if}
				{#if variant === 'figma'}<div class="timeline-heading"><h2>{tr($siteLocale, "주요 장면 재생")}</h2></div>{/if}

				{#if selectableItems.length > maxItems}
					<button
						type="button"
						class="all-button clickable"
						aria-expanded={expanded}
						onclick={() => (expanded = !expanded)}
					>
						<span>{expanded ? tr($siteLocale, "피드백 접기") : `전체 피드백 보기 (${selectableItems.length})`}</span>
						<span class="toggle-icon" class:expanded aria-hidden="true"
							><img src={figmaChevronDown} alt="" /></span
						>
					</button>
				{/if}

				{#if selectedItem}
					<article class="evidence-panel" aria-live="polite">
						{#if variant === 'figma'}
							<header class="scene-header"><h3>{selectedItem.title}</h3><time>{formatSeconds(selectedItem.time_sec)}</time></header>
							<p class="scene-insight"><img src={reportDetailInterpretation} alt="" /><span>{selectedItem.description}</span></p>
							<div class="scene-audience-metrics" data-api-gap="report-timeline-audience-deltas">
								<div><img src={Exclude} alt="" /><span>{$locale === 'en' ? 'Head direction toward audience' : '청중 방향 비율 (헤드셋)'}</span><strong>{selectedItem?.audience_gaze_ratio == null ? copy($locale, '미측정') : `${Math.round(selectedItem.audience_gaze_ratio * 100)}%`}</strong></div>
								<div class:has-intent={selectedQuestionIntents.length > 0}><img src={sms} alt="" /><span>{copy($locale, '질문 생성 의도')}</span><strong>{selectedQuestionIntents.length ? selectedQuestionIntents.join(' · ') : copy($locale, '미측정')}</strong></div>
							</div>
							{#if selectedEvidence}<div class="scene-transcript"><strong>{copy($locale, '세션 중 발화')}</strong><p><span>“{selectedEvidence.transcript_excerpt}”</span></p></div>{/if}
							<details class="scene-impact-details" data-api-gap={Object.values(selectedItem.metric_impacts ?? {}).some(Number.isFinite) ? undefined : 'report-timeline-metric-impacts'}>
								<summary>{copy($locale, '선택 구간의 평가 근거')}{#if !Object.values(selectedItem.metric_impacts ?? {}).some(Number.isFinite)} · {copy($locale, '미측정')}{/if}</summary>
								<div class="impact-grid">
									<span>{copy($locale, '몰입도')} <b>{impact(selectedItem.metric_impacts?.engagement)}</b></span>
									<span>{copy($locale, '명확도')} <b>{impact(selectedItem.metric_impacts?.clarity)}</b></span>
									<span>{copy($locale, '신뢰도')} <b>{impact(selectedItem.metric_impacts?.credibility)}</b></span>
								</div>
								{#if selectedReactions.length > 0}
									<p class="reaction-link"><img src={reportAudience} alt="" /><span>{$locale === 'en' ? 'Audience reactions: ' : '이 평가로 청중 '}{selectedReactions.flatMap((item) => item.audiences ?? []).length}{$locale === 'en' ? ' · Unity commands: ' : '명의 반응과 Unity 명령 '}{selectedReactions.flatMap((item) => item.commands ?? []).length}{$locale === 'en' ? '' : '개가 기록되었습니다.'}</span></p>
								{/if}
							</details>
							{#if !hasMediaPane}<button type="button" class="scene-nav previous" aria-label={$locale === 'en' ? 'Previous scene' : '이전 구간'} disabled={selectedIndex === 0} onclick={() => selectAdjacent(-1)}><img src={figmaArrowForward} alt="" /></button>{/if}
							<button type="button" class="scene-nav next" aria-label={$locale === 'en' ? 'Next scene' : '다음 구간'} disabled={selectedIndex === selectableItems.length - 1} onclick={() => selectAdjacent(1)}><img src={figmaArrowForward} alt="" /></button>
						{:else}
						<header>
							<div><img src={reportPlay} alt="" /><strong>{tr($siteLocale, "선택 구간의 평가 근거")}</strong></div>
							<time
								>{formatSeconds(selectedItem.time_sec)}–{formatSeconds(
									segmentEnd(selectedItem)
								)}</time
							>
						</header>
						<div class="impact-grid">
							<span>{copy($locale, "몰입도")} <b>{impact(selectedItem.metric_impacts?.engagement)}</b></span>
							<span>{copy($locale, "명확도")} <b>{impact(selectedItem.metric_impacts?.clarity)}</b></span>
							<span>{copy($locale, "신뢰도")} <b>{impact(selectedItem.metric_impacts?.credibility)}</b></span>
						</div>
						{#if selectedEvidence}
							<p class="transcript">
								<strong>{tr($siteLocale, "발표 내용")}</strong>“{selectedEvidence.transcript_excerpt}”
							</p>
						{/if}
						{#if selectedReactions.length > 0}
							<p class="reaction-link">
								<img src={reportAudience} alt="" /><span
									>{$locale === "en" ? "Audience reactions: " : "이 평가로 청중 "}{selectedReactions.flatMap((item) => item.audiences ?? [])
										.length}{$locale === "en" ? " · Unity commands: " : "명의 반응과 Unity 명령 "}{selectedReactions.flatMap(
										(item) => item.commands ?? []
									).length}{$locale === "en" ? "" : "개가 기록되었습니다."}</span
								>
							</p>
						{/if}
						{/if}
					</article>
				{/if}
			</section>
			{#if hasMediaPane}
				<section class="video-pane" aria-label={tr($siteLocale, "선택 구간 영상")}>
					{#if variant === 'figma' && selectedItem}<button type="button" class="scene-nav previous" aria-label={$locale === 'en' ? 'Previous scene' : '이전 구간'} disabled={selectedIndex === 0} onclick={() => selectAdjacent(-1)}><img src={figmaArrowForward} alt="" /></button>{/if}
					<input
						{@attach (node) => {
							fileInput = node;
							return () => {
								fileInput = undefined;
							};
						}}
						class="video-file-input"
						type="file"
						accept=".mp4,.webm,.mov,video/mp4,video/webm,video/quicktime"
						onchange={(event) => void uploadVideo(event.currentTarget.files?.[0])}
					/>
					{#if videoUrl}
						<video
							{@attach (node) => {
								videoElement = node;
								return () => {
									videoElement = undefined;
								};
							}}
							src={videoUrl}
							controls
							preload="metadata"
							onplay={() => (isPlaying = true)}
							onpause={() => (isPlaying = false)}
							onended={() => (isPlaying = false)}
							ontimeupdate={handleTimeUpdate}
							crossorigin="use-credentials"
						>
							<track kind="captions" />
						</video>
					{:else if resolvedMedia.hasSessionMismatch}
						<div class="video-empty media-mismatch" role="alert">
							<strong>{tr($siteLocale, "이 세션의 영상이 아닙니다")}</strong>
							<p>
								{tr($siteLocale, "다른 세션에 연결된 주소라 재생하지 않았어요. 현재 세션에 영상을 다시 연결해 주세요.")}
							</p>
							<button
								type="button"
								class="upload-button clickable"
								onclick={() => fileInput?.click()}
							>
								{tr($siteLocale, "현재 세션 영상 업로드")}
							</button>
						</div>
					{:else}
						<div class="video-empty" data-api-gap="report-timeline-video">
							<strong>{tr($siteLocale, "동영상이 없습니다")}</strong>
							<p>{tr($siteLocale, "이 세션에 연결된 영상을 업로드하면 문제 구간과 함께 재생할 수 있어요.")}</p>
							<button
								type="button"
								class="upload-button clickable"
								disabled={uploading}
								onclick={() => fileInput?.click()}
							>
								{uploading ? tr($siteLocale, "업로드 중…") : tr($siteLocale, "동영상 업로드")}
							</button>
						</div>
					{/if}

					{#if videoUrl}
						<div class="media-action-row">
							<span>{videoTitle}</span>
							<button
								type="button"
								class="replace-button clickable"
								disabled={uploading}
								onclick={() => fileInput?.click()}
							>
								{uploading ? tr($siteLocale, "업로드 중…") : tr($siteLocale, "영상 교체")}
							</button>
						</div>

						<div class="current-segment" class:active={Boolean(selectedItem)} aria-live="polite">
							<div>
								<span>{tr($siteLocale, "현재 선택")}</span>
								{#if selectedItem}
									<strong>{selectedItem.title}</strong>
									<small
										>{formatSeconds(selectedItem.time_sec)}–{formatSeconds(
											segmentEnd(selectedItem)
										)}</small
									>
								{:else}
									<strong>{tr($siteLocale, "구간을 선택해 주세요")}</strong>
									<small>{videoTitle}</small>
								{/if}
							</div>
							<span class="playback-state" class:playing={isPlaying}>{playbackLabel}</span>
						</div>
					{/if}

					{#if uploadError}<p class="upload-error" role="alert">{uploadError}</p>{/if}
				</section>
			{/if}
		</div>
	</div>
</ReportCard>

<style>
	.timeline-layout.media-empty {
		display: flex;
		flex-direction: column;
	}
	.timeline-layout.media-empty > section {
		width: 100%;
	}
	.timeline-layout:not(.media-empty) .video-pane {
		order: -1;
	}
	.timeline-card {
		container-type: inline-size;
		display: grid;
		gap: var(--space-5);
	}

	.timeline-card.figma {
		gap: 24px;
	}
	:global(.timeline-figma-report-card.report-card) { box-shadow: none; overflow: visible; background: transparent; }

	.timeline-card.figma .timeline-heading p,
	.timeline-card.figma .count-chip {
		display: none;
	}

	.timeline-card.figma .timeline-heading h2 {
		font: 600 var(--odi-font-40, clamp(27px, 3cqi, 40px))/1.35 Pretendard, sans-serif;
	}
	.timeline-card.figma .timeline-heading { grid-column: 1 / -1; grid-row: 2; margin-top: 74px; }

	.timeline-card.figma .timeline-layout {
		display: grid;
		grid-template-columns: minmax(0, 1.07fr) minmax(0, 1fr);
		gap: 18px 32px;
	}
	@container (min-width: 1450px) {
		.timeline-card.figma .timeline-layout {
			padding-right: var(--scene-right-padding, 32px);
			grid-template-columns: minmax(0, 762fr) minmax(0, 711fr);
			column-gap: 33px;
		}
	}

	.timeline-card.figma .feedback-pane {
		display: contents;
	}

	.timeline-card.figma .timeline-list {
		grid-column: 1 / -1;
		grid-row: 1;
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 32px;
		margin: 0 clamp(0px, 2.35cqi, 36px) 0 clamp(0px, 4.65cqi, 71px);
	}
	@container (min-width: 1450px) {
		.timeline-card.figma .timeline-list { margin-right: 19px; }
	}

	.timeline-card.figma .timeline-item {
		min-height: 167.15px;
		display: grid;
		grid-template-columns: 22px minmax(0, 1fr);
		align-content: start;
		align-items: start;
		padding: 20px 19px 16px;
		border: 1px solid #d4d6e2;
		border-radius: 16px;
		box-shadow: 0 0 16px rgba(0, 0, 0, 0.15);
		gap: 6px 8px;
	}
	.timeline-card.figma .timeline-icon { width: 22px; height: 22px; margin-top: 1px; border-radius: 0; clip-path: polygon(50% 0%, 64% 28%, 100% 38%, 77% 63%, 80% 100%, 50% 83%, 20% 100%, 23% 63%, 0 38%, 36% 28%); }
	.timeline-card.figma .timeline-icon.warning { background: #ff4343; }
	.timeline-card.figma .timeline-meta { font: 500 var(--odi-font-20, 20px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; }
	.timeline-card.figma .timeline-text { display: contents; }
	.timeline-card.figma .timeline-text strong, .timeline-card.figma .description { grid-column: 1 / -1; }
	.timeline-card.figma .timeline-text strong { font: 700 var(--odi-font-24, 24px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; margin-top: 6px; }
	.timeline-card.figma .description { font: 500 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; letter-spacing: -.01em; word-break: keep-all; max-width: 221px; }

	.timeline-card.figma .timeline-item.selected {
		border: 2px solid var(--primary);
		padding: 19px 18px 14px;
		background: #cfd1db;
		box-shadow: inset 0 0 18px 6px #f2f4ff, 0 0 16px rgba(0, 0, 0, 0.15);
	}
	.timeline-card.figma .timeline-item.selected .timeline-text strong { margin-top: 3px; }
	.timeline-card.figma .timeline-item.selected .description { max-width: 242px; margin-top: 3px; }
	.timeline-card.figma .timeline-item.selected::before { content: ''; position: absolute; left: calc(50% - 9px); top: -17px; border-left: 9px solid transparent; border-right: 9px solid transparent; border-bottom: 16px solid #0033ff; }

	.timeline-card.figma .video-pane {
		grid-column: 1;
		grid-row: 3;
		position: relative;
	}
	.timeline-card.figma .video-empty {
		background: #f4f5f7;
		color: var(--text-primary);
		font-size: var(--odi-font-18, 18px);
	}
	.timeline-card.figma .video-empty p { color: #616678; }

	.timeline-card.figma .evidence-panel {
		grid-column: 2;
		grid-row: 3;
		align-self: stretch;
		margin: 0;
		background: #fff;
		padding: 28px 32px;
		border: 0;
		box-shadow: 0 2px 10px rgb(5 6 50 / 10%);
		border-radius: 16px;
		position: relative;
		align-content: start;
		gap: 12px;
	}
	.scene-header { justify-content: flex-start !important; flex-wrap: wrap; gap: 8px 14px !important; }
	.scene-header h3 { color: #030812; font: 700 var(--odi-font-28, 28px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; }
	.timeline-card.figma .scene-header time { border-radius: 28px; padding: 4px 12px; background: rgb(212 214 226 / 15%); color: #81838f; font: 500 var(--odi-font-20, 20px)/1.2 Pretendard, sans-serif; letter-spacing: -.01em; }
	.scene-insight { min-height: 88px; background: rgb(0 63 250 / 5%); color: #0033ff; padding: 14px 16px; border-radius: 8px; display: flex; align-items: center; gap: 16px; font: 500 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; }
	.scene-insight span { max-width: 370px; }
	.timeline-card.figma .scene-insight img { width: 36px; height: 36px; flex-shrink: 0; }
	.scene-audience-metrics { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 9px; }
	.scene-audience-metrics > div { display: grid; grid-template-columns: 28px minmax(0, 1fr) auto; align-items: center; min-height: 88px; gap: 8px; padding: 12px clamp(12px, 1.5cqi, 23px); background: #fff; border: 1px solid #caced9; border-radius: 8px; color: #030812; font: 500 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; }
	.timeline-card.figma .scene-audience-metrics img { width: 28px; height: 28px; padding: 5px; background: #e6eaff; border-radius: 50%; }
	.scene-audience-metrics strong { color: #616678; font: 500 var(--odi-font-22, 20px)/1.35 Pretendard, sans-serif; white-space: nowrap; }
	.scene-audience-metrics > .has-intent { grid-template-columns: 28px minmax(0, 1fr); }
	.scene-audience-metrics .has-intent strong { grid-column: 2; min-width: 0; white-space: normal; overflow-wrap: anywhere; }
	.scene-transcript { color: #81838f; font: 500 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif; }
	.scene-transcript p { min-height: 88px; background: rgb(129 131 143 / 15%); border-radius: 8px; margin-top: 11px; padding: 16px; }
	.scene-transcript p span { display: block; max-width: 575px; letter-spacing: -.01em; }
	.scene-impact-details { color: #616678; font: 500 var(--odi-font-14, 14px)/1.35 Pretendard, sans-serif; }
	.scene-impact-details summary { cursor: pointer; }
	.scene-nav { width: 48px; height: 48px; border-radius: 50%; display: grid; place-items: center; background: #f2f4ff; justify-self: end; color: #0033ff; }
	.scene-nav img { width: 25px; height: 25px; }
	.scene-nav.previous { left: -58px; }
	.scene-nav.previous img { transform: rotate(180deg); }
	.scene-nav.next { right: -65px; }
	.scene-nav:disabled { opacity: .45; }
	@container (min-width: 1450px) {
		.timeline-card.figma :is(.video-pane, .evidence-panel):has(> .scene-nav.previous) { margin-inline-start: 62px; }
		.timeline-card.figma .evidence-panel:has(> .scene-nav.next) { margin-inline-end: max(0px, calc(69px - var(--scene-right-padding, 32px))); }
		.timeline-card.figma .evidence-panel { margin-top: 2px; }
		.timeline-card.figma .evidence-panel:has(.scene-impact-details:not([open])) .scene-header { padding-right: 176px; }
		.scene-impact-details:not([open]) { position: absolute; right: 32px; top: 32px; }
		.scene-nav { position: absolute; z-index: 1; top: calc(50% - 24px); }
	}

	.timeline-card.figma .all-button,
	.timeline-card.figma .timeline-empty {
		grid-column: 1 / -1;
	}

	.timeline-card.figma .timeline-layout.timeline-only {
		grid-template-columns: minmax(0, 1fr);
	}

	.timeline-card.figma .timeline-layout.timeline-only .evidence-panel {
		grid-column: 1;
		grid-row: 3;
	}

	.timeline-heading {
		display: flex;
		align-items: flex-start;
		justify-content: space-between;
		gap: var(--space-5);
	}

	h2 {
		color: var(--brand-black);
		font-size: var(--odi-font-20, 20px);
		font-weight: var(--font-bold);
	}

	.timeline-heading p {
		margin-top: 6px;
		color: var(--text-secondary);
		font-size: var(--odi-font-14, 14px);
		line-height: 1.45;
	}

	.count-chip {
		padding: 7px 10px;
		border-radius: var(--radius-full);
		background: var(--blue-light);
		color: var(--primary);
		font-size: var(--odi-font-13, 13px);
		font-weight: var(--font-bold);
		white-space: nowrap;
	}

	.timeline-layout {
		display: grid;
		grid-template-columns: minmax(360px, 1.05fr) minmax(360px, 0.95fr);
		gap: var(--space-6);
		align-items: start;
	}

	.timeline-layout.timeline-only {
		grid-template-columns: minmax(0, 1fr);
	}

	.video-pane,
	.feedback-pane {
		min-width: 0;
		display: grid;
		gap: var(--space-3);
	}

	.video-file-input {
		display: none;
	}

	.video-pane video,
	.video-empty {
		width: 100%;
		aspect-ratio: 16 / 9;
		border-radius: 12px;
		background: #10131a;
	}

	.video-pane video {
		object-fit: contain;
	}

	.video-empty {
		padding: 28px;
		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;
		gap: var(--space-2);
		color: #fff;
		text-align: center;
	}

	.video-empty p {
		max-width: 440px;
		color: #caced9;
		font-size: var(--odi-font-14, 14px);
		line-height: 1.45;
	}

	.upload-button {
		min-height: 40px;
		margin-top: 8px;
		padding: 0 18px;
		border-radius: 8px;
		background: var(--primary);
		color: #fff;
		font-size: var(--odi-font-14, 14px);
		font-weight: var(--font-bold);
	}

	.upload-button:disabled,
	.replace-button:disabled {
		cursor: wait;
		opacity: 0.65;
	}

	.media-action-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 12px;
		color: var(--text-secondary);
		font-size: var(--odi-font-13, 13px);
	}

	.media-action-row > span {
		min-width: 0;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.replace-button {
		flex: 0 0 auto;
		padding: 6px 10px;
		border: 1px solid var(--cool-grey-light-active);
		border-radius: 7px;
		color: var(--primary);
		font-size: var(--odi-font-12, 12px);
		font-weight: var(--font-bold);
	}

	.upload-error {
		padding: 10px 12px;
		border-radius: 8px;
		background: #fff0f2;
		color: #c9364d;
		font-size: var(--odi-font-13, 13px);
		line-height: 1.45;
	}

	.evidence-panel {
		padding: 18px;
		display: grid;
		gap: 14px;
		border: 1px solid #dfe3ff;
		border-radius: 12px;
		background: #f8f9ff;
	}

	.evidence-panel header,
	.evidence-panel header > div,
	.reaction-link {
		display: flex;
		align-items: center;
	}

	.evidence-panel header {
		justify-content: space-between;
		gap: 12px;
	}

	.evidence-panel header > div,
	.reaction-link {
		gap: 8px;
	}

	.evidence-panel img {
		width: 20px;
		height: 20px;
	}

	.evidence-panel time {
		color: var(--primary);
		font-size: var(--odi-font-13, 13px);
		font-weight: var(--font-bold);
	}

	.impact-grid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 8px;
	}

	.impact-grid span {
		padding: 9px 10px;
		border-radius: 8px;
		background: #fff;
		color: var(--text-secondary);
		font-size: var(--odi-font-12, 12px);
	}

	.impact-grid b {
		display: block;
		margin-top: 3px;
		color: var(--brand-black);
		font-size: var(--odi-font-17, 17px);
	}

	.transcript,
	.reaction-link {
		color: var(--text-secondary);
		font-size: var(--odi-font-13, 13px);
		line-height: 1.55;
	}

	.transcript strong {
		display: grid;
		gap: 4px;
	}

	.transcript strong {
		color: var(--brand-black);
	}

	.current-segment {
		min-height: 68px;
		padding: 12px 14px;
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-4);
		border: 1px solid var(--cool-grey-light-active);
		border-radius: var(--radius-sm);
		background: var(--surface);
	}

	.current-segment.active {
		border-color: var(--primary);
		background: rgba(0, 51, 255, 0.03);
	}

	.current-segment > div {
		min-width: 0;
		display: grid;
		gap: 2px;
	}

	.current-segment div > span,
	.current-segment small {
		color: var(--text-secondary);
		font-size: var(--odi-font-12, 12px);
	}

	.current-segment strong {
		overflow: hidden;
		color: var(--brand-black);
		font-size: var(--odi-font-15, 15px);
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.playback-state {
		padding: 6px 9px;
		border-radius: var(--radius-full);
		background: var(--cool-grey-light);
		color: var(--text-secondary);
		font-size: var(--odi-font-12, 12px);
		font-weight: var(--font-bold);
		white-space: nowrap;
	}

	.playback-state.playing {
		background: rgba(68, 198, 153, 0.15);
		color: #238b66;
	}

	.timeline-list {
		display: flex;
		flex-direction: column;
		gap: var(--space-2);
	}

	.timeline-item {
		position: relative;
		width: 100%;
		min-width: 0;
		padding: 13px 14px;
		display: flex;
		align-items: flex-start;
		gap: var(--space-3);
		border: 1px solid var(--cool-grey-light-active);
		border-radius: var(--radius-sm);
		background: var(--surface);
		text-align: left;
	}

	.timeline-item:hover,
	.timeline-item.selected {
		border-color: var(--primary);
		background: rgba(0, 51, 255, 0.04);
	}

	.timeline-icon {
		width: 12px;
		height: 12px;
		margin-top: 4px;
		border-radius: var(--radius-full);
		background: var(--cool-grey-light-active);
		flex-shrink: 0;
	}

	.timeline-icon.positive {
		background: #44c699;
	}
	.timeline-icon.warning {
		background: #ffd736;
	}
	.timeline-icon.negative {
		background: #ff4343;
	}

	.timeline-text {
		min-width: 0;
		display: flex;
		flex: 1;
		flex-direction: column;
		gap: 4px;
	}

	.timeline-meta {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: var(--space-3);
		color: var(--text-secondary);
		font-size: var(--odi-font-12, 12px);
	}

	.timeline-meta > span {
		color: #b48a00;
		font-weight: var(--font-bold);
	}

	.timeline-text strong {
		color: var(--brand-black);
		font-size: var(--odi-font-16, 16px);
		font-weight: var(--font-bold);
	}

	.description {
		display: -webkit-box;
		overflow: hidden;
		color: var(--text-secondary);
		font-size: var(--odi-font-14, 14px);
		line-height: 1.4;
		-webkit-line-clamp: 2;
		line-clamp: 2;
		-webkit-box-orient: vertical;
	}

	.timeline-empty {
		min-height: 180px;
		display: grid;
		place-items: center;
		border: 1px dashed var(--cool-grey-light-active);
		border-radius: var(--radius-sm);
		color: var(--text-secondary);
	}

	.all-button {
		min-height: 46px;
		padding: 10px 14px;
		display: flex;
		align-items: center;
		justify-content: space-between;
		border: 1px solid var(--primary);
		border-radius: var(--radius-sm);
		background: rgba(0, 51, 255, 0.05);
		color: var(--primary);
		font-size: var(--odi-font-15, 15px);
		font-weight: var(--font-medium);
	}
	.toggle-icon {
		display: grid;
		width: 24px;
		height: 24px;
		place-items: center;
	}
	.toggle-icon img {
		display: block;
		width: 24px;
		height: 24px;
		object-fit: contain;
		transition: transform 0.2s ease;
		transform-origin: center;
	}
	.toggle-icon.expanded img {
		transform: rotate(180deg);
	}
	@media (prefers-reduced-motion: reduce) { .toggle-icon img { transition: none; } }

	@container (max-width: 860px) {
		.timeline-layout {
			grid-template-columns: 1fr;
		}
		.timeline-card.figma .timeline-layout {
			grid-template-columns: minmax(0, 1fr);
		}
		.timeline-card.figma .timeline-list {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}
		.timeline-card.figma .timeline-heading { margin-top: 24px; }
		.timeline-card.figma .evidence-panel {
			grid-column: 1;
			grid-row: 4;
		}
		.scene-audience-metrics { grid-template-columns: 1fr; }
		.scene-nav { position: static; justify-self: end; }
	}

	@container (max-width: 480px) {
		.timeline-heading,
		.current-segment {
			align-items: flex-start;
			flex-direction: column;
		}

		.video-empty {
			padding: 20px;
		}
		.timeline-card.figma .timeline-list {
			grid-template-columns: minmax(0, 1fr);
			margin-inline: 0;
			gap: 22px;
		}
		.timeline-card.figma .timeline-item, .timeline-card.figma .timeline-item.selected {
			min-height: 0;
			padding: 14px 16px;
		}
		.timeline-card.figma .description, .timeline-card.figma .timeline-item.selected .description {
			max-width: none;
			display: block;
			overflow: visible;
			-webkit-line-clamp: unset;
			line-clamp: unset;
			overflow-wrap: anywhere;
		}
		.timeline-card.figma .video-empty { min-width: 0; min-height: 210px; aspect-ratio: auto; }
		.timeline-card.figma .evidence-panel { padding: 16px; }
		.scene-insight { padding: 12px; gap: 10px; font-size: var(--odi-font-20, 16px); }
		.timeline-card.figma .scene-insight img { width: 28px; height: 28px; }
		.scene-insight span { min-width: 0; overflow-wrap: anywhere; }
		.scene-audience-metrics > div { grid-template-columns: 28px minmax(0, 1fr); font-size: var(--odi-font-20, 16px); }
		.scene-audience-metrics strong { grid-column: 2; font-size: var(--odi-font-22, 16px); }
		.scene-transcript { font-size: var(--odi-font-20, 16px); overflow-wrap: anywhere; }
	}
</style>
