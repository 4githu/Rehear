import { fork } from 'node:child_process';
import { mkdir, mkdtemp, readFile, writeFile } from 'node:fs/promises';
import { get as httpsGet } from 'node:https';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { chromium, firefox, webkit } from 'playwright';

const artifacts = process.env.REHEAR_AUDIT_ARTIFACTS ?? join(import.meta.dirname, '../.svelte-kit/rehear-design-runs/sleep');
const mode = process.argv[2] ?? 'web';
const metricsOnly = mode.startsWith('metrics-');
const apiMode = mode.startsWith('api-');
const motionMode = mode.startsWith('motion-');
const responsiveMode = mode.startsWith('responsive');
const resizeMode = mode.startsWith('responsive-resize');
const zoomMode = mode.startsWith('responsive-zoom');
const reportEvidence = mode.startsWith('report-');
const reportDataset = process.env.REHEAR_REVIEW_REPORT_DATA ?? 'standard';
const penpotReportData = ['penpot', 'penpot-favorites'].includes(reportDataset);
const reportReference = reportEvidence
	? JSON.parse(await readFile(join(artifacts, 'inventory/index.json'), 'utf8').catch(() => '{"boardIndex":[]}'))
	: { boardIndex: [] };
const referenceBoard = process.env.REHEAR_REVIEW_BOARD;
const only = new Set(process.argv.slice(3));
const port = process.env.REHEAR_REVIEW_WEB_PORT ?? await freePort('127.0.0.2');
const apiPort = process.env.REHEAR_REVIEW_API_PORT ?? await freePort('127.0.0.1');
const localCertificate = process.env.REHEAR_REVIEW_TLS_CERT && process.env.REHEAR_REVIEW_TLS_KEY
	? await readFile(process.env.REHEAR_REVIEW_TLS_CERT)
	: undefined;
const baseURL = (localCertificate ? 'https' : 'http') + '://127.0.0.2:' + port;
const browserName = process.env.REHEAR_AUDIT_BROWSER ?? 'chromium';
const webp = browserName === 'chromium' ? chromium : browserName === 'firefox' ? firefox : webkit;
const vrTitles = [
	/세션이 준비되었습니다/, /VR 세션을 진행 중/, /리포트 생성 대기 중/, /결과 리포트를 생성/,
	/리포트 생성이 완료/, /리포트를 생성하지 못/, /PIN이 만료/, /세션이 취소/
];
const scenarios = [
	{ id: 'home', path: '/' },
	{ id: 'english-home', path: '/?review_preview=en', title: /hello|good morning|good afternoon|good evening/i },
	{ id: 'guest-home', path: '/', identity: 'guest' },
	{ id: 'home-modal', path: '/', role: 'button', name: /^새 세션$|^new session$/i },
	{ id: 'login', path: '/login', identity: 'guest' },
	{ id: 'signup', path: '/rehear-register', identity: 'guest' },
	{ id: 'signup-policy', path: '/rehear-register', identity: 'guest', role: 'button', name: /전문 보기/, gap: 'register-policy-text' },
	{ id: 'signup-states', path: '/rehear-register', identity: 'guest', accountFlow: 'signup' },
	{ id: 'reset', path: '/login/reset', identity: 'guest' },
	{ id: 'join', path: '/join', identity: 'new' },
	{ id: 'join-policy', path: '/join', identity: 'new', role: 'button', name: /전문 보기/, gap: 'join-policy-text' },
	{ id: 'join-states', path: '/join', identity: 'new', accountFlow: 'join' },
	{ id: 'templates', path: '/templates' },
	{ id: 'templates-modal', path: '/templates', role: 'button', name: /바로 시작|이 환경으로 시작/ },
	{ id: 'templates-start-last-audience', path: '/templates', role: 'button', name: /바로 시작|이 환경으로 시작/, referenceOnly: true },
	{ id: 'favorites', path: '/favorites', finalPath: '/templates' },
	{ id: 'practice', path: '/practice' },
	{ id: 'report-list', path: '/report' },
	{ id: 'report-list-all', path: '/report', role: 'button', name: /전체 기록/ },
	{ id: 'presentation-01', path: '/session/presentation' },
	{ id: 'presentation-02', path: '/session/presentation/upload' },
	{ id: 'presentation-03', path: '/session/presentation/script' },
	{ id: 'presentation-script-provider', path: '/session/presentation/script', script: true },
	{ id: 'presentation-04', path: '/session/presentation/AIsetup' },
	{ id: 'presentation-05', path: '/session/presentation/confirm' },
	{ id: 'interview-01', path: '/session/interview' },
	{ id: 'interview-02', path: '/session/interview/upload' },
	{ id: 'interview-03', path: '/session/interview/AIsetup' },
	{ id: 'interview-04', path: '/session/interview/confirm' },
	...vrTitles.map((title, offset) => ({
		id: 'vr-' + (7810 + offset), path: '/waitvr?previewPin=' + (7810 + offset), title
	})),
	{ id: 'vr-pin-design', path: '/waitvr?previewPin=1580', title: vrTitles[0], referenceOnly: true },
	{
		id: 'vr-pin-regenerated', path: '/waitvr?previewPin=7810', title: vrTitles[0], referenceOnly: true,
		role: 'button', name: 'PIN 번호 다시 생성하기', regeneratedPin: '1580'
	},
	{ id: 'vr-delay', path: '/waitvr?previewPin=7813', role: 'button', name: /버튼이 활성화되지 않나요|상태 확인 도움/ },
	{ id: 'vr-failed-dialog', path: '/waitvr?previewPin=7815', role: 'button', name: /리포트 생성 다시 시도/ },
	{ id: 'report-summary', path: '/report/review-report' },
	{ id: 'english-report', path: '/report/review-report?review_preview=en', role: 'tab', name: /Q&A feedback/i },
	{ id: 'report-timeline', path: '/report/review-report', role: 'tab', name: /타임라인/ },
	{ id: 'report-details', path: '/report/review-report', role: 'tab', name: /세부/ },
	{ id: 'report-details-open', path: '/report/review-report', role: 'tab', name: /세부/, expand: /메시지 명확성/ },
	{ id: 'report-qa', path: '/report/review-report', role: 'tab', name: /Q&A/ },
	{ id: 'report-training', path: '/report/review-report', role: 'tab', name: /맞춤 훈련/ },
	{ id: 'report-previous', path: '/report/review-report-previous' },
	{ id: 'report-interview', path: '/report/review-interview-report' },
	{ id: 'report-missing', path: '/report/review-missing' },
	{ id: 'report-v1', path: '/report/review-report?previewView=v1' },
	{ id: 'report-v2', path: '/report/review-report?previewView=v2' },
	{ id: 'report-demo', path: '/report/review-demo-report' }
];
const desktop = { width: 1920, height: 1080 };
const otherViewports = [
	{ width: 2560, height: 1440 }, desktop, { width: 1440, height: 900 },
	{ width: 1366, height: 768 }, { width: 1280, height: 720 }, { width: 1024, height: 768 },
	{ width: 768, height: 1024 }, { width: 390, height: 844 }, { width: 320, height: 800 }
];
const extraViewport = process.env.REHEAR_AUDIT_EXTRA_VIEWPORT?.match(/^(\d+)x(\d+)$/);
if (extraViewport) otherViewports.push({ width: Number(extraViewport[1]), height: Number(extraViewport[2]), extra: true });
const zoomViewports = [{ width: 960, height: 540 }, { width: 720, height: 450 }, { width: 640, height: 360 }];
const representative = new Set(['home', 'guest-home', 'home-modal', 'login', 'signup', 'join', 'templates', 'templates-modal', 'practice', 'presentation-01', 'presentation-02', 'presentation-03', 'presentation-04', 'presentation-05', 'interview-01', 'interview-02', 'interview-03', 'interview-04', 'vr-7810', 'vr-7813', 'vr-7814', 'vr-7815', 'report-list', 'report-list-all', 'report-summary', 'report-timeline', 'report-details-open', 'report-qa', 'report-training']);
const resizeScenarios = new Set(['home', 'guest-home', 'signup', 'templates', 'practice', 'presentation-01', 'presentation-04', 'interview-04', 'vr-7813', 'report-list', 'report-summary', 'report-qa']);
const zoomScenarios = new Set([...resizeScenarios, 'home-modal', 'join', 'templates-modal', 'report-timeline', 'report-details-open', 'report-training', 'presentation-02', 'interview-01']);
const metricScenarios = new Set(['home-modal', 'presentation-01', 'vr-7813', 'report-qa']);
const motionScenarios = new Set(['home', 'guest-home', 'practice', 'report-summary', 'report-timeline', 'report-details', 'report-qa', 'vr-7810', 'vr-7811', 'vr-7813', 'vr-7814', 'vr-7815']);
const log = [];
const dataDir = await mkdtemp(join(tmpdir(), 'rehear-audit-'));
const preview = fork(join(import.meta.dirname, 'rehear-design-preview.mjs'), {
	env: {
		...process.env,
		REHEAR_REVIEW_DATA_DIR: dataDir,
		REHEAR_REVIEW_SNAPSHOT: '1',
		REHEAR_REVIEW_WEB_PORT: port,
		REHEAR_REVIEW_API_PORT: apiPort
	},
	stdio: ['ignore', 'pipe', 'pipe', 'ipc']
});
for (const stream of [preview.stdout, preview.stderr]) {
	stream.on('data', (chunk) => log.push(String(chunk).replaceAll(/\u001b\[[\d;]*m/g, '')));
}

let browser;
const results = [];
try {
	await mkdir(artifacts, { recursive: true });
	const output = join(artifacts, mode + (browserName === 'chromium' ? '' : '-' + browserName));
	await mkdir(output, { recursive: true });
	await mkdir(join(output, 'api-gaps'), { recursive: true });
	await waitForPreview();
	browser = await webp.launch(browserName === 'chromium'
		? { channel: 'chrome', args: ['--disable-gpu', '--no-proxy-server', ...(referenceBoard ? ['--disable-lcd-text'] : [])], headless: true }
		: { headless: true });
	const credentials = JSON.parse(await readFile(join(dataDir, 'credentials.json'), 'utf8'));
	const openApiResponse = await fetch('http://127.0.0.1:' + apiPort + '/openapi.json');
	if (!openApiResponse.ok) throw new Error('Local FastAPI OpenAPI returned ' + openApiResponse.status);
	const spec = await openApiResponse.json();
	await writeFile(join(artifacts, 'openapi-paths.json'), JSON.stringify(spec.paths, null, 2));
	const requestedWidths = new Set((process.env.REHEAR_AUDIT_WIDTHS ?? process.env.REHEAR_AUDIT_WIDTH ?? '').split(',').map(Number).filter((width) => width > 0));
	const responsiveViews = resizeMode ? [desktop] : zoomMode ? zoomViewports : otherViewports;
	const views = responsiveMode ? responsiveViews.filter((view) => !requestedWidths.size || requestedWidths.has(view.width)) : [desktop];
	for (const viewport of views) {
		const contextOptions = {
			baseURL, viewport: { width: viewport.width, height: viewport.height }, deviceScaleFactor: zoomMode ? 2 : 1, reducedMotion: motionMode && mode.endsWith('normal') ? 'no-preference' : 'reduce', timezoneId: 'Asia/Seoul',
			ignoreHTTPSErrors: Boolean(localCertificate)
		};
		const context = await browser.newContext(contextOptions);
		try {
			await login(context, credentials.email, credentials.password, true);
			let queue = scenarios.filter(({ id, accountFlow, referenceOnly }) => {
				if (id === 'templates-start-last-audience' && reportDataset !== 'penpot-favorites') return false;
				if (referenceOnly && !referenceBoard && id !== 'templates-start-last-audience') return false;
				if (only.size) return only.has(id);
				if (mode === 'variants') return Boolean(accountFlow);
				if (accountFlow) return false;
				if (metricsOnly) return metricScenarios.has(id);
				if (motionMode) return motionScenarios.has(id);
				return !responsiveMode || (resizeMode ? resizeScenarios : zoomMode ? zoomScenarios : representative).has(id);
			});
			if (metricsOnly) {
				queue = [0, 1, 2, 3].flatMap((repeat) => queue.map((item) => ({ ...item, repeat })));
			}
			if (responsiveMode && viewport.width <= 900 && (!only.size || only.has('mobile-navigation'))) {
				queue.push({ id: 'mobile-navigation', path: '/', mobileMenu: true });
			}
			const workerCount = Math.max(1, Number(process.env.REHEAR_AUDIT_WORKERS ?? (metricsOnly ? 1 : 3)) || 1);
			await Promise.all(Array.from({ length: workerCount }, async () => {
				while (queue.length) {
					const item = queue.shift();
					const isolated = item.identity
						? await browser.newContext(contextOptions)
						: null;
					try {
						if (item.identity === 'new') await login(isolated, credentials.new_email, credentials.password, false);
						results.push(await capture(isolated ?? context, item, viewport, output));
					} finally {
						await isolated?.close();
					}
				}
			}));
		} finally {
			await context.close();
		}
	}
	await writeFile(join(output, 'results.json'), JSON.stringify({ browserName, version: browser.version(), mode, results }, null, 2));
	const failures = results.filter((entry) =>
		entry.error || entry.pageErrors?.length || entry.layout?.overflow || entry.layout?.brokenImages?.length || entry.resizeChecks?.some((check) => check.overflow) || entry.reflowControls?.some((control) => !control.reachable) || entry.motion?.failures?.length
	);
	console.log(JSON.stringify({
		mode, browserName, captures: results.length, failures: failures.map(({ id, width, error, pageErrors, layout }) => ({
			id, width, error, pageErrors, overflow: layout?.overflow, brokenImages: layout?.brokenImages
		}))
	}, null, 2));
	if (failures.length || !results.length) process.exitCode = 1;
} catch (error) {
	console.error(error.message);
	process.exitCode = 1;
} finally {
	await browser?.close();
	if (preview.connected) preview.disconnect();
	await writeFile(join(artifacts, 'preview-' + mode + '-' + browserName + '.log'), log.join(''));
}

async function waitForPreview() {
	const deadline = Date.now() + 120_000;
	while (Date.now() < deadline && preview.exitCode === null) {
		try {
			const available = localCertificate
				? await new Promise((resolve, reject) => {
					const request = httpsGet(baseURL + '/__review', { ca: localCertificate, timeout: 1500 }, (response) => {
						response.resume();
						resolve(response.statusCode === 200);
					});
					request.once('error', reject);
					request.once('timeout', () => request.destroy(new Error('TLS probe timed out')));
				})
				: (await fetch(baseURL + '/__review', { signal: AbortSignal.timeout(1500) })).ok;
			if (available) return;
		} catch {
			// Wait for the API and Vite to finish startup.
		}
		await new Promise((resolve) => setTimeout(resolve, 350));
	}
	throw new Error('Local review preview failed to start. See the preview log.');
}

async function freePort(host) {
	const listener = createServer();
	await new Promise((resolve, reject) => {
		listener.once('error', reject);
		listener.listen(0, host, resolve);
	});
	const { port } = listener.address();
	await new Promise((resolve, reject) => listener.close((error) => error ? reject(error) : resolve()));
	return String(port);
}

async function login(context, email, password, withOdi) {
	const answer = await context.request.post('/auth/login', { data: { email, password } });
	if (!answer.ok()) throw new Error('Review login returned ' + answer.status());
	if (!withOdi) return;
	const identityResponse = await context.request.get('/auth/isjwt?key=mainauth');
	const identity = await identityResponse.json();
	const odi = await context.request.post('/odi/db/login', { data: { auth_id: String(identity.data.id) } });
	if (!odi.ok()) throw new Error('Review profile returned ' + odi.status());
}

async function capture(context, scenario, viewport, output) {
	const { id, path, role, name, title, expand } = scenario;
	const page = await context.newPage();
	const network = new Map();
	const pageErrors = [];
	const result = { id, path, width: viewport.width, height: viewport.height, pageErrors };
	if (reportEvidence) result.reviewDataset = penpotReportData ? reportDataset : 'standard';
	if (metricsOnly) {
		result.repeat = scenario.repeat;
		await page.addInitScript(() => {
			const metrics = { lcpMs: null, cls: 0, clickAt: null };
			window.__rehearMetrics = metrics;
			new PerformanceObserver((entries) => {
				metrics.lcpMs = entries.getEntries().at(-1)?.startTime ?? metrics.lcpMs;
			}).observe({ type: 'largest-contentful-paint', buffered: true });
			let windowStart = -Infinity;
			let previous = -Infinity;
			let shift = 0;
			new PerformanceObserver((entries) => {
				for (const entry of entries.getEntries()) {
					if (entry.hadRecentInput) continue;
					if (entry.startTime - previous > 1000 || entry.startTime - windowStart > 5000) {
						windowStart = entry.startTime;
						shift = 0;
					}
					previous = entry.startTime;
					shift += entry.value;
					metrics.cls = Math.max(metrics.cls, shift);
				}
			}).observe({ type: 'layout-shift', buffered: true });
			document.addEventListener('click', () => { metrics.clickAt = performance.now(); }, { capture: true });
		});
	}
	const file = id + (responsiveMode ? '-' + viewport.width + (viewport.extra ? 'x' + viewport.height : '') : '') + '.png';
	page.setDefaultTimeout(14_000);
	page.on('pageerror', (error) => pageErrors.push(error.message));
	page.on('response', (response) => {
		const url = new URL(response.url());
		if (url.origin === baseURL && /^\/(?:auth|odi\/(?:db|coaching|files|xreal_rehear))\//.test(url.pathname)) {
			network.set(response.request().method() + ' ' + url.pathname, response.status());
		}
	});
	if (reportDataset === 'penpot' && id === 'report-list') {
		await page.route(/\/odi\/db\/users\/[^/]+\/sessions\?limit=200&offset=0$/, async (route) => {
			const response = await route.fetch();
			if (!response.ok()) return route.fulfill({ response });
			const data = await response.json();
			const example = data.sessions.find((row) => row.feedback);
			const groups = [
				{ title: 'AI 요약 도구는 실질적인 글쓰기 부담을 줄여주는가?', type: 'presentation', place: '세미나실', audience: 6, duration: 30, questions: 2, scores: [[16, 82, 35], [10, 74, 24], [3, 88, 30]] },
				{ title: '제품 디자이너 실무 면접', type: 'interview', place: '면접실', audience: 3, duration: 20, questions: 3, scores: [[13, 82, 20], [8, 74, 18], [1, 88, 21]] },
				{ title: '연구 논문 중간 발표', type: 'presentation', place: '학회 발표장', audience: 50, duration: 15, questions: 2, scores: [[12, 82, 35], [11, 74, 35], [4, 68, 29]] },
				{ title: '창업 전략 기획안 발표', type: 'presentation', place: '세미나실', audience: 6, duration: 10, questions: 2, scores: [[3, 80, 20], [2, 76, 15]] },
				{ title: '포트폴리오 발표', type: 'presentation', place: '세미나실', audience: 6, duration: 10, questions: 1, scores: [[1, 87, 15]] }
			];
			const details = [
				'논리적 구조가 명확하고 근거 제시가 우수했어요. 도입부의 문제 제기가 인상적이었어요.',
				'핵심 가치 전달은 좋았으나 차별성 설명이 부족했어요. 시장 규모 수치 보완을 추천해요.',
				'전략은 좋았지만 계획이 구체적이지 않았어요. 성과 지표를 명확히 설정해보세요.'
			];
			const sessions = groups.flatMap((group, groupIndex) => group.scores.map(([day, score, minutes], index) => {
				const date = `2026-07-${String(day).padStart(2, '0')}T14:00:00+09:00`;
				const templateId = `topic-reference-${groupIndex}`;
				return {
					...example, session_id: `${templateId}-${index}`, template_id: templateId, state: 'completed',
					created_at: date, started_at: date, ended_at: date,
					template: { ...example.template, type: group.type, environment: { ...example.template.environment, title: group.title, place: group.place, duration_minutes: group.duration, question_count: group.questions }, audience: { ...example.template.audience, audience_count: group.audience } },
					feedback: { ...example.feedback, score: { ...example.feedback.score, overall_score: score }, duration: { actual_seconds: minutes * 60, qa_seconds: 0 }, ai_insight: { description: details[index % details.length] } }
				};
			}));
			return route.fulfill({ response, json: { ...data, sessions } });
		});
	}
	try {
		const response = await page.goto(path, { waitUntil: 'domcontentloaded', timeout: 60_000 });
		if (!response || (!response.ok() && response.status() !== 304)) throw new Error('Document returned HTTP ' + response?.status());
		if (scenario.finalPath) await page.waitForURL((url) => url.pathname === scenario.finalPath);
		if (id === 'reset') {
			await page.getByRole('textbox').first().waitFor();
		} else {
			await page.locator('.layout[aria-busy="false"]').waitFor({ timeout: 30_000 });
		}
		await page.locator('html').evaluate((root) => root.ownerDocument.fonts.ready);
		if (reportEvidence && path.startsWith('/report/review-report')) {
			await page.locator('[data-report-version="v3"]').waitFor();
		}
		if (title) await page.getByRole('heading', { name: title }).first().waitFor();
		if (reportDataset === 'penpot' && id === 'report-list') {
			const topic = page.locator('.topic').filter({ has: page.getByRole('heading', { name: '연구 논문 중간 발표' }) });
			await topic.click();
			await page.locator('.active-topic h2').filter({ hasText: '연구 논문 중간 발표' }).waitFor();
			if (await topic.getAttribute('aria-pressed') !== 'true' || await page.locator('.topic').count() !== 5) throw new Error('Review topic group selection differs');
			if (await page.getByRole('textbox', { name: '세션 이름 검색' }).count()) throw new Error('Topic view must show the selected group without a search control');
			result.selectedTopic = '연구 논문 중간 발표';
		}
		if (id === 'vr-pin-design') {
			await page.getByText('1580', { exact: true }).waitFor();
			const reportButton = page.getByRole('button', { name: '리포트 보러가기' });
			if (!await reportButton.isDisabled()) throw new Error('Initial PIN report button must be disabled');
		}
		if (scenario.regeneratedPin) {
			const preSession = await page.evaluate(async (pin) => {
				const response = await fetch('/odi/db/pre-sessions/' + pin, { credentials: 'include' });
				if (!response.ok) throw new Error('Review PIN fixture returned ' + response.status);
				return (await response.json()).pre_session;
			}, scenario.regeneratedPin);
			await page.route('**/odi/db/pre-sessions/start', (route) => route.fulfill({
				json: { pin_code: preSession.pin_code, pre_session: preSession }
			}));
		}
		if (role) {
			if (id === 'home-modal' && responsiveMode && viewport.width <= 900) {
				await page.getByRole('button', { name: /사이드바 열기|open sidebar/i }).click();
			}
			const scope = penpotReportData && (id === 'templates-modal' || id === 'templates-start-last-audience')
				? page.locator('.template-card').filter({ has: page.getByRole('heading', { name: '세미나실 발표 30분' }) })
				: page;
			const control = scope.getByRole(role, { name }).first();
			if (reportEvidence && role === 'tab') {
				await control.click({ timeout: 6000 }).catch(() => control.click());
				if (await control.getAttribute('aria-selected') !== 'true') {
					throw new Error('Report tab did not become selected: ' + name);
				}
			} else {
				await control.click();
			}
			if (metricsOnly) {
				result.interactionMs = await page.evaluate(() => new Promise((resolve) => {
					requestAnimationFrame(() => requestAnimationFrame(() => {
						const click = window.__rehearMetrics.clickAt;
						resolve(click === null ? null : Math.round(performance.now() - click));
					}));
				}));
			}
		}
		if (expand) await page.getByRole('button', { name: expand }).first().click();
		if (reportDataset === 'penpot' && id === 'report-list-all') {
			const search = page.getByRole('textbox', { name: '세션 이름 검색' });
			const sort = page.getByRole('combobox', { name: '정렬' });
			await search.fill('제품 아이디어');
			const results = page.locator('.table-scroll tbody tr');
			await results.first().filter({ hasText: '제품 아이디어 피칭 발표' }).waitFor();
			if (await results.count() !== 1) throw new Error('All-records search failed');
			await search.clear();
			await sort.selectOption('score');
			await results.first().filter({ hasText: '연구 논문 중간 발표' }).waitFor();
			await sort.selectOption('recent');
			await results.first().filter({ hasText: 'AI 요약 도구는 실질적인' }).waitFor();
			result.listControls = { search: 'passed', sorting: 'passed' };
		}
		if (reportDataset === 'penpot-favorites' && (id === 'templates-modal' || id === 'templates-start-last-audience')) {
			const saved = page.locator('.template-card').filter({ has: page.getByRole('heading', { name: '세미나실 발표 30분' }) });
			const dialog = page.getByRole('dialog');
			await saved.getByText(/6\s*(?:명|인)/).waitFor({ state: 'attached' });
			await dialog.getByText('50명', { exact: true }).waitFor();
			result.audienceSettings = { saved: 6, lastSession: 50 };
			if (id === 'templates-start-last-audience') {
				await dialog.getByRole('button', { name: '시작하기', exact: true }).click();
				await page.waitForURL((url) => url.pathname === '/session/presentation/confirm');
				await page.getByText(/50\s*(?:명|인)/).first().waitFor();
				result.audienceSettings.sessionDraft = 50;
				const savedCount = await page.evaluate(async () => {
					const response = await fetch('/odi/db/templates/review-seminar', { credentials: 'include' });
					if (!response.ok) throw new Error('Stored review template returned ' + response.status);
					return (await response.json()).template.template.audience.audience_count;
				});
				if (savedCount !== 6) throw new Error('Starting a session changed the saved audience count');
				result.audienceSettings.savedAfterStart = savedCount;
			}
		}
		if (reportDataset === 'penpot' && id === 'report-summary') {
			await page.getByText('상위 16%', { exact: true }).waitFor();
			await page.getByText('발표자 중 상위 22%예요', { exact: true }).waitFor();
			result.percentiles = { overall: 16, amongPresenters: 22 };
		}
		if (reportEvidence && id === 'report-qa') {
			const summary = page.locator('.qa-summary');
			const speed = summary.locator('.qa-summary-metrics > div').filter({ hasText: '답변 속도 평가' });
			await speed.waitFor();
			const average = await summary.locator('li').filter({ hasText: '평균 답변 시간' }).innerText();
			const score = await speed.locator('strong').innerText();
			const missing = (await speed.getAttribute('data-api-gap')) === 'report-qa-answer-speed-score';
			if (reportDataset === 'penpot' && (!average.includes('42초') || !score.replace(/\s/g, '').includes('86/100') || missing)) {
				throw new Error('Q&A review duration and speed score do not match their separate Penpot values');
			}
			if (reportDataset === 'standard' && !missing) throw new Error('Unmeasured speed score was not marked unavailable');
			result.qaTiming = { average, score, missing };
			const questionTabs = page.locator('.qa-question-tabs button');
			if (await questionTabs.count() > 1) {
				await questionTabs.nth(1).click();
				await page.locator('.qa-question-group header > span').filter({ hasText: /^Q2$/ }).waitFor();
				if (await questionTabs.nth(1).getAttribute('aria-pressed') !== 'true') throw new Error('Q&A question selection not reflected');
				await questionTabs.first().click();
				await page.locator('.qa-question-group header > span').filter({ hasText: /^Q1$/ }).waitFor();
				result.questionSelection = 'passed';
			}
		}
		if (scenario.regeneratedPin) {
			await page.getByText(scenario.regeneratedPin, { exact: true }).waitFor();
			await page.getByRole('button', { name: '다음 화면으로 이동하지 않나요?' }).waitFor();
		}
		if (reportEvidence && id === 'report-details-open') {
			for (const metric of await page.locator('.metric-row').all()) {
				if (await metric.getAttribute('aria-expanded') === 'false') await metric.click();
			}
		}
		if (reportEvidence && id === 'report-training') {
			const more = page.locator('.more-training-toggle[aria-expanded="false"]');
			if (await more.isVisible()) await more.click();
		}
		if (reportDataset === 'penpot' && (id === 'report-details' || id === 'report-details-open')) {
			const rows = await page.locator('.metric-row').all();
			if (rows.length !== 10) throw new Error('Expected ten Penpot evaluation metrics');
			result.detailStates = [];
			for (const row of rows) {
				const score = (await row.locator('.metric-score').innerText()).replace(/\s/g, '');
				const grade = await row.locator('.badge').innerText();
				const expanded = await row.getAttribute('aria-expanded') === 'true';
				if (score !== '82/100' || grade !== '우수' || expanded !== (id === 'report-details-open')) {
					throw new Error('Review metric score, calculated grade, or expanded state differs');
				}
				result.detailStates.push({ label: await row.locator('.metric-name').innerText(), score, grade, expanded });
			}
			if (id === 'report-details-open' && await page.locator('.metric-evidence .summary-text').count() !== 10) {
				throw new Error('Expected all ten reference evidence summaries');
			}
		}
		if (reportDataset === 'penpot' && (id === 'report-timeline' || id === 'report-summary')) {
			const times = await page.locator('.timeline-item time').allTextContents();
			const expected = ['05:12', '07:18', '15:33', '25:12'];
			if (times.length !== expected.length || times.some((time, index) => !time.startsWith(expected[index]))) {
				throw new Error('Review timeline does not contain the four Penpot event times');
			}
			await page.locator('.timeline-item').filter({ has: page.locator('time', { hasText: '15:33' }) }).click();
			if (!(await page.locator('.timeline-item.selected time').innerText()).startsWith('15:33')) {
				throw new Error('Review timeline selection differs from the Penpot state');
			}
			result.timelineTimes = times;
			await page.evaluate(() => window.scrollTo(0, 0));
		}
		if (reportDataset === 'penpot' && id === 'report-training') {
			const priority = page.locator('.training-card').filter({ has: page.getByRole('heading', { name: '발화 속도 안정화 훈련' }) });
			const gaze = page.locator('[data-api-gap="report-training-unavailable"]').filter({ has: page.getByRole('heading', { name: '시선 분배 훈련' }) });
			await priority.locator('a[href="/practice?training=speech_rate"]').waitFor();
			if (!await gaze.getByRole('button').isDisabled()) throw new Error('Unconnected gaze training must be disabled');
			result.trainingStates = { priority: 'speech_rate', gaze: 'unavailable' };
		}
		const gap = scenario.gap ?? (
			id === 'home' && !metricsOnly ? 'home-schedule-notifications' :
			id === 'practice' ? 'practice-custom-missions' : null
		);
		if (gap) await page.locator('[data-api-gap="' + gap + '"]').waitFor();
		if (scenario.script) {
			const text = page.locator('textarea').first();
			await text.fill('오늘 발표에서는 배경과 조사 방법, 그리고 결과를 설명합니다.');
			await page.getByRole('button', { name: /스크립트 분석|검사하기/ }).first().click();
			await page.locator('[data-api-gap="script-check-provider"], [role="alert"]').first().waitFor();
		}
		if (scenario.mobileMenu) {
			const toggle = page.getByRole('button', { name: /사이드바 열기|open sidebar/i });
			const sidebar = page.getByRole('navigation', { name: 'Re:hear' });
			await toggle.focus();
			await page.keyboard.press('Enter');
			await sidebar.getByRole('link', { name: /리포트|report/i }).waitFor();
			await page.screenshot({
				path: join(output, 'mobile-navigation-open-' + viewport.width + '.png'),
				animations: 'disabled'
			});
			await page.keyboard.press('Escape');
			await toggle.waitFor();
			if (!(await toggle.evaluate((element) => document.activeElement === element))) {
				throw new Error('Mobile navigation did not restore keyboard focus');
			}
		}
		if (scenario.accountFlow) {
			result.stateScreenshots = await captureAccountStates(page, scenario.accountFlow, output);
		}
		if (apiMode) {
			const persistenceSelectors = { home: '.dashboard-stats, .recent-row', templates: '.template-card', practice: '.practice-card, .practice-goal', 'report-list': '.topic', 'report-summary': '.report-v3 .hero' };
			const selector = persistenceSelectors[id];
			if (selector) {
				const settledText = async () => {
					await page.locator(selector).first().waitFor();
					await page.waitForLoadState('networkidle', { timeout: 3500 }).catch(() => null);
					return (await page.locator(selector).allTextContents()).map((value) => value.trim().replace(/\s+/g, ' '));
				};
				const before = await settledText();
				await page.reload({ waitUntil: 'domcontentloaded', timeout: 60_000 });
				await page.locator('.layout[aria-busy="false"]').waitFor({ timeout: 30_000 });
				const after = await settledText();
				if (JSON.stringify(before) !== JSON.stringify(after)) throw new Error('Persisted display differs after reload: ' + id);
				result.persistence = { elements: after.length, matched: true };
			}
			if (id === 'home') {
				const homeLevel = (await page.locator('.level-copy dd').innerText()).trim();
				const sidebarLevel = (await page.locator('.navigation .account-copy small').innerText()).trim();
				if (!homeLevel || homeLevel !== sidebarLevel) throw new Error('Home and sidebar show different levels');
				result.level = { home: homeLevel, sidebar: sidebarLevel };
			}
		}
		if (motionMode) result.motion = await measureMotion(page, id, mode.endsWith('normal'));
		await page.waitForLoadState('networkidle', { timeout: 3500 }).catch(() => null);
		if (referenceBoard && path.startsWith('/waitvr')) {
			result.visual = await measureVrReport(page);
		}
		if (metricsOnly) {
			result.vitals = await page.evaluate(() => {
				const { lcpMs, cls } = window.__rehearMetrics;
				return { lcpMs: lcpMs === null ? null : Math.round(lcpMs), cls };
			});
		}
		result.layout = await page.evaluate(() => ({
			headings: Array.from(document.querySelectorAll('h1, h2'), (heading) => heading.textContent.trim()).slice(0, 14),
			overflow: document.documentElement.scrollWidth > window.innerWidth,
			overflowElements: Array.from(document.querySelectorAll('main *'))
				.filter((element) => element.getBoundingClientRect().right > window.innerWidth + 1)
				.slice(0, 8)
				.map((element) => element.tagName + '.' + Array.from(element.classList).slice(0, 3).join('.')),
			brokenImages: Array.from(document.images)
				.filter((image) => image.complete && image.naturalWidth === 0 && image.currentSrc)
				.map((image) => new URL(image.currentSrc).pathname),
			mainLandmarks: document.querySelectorAll('main, [role=main]').length,
			background: getComputedStyle(document.body).backgroundColor
		}));
		if (resizeMode) result.resizeChecks = await measureResizeTransitions(page, output, id, viewport);
		if (responsiveMode && !resizeMode && (viewport.height <= 800 || zoomMode)) result.reflowControls = await verifyReachableControls(page);
		if (!responsiveMode && !metricsOnly) {
			result.apiGaps = [];
			for (const element of await page.locator('[data-api-gap]:visible').all()) {
				const gap = await element.getAttribute('data-api-gap');
				if (!gap || !/^[a-z0-9-]+$/.test(gap) || result.apiGaps.some((item) => item.gap === gap)) continue;
				const screenshot = 'api-gaps/' + id + '-' + gap + '.png';
				await element.screenshot({ path: join(output, screenshot), animations: 'disabled', timeout: 6500 });
				result.apiGaps.push({ gap, screenshot, summary: (await element.innerText()).trim().slice(0, 180) });
			}
		}
	} catch (error) {
		result.error = error.message.split('\n')[0];
		if (reportEvidence) result.errorDetails = error.message;
	} finally {
		try {
			if (!metricsOnly) {
				if (reportEvidence) {
					await page.evaluate(() => scrollTo({ top: 0, left: 0, behavior: 'instant' }));
					await page.mouse.move(0, 0);
					result.visual = await measureReportEvidence(page);
					const viewportFile = id + '-viewport.png';
					await page.screenshot({ path: join(output, viewportFile), animations: 'disabled', timeout: 9000 });
					result.viewportScreenshot = viewportFile;
					const referenceHeight = reportReference.boardIndex.find((board) => board.scenario === id)?.canvas?.height ?? viewport.height;
					const sharedOffset = Math.floor(Math.min(viewport.height, referenceHeight - viewport.height, result.visual.documentHeight - viewport.height));
					if (sharedOffset > 0) {
						const scrollY = await page.evaluate((top) => {
							scrollTo({ top, left: 0, behavior: 'instant' });
							return window.scrollY;
						}, sharedOffset);
						const scrolledFile = id + '-scroll.png';
						await page.screenshot({ path: join(output, scrolledFile), animations: 'disabled', timeout: 9000 });
						result.scrolledViewport = { path: scrolledFile, scrollY };
						await page.evaluate(() => scrollTo({ top: 0, left: 0, behavior: 'instant' }));
					}
				}
				await page.screenshot({ path: join(output, file), animations: 'disabled', fullPage: !responsiveMode, timeout: 9000 });
				result.screenshot = file;
				if (responsiveMode && !resizeMode && process.env.REHEAR_AUDIT_FULL_PAGE === '1' && viewport.width <= 390) {
					const fullFile = file.replace(/\.png$/, '-full.png');
					await page.screenshot({ path: join(output, fullFile), animations: 'disabled', fullPage: true, timeout: 12_000 });
					result.fullScreenshot = fullFile;
				}
			}
		} catch (error) {
			result.error ??= error.message.split('\n')[0];
		}
		result.url = new URL(page.url()).pathname;
		result.network = Object.fromEntries(network);
		await page.close();
	}
	return result;
}

async function measureMotion(page, id, normal) {
	const selectors = {
		home: [{ selector: '.trend-line', name: 'draw-trend', property: 'stroke-dashoffset' }],
		'guest-home': [{ selector: '.trend-line', name: 'draw-trend', property: 'stroke-dashoffset' }, { selector: '.animated-progress .fill', name: 'fill-progress', property: 'transform' }],
		practice: [{ selector: '.animated-progress .fill', name: 'fill-progress', property: 'transform' }],
		'report-summary': [{ selector: '.radar .user-polygon', name: 'plot-score', property: 'transform' }, { selector: '.line-chart .line', name: 'reveal-line', property: 'stroke-dashoffset' }, { selector: '.score-ring .value', name: 'fill-ring', property: 'stroke-dashoffset' }],
		'report-timeline': [{ selector: '.line-chart .line', name: 'reveal-line', property: 'stroke-dashoffset' }],
		'report-details': [{ selector: '.progress i', name: 'detail-score', property: 'transform' }],
		'report-qa': [{ selector: '.score-ring .value', name: 'fill-ring', property: 'stroke-dashoffset' }],
		'vr-7811': [{ selector: '.spinner', name: 'spin', property: 'transform', infinite: true }],
		'vr-7813': [{ selector: '.spinner', name: 'spin', property: 'transform', infinite: true }]
	};
	const expected = selectors[id] ?? [];
	for (const item of expected) await page.locator(item.selector).first().waitFor({ state: 'attached' });
	await page.emulateMedia({ reducedMotion: 'reduce' });
	await page.evaluate(() => document.documentElement.offsetHeight);
	if (normal) {
		await page.emulateMedia({ reducedMotion: 'no-preference' });
		await page.evaluate(() => document.documentElement.offsetHeight);
	}
	return page.evaluate(({ expected, normal, id }) => {
		const failures = [];
		const checks = expected.map((item) => {
			const nodes = [...document.querySelectorAll(item.selector)];
			const element = nodes[0];
			const computed = getComputedStyle(element);
			const animationName = computed.animationName;
			const animationDuration = computed.animationDuration;
			const transitionDuration = computed.transitionDuration;
			const animation = element.getAnimations().find((entry) => entry.animationName?.includes(item.name));
			let start = null, end = null;
			if (normal && animation) {
				const duration = Number(animation.effect.getComputedTiming().duration);
				animation.pause();
				animation.currentTime = 0;
				start = getComputedStyle(element).getPropertyValue(item.property);
				animation.currentTime = item.infinite ? duration / 2 : duration;
				end = getComputedStyle(element).getPropertyValue(item.property);
				animation.play();
			}
			const passed = normal ? animationName.includes(item.name) && Boolean(animation) && start !== end : animationName === 'none' && transitionDuration.split(',').every((duration) => parseFloat(duration) === 0);
			if (!passed) failures.push(item.selector + ' motion did not match the preference');
			return { selector: item.selector, count: nodes.length, animationName, animationDuration, transitionDuration, start, end, passed };
		});
		const ratios = [...document.querySelectorAll('.animated-progress')].map((element) => {
			const progress = element.querySelector('progress');
			const fill = element.querySelector('.fill');
			const actual = progress.value / progress.max * 100;
			const visual = parseFloat(fill.style.width);
			if (Math.abs(actual - visual) > 0.01) failures.push('Progress fill differs from accessible native value');
			return { label: progress.getAttribute('aria-label'), value: progress.value, max: progress.max, visual, actual };
		});
		const rings = [...document.querySelectorAll('.score-ring .value')].map((element) => {
			const value = Number(element.closest('.score-ring').querySelector('.score-value strong').textContent);
			const offset = Number(element.style.getPropertyValue('--offset'));
			const pathLength = Number(element.getAttribute('pathLength'));
			if (pathLength !== 100 || offset !== 100 - Math.min(100, Math.max(0, value))) failures.push('Score ring ratio differs from the measured score');
			return { value, offset, pathLength };
		});
		const terminal = ['vr-7810', 'vr-7814', 'vr-7815'].includes(id);
		if (terminal && document.querySelector('.spinner')) failures.push('Spinner shown outside an active processing state');
		return { preference: normal ? 'no-preference' : 'reduce', checks, ratios, rings, spinnerPresent: Boolean(document.querySelector('.spinner')), failures };
	}, { expected, normal, id });
}

async function verifyReachableControls(page) {
	return page.evaluate(() => {
		const visible = (element) => {
			const rect = element.getBoundingClientRect();
			return rect.width >= 4 && rect.height >= 4 && getComputedStyle(element).visibility !== 'hidden' && !element.closest('[inert]');
		};
		const dialogs = Array.from(document.querySelectorAll('dialog[open], [role="dialog"]')).filter(visible);
		const scope = dialogs.at(-1) ?? document.querySelector('main');
		if (!scope) return [];
		const controls = Array.from(scope.querySelectorAll('button:not(:disabled), a[href], input:not(:disabled), select:not(:disabled), textarea:not(:disabled), [tabindex="0"]')).filter(visible);
		if (!controls.length) return [];
		const samples = [...new Set([controls[0], controls[Math.floor(controls.length / 2)], controls.at(-1)])];
		const previous = document.activeElement;
		const scrollState = Array.from(document.querySelectorAll('*')).filter((element) => element.scrollLeft || element.scrollTop).map((element) => ({ element, x: element.scrollLeft, y: element.scrollTop }));
		const windowPosition = [window.scrollX, window.scrollY];
		const checks = samples.map((element) => {
			element.scrollIntoView({ block: 'center', inline: 'nearest', behavior: 'instant' });
			element.focus({ preventScroll: true });
			const rect = element.getBoundingClientRect();
			const x = Math.max(0, Math.min(innerWidth - 1, rect.left + rect.width / 2));
			const y = Math.max(0, Math.min(innerHeight - 1, rect.top + rect.height / 2));
			const target = document.elementFromPoint(x, y);
			return { text: element.textContent.trim().replace(/\s+/g, ' ').slice(0, 60) || element.getAttribute('aria-label') || element.getAttribute('placeholder') || element.tagName, focused: document.activeElement === element, reachable: document.activeElement === element && Boolean(target && (target === element || element.contains(target))), target: target?.tagName };
		});
		if (previous instanceof HTMLElement) previous.focus({ preventScroll: true });
		for (const element of document.querySelectorAll('*')) if (element.scrollLeft || element.scrollTop) element.scrollTo({ left: 0, top: 0, behavior: 'instant' });
		for (const { element, x, y } of scrollState) element.scrollTo({ left: x, top: y, behavior: 'instant' });
		window.scrollTo({ left: windowPosition[0], top: windowPosition[1], behavior: 'instant' });
		return checks;
	});
}

async function measureResizeTransitions(page, output, id, originalViewport) {
	const breakpoints = [360, 370, 380, 420, 430, 480, 510, 520, 540, 550, 560, 580, 600, 620, 640, 641, 650, 700, 720, 750, 760, 768, 780, 800, 850, 860, 900, 901, 950, 980, 981, 1000, 1024, 1050, 1080, 1100, 1101, 1120, 1150, 1180, 1181, 1200, 1280, 1300, 1380, 1400, 1450, 1451, 1500, 1510, 1550, 1600];
	const widths = [...new Set([2560, 1920, 1440, 1366, 390, 320, ...breakpoints.flatMap((point) => [point - 1, point, point + 1])])].sort((a, b) => b - a);
	const checks = [];
	let failureCaptured = false;
	for (const width of [...widths, ...widths.slice(0, -1).reverse()]) {
		await page.setViewportSize({ width, height: 900 });
		const check = await page.evaluate(async () => {
			await new Promise((resolve) => setTimeout(resolve, 0));
			const root = document.documentElement;
			const main = document.querySelector('main');
			const clippedControls = Array.from(document.querySelectorAll('main button, main a, main label, main input, main select'))
				.filter((element) => {
					const rect = element.getBoundingClientRect();
					return rect.width > 0 && rect.left >= -1 && rect.right <= innerWidth + 1 && element.clientWidth > 0 && element.scrollWidth > element.clientWidth + 1;
				})
				.slice(0, 8)
				.map((element) => ({ tag: element.tagName, text: element.textContent.trim().replace(/\s+/g, ' ').slice(0, 60), clientWidth: element.clientWidth, scrollWidth: element.scrollWidth }));
			return { width: innerWidth, height: innerHeight, scrollWidth: root.scrollWidth, mainWidth: main?.getBoundingClientRect().width, overflow: root.scrollWidth > innerWidth, clippedControls };
		});
		checks.push(check);
		if (check.overflow && !failureCaptured) {
			await page.screenshot({ path: join(output, id + '-resize-overflow-' + width + '.png'), animations: 'disabled' });
			failureCaptured = true;
		}
	}
	await page.setViewportSize({ width: originalViewport.width, height: originalViewport.height });
	return checks;
}

async function measureReportEvidence(page) {
	return page.evaluate(() => {
		const selectors = {
			sidebar: '.navigation',
			shell: '.odi-workspace > header, .report-v3',
			title: 'main h1',
			subtitle: '.odi-workspace > header p, .hero-copy > p',
			stats: '.stat',
			statNumbers: '.stat > strong, .stat > strong > span, .stat > strong small',
			tabs: '.report-tabs',
			activeTab: '.report-tabs .active',
			toolbar: '.toolbar',
			rows: '.template-card, .table-scroll tbody tr',
			topics: '.topic-carousel, .topics .topic, .active-topic',
			modal: 'dialog[open], dialog[open] h2, dialog[open] .details, dialog[open] .modal-actions',
			reportHero: '.report-v3 .hero, .report-v3 .hero-score, .report-v3 .hero-score strong',
			reportHeroContent: '.report-v3 .hero-copy > p, .report-v3 .hero h1, .report-v3 .meta-row > span, .report-v3 .file-row, .report-v3 .hero-score em, .report-v3 .hero-score p',
			reportTabButtons: '.report-v3 .report-tabs button',
			panel: '.v3-tab-panel, .tab-heading, .score-layout, .metric-cards',
			timeline: '.timeline-summary, .timeline-chart',
			details: '.analysis-columns, .analysis-columns section > h3, .metric-row, .metric-name, .metric-score, .metric-row .badge, .metric-detail, .metric-detail > div, .metric-detail > div > strong, .metric-detail > div > p, .metric-evidence .summary-text',
			qa: '.qa-summary, .qa-workspace, .qa-question-tabs',
			qaDetails: '.qa-summary-copy, .qa-summary-metrics, .qa-summary-metrics > div, .qa-question-tabs > button, .qa-question-group, .qa-question-group > header, .question-intent, .qa-answer-group, .answer-title, .qa-detail-card [data-api-gap="report-qa-audio"], .answer-content, .qa-feedback-group, .qa-feedback-grid, .qa-feedback-grid > div, .question-scores, .question-scores > div, .question-scores .primary-action, .qa-main > .qa-detail-card, .qa-closed-question, .qa-workspace > aside, .suggested-answer, .qa-chat-composer',
			training: '.training-card',
			practice: '.practice-overview, .practice-recommendations, .my-progress, .exercise-section, .practice-goal'
		};
		const styles = ['fontFamily', 'fontSize', 'fontWeight', 'lineHeight', 'letterSpacing', 'color', 'backgroundColor', 'backgroundImage', 'borderRadius', 'padding', 'gap'];
		const elements = Object.fromEntries(Object.entries(selectors).map(([key, selector]) => [
			key, [...document.querySelectorAll(selector)].filter((element) => element.getClientRects().length).map((element) => {
				const { x, y, width, height } = element.getBoundingClientRect();
				const computed = getComputedStyle(element);
				const range = document.createRange();
				range.selectNodeContents(element);
				const renderedLines = Array.from(range.getClientRects(), (rect) => [rect.x + scrollX, rect.y + scrollY, rect.width, rect.height]);
				return { bounds: [x + scrollX, y + scrollY, width, height], renderedLines, text: element.textContent.trim().replace(/\s+/g, ' ').slice(0, 150), style: Object.fromEntries(styles.map((name) => [name, computed[name]])) };
			})
		]));
		return {
			viewport: { width: innerWidth, height: innerHeight, dpr: devicePixelRatio, scrollX, scrollY },
			documentHeight: document.documentElement.scrollHeight,
			fonts: [...document.fonts].map(({ family, status }) => ({ family, status })),
			elements
		};
	});
}

async function measureVrReport(page) {
	return page.evaluate(() => {
		const properties = [
			'fontFamily', 'fontSize', 'fontWeight', 'lineHeight', 'letterSpacing', 'color',
			'backgroundColor', 'borderRadius', 'boxShadow', 'objectFit', 'objectPosition'
		];
		const selectors = {
			sidebar: '.navigation', logo: '.logo', slogan: '.slogan', newSession: '.new-session button',
			menu: '.menu', navItems: '.menu a', navLabels: '.menu a span', navIcons: '.menu a img',
			newSessionLabel: '.new-session .text-button', account: '.my-page', avatar: '.profile-icon',
			accountName: '.account-copy strong', accountPlan: '.account-copy small',
			titleGroup: '.ready-title-group', title: '.ready-title-group h1', subtitle: '.pin-help',
			card: '.session-result', image: '.session-image', spinner: '.image-overlay .spinner',
			tag: '.session-tag', badge: '.session-badge', purpose: '.session-tag > span:not(.session-badge)', cardTitle: '.session-info h2',
			facts: '.session-facts > div', factLabels: '.session-facts > div > span',
			factValues: '.session-facts strong', actions: '.ready-actions',
			button: '.ready-actions .button', buttonLabel: '.ready-actions .text-button-start',
			help: '.action-help', helpLink: '.help-link', pin: '.pin-code',
			dialog: 'dialog[open]', dialogImage: '.dialog-status', dialogTitle: 'dialog h2',
			dialogLabel: '.dialog-label', dialogMessage: '#vr-help-message', dialogActions: '.dialog-actions',
			dialogButtons: '.dialog-actions .button', dialogButtonLabels: '.dialog-actions .text-button'
		};
		const elements = Object.fromEntries(Object.entries(selectors).map(([name, selector]) => [
			name, Array.from(document.querySelectorAll(selector)).filter((element) => element.getClientRects().length).map((element) => {
				const { x, y, width, height } = element.getBoundingClientRect();
				const style = getComputedStyle(element);
				const textRange = document.createRange();
				textRange.selectNodeContents(element);
				const textRect = textRange.getBoundingClientRect();
				return {
					x, y, width, height, text: element.textContent.trim().replace(/\s+/g, ' '),
					textBounds: { x: textRect.x, y: textRect.y, width: textRect.width, height: textRect.height },
					image: element instanceof HTMLImageElement ? {
						source: new URL(element.currentSrc || element.src).pathname,
						width: element.naturalWidth, height: element.naturalHeight
					} : undefined,
					disabled: element.matches(':disabled'),
					style: Object.fromEntries(properties.map((property) => [property, style[property]]))
				};
			})
		]));
		return {
			viewport: { width: innerWidth, height: innerHeight, dpr: devicePixelRatio },
			language: document.documentElement.lang,
			fonts: Array.from(document.fonts, (font) => ({ family: font.family, status: font.status })),
			elements
		};
	});
}

async function captureAccountStates(page, flow, output) {
	const images = [];
	async function snapshot(state) {
		const screenshot = flow + '-' + state + '.png';
		await page.screenshot({ path: join(output, screenshot), animations: 'disabled' });
		images.push(screenshot);
	}
	async function agreeToRequiredTerms() {
		await page.getByRole('checkbox', { name: /서비스 이용약관 동의/ }).click();
		await page.getByRole('checkbox', { name: /개인정보 수집 및 이용 동의/ }).click();
	}

	if (flow === 'signup') {
		const name = page.getByPlaceholder('이름을 입력해주세요');
		const email = page.getByRole('textbox', { name: /이메일/ }).first();
		const password = page.locator('input[type=password]').nth(0);
		const confirmation = page.locator('input[type=password]').nth(1);
		await name.fill('검토 계정');
		await snapshot('name');
		await email.fill('account-review@rehear.test');
		await snapshot('email');
		await password.fill('short');
		await page.getByText('영문, 숫자, 특수문자 포함 8자리 이상 입력해주세요').waitFor();
		await snapshot('password-invalid');
		await password.fill('ReviewOnly!2026');
		await snapshot('password');
		await confirmation.fill('ReviewOnly!2025');
		await page.getByText('비밀번호가 일치하지 않습니다').waitFor();
		await snapshot('password-mismatch');
		await confirmation.fill('ReviewOnly!2026');
		await page.getByText('비밀번호가 일치합니다').waitFor();
		await snapshot('password-confirmed');
		await agreeToRequiredTerms();
		const next = page.getByRole('button', { name: '다음 단계' });
		await next.click();
		await page.getByRole('button', { name: '인증 완료' }).waitFor();
		await snapshot('email-verification');
		return images;
	}

	await page.getByPlaceholder('Re:hear에서 사용할 닉네임').fill('목표 검토');
	await agreeToRequiredTerms();
	await page.getByRole('button', { name: '다음 단계' }).click();
	await page.getByRole('heading', { name: '훈련 목표 설정하기' }).waitFor();
	await snapshot('goal');
	await page.getByRole('button', { name: /발표 연습/ }).click();
	await snapshot('training-type');
	await page.getByRole('button', { name: /전달 방식/ }).click();
	await snapshot('focus-area');
	await page.getByRole('button', { name: '주 3회' }).click();
	await snapshot('frequency');
	await page.getByRole('button', { name: '다음 단계' }).click();
	await page.getByRole('heading', { name: /계정 설정이 완료/ }).waitFor();
	await snapshot('complete');
	return images;
}
