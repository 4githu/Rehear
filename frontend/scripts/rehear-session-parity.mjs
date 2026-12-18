import { fork } from 'node:child_process';
import assert from 'node:assert/strict';
import { mkdir, mkdtemp, readFile, writeFile } from 'node:fs/promises';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { chromium } from 'playwright';

const root = join(import.meta.dirname, '../.svelte-kit/rehear-design-runs');
const manifest = await readFile(join(root, 'sleep/screen-map.md'), 'utf8');
const output = join(root, 'parity', process.env.REHEAR_CAPTURE_DIR ?? 'sessions-after');
const filter = new Set(process.argv.slice(2));
const researchTitle = 'AI 기반 단백질 구조 예측 정확도 향상을 위한 Transformer 모델 연구';
const scriptBoard = JSON.parse(await readFile(join(root, 'parity/fonts/boards/04db0ed5-33fe-53ed-b08d-d712b4865c04.json'), 'utf8'));
const uploadBoard = JSON.parse(await readFile(join(root, 'parity/fonts/boards/af83a723-8892-5611-9e2b-cb9f54495bd7.json'), 'utf8'));
const uploadScript = uploadBoard.textSummary.find(({ id }) => id === 'aef82a6d-9c55-5bbf-a753-73440b74d832')
	.paragraphs.map(({ runs }) => runs.map((run) => run.text).join('')).join('\n');
const sections = scriptBoard.textSummary.filter(({ x, y, width, hidden }) => x >= 330 && x < 350 && y > 215 && width > 600 && !hidden)
	.sort((a, b) => a.y - b.y)
	.map((layer, index) => ({ slide: index + 1, text: layer.paragraphs.map(({ runs }) => runs.map((run) => run.text).join('')).join('\n') }));
const scriptText = sections.map(({ text }) => text).join('');
const boards = manifest.split('\n').flatMap((line) => {
	const match = line.match(/^\| (세션-\d{2}|날짜-01) \| .*?board-id=([a-f0-9-]+).*? \| `([^`]*)` \|/);
	if (!match) return [];
	const [, code, id, path] = match;
	if (path.startsWith('/waitvr') || (filter.size && !filter.has(code))) return [];
	return [{ code, id, path }];
});

const data = await mkdtemp(join(tmpdir(), 'rehear-session-parity-'));
await mkdir(output, { recursive: true });
const [webPort, apiPort] = await Promise.all([freePort('127.0.0.2'), freePort('127.0.0.1')]);
const baseURL = `http://127.0.0.2:${webPort}`;
const preview = fork(join(import.meta.dirname, 'rehear-design-preview.mjs'), {
	env: {
		...process.env, REHEAR_REVIEW_DATA_DIR: data, REHEAR_REVIEW_SNAPSHOT: '1',
		REHEAR_REVIEW_WEB_PORT: webPort, REHEAR_REVIEW_API_PORT: apiPort,
		REHEAR_REVIEW_BOARD: 'decdcd58-579e-58f7-851f-51a48fdebd47'
	},
	stdio: ['ignore', 'pipe', 'pipe', 'ipc']
});
const log = [];
for (const stream of [preview.stdout, preview.stderr]) stream.on('data', (chunk) => log.push(String(chunk)));

let browser;
const results = [];
try {
	const deadline = Date.now() + 120_000;
	while (true) {
		if (preview.exitCode !== null || Date.now() >= deadline) throw new Error('Preview did not start');
		const ready = await fetch(baseURL + '/__review', { signal: AbortSignal.timeout(1500) }).catch(() => null);
		if (ready?.ok) break;
		await new Promise((resolve) => setTimeout(resolve, 350));
	}
	const credentials = JSON.parse(await readFile(join(data, 'credentials.json'), 'utf8'));
	browser = await chromium.launch({
		channel: 'chrome',
		args: ['--disable-gpu', '--no-proxy-server'],
		...(process.env.REHEAR_SHOW_SCROLLBARS === '1' ? { ignoreDefaultArgs: ['--hide-scrollbars'] } : {}),
		headless: true
	});
	const context = await browser.newContext({
		baseURL, viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1,
		reducedMotion: 'reduce', timezoneId: 'Asia/Seoul'
	});
	const login = await context.request.post('/auth/login', { data: { email: credentials.email, password: credentials.password } });
	if (!login.ok()) throw new Error('Review login failed with HTTP ' + login.status());
	const identity = await (await context.request.get('/auth/isjwt?key=mainauth')).json();
	const profile = await context.request.post('/odi/db/login', { data: { auth_id: String(identity.data.id) } });
	if (!profile.ok()) throw new Error('Review profile failed with HTTP ' + profile.status());
	const queue = [...boards];
	await Promise.all(Array.from({ length: 3 }, async () => {
		while (queue.length) results.push(await capture(context, queue.shift()));
	}));
	const oldResults = filter.size
		? JSON.parse(await readFile(join(output, 'results.json'), 'utf8').catch(() => '[]'))
		: [];
	const merged = new Map([...oldResults, ...results].map((entry) => [entry.id, entry]));
	const manifest = [...merged.values()].sort((a, b) => a.code.localeCompare(b.code));
	await writeFile(join(output, 'results.json'), JSON.stringify(manifest, null, 2) + '\n');
	if (process.env.REHEAR_VALIDATE_LEGACY_INTERVIEW === '1') await verifyLegacyInterview(context);
	console.log(JSON.stringify({ captures: results.length, failures: results.filter((r) => r.error || r.pageErrors.length) }));
	if (!results.length || results.some((r) => r.error || r.pageErrors.length)) process.exitCode = 1;
} finally {
	await browser?.close();
	if (preview.connected) preview.disconnect();
	await writeFile(join(output, 'preview.log'), log.join(''));
}

async function verifyLegacyInterview(context) {
	const page = await context.newPage();
	const errors = [];
	const evidence = { pageErrors: errors, responsive: [] };
	page.on('pageerror', (error) => errors.push(error.message));
	const draft = () => page.evaluate(async () => (await import('/src/lib/odi/stores/template.ts')).template.get());
	const goto = async (path) => {
		const response = await page.goto(path, { waitUntil: 'domcontentloaded', timeout: 60_000 });
		assert.ok(response?.ok(), `${path} did not load`);
		await page.locator('.layout[aria-busy="false"]').waitFor({ timeout: 30_000 });
		await page.evaluate(() => document.fonts.ready);
	};
	const next = page.getByRole('button', { name: '다음 단계' });
	const scenario = page.getByRole('button', { name: '일대다', exact: true });
	const count = page.getByRole('combobox', { name: '면접관 수' });
	const order = page.getByRole('combobox', { name: '답변 순서' });
	const language = page.getByRole('combobox', { name: '사용 언어' });
	const slider = page.getByRole('slider', { name: '면접 시간' });
	const legacy = page.locator('.legacy-value-hint');
	try {
		await goto('/session/interview');
		await legacy.filter({ hasText: '직무 면접' }).waitFor();
		assert.equal(await language.inputValue(), 'ko');
		assert.equal(await order.inputValue(), 'sequential');
		assert.equal(await count.inputValue(), '2');
		assert.equal(await slider.inputValue(), '15');
		assert.equal(await slider.getAttribute('step'), '5');
		assert.equal(await count.isDisabled(), true);
		assert.equal(await order.isDisabled(), true);
		assert.equal(await next.isDisabled(), true);
		evidence.legacyBasic = { language: await language.inputValue(), answerOrder: await order.inputValue(), duration: await slider.inputValue(), countDisabled: await count.isDisabled(), answerOrderDisabled: await order.isDisabled(), nextDisabled: await next.isDisabled(), hint: await legacy.textContent() };
		await page.screenshot({ path: join(output, 'legacy-basic.png'), animations: 'disabled' });
		await page.getByRole('textbox', { name: '상세 직무' }).fill('검토용 직무 설명');
		assert.equal((await draft()).environment.interview_context, '직무 면접');
		assert.equal(await next.isDisabled(), true);
		await slider.focus();
		await slider.press('ArrowRight');
		assert.equal(await slider.inputValue(), '20');
		await slider.press('ArrowLeft');
		assert.equal(await slider.inputValue(), '15');
		await scenario.click();
		assert.equal(await count.isEnabled(), true);
		assert.equal(await order.isEnabled(), true);
		assert.equal(await next.isEnabled(), true);
		await next.click();
		await page.waitForURL('**/session/interview/upload');
		const actualEnvironment = (await draft()).environment;
		assert.equal(actualEnvironment.language, 'ko');
		assert.equal(actualEnvironment.answer_order, 'sequential');
		assert.equal(actualEnvironment.interview_context, 'one-to-many');
		assert.equal(actualEnvironment.duration_minutes, 15);
		evidence.resolvedBasic = actualEnvironment;

		await goto('/session/interview/AIsetup');
		await legacy.filter({ hasText: '경험 중심' }).waitFor();
		const practical = page.getByRole('button', { name: /실무자\(Practical\)/ });
		assert.equal(await practical.getAttribute('aria-pressed'), 'true');
		assert.equal(await next.isDisabled(), true);
		assert.equal((await draft()).audience.interview_style, '경험 중심');
		evidence.legacyAI = { personaPressed: await practical.getAttribute('aria-pressed'), nextDisabled: await next.isDisabled(), hint: await legacy.textContent() };
		await page.screenshot({ path: join(output, 'legacy-ai.png'), animations: 'disabled' });
		await page.getByRole('button', { name: /일반적\(Neutral\)/ }).click();
		assert.equal(await next.isEnabled(), true);
		await next.click();
		await page.waitForURL('**/session/interview/confirm');
		const audience = (await draft()).audience;
		assert.equal(audience.interviewer_persona, 'practical');
		assert.equal(audience.interview_style, 'neutral');
		evidence.resolvedAI = audience;

		for (const width of [320, 390]) {
			await page.setViewportSize({ width, height: 844 });
			for (const [id, path, value] of [['basic', '/session/interview', '직무 면접'], ['ai', '/session/interview/AIsetup', '경험 중심']]) {
				await goto(path);
				await legacy.filter({ hasText: value }).waitFor();
				const widthCheck = await legacy.evaluate((node) => {
					const bounds = node.getBoundingClientRect();
					return { rootWidth: document.documentElement.scrollWidth, hintWidth: bounds.width, hintLeft: bounds.left, hintRight: bounds.right };
				});
				assert.equal(widthCheck.rootWidth, width);
				assert.ok(widthCheck.hintLeft >= 0 && widthCheck.hintRight <= width);
				await page.screenshot({ path: join(output, `legacy-${id}-${width}.png`), fullPage: true, animations: 'disabled' });
				evidence.responsive.push({ id, width, ...widthCheck });
			}
		}
		assert.deepEqual(errors, []);
	} catch (error) {
		evidence.error = error.message;
		throw error;
	} finally {
		await writeFile(join(output, 'legacy-interview-validation.json'), JSON.stringify(evidence, null, 2) + '\n');
		await page.close();
	}
}

async function freePort(host) {
	const listener = createServer();
	await new Promise((resolve, reject) => listener.once('error', reject).listen(0, host, resolve));
	const { port } = listener.address();
	await new Promise((resolve, reject) => listener.close((error) => error ? reject(error) : resolve()));
	return String(port);
}

function customizeDraft(draft, code) {
	delete draft.id;
	if (draft.type === 'interview') {
		if (code === '세션-24') Object.assign(draft.audience, { interviewer_persona: 'hr', interview_style: 'friendly' });
		if (code === '세션-25') draft.files = {};
		if (code === '세션-26') {
			Object.assign(draft.environment, {
				company_name: '', department: '', position: '', job_detail: '', duration_minutes: 0,
				interviewer_count: 1, interview_context: '', answer_order: 'sequential', language: 'ko'
			});
		}
		if (code === '세션-23') {
			Object.assign(draft.environment, {
				company_name: '주식회사 Re:hear', department: 'Product Design 부서', position: 'UX Designer',
				duration_minutes: 30, interviewer_count: 3, interview_context: '일대다'
			});
			Object.assign(draft.audience, { interviewer_persona: '인사담당자 + 실무자', interview_style: '일반적' });
		}
		return;
	}
	const step = Number(code.split('-')[1]);
	if (code === '날짜-01' || code === '세션-20') {
		Object.assign(draft.environment, {
			title: code === '날짜-01' ? '시대의 커뮤니케이션 전략 발표' : researchTitle,
			purpose: '연구 및 공유', duration_minutes: 15, place: '세미나실'
		});
		return;
	}
	if (step >= 3 && step <= 10) {
		Object.assign(draft.environment, {
			title: step === 3 ? '' : researchTitle, purpose: step === 4 || step === 5 ? '정보 전달' : '연구 결과 공유',
			duration_minutes: step >= 8 ? 15 : 10, place: step >= 9 ? '세미나실' : '', question_count: step === 10 ? 3 : 0
		});
		draft.files = {};
	}
	if (step >= 11 && step <= 14) {
		const { slide, paper } = draft.files;
		draft.files = {
			slide: step >= 12 ? { ...slide, original_name: researchTitle + '.pdf', size_bytes: Math.round(158.7 * 1024 ** 2), page_count: null } : null,
			paper: step >= 13 ? { ...(paper ?? slide), original_name: step === 13 ? '대한생명공학회_논문원고.pdf' : 'text.pdf', size_bytes: 0 } : null,
			script_content: step === 14 ? uploadScript : null
		};
	}
	if (step >= 15 && step <= 19) {
		draft.audience = {
			audience_type: step >= 16 ? '심사위원 중심' : '', audience_count: step >= 17 ? 6 : 0,
			expertise_level: step >= 18 ? '높음' : '', interest_level: step === 19 ? '중간' : ''
		};
	}
	if (step === 22) {
		draft.files.script_sections = sections;
		draft.files.script_content = scriptText;
		draft.files.slide.page_count = sections.length;
	}
}

function scriptResult({ text, version }) {
	const classes = ['length', 'length', 'structure', 'terms', 'terms', 'rhythm', 'rhythm'];
	const suggestions = classes.map((category, index) => {
		const section = sections[index];
		const startInSection = index === 0 ? section.text.indexOf('오늘은') : 0;
		const original = section.text.slice(startInSection).match(/^[^.]+\./)?.[0] ?? section.text;
		const before = sections.slice(0, index).reduce((length, entry) => length + Array.from(entry.text).length, 0)
			+ Array.from(section.text.slice(0, startInSection)).length;
		const replacement = [
			'오늘은 더 안전하고 편안한 VR 경험을 위해 꼭 확인해야 할 \n세 가지를 말씀드리겠습니다.',
			'같은 VR 콘텐츠도 사용자와 이용 시간, 방식에 따라 다르게 느껴질 수 있습니다.'
		][index] ?? original.replace(/습니다\.$/, '어요.');
		return { id: String(index), category, start: before, end: before + Array.from(original).length, original, replacement };
	});
	return { source_text: text, source_hash: 'penpot-review', version, sections, suggestions,
		page_count: sections.length, mapping_available: true, estimated_seconds: 190 };
}

async function prepareHomeBackground(page) {
	await page.addInitScript(() => {
		const NativeDate = Date;
		const now = new NativeDate('2026-07-10T09:00:00+09:00').getTime();
		window.Date = class extends NativeDate {
			constructor(...args) { super(...(args.length ? args : [now])); }
			static now() { return now; }
		};
	});
	await page.route(/\/odi\/db\/(?:login|me)(?:\?.*)?$/, async (route) => {
		const response = await route.fetch();
		if (!response.ok()) return route.fulfill({ response });
		const json = await response.json();
		if (!json.user) return route.fulfill({ response });
		const config = json.user.config;
		json.user.config = {
			...config,
			profile: { ...config.profile, nickname: '김서현', level: '새싹 보이스', current_exp: 14, next_level_exp: 70 },
			dashboard: { ...config.dashboard, best_skill: '발표 구조', best_skill_score: 89, best_skill_percentile: 11 },
			today_insight: { title: '설득은 말하는 사람의 신뢰에서 시작된다.\n— Aristotle', description: '좋은 발표는 청중이 믿고 따라올 수 있는 흐름을 만드는 것입니다.' },
			current_goal: { title: '연속 5회 평균 점수 85점 달성', target_score: 85, current_score: 86, remaining_sessions: 4, practice_frequency: 5 }
		};
		return route.fulfill({ response, json });
	});
	await page.route(/\/odi\/db\/users\/[^/]+\/sessions\?limit=200&offset=0$/, async (route) => {
		const response = await route.fetch();
		if (!response.ok()) return route.fulfill({ response });
		const json = await response.json();
		const examples = [
			['랩 세미나 연구 발표', '2026-07-09T14:00:00+09:00', '세미나실', 6, 82, 2273],
			['연구실 중간 발표', '2026-06-26T18:00:00+09:00', '강의실', 6, 68, 1757],
			['대한생명공학회 예비 발표', '2026-06-23T14:00:00+09:00', '학회 발표장', 10, 63, 892]
		];
		const source = json.sessions[0];
		if (!source) return route.fulfill({ response });
		const summaries = examples.map(([title, date, place, audience, score, duration], index) => {
			const session = json.sessions[index] ?? source;
			return {
				...session, started_at: date, ended_at: date, created_at: date,
				template: { ...source.template, type: 'presentation',
					environment: { ...source.template.environment, title, place }, audience: { ...source.template.audience, audience_count: audience } },
				feedback: { ...source.feedback, score: { ...source.feedback?.score, overall_score: score },
					duration: { actual_seconds: duration, qa_seconds: 0 },
					...(index === 0 ? {
						recommended_trainings: [
							{ id: 'filler_words', title: '습관어 줄이기', description: '자주 사용하는 추임새와 불필요한 반복 표현을 줄여 메시지를 더 명확하게 전달해요.' },
							{ id: 'speech_rate', title: '적정 말하기 속도 유지', description: '말하기 속도를 안정적으로 유지하여 전달력을 높이도록 연습해요.' },
							{ id: 'qa_answer_structure', title: 'Q&A 답변 구조 강화', description: '두괄식으로 핵심을 먼저 말하고, 근거를 덧붙이는 답변 구조를 학습해요.' }
						]
					} : {}) }
			};
		});
		const pending = [5, 6, 7, 8].map((day) => {
			const date = `2026-07-0${day}T09:00:00+09:00`;
			return { ...source, session_id: 'session-visual-streak-' + day, started_at: date, ended_at: date, created_at: date, feedback: null };
		});
		return route.fulfill({ response, json: { ...json, sessions: [...summaries, ...pending] } });
	});
}

async function capture(context, { code, id, path }) {
	const page = await context.newPage();
	const pageErrors = [];
	const result = { code, id, path, pageErrors };
	page.setDefaultTimeout(15_000);
	page.on('pageerror', (error) => pageErrors.push(error.message));
	try {
		if (path === '/') await prepareHomeBackground(page);
		if (code === '세션-22') await page.route('**/odi/coaching/script/check', (route) => route.fulfill({ json: scriptResult(route.request().postDataJSON()) }));
		await page.route('**/odi/db/templates/review-*', async (route) => {
			const response = await route.fetch();
			if (!response.ok()) return route.fulfill({ response });
			const json = await response.json();
			customizeDraft(json.template.template, code);
			await route.fulfill({ response, json });
		});
		const response = await page.goto(path, { waitUntil: 'domcontentloaded', timeout: 60_000 });
		if (!response?.ok()) throw new Error('Document returned HTTP ' + response?.status());
		await page.locator('.layout[aria-busy="false"]').waitFor({ timeout: 30_000 });
		await page.evaluate(() => document.fonts.ready);
		if (path === '/') {
			await page.getByRole('heading', { name: '최근 세션' }).waitFor();
			await page.getByRole('button', { name: /^New Session$|^새 세션$/i }).first().click();
			await page.getByRole('dialog').first().waitFor();
			if (code === '세션-02') {
				await page.getByRole('button', { name: /^발표 연습/ }).click();
			}
			await page.mouse.move(0, 0);
		}
		if (code === '세션-04') await page.getByRole('textbox', { name: /^발표 제목/ }).focus();
		if (code === '세션-05') await page.getByRole('combobox', { name: '발표 목적' }).click();
		if (code === '세션-07') await page.getByRole('combobox', { name: '발표 시간' }).click();
		if (code === '세션-22') await page.locator('.suggestions').waitFor();
		await page.evaluate(async () => {
			await document.fonts.ready;
			await Promise.all(Array.from(document.images, (image) => image.decode().catch(() => null)));
			await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
		});
		if (path === '/') {
			const images = await page.locator('dialog .type-image').evaluateAll((elements) => elements.map((image) => ({ complete: image.complete, width: image.naturalWidth, height: image.naturalHeight })));
			if (images.length !== 2 || images.some((image) => !image.complete || !image.width || !image.height)) throw new Error('Session modal illustrations did not load');
			result.modalImages = images;
		}
		await page.screenshot({ path: join(output, id + '.png'), animations: 'disabled' });
		result.dom = await page.evaluate(() => ({
			title: document.querySelector('h1')?.textContent,
			dpr: devicePixelRatio,
			path: location.pathname,
			viewport: [innerWidth, innerHeight],
			measurements: [...document.querySelectorAll('.page-header, .page-header p, h1, h2, h3, .progress-stepper, .step-indicator .label, .step-indicator .circle, .surface-card, .page-actions, .actions, .confirm-card, .preview-image, .tip-content, .tip-content p, .start-area, .summary-item, .summary-icon, .summary-label, .summary-value, .segment-item, .segment-item .text-group span, .card-icon, .slider .track, .slider .thumb, .slider output, .slider-label, .slider .current-value, .top-grid, .text-input .label, .text-input input, .interview-section, .upload-section, .script-grid > .surface, .script-grid .categories button, .category-icon img, .suggestion-list article > div, .suggestion-list article p, .section-preview strong, .section-preview p, .session-type-card, .session-type-card .type-image, .session-type-card .text-group p, .arrow-icon, .modal-description, .load-button, .select, .select select, select:open option, .button, .button .text-button, .button .text-button-start, dialog')].map((element) => {
				const { x, y, width, height } = element.getBoundingClientRect();
				const { fontFamily, fontSize, color, lineHeight, fontWeight, letterSpacing, backgroundColor, borderColor } = getComputedStyle(element);
				const text = element instanceof HTMLInputElement ? element.value : element instanceof HTMLSelectElement ? element.selectedOptions[0]?.textContent : element.textContent?.trim();
				return { class: element.classList[0], x, y, width, height, text, fontFamily, fontSize, fontWeight, color, lineHeight, letterSpacing, backgroundColor, borderColor, pressed: element.getAttribute('aria-pressed'), disabled: element.matches(':disabled') };
			})
		}));
		if (result.dom.path !== path) throw new Error(`State navigated to ${result.dom.path}`);
		if (code === '세션-22') {
			result.scriptScroll = await page.locator('.section-preview').evaluate((element) => {
				const { clientHeight, scrollHeight, clientWidth, offsetWidth } = element;
				element.scrollTop = scrollHeight;
				const scrollTop = element.scrollTop;
				return { clientHeight, scrollHeight, clientWidth, offsetWidth, scrollTop };
			});
			if (result.scriptScroll.scrollTop <= 0) throw new Error('The script review content could not scroll');
		}
		if (code === '세션-10') {
			const slider = page.getByRole('slider', { name: '질의 응답 개수' });
			const prior = Number(await slider.inputValue());
			await slider.focus();
			await slider.press('Home');
			const zero = Number(await slider.inputValue());
			await slider.press('End');
			const five = Number(await slider.inputValue());
			result.questionInteraction = { prior, zero, five };
			if (prior !== 3 || zero !== 0 || five !== 5) throw new Error('Question slider did not support the full visible 0–5 range');
		}
		if (code === '세션-17') {
			const slider = page.getByRole('slider', { name: '청중 규모' });
			await slider.focus();
			const prior = Number(await slider.inputValue());
			await slider.press('ArrowRight');
			const next = Number(await slider.inputValue());
			const track = await page.locator('.audience-slider .track').boundingBox();
			if (!track) throw new Error('Audience slider track is missing');
			await page.mouse.click(track.x + track.width - 1, track.y);
			const max = Number(await slider.inputValue());
			result.sliderInteraction = { prior, arrowRight: next, rightEndpoint: max };
			if (prior !== 6 || next !== 7 || max !== 50) throw new Error('Audience slider pointer or keyboard did not follow its visible range');
		}
	} catch (error) {
		result.error = error.message.split('\n')[0];
	} finally {
		await page.close();
	}
	return result;
}
