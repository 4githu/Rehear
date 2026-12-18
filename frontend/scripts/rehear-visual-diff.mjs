import { readFile, writeFile } from 'node:fs/promises';
import { chromium } from 'playwright';

const [referencePath, actualPath, output, option] = process.argv.slice(2);
if (!referencePath || !actualPath || !output) {
	throw new Error('Usage: node frontend/scripts/rehear-visual-diff.mjs reference.png actual.png output-prefix [--report-logo-separately]');
}
if (option && option !== '--report-logo-separately') throw new Error('Unknown comparison option: ' + option);
// Union of the original logo layers on the desktop boards, including the split import variant.
const logoRegion = option ? { left: 16, top: 38, right: 188, bottom: 83 } : null;

const [reference, actual] = await Promise.all([referencePath, actualPath].map(async (path) =>
	'data:image/png;base64,' + (await readFile(path)).toString('base64')
));
const browser = await chromium.launch({ channel: 'chrome', headless: true });
try {
	const page = await browser.newPage();
	const { comparison, png } = await page.evaluate(async ([referenceUrl, actualUrl, logo]) => {
		async function rasterize(url) {
			const source = await createImageBitmap(await (await fetch(url)).blob());
			const canvas = document.createElement('canvas');
			canvas.width = source.width;
			canvas.height = source.height;
			const ctx = canvas.getContext('2d');
			ctx.fillStyle = '#fff';
			ctx.fillRect(0, 0, source.width, source.height);
			ctx.drawImage(source, 0, 0);
			source.close();
			return { width: canvas.width, height: canvas.height, ctx };
		}

		const target = await rasterize(referenceUrl);
		const web = await rasterize(actualUrl);
		const { width, height } = target;
		if (width !== web.width || height !== web.height) {
			return {
				comparison: { reference: [width, height], actual: [web.width, web.height], dimensionsMatch: false },
				png: null
			};
		}

		const expected = target.ctx.getImageData(0, 0, width, height);
		const observed = web.ctx.getImageData(0, 0, width, height);
		const diff = web.ctx.createImageData(width, height);
		const all = { changed: 0, visibleDelta: 0, channelDelta: 0 };
		const logoDifference = { changed: 0, visibleDelta: 0, channelDelta: 0 };
		const regions = {
			sidebar: { changed: 0, visibleDelta: 0, channelDelta: 0 },
			content: { changed: 0, visibleDelta: 0, channelDelta: 0 }
		};
		for (let i = 0; i < observed.data.length; i += 4) {
			const delta =
				Math.abs(expected.data[i] - observed.data[i]) +
				Math.abs(expected.data[i + 1] - observed.data[i + 1]) +
				Math.abs(expected.data[i + 2] - observed.data[i + 2]);
			const x = (i / 4) % width;
			const y = Math.floor(i / 4 / width);
			const region = x < 260 ? regions.sidebar : regions.content;
			all.changed += Number(delta !== 0);
			all.visibleDelta += Number(delta >= 24);
			all.channelDelta += delta;
			region.changed += Number(delta !== 0);
			region.visibleDelta += Number(delta >= 24);
			region.channelDelta += delta;
			if (logo && x >= logo.left && x < logo.right && y >= logo.top && y < logo.bottom) {
				logoDifference.changed += Number(delta !== 0);
				logoDifference.visibleDelta += Number(delta >= 24);
				logoDifference.channelDelta += delta;
			}
			const luminosity = (observed.data[i] + observed.data[i + 1] + observed.data[i + 2]) / 3;
			diff.data[i] = delta ? 226 : luminosity;
			diff.data[i + 1] = delta ? Math.max(25, 225 - delta) : luminosity;
			diff.data[i + 2] = delta ? 76 : luminosity;
			diff.data[i + 3] = 255;
		}
		const describe = (region, pixels) => ({
			pixels,
			changedPixels: region.changed,
			pixelsWithCombinedDeltaAtLeast24: region.visibleDelta,
			changedPercent: Number((region.changed * 100 / pixels).toFixed(4)),
			meanChannelDelta: Number((region.channelDelta / (pixels * 3)).toFixed(4))
		});
		const sidebarWidth = Math.min(width, 260);
		const logoPixels = logo ? Math.max(0, Math.min(width, logo.right) - logo.left) * Math.max(0, Math.min(height, logo.bottom) - logo.top) : 0;
		const outsideLogo = {
			changed: all.changed - logoDifference.changed,
			visibleDelta: all.visibleDelta - logoDifference.visibleDelta,
			channelDelta: all.channelDelta - logoDifference.channelDelta
		};
		web.ctx.putImageData(diff, 0, 0);
		return {
			comparison: {
				reference: [width, height],
				actual: [width, height],
				dimensionsMatch: true,
				exact: all.changed === 0,
				all: describe(all, width * height),
				...(logoPixels && { logo, logoDifference: describe(logoDifference, logoPixels), outsideLogo: describe(outsideLogo, width * height - logoPixels) }),
				sidebar: describe(regions.sidebar, sidebarWidth * height),
				...(width > sidebarWidth ? { content: describe(regions.content, (width - sidebarWidth) * height) } : {})
			},
			png: web.ctx.canvas.toDataURL().split(',')[1]
		};
	}, [reference, actual, logoRegion]);
	await writeFile(output + '.json', JSON.stringify(comparison, null, 2) + '\n');
	if (png) await writeFile(output + '.png', Buffer.from(png, 'base64'));
	console.log(JSON.stringify(comparison));
	if (!comparison.exact) process.exitCode = 1;
} finally {
	await browser.close();
}
