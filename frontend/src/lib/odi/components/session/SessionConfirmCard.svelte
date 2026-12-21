<script lang="ts">
 import { locale as siteLocale, copy as tr } from "$lib/odi/i18n";
	import SurfaceCard from '$lib/odi/components/common/SurfaceCard.svelte';

	type SummaryItem = {
		label: string;
		value: string;
		icon?: string;
	};

	let {
		previewImage = '',
		previewAlt = '',
		previewFit = 'cover',
		items = []
	}: {
		previewImage?: string;
		previewAlt?: string;
		previewFit?: 'cover' | 'contain';
		items?: SummaryItem[];
	} = $props();
</script>

<SurfaceCard padding="0" minHeight="550px">
	<div class="confirm-card">
		{#if previewImage}
			<img class="preview-image" class:contained={previewFit === 'contain'} src={previewImage} alt={previewAlt} decoding="async" />
		{:else}
			<div class="preview-placeholder">
				<p class="text-title-middle">{tr($siteLocale, "면접 세션 미리보기")}</p>
			</div>
		{/if}

		<div class="summary-row">
			{#each items as item (item.label)}
				<div class="summary-item">
					{#if item.icon}<img class="summary-icon" src={item.icon} alt="" />{/if}

					<p class="text-body-medium summary-label">
						{item.label}
					</p>

					<p class="summary-value">
						{item.value}
					</p>
				</div>
			{/each}
		</div>
	</div>
</SurfaceCard>

<style>
	.confirm-card {
		width: 100%;

		display: flex;
		flex-direction: column;
	}

	.preview-image {
		width: 100%;
		height: clamp(240px, 34.26vh, 370px);

		object-fit: cover;

		border-top-left-radius: var(--radius-md);
		border-top-right-radius: var(--radius-md);
	}

	.preview-placeholder {
		width: 100%;
		height: clamp(240px, 31vh, 370px);

		display: flex;
		align-items: center;
		justify-content: center;

		background: linear-gradient(135deg, var(--purple-light), var(--blue-light));

		color: var(--text-secondary);

		border-top-left-radius: var(--radius-md);
		border-top-right-radius: var(--radius-md);
	}

	.preview-image.contained {
		object-fit: contain;
		background: linear-gradient(135deg, var(--purple-light), var(--blue-light));
		padding: clamp(16px, 4vw, 48px);
	}

	.summary-row {
		display: grid;

		grid-template-columns: repeat(4, minmax(0, 1fr));

		background: var(--surface);
	}

	.summary-item {
		min-height: 150px;
		margin-block: 15px;

		display: flex;
		flex-direction: column;
		align-items: center;
		justify-content: center;

		gap: 14px;

		padding: 7.67px var(--space-5) 5px;
	}

	.summary-item + .summary-item {
		position: relative;
	}

	.summary-item + .summary-item::before {
		content: '';
		position: absolute;
		inset-block: 0;
		inset-inline-start: -5px;
		width: 1px;
		background: #caced9;
		pointer-events: none;
	}

	@media (min-width: 901px) {
		.summary-item:last-child > * {
			transform: translateX(5px);
		}
	}

	.summary-icon {
		width: 40px;
		height: 40px;

		object-fit: contain;
	}

	.summary-label {
		color: #353841;
		font-family: '42dot Sans', var(--font-family);
		font-size: var(--odi-font-18, 18px);
		font-weight: 500;
		line-height: 1.35;
		letter-spacing: -0.01em;

		text-align: center;
	}

	.summary-value {
		color: #030812;

		font-family: 'Noto Sans KR', var(--font-family);
		font-size: var(--odi-font-32, clamp(22px, 1.8vw, 32px));
		font-weight: var(--font-bold);
		line-height: 140%;
		letter-spacing: -0.01em;

		text-align: center;
		word-break: keep-all;
		overflow-wrap: anywhere;
	}

	@media (max-width: 900px) {
		.preview-image,
		.preview-placeholder {
			height: auto;
			aspect-ratio: 16 / 9;
		}

		.summary-row {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}

		.summary-item {
			min-height: 148px;
		}

		.summary-item + .summary-item {
			border-left: 0;
		}

		.summary-item:nth-child(even) {
			border-left: 1px solid var(--cool-grey-light-active);
		}

		.summary-item::before { display: none; }

		.summary-item:nth-child(n + 3) {
			border-top: 1px solid var(--cool-grey-light-active);
		}
	}

	@media (max-width: 420px) {
		.summary-item {
			min-height: 110px;
			margin-block: 8px;
			padding: 10px;
			gap: 8px;
		}

		.summary-icon {
			width: 32px;
			height: 32px;
		}

		.summary-label {
			font-size: var(--odi-font-18, 16px);
		}

		.summary-value {
			font-size: var(--odi-font-32, 20px);
		}
	}
</style>
