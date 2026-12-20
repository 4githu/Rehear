<script lang="ts">
	import SurfaceCard from '$lib/odi/components/common/SurfaceCard.svelte';
	import UploadBackground from '$lib/odi/assets/session-tip-upload.webp';
	import AudienceBackground from '$lib/odi/assets/session-tip-audience.webp';

	type Tip = {
		title?: string;
		description: string;
		icon: string;
	};

	let {
		title,
		description,
		variant = 'audience',
		tips = []
	}: {
		title: string;
		description: string;
		variant?: 'audience' | 'upload';
		tips?: Tip[];
	} = $props();
</script>

<SurfaceCard padding="0" minHeight="609px">
	<aside class="tip-content" class:upload={variant === 'upload'}>
		<div class="background-shape" style:--illustration={'url(' + (variant === 'upload' ? UploadBackground : AudienceBackground) + ')'}></div>

		<div class="content">
			<h2 class="text-title-middle">
				{title}
			</h2>

			<p class="main-description text-body-medium">
				{description}
			</p>

			<div class="tip-list">
				{#each tips as tip}
					<div class="tip-item">
						<div class="tip-icon">
							<img src={tip.icon} alt="" />
						</div>

						<div class="tip-text">
							{#if tip.title}
								<h3 class="tip-title text-caption-medium">
									{tip.title}
								</h3>
							{/if}

							<p class="tip-description text-caption-medium">
								{tip.description}
							</p>
						</div>
					</div>
				{/each}
			</div>
		</div>
	</aside>
</SurfaceCard>

<style>
	.tip-content {
		position: relative;

		width: 100%;
		height: 100%;

		overflow: hidden;
	}

	.content {
		position: relative;
		z-index: 1;

		display: flex;
		flex-direction: column;
		padding: 43px 36px;
	}

	.content h2 {
		color: #030812;
		line-height: 1.2;
	}

	.main-description {
		width: 100%;

		margin-top: 22px;

		color: #4522c4;
		font-size: var(--odi-font-18, 18px);
		font-weight: 500;
		letter-spacing: -0.01em;

		line-height: 135%;
	}

	.tip-list {
		display: flex;
		flex-direction: column;
		gap: 18px;

		margin-top: 44px;
	}

	.upload .tip-list {
		gap: 32px;
	}

	.tip-item {
		display: flex;
		align-items: flex-start;
		gap: 18px;
	}

	.tip-icon {
		width: 26px;
		height: 22px;

		display: flex;
		align-items: center;
		justify-content: center;

		flex-shrink: 0;

		border-radius: var(--radius-full);

		background: transparent;
	}

	.upload .tip-icon {
		width: 36px;
		height: 36px;
		background: rgb(128 125 254 / 15%);
	}

	.tip-icon img {
		width: 18px;
		height: 18px;
	}

	.upload .tip-icon img {
		width: 22px;
		height: 22px;
	}

	.tip-text {
		flex: 1;
		min-width: 0;

		display: flex;
		flex-direction: column;
		gap: var(--space-1);
	}

	.tip-title {
		color: #030812;
		font-size: var(--odi-font-16, 16px);
		font-weight: 700;
		line-height: 135%;
		letter-spacing: -0.01em;
	}

	.tip-description {
		color: #616678;
		font-weight: 500;
		font-size: var(--odi-font-16, 16px);
		line-height: 135%;
		letter-spacing: -0.01em;
	}

	.background-shape {
		position: absolute;
		inset: 0;
		background: linear-gradient(to bottom, #fff 50%, rgb(255 255 255 / 30%)), var(--illustration) center bottom / cover no-repeat;
	}

	.upload .background-shape {
		inset: auto 0 -33px auto;
		width: max(100%, 445px);
		aspect-ratio: 445 / 790;
		background: linear-gradient(to bottom, #fff 50%, rgb(255 255 255 / 30%)), var(--illustration) center / cover no-repeat;
	}

	@media (max-width: 640px) {
		.content {
			padding: 24px;
		}

		.tip-list {
			margin-top: 28px;
		}

		.tip-item {
			gap: 12px;
		}
	}
</style>
