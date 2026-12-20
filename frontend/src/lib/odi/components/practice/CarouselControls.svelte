<script lang="ts">
	let { strip, label }: { strip?: HTMLDivElement | null; label: string } = $props();
	let canPrevious = $state(false);
	let canNext = $state(false);

	$effect(() => {
		const scroller = strip;
		if (!scroller) return;
		const update = () => {
			canPrevious = scroller.scrollLeft > 1;
			canNext = scroller.scrollLeft + scroller.clientWidth < scroller.scrollWidth - 1;
		};
		const resize = new ResizeObserver(update);
		const mutation = new MutationObserver(update);
		resize.observe(scroller);
		mutation.observe(scroller, { childList: true });
		scroller.addEventListener('scroll', update, { passive: true });
		update();
		return () => {
			resize.disconnect();
			mutation.disconnect();
			scroller.removeEventListener('scroll', update);
		};
	});

	function move(direction: -1 | 1) {
		if (!strip) return;
		strip.scrollBy({
			left: direction * strip.clientWidth,
			behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'
		});
	}
</script>

<div class="carousel-controls" data-at-end={!canNext} hidden={!canPrevious && !canNext}>
	<button type="button" aria-label={label + ' 이전 카드'} disabled={!canPrevious} onclick={() => move(-1)}>‹</button>
	<button type="button" aria-label={label + ' 다음 카드'} disabled={!canNext} onclick={() => move(1)}>›</button>
</div>

<style>
	.carousel-controls {
		display: flex;
		flex: 0 0 auto;
		gap: 6px;
	}
	.carousel-controls[hidden] { display: none; }
	button {
		width: 40px;
		height: 40px;
		display: grid;
		place-items: center;
		border: 1px solid currentColor;
		border-radius: 8px;
		font-size: var(--odi-font-25, 25px);
		line-height: 1;
	}
	button:disabled { opacity: .45; }
	@container practice (1000px <= width <= 1300px) {
		button { width: 34px; height: 34px; font-size: var(--odi-font-25, 21px); }
	}
	@container (max-width: 480px) {
		button { width: 44px; height: 44px; }
	}
</style>
