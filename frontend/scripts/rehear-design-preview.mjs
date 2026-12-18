import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { createServer } from 'vite';

const frontend = fileURLToPath(new URL('../', import.meta.url));
const workspace = resolve(frontend, '..');
const dataDir = process.env.REHEAR_REVIEW_DATA_DIR
	? resolve(process.env.REHEAR_REVIEW_DATA_DIR)
	: join(frontend, '.svelte-kit', 'rehear-design-review');
const host = '127.0.0.2';
const webPort = Number(process.env.REHEAR_REVIEW_WEB_PORT ?? 5195);
const apiPort = Number(process.env.REHEAR_REVIEW_API_PORT ?? 8195);
const tls = process.env.REHEAR_REVIEW_TLS_CERT && process.env.REHEAR_REVIEW_TLS_KEY
	? {
			cert: readFileSync(process.env.REHEAR_REVIEW_TLS_CERT),
			key: readFileSync(process.env.REHEAR_REVIEW_TLS_KEY)
		}
	: undefined;
const origin = `${tls ? 'https' : 'http'}://${host}:${webPort}`;
const api = `http://127.0.0.1:${apiPort}`;
const catalogOrigin = 'http://127.0.0.2:5195';
const catalog = join(workspace, 'docs', 'rehear-screen-review.md');

function escapeHtml(value) {
	return value.replaceAll('&', '&amp;').replaceAll('<', '&lt;').replaceAll('>', '&gt;').replaceAll('"', '&quot;');
}

function reviewIndex(markdown) {
	const entries = [];
	let heading;
	for (const line of markdown.split(/\r?\n/)) {
		if (line.startsWith('## ')) {
			heading = line.slice(3);
			continue;
		}
		if (!line.startsWith('|')) continue;
		const [, name, link, detail] = line.split('|').map((cell) => cell.trim());
		if (name.startsWith('---') || name.startsWith('화면 번호') || name === '주소') continue;
		if (heading) {
			entries.push(`<h2>${escapeHtml(heading)}</h2>`);
			heading = undefined;
		}
		const links = [...(name + ' ' + link).matchAll(/\[([^\]]+)\]\((http:\/\/[^ )]+)\)/g)]
			.filter(([, , url]) => new URL(url).origin === catalogOrigin)
			.map(([, label, href]) => [null, label, href.replace(catalogOrigin, origin)]);
		for (const [, path, url] of links) {
			const title = name.includes('](') ? path : name;
			const note = detail || (name.includes('](') ? link : '');
			entries.push(`<a href="${escapeHtml(url)}" target="_blank" rel="noopener"><strong>${escapeHtml(title)}</strong><small>${escapeHtml(path)}</small></a>`);
			if (note) entries.push(`<p>${escapeHtml(note.replaceAll('`', ''))}</p>`);
		}
		if (!links.length) entries.push(`<p><strong>${escapeHtml(name)}</strong> ${escapeHtml(link.replaceAll('`', '').replaceAll('**', ''))}</p>`);
	}
	return `<!doctype html><html lang="ko"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Re:hear 화면 검토</title>
<style>body{font-family:system-ui,sans-serif;background:#f6f7fb;color:#141832;margin:0}main{max-width:840px;margin:auto;padding:32px 20px 64px}h2{font-size:1.2rem;margin:32px 0 10px}a{display:flex;gap:6px 20px;flex-wrap:wrap;align-items:baseline;color:#2924b9;background:white;padding:12px 16px;border-radius:8px;margin-top:6px}small,p{color:#515771}p{margin:4px 0 12px}a:focus-visible{outline:2px solid #2924b9;outline-offset:2px}</style>
<main><h1>Re:hear 화면 검토</h1><p>화면 이름 앞의 코드로 수정할 곳을 알려 주세요.</p>
<a href="/login">검토 계정으로 로그인</a>${entries.join('\n')}</main></html>`;
}

const restoreDraft = `
const reviewType = /^\\/session\\/(presentation|interview)(?:\\/|$)/.exec(location.pathname)?.[1];
if (reviewType) {
	await odiuser.requireUser().then(async () => {
		const res = await fetch('/odi/db/templates/review-' + reviewType, { credentials: 'include' });
		if (res.ok) template.loadSaved((await res.json()).template.template);
	}).catch(() => undefined);
}
`;

const restorePin = `
if (location.pathname === '/waitvr') {
	const reviewPin = new URLSearchParams(location.search).get('previewPin') ?? '7810';
	if (/^781[0-7]$/.test(reviewPin) || (${['waitvr', 'decdcd58-579e-58f7-851f-51a48fdebd47'].includes(process.env.REHEAR_REVIEW_BOARD)} && reviewPin === '1580')) {
		await odiuser.requireUser().then(() => session.refreshPreSession(reviewPin)).catch(() => undefined);
	}
}
`;

function designPreview() {
	return {
		name: 'rehear-design-preview',
		enforce: 'pre',
		configureServer(server) {
			server.middlewares.use((req, res, next) => {
				const url = new URL(req.url ?? '/', origin);
				if (url.pathname === '/__review') {
					res.setHeader('Content-Type', 'text/html; charset=utf-8');
					res.setHeader('Cache-Control', 'no-store');
					res.end(reviewIndex(readFileSync(catalog, 'utf8')));
					return;
				}
				if (url.pathname === '/rehear/presentation/setup' || url.pathname.startsWith('/rehear/presentation/setup/')) {
					res.writeHead(307, { Location: '/GITA' + url.pathname + url.search });
					res.end();
					return;
				}
				next();
			});
		},
		transform(code, id, options) {
			const file = id.split('?')[0].replaceAll('\\', '/');
			if (file.endsWith('/src/hooks.ts')) {
				return code.replace('rootRoute(url.pathname) ?? undefined',
					`(url.pathname === '/login' && url.searchParams.get('preview') === 'legacy')
						? undefined : rootRoute(url.pathname) ?? undefined`);
			}
			if (file.endsWith('/src/routes/odi/report/[session_id]/+page.svelte')) {
				return code.replace('$odiuser?.config?.preferences?.report_view_version',
					"page.url.searchParams.get('previewView') ?? $odiuser?.config?.preferences?.report_view_version");
			}
			if (file.endsWith('/src/lib/odi/firebase/session-materials.ts')) {
				return 'export async function publishPresentationData() {}\nexport async function deletePresentationData() {}';
			}
			if (options?.ssr) return;
			if (file.endsWith('/src/lib/odi/stores/template.ts')) return code + restoreDraft;
			if (file.endsWith('/src/lib/odi/stores/session.ts')) return code + restorePin;
		}
	};
}

mkdirSync(dataDir, { recursive: true });
process.env.HOST = host;
process.env.PORT = String(webPort);
process.env.ORIGIN = origin;
process.env.API_UPSTREAM_URL = api;
process.env.VITE_SUSHIFASTURL = '';
process.env.DATABASE_URL = join(dataDir, 'frontend.db');
for (const key of ['API_KEY', 'APP_ID', 'AUTH_DOMAIN', 'DATABASE_URL', 'MESSAGING_SENDER_ID', 'PROJECT_ID', 'STORAGE_BUCKET']) {
	process.env[`PUBLIC_FIREBASE_${key}`] = '';
}

const python = process.env.REHEAR_REVIEW_PYTHON ?? [
	join(workspace, 'backend', '.venv', 'Scripts', 'python.exe'),
	resolve(workspace, '../Rehear-integration/backend/.venv/Scripts/python.exe'),
	join(workspace, 'backend', '.venv', 'bin', 'python')
].find(existsSync) ?? 'python';
const backend = spawn(python, [
	join(workspace, 'ops', 'rehear-design-api.py'),
	'--data-dir', dataDir,
	'--port', String(apiPort),
	'--web-port', String(webPort)
], {
	stdio: 'inherit',
	env: { ...process.env, PYTHONUTF8: '1' }
});
process.on('exit', () => backend.kill());
backend.once('error', (error) => {
	console.error(error.message);
	process.exit(1);
});
backend.once('exit', (code) => process.exit(code ?? 0));
for (const signal of ['SIGINT', 'SIGTERM']) process.on(signal, () => process.exit(0));
if (process.connected) process.on('disconnect', () => process.exit(0));

process.chdir(frontend);
const server = await createServer({
	configFile: join(frontend, 'vite.config.ts'),
	plugins: [designPreview()],
	server: {
		host,
		port: webPort,
		https: tls,
		strictPort: true,
		hmr: process.env.REHEAR_REVIEW_SNAPSHOT === '1' ? false : undefined,
		watch: process.env.REHEAR_REVIEW_SNAPSHOT === '1' ? null : undefined
	}
});
await server.listen();
console.log(`Re:hear 화면 검토 ${origin}/__review`);
