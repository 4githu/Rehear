<script lang="ts">
 import { locale, copy } from "$lib/odi/i18n";
	import type { SessionSummary } from '$lib/odi/domain/sessionSummary';
	import { school, voice } from '$lib/odi/icons';
	let {
		latest,
		count,
		delta,
		selected = false,
		onselect
	}: {
		latest: SessionSummary;
		count: number;
		delta: number | null;
		selected?: boolean;
		onselect: () => void;
	} = $props();
</script>

<button type="button" class="topic" class:selected onclick={onselect} aria-pressed={selected}
	><div><span class="chip" class:interview={latest.type === '면접'}><span class="type-symbol" aria-hidden="true" style:--type-icon={'url("' + (latest.type === '면접' ? voice : school) + '")'}></span>{copy($locale, latest.type)}</span><span class="rounds">{$locale === 'en' ? `${count} ${count === 1 ? 'session' : 'sessions'}` : `${count}회 연습 중`}</span></div>
	<h3>{latest.title}</h3>
	<footer>
		<small>{$locale === 'en' ? 'Latest ' : '최근 '}{new Date(latest.date).toLocaleDateString('en-US', { month: 'numeric', day: 'numeric' })}</small><strong>{latest.score ?? '—'}{latest.score != null ? ($locale === 'en' ? ' pts' : '점') : ''}</strong
		>{#if delta !== null}<span class="delta" class:negative={delta < 0}
				>{Math.abs(delta)}{$locale === 'en' ? ' pts' : '점'}{delta > 0 ? ' ↑' : delta < 0 ? ' ↓' : ''}</span
			>{/if}
	</footer></button
>

<style>
	.topic {
		text-align: left;
		min-width: 0;
		min-height: 286px;
		width: 100%;
		margin: 18px 18px 0 0;
		display: flex;
		flex-direction: column;
		padding: 34px 27px 38px 30px;
		border: 0;
		border-radius: 16px;
		background: white;
		--topic-stroke: #d4d6e2;
		box-shadow:
			inset 0 0 0 2px var(--topic-stroke),
			0 0 16px rgb(0 0 0 / 15%),
			9px -8px 0 #fff,
			9px -8px 16px rgb(0 0 0 / 15%),
			18px -18px 0 #fff,
			18px -18px 16px rgb(0 0 0 / 15%);
	}
	.topic.selected {
		--topic-stroke: #03f;
		background: linear-gradient(rgb(0 51 255 / 5%), rgb(0 51 255 / 5%)), white;
	}
	.topic > div {
		display: flex;
		width: 100%;
		flex-wrap: wrap;
		justify-content: space-between;
		gap: 8px;
	}
	.topic .chip {
		display: inline-flex;
		align-items: center;
		gap: 14px;
		min-height: 40px;
		padding: 4px 16px 4px 10px;
		border-radius: 8px;
		background: rgb(128 125 254 / 15%);
		color: #4522c4;
		font: 500 20px/1.2 Pretendard, sans-serif;
		letter-spacing: -.01em;
	}
	.topic .chip.interview { background: rgb(159 227 0 / 15%); color: #9fe300; }
	.type-symbol { width: 26px; height: 26px; background: currentColor; mask: var(--type-icon) center / contain no-repeat; }
	.rounds {
		align-self: start;
		padding: 4px 16px;
		border-radius: 999px;
		background: #d9e0ff;
		font: 500 clamp(14px, 1.05vw, 20px)/1.2 Pretendard, sans-serif;
		letter-spacing: -.01em;
		color: #03f;
	}
	.topic h3 {
		flex: 1;
		margin: 16px 0 !important;
		font: 700 clamp(19px, 1.5vw, 28px)/1.25 Pretendard, sans-serif;
		letter-spacing: -.01em;
		color: #000;
		overflow-wrap: anywhere;
	}
	footer {
		display: flex;
		width: 100%;
		flex-wrap: wrap;
		gap: 8px;
		align-items: center;
	}
	small {
		color: #81838f;
		font: 500 clamp(15px, 1.2vw, 22px)/1.2 Pretendard, sans-serif;
		letter-spacing: -.01em;
		flex: 1;
	}
	strong {
		color: #03f;
		font: 700 clamp(19px, 1.5vw, 28px)/1.2 Pretendard, sans-serif;
		letter-spacing: -.03em;
	}
	.delta {
		background: rgb(68 198 153 / 15%);
		color: #44c699;
		border-radius: 20px;
		padding: 4px 12px;
		font: 500 clamp(14px, 1.05vw, 20px)/1.2 Pretendard, sans-serif;
		letter-spacing: -.01em;
	}
	.delta.negative {
		color: #c44555;
		background: #ffedf0;
	}
</style>
