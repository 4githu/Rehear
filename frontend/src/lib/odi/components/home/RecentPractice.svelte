<script lang="ts">
	import { locale, copy } from '$lib/odi/i18n';
	import { grade, type SessionSummary } from '$lib/odi/domain/sessionSummary';
	import { calendar_month, group, figmaSchedule, podium, voice, chair_alt, school } from '$lib/odi/icons';
	import { formatSeconds } from '../report/reportUtils';

	let {
		rows,
		preview = false,
		onrepeat,
		busy = false
	}: {
		rows: (Pick<SessionSummary, 'id' | 'title' | 'date' | 'audience' | 'type' | 'seconds' | 'score'> & { place?: string })[];
		preview?: boolean;
		onrepeat?: () => void;
		busy?: boolean;
	} = $props();
	const sessionDate = $derived(new Intl.DateTimeFormat($locale === 'en' ? 'en-US' : 'ko-KR', {
		year: 'numeric',
		month: 'numeric',
		day: 'numeric',
		weekday: 'short',
		hour: '2-digit',
		minute: '2-digit',
		hourCycle: 'h23'
	}));
	function displayDate(value: string) {
		const date = new Date(value);
		if (!Number.isFinite(date.getTime())) return '—';
		if ($locale === 'en') return sessionDate.format(date);
		const parts = Object.fromEntries(sessionDate.formatToParts(date).map(({ type, value }) => [type, value]));
		return `${parts.year}.${parts.month}.${parts.day} (${parts.weekday}) ${parts.hour}:${parts.minute}`;
	}
	function venueIcon(row: (typeof rows)[number]) {
		if (row.type === '면접') return voice;
		if (row.place === '강의실') return chair_alt;
		if (row.place === '학회 발표장') return school;
		return podium;
	}
</script>

<section class="surface">
	<div class="section-head">
		<h2>{$locale === 'en' ? 'Recent sessions' : '최근 세션'}</h2>
		<div class="section-actions">
			{#if onrepeat}
				<button class="repeat" disabled={busy} onclick={onrepeat}>{copy($locale, '다시 연습하기')}</button>
			{/if}
			<a href="/report">{copy($locale, '전체 보기 ›')}</a>
		</div>
	</div>
	<ol class="recent-list">
		{#each rows.slice(0, 3) as row, i (row.id)}
			<li>
				<a class="recent-row" class:first={i === 0} href={preview ? '/report' : `/report/${row.id}`}>
					<span class="rank" aria-hidden="true">{i + 1}</span>
					<div class="session-copy">
						<strong>{row.title}</strong>
						<div class="session-meta">
							<div class="meta-line">
								<small><img src={calendar_month} alt="" />{displayDate(row.date)}</small>
								{#if row.audience > 0}<small><img src={group} alt="" />{row.audience}{$locale === 'en' ? ' people' : '인'}</small>{/if}
							</div>
							<div class="meta-line secondary">
								<small><span class="venue-icon" aria-hidden="true" style:--venue-icon={'url(' + JSON.stringify(venueIcon(row)) + ')'}></span>{copy($locale, row.place || row.type)}</small>
								<small><img src={figmaSchedule} alt="" />{formatSeconds(row.seconds)}</small>
							</div>
						</div>
					</div>
					<div class="session-score" class:high={row.score !== null && row.score >= 80} class:medium={row.score !== null && row.score >= 65 && row.score < 80}>
						<b>{row.score ?? '—'}</b>
						<small>{copy($locale, grade(row.score))}</small>
					</div>
				</a>
			</li>
		{/each}
	</ol>
</section>

<style>
	section.surface { padding: 22px 19px 18px; }
	.section-head { margin-bottom: 22px; }
	.section-head h2 { color: #030812; font: 700 20px/24px 'Noto Sans KR', var(--font-family); letter-spacing: -0.01em; margin: 0; }
	.section-actions { display: flex; align-items: center; flex-wrap: wrap; justify-content: flex-end; gap: 12px; }
	.section-actions a { font: 500 16px/1.2 '42dot Sans', var(--font-family); letter-spacing: -0.01em; }
	button.repeat { font-size: 14px; color: #5f6578; }
	@media (hover: hover) { button.repeat:not(:focus-visible) { opacity: 0; } section.surface:hover button.repeat { opacity: 1; } }
	button.repeat:hover { color: var(--primary); text-decoration: underline; }
	.recent-list {
		list-style: none;
		padding: 0;
		margin: 0;
		display: grid;
		gap: 8px;
	}
	.recent-row {
		display: grid;
		grid-template-columns: auto minmax(0, 1fr) auto;
		gap: 22px;
		align-items: center;
		border: 1px solid #caced9;
		border-radius: 8px;
		padding: 13px 13px 13px 15px;
		min-height: 128px;
		color: inherit;
	}
	.recent-row.first,
	.recent-row:hover {
		border-color: var(--primary);
	}
	.recent-row.first strong {
		color: var(--primary);
	}
	.rank {
		display: grid;
		place-items: center;
		width: 28px;
		height: 28px;
		border-radius: 5px;
		background: #5f6578;
		color: white;
		font-size: 14px;
		font-weight: 500;
		font-family: '42dot Sans', var(--font-family);
		line-height: 1.35;
		letter-spacing: -0.01em;
	}
	.first .rank {
		background: var(--primary);
	}
	.session-score {
		min-width: 68px;
		min-height: 80px;
		display: flex;
		flex-direction: column;
		justify-content: center;
		align-items: center;
		border: 1px solid #caced9;
		border-radius: 8px;
		text-align: center;
	}
	.session-meta {
		display: grid;
		gap: 6px;
		margin-top: 7px;
	}
	.meta-line { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 26px; }
	.meta-line.secondary { gap: 6px 24px; }
	.meta-line.secondary small:first-child { gap: 4px; }
	.venue-icon { width: 19px; height: 19px; flex: 0 0 19px; background: #616678; mask: var(--venue-icon) center / contain no-repeat; }
	.session-meta small { display: flex; min-width: 0; align-items: center; gap: 8px; color: #616678; font: 500 16px/1.2 '42dot Sans', var(--font-family); letter-spacing: -0.01em; }
	.session-meta img { width: 16px; height: 16px; flex-shrink: 0; }
	.session-score small {
		padding: 3px 9px;
		border-radius: 20px;
		background: #e4e7ef;
		color: #5f6578;
		font-size: 14px;
		font-weight: 500;
		line-height: 1.2;
		letter-spacing: -0.01em;
	}
	.session-score.high small { color: #44c699; background: #def6ee; }
	.session-score.medium small { color: #ca9b00; background: #fff6d9; }
	.recent-row b {
		font-size: 22px;
		font-weight: 500;
		font-family: '42dot Sans', var(--font-family);
		line-height: 1.35;
		letter-spacing: -0.01em;
		color: var(--primary);
	}
	.recent-row strong {
		font-size: 18px;
		font-family: 'Noto Sans KR', var(--font-family);
		color: #030812;
		font-weight: 700;
		line-height: 1.2;
		letter-spacing: -0.01em;
		overflow-wrap: anywhere;
	}
	@media (max-width: 1150px) {
		.recent-row { gap: 12px; }
		.meta-line, .meta-line.secondary { gap: 6px 12px; }
		.session-meta small { font-size: 14px; }
	}
	@media (max-width: 550px) {
		.recent-row { grid-template-columns: 28px minmax(0, 1fr); align-items: start; gap: 8px 12px; }
		.session-score { grid-column: 2; min-width: 0; min-height: 0; width: fit-content; flex-direction: row; gap: 8px; padding: 4px 8px; }
		.session-copy { min-width: 0; }
	}
</style>
