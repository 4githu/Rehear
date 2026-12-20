<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import { scoreGrade, scoreCardLabel } from './reportUtils';
	import { metricEnglish } from './reportViewModel';
	let {
		metric,
		score,
		description
	}: {
		metric: { key: 'engagement' | 'clarity' | 'credibility'; meaning: string; icon: string };
		score?: number;
		description?: string;
	} = $props();
</script>

<article class="metric-card">
	<div class="metric-copy">
		<div class="metric-title">
			<div>
				<h3>{metricEnglish(metric.key)}</h3>
				{#if $siteLocale === "ko"}<small>{scoreCardLabel(metric.key)}</small>{/if}
			</div>
		</div>
		<p class="metric-number">
			{#if score != null}<strong>{score}</strong><small>/100</small>{/if}<span
				>{score == null ? tr($siteLocale, "미측정") : tr($siteLocale, scoreGrade(score))}</span
			>
		</p>
		<p>{description ?? tr($siteLocale, metric.meaning)}</p>
	</div>
	<div class={`metric-icon ${metric.key}`}>
		<img src={metric.icon} alt="" aria-hidden="true" />
	</div>
</article>

<style>
	.metric-card {
		min-width: 0;
		border: 1px solid #eceef3;
		border-radius: 16px;
		background: #e1e1e2;
		box-shadow: -4px -4px 10px rgb(0 0 0 / 6%), 4px 4px 4px rgb(0 0 0 / 8%);
	}

	.metric-card {
		min-height: 307px;
		padding: clamp(16px, 1.8vw, 34px) clamp(16px, 1.9vw, 36px) clamp(16px, 1.8vw, 34px) clamp(16px, 2.3vw, 44px);
		display: flex;
		align-items: flex-start;
		justify-content: space-between;
		gap: clamp(10px, 1.9vw, 35px);
	}

	.metric-icon {
		width: clamp(50px, 41%, 167px);
		aspect-ratio: 1;
		flex: 0 0 auto;
		display: grid;
		place-items: center;
		background: transparent;
	}

	.metric-icon img {
		width: 100%;
		height: 100%;
		object-fit: contain;
	}

	.metric-copy {
		min-width: 0;
		display: grid;
		gap: 8px;
		width: min(210px, 100%);
	}

	.metric-title {
		display: flex;
		align-items: flex-start;
		gap: 6px;
	}

	.metric-title h3 {
		font: 600 var(--odi-font-32, clamp(18px, 1.7vw, 32px))/1.35 Pretendard, sans-serif;
		overflow-wrap: anywhere;
	}

	.metric-title small {
		display: block;
		margin-top: 0;
		color: #000;
		font: 400 var(--odi-font-20, 20px)/1.35 Pretendard, sans-serif;
	}

	.metric-number {
		display: flex;
		align-items: flex-end;
		flex-wrap: wrap;
		gap: 4px;
		color: #636363;
		font-size: var(--odi-font-20, 20px);
	}

	.metric-number strong {
		margin-right: 2px;
		color: #000;
		font: 600 var(--odi-font-64, clamp(30px, 4vw, 64px))/1.35 Pretendard, sans-serif;
	}

	.metric-number small {
		padding-bottom: 20px;
		font-size: var(--odi-font-20, 20px);
	}

	.metric-number span {
		align-self: flex-end;
		margin-bottom: 10px;
		margin-left: 8px;
		padding: 6px 15px;
		border-radius: 14px;
		background: #d9e0ff;
		color: #03f;
		font-size: var(--odi-font-20, clamp(13px, 1vw, 20px));
	}

	.metric-copy > p:last-child {
		color: #575757;
		font-size: var(--odi-font-20, clamp(14px, 1.1vw, 20px));
		line-height: 1.35;
		word-break: keep-all;
	}

	@container (max-width: 480px) {
		.metric-card {
			flex-direction: column;
		}
	}
	@container (min-width: 1000px) and (max-width: 1450px) {
		.metric-card {
			min-height: clamp(218px, 20.1cqw, 292px);
			padding: clamp(16px, 1.65cqw, 24px);
			gap: 12px;
		}
		.metric-icon { width: clamp(56px, 32%, 130px); }
		.metric-title h3 { font-size: var(--odi-font-32, clamp(18px, 2cqw, 28px)); }
		.metric-title small { font-size: var(--odi-font-20, 16px); }
		.metric-number strong { font-size: var(--odi-font-64, clamp(38px, 4.1cqw, 58px)); }
		.metric-number small { padding-bottom: 10px; font-size: var(--odi-font-20, 15px); }
		.metric-number span { margin: 0 0 5px; padding: 4px 8px; font-size: var(--odi-font-20, 14px); }
	}
</style>
