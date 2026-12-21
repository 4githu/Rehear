import { after, before, test } from 'node:test';
import { mkdir, mkdtemp, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { expect as playwrightExpect } from '@playwright/test';
import { chromium } from 'playwright';

const expect = playwrightExpect.configure({ timeout: 12_000 });
const baseURL = process.env.REHEAR_TEST_URL;
const output = process.env.REHEAR_RESPONSIVE_STATES_OUTPUT;
const userId = 'responsive-state-user';
const longText = '발표 과정에서 확인한 구체적인 비교 조건과 근거를 설명합니다. '.repeat(10);
const views = [[1920, 1080], [1440, 766], [1280, 720], [768, 1024], [390, 844]];
const widths = new Set((process.env.REHEAR_STATE_WIDTHS ?? '').split(',').map(Number).filter(Boolean));
const groups = new Set((process.env.REHEAR_STATE_GROUPS ?? '').split(',').filter(Boolean));
const captures = [];
let browser;

before(async () => {
	// A continuous tone gives the real AudioWorklet stable, non-silent input at every viewport.
	const sampleRate = 16000;
	const samples = sampleRate * 10;
	const wav = Buffer.alloc(44 + samples * 2);
	wav.write('RIFF', 0);
	wav.writeUInt32LE(wav.length - 8, 4);
	wav.write('WAVEfmt ', 8);
	wav.writeUInt32LE(16, 16);
	wav.writeUInt16LE(1, 20);
	wav.writeUInt16LE(1, 22);
	wav.writeUInt32LE(sampleRate, 24);
	wav.writeUInt32LE(sampleRate * 2, 28);
	wav.writeUInt16LE(2, 32);
	wav.writeUInt16LE(16, 34);
	wav.write('data', 36);
	wav.writeUInt32LE(samples * 2, 40);
	for (let index = 0; index < samples; index++) wav.writeInt16LE(Math.round(8192 * Math.sin(2 * Math.PI * 220 * index / sampleRate)), 44 + index * 2);
	const audio = join(await mkdtemp(join(tmpdir(), 'rehear-fake-audio-')), 'fixture.wav');
	await writeFile(audio, wav);
	browser = await chromium.launch({ channel: 'chrome', headless: true, args: ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream', '--use-file-for-fake-audio-capture=' + audio] });
	if (output) await mkdir(output, { recursive: true });
});
after(async () => {
	await browser?.close();
	if (output) await writeFile(join(output, 'measurements.json'), JSON.stringify(captures, null, 2));
});

async function open(t, [width, height]) {
	const context = await browser.newContext({ baseURL, viewport: { width, height }, deviceScaleFactor: width === 1440 ? 2 : 1, locale: 'ko-KR', reducedMotion: 'reduce' });
	await context.grantPermissions(['microphone']);
	await context.addInitScript(() => {
		const Worklet = window.AudioWorkletNode;
		if (!Worklet) return;
		window.AudioWorkletNode = class extends Worklet {
			constructor(audioContext, name, options) {
				super(audioContext, name, options);
				if (name !== 'odi-audio-capture') return;
				const probe = { samples: 0, sampleRate: audioContext.sampleRate };
				window.__rehearRecordedPcm = probe;
				this.port.addEventListener('message', event => { probe.samples += event.data.length; });
				this.port.start();
			}
		};
	});
	const page = await context.newPage();
	const errors = [];
	page.on('pageerror', error => errors.push(error.message));
	t.after(async () => {
		try { expect(errors).toEqual([]); }
		finally { await context.close(); }
	});
	const user = { user_id: userId, config: {}, recent_template: null };
	await page.route('**/auth/isjwt?key=mainauth', route => route.fulfill({ json: { sub: userId, data: { id: userId, email: 'responsive@example.invalid' }, exp: Date.now() / 1000 + 300 } }));
	await page.route('**/odi/db/login', route => route.fulfill({ json: { user } }));
	await page.route('**/odi/db/users/*/sessions?**', route => route.fulfill({ json: { sessions: [] } }));
	return { page, user };
}

async function record(page, state) {
	await page.evaluate(() => document.fonts.ready);
	await page.evaluate(() => scrollTo({ top: 0, left: 0, behavior: 'instant' }));
	const geometry = await page.evaluate(() => {
		const documentSize = [document.documentElement.clientWidth, document.documentElement.scrollWidth, document.documentElement.scrollHeight];
		const rings = [...document.querySelectorAll('.score-ring.qa')].filter(ring => ring.getClientRects().length).map(ring => {
			const outer = ring.getBoundingClientRect();
			const value = ring.querySelector('.score-value');
			const excess = Math.max(0, ...[...value.children].map(element => {
				const rect = element.getBoundingClientRect();
				return Math.max(outer.left - rect.left, rect.right - outer.right);
			}));
			return { score: value.innerText, excess };
		});
		return { viewport: [innerWidth, innerHeight, devicePixelRatio], document: documentSize, rings };
	});
	const name = geometry.viewport.slice(0, 2).join('x') + '-' + state;
	if (output) {
		await page.screenshot({ path: join(output, name + '.png'), animations: 'disabled', scale: 'css' });
		if (geometry.document[2] > geometry.viewport[1]) await page.screenshot({ path: join(output, name + '-full.png'), animations: 'disabled', scale: 'css', fullPage: true });
	}
	captures.push({ state, ...geometry });
	expect(geometry.document[1], state).toBeLessThanOrEqual(geometry.document[0] + 1);
	for (const ring of geometry.rings) expect(ring.excess, state + ' score ' + ring.score).toBeLessThanOrEqual(1);
}

function suite(group, description, execute) {
	if (groups.size && !groups.has(group)) return;
	for (const view of views.filter(([width]) => !widths.size || widths.has(width))) {
		test(description + ' at ' + view.join('x'), async t => execute(await open(t, view)));
	}
}

const template = (title, type = 'presentation') => ({
	type,
	id: type + '-template',
	environment: { title, duration_minutes: 15, question_count: 2, interviewer_count: 3, place: '세미나실' },
	audience: { audience_count: 6, interviewer_persona: '실무 면접관' },
	files: { slide: null, paper: null, script_content: '' }
});
const reports = Array.from({ length: 9 }, (_, index) => ({
	session_id: 'state-report-' + index, template_id: 'state-template-' + index, user_id: userId,
	state: 'completed', created_at: new Date(Date.UTC(2026, 11, index + 1)).toISOString(),
	template: template(index === 0 ? longText : '세션 ' + index, index % 2 ? 'interview' : 'presentation'),
	feedback: { score: { overall_score: 50 + index * 5 }, duration: { actual_seconds: 240, qa_seconds: 60 }, ai_insight: { description: longText } }
}));

suite('home', 'dashboard empty, loading, failure and populated activity', async ({ page }) => {
	let release;
	let state = 'loading';
	await page.route('**/odi/db/me/dashboard-activity', async route => {
		if (state === 'loading') await new Promise(resolve => { release = resolve; });
		if (state === 'failed') return route.fulfill({ status: 503, json: { detail: 'fixture failure' } });
		const empty = state === 'empty';
		return route.fulfill({ json: {
			schedule: empty ? [] : [{ pin_code: '1234', title: longText, state: 'waiting', expires_at: '2026-12-19T13:00:00Z' }],
			notifications: empty ? [] : [{ id: 'state', status: 'failed', title: longText, created_at: '2026-12-19T10:00:00Z' }]
		} });
	});
	await page.goto('/');
	await page.getByRole('button', { name: '나의 일정' }).click();
	await expect(page.getByText('불러오는 중…', { exact: true })).toBeVisible();
	await record(page, 'home-activity-loading');
	state = 'failed';
	release();
	await expect(page.getByText('정보를 불러오지 못했어요.')).toBeVisible();
	await record(page, 'home-activity-error');
	state = 'empty';
	await page.getByRole('button', { name: '다시 시도' }).click();
	await expect(page.getByText('준비된 VR 세션이 없어요.')).toBeVisible();
	await record(page, 'home-activity-empty');
	await page.getByRole('button', { name: '닫기', exact: true }).click();
	state = 'populated';
	await page.getByRole('button', { name: '알림', exact: true }).click();
	await expect(page.getByTestId('dashboard-notifications')).toContainText(longText.trim());
	await record(page, 'home-notification-long');
});

suite('favorites', 'favorite filters, save and remove a long-title template', async ({ page, user }) => {
	const items = [{ template_id: 'long', template: template(longText), use_count: 2, version: 1, updated_at: '2026-12-19T12:00:00Z' }, { template_id: 'interview', template: template('면접 예시', 'interview'), use_count: 1, version: 1, updated_at: '2026-12-18T12:00:00Z' }];
	await page.route('**/odi/db/users/*/templates', route => route.fulfill({ json: { templates: items } }));
	await page.route('**/odi/db/users/*/config', route => {
		user.config = route.request().postDataJSON().config;
		return route.fulfill({ json: { user } });
	});
	await page.goto('/favorites');
	await expect(page).toHaveURL(/\/templates$/);
	await expect(page.locator('.template-card')).toHaveCount(2);
	await record(page, 'favorites-long');
	const first = page.locator('.template-card').first();
	await first.getByRole('button', { name: /즐겨찾기 추가/ }).click();
	await expect(first.getByRole('button', { name: /즐겨찾기 해제/ })).toHaveAttribute('aria-pressed', 'true');
	await page.getByRole('combobox', { name: '정렬' }).selectOption('favorites-recent');
	await expect(page.locator('.template-card')).toHaveCount(1);
	await record(page, 'favorites-selected');
	await first.getByRole('button', { name: /즐겨찾기 해제/ }).click();
	await expect(page.getByText('즐겨찾는 주제가 없어요')).toBeVisible();
	await record(page, 'favorites-empty');
	await page.getByRole('combobox', { name: '정렬' }).selectOption('recent');
	await page.getByRole('button', { name: '면접', exact: true }).click();
	await expect(page.locator('.template-card')).toHaveCount(1);
	await page.getByRole('searchbox').fill('없는 템플릿');
	await expect(page.getByText('표시할 주제가 없어요')).toBeVisible();
	await record(page, 'favorites-search-empty');
});

suite('report-list', 'report loading, retry, empty, filtering and paging', async ({ page }) => {
	let mode = 'loading';
	let release;
	await page.route('**/odi/db/users/*/sessions?**', async route => {
		if (mode === 'loading') await new Promise(resolve => { release = resolve; });
		if (mode === 'error') return route.fulfill({ status: 503, json: { detail: '리포트 조회 실패' } });
		const sessions = mode === 'empty' ? [] : [...reports, { ...reports[0], session_id: 'not-completed', state: 'failed', template: template('표시되지 않는 미완료 기록') }];
		return route.fulfill({ json: { sessions } });
	});
	await page.goto('/report');
	await expect(page.getByText('리포트를 불러오는 중…')).toBeVisible();
	await record(page, 'report-list-loading');
	mode = 'error';
	release();
	await expect(page.getByRole('alert')).toBeVisible();
	await record(page, 'report-list-error');
	mode = 'empty';
	await page.getByRole('button', { name: '다시 시도' }).click();
	await expect(page.getByText('아직 완료한 세션이 없어요')).toBeVisible();
	await record(page, 'report-list-empty');
	mode = 'populated';
	await page.reload();
	await page.getByRole('button', { name: '전체 기록' }).click();
	await expect(page.getByText('총 9개 기록')).toBeAttached();
	await page.getByRole('button', { name: '다음 페이지' }).click();
	await expect(page.getByRole('navigation', { name: '페이지 이동' }).getByRole('button', { name: '이전 페이지' })).toBeEnabled();
	await record(page, 'report-list-page-two');
	await page.getByRole('textbox', { name: '세션 이름 검색' }).fill('발표 과정');
	await expect(page.getByText('총 1개 기록')).toBeAttached();
	await expect(page.getByText('표시되지 않는 미완료 기록')).toHaveCount(0);
	await record(page, 'report-list-long-filter');
});

suite('report-detail', 'report zero, single and multiple Q&A states, timeline and training cards', async ({ page }) => {
	const data = { ...reports[0], session_id: 'state-detail', feedback: {
		version: 'presentation-report-v2', score: { overall_score: 0, presenter_percentile_reason: 'insufficient_comparison_data' },
		qa_feedback: { score: null, questions: [] }, timeline: [],
		recommended_trainings: [{ id: 'speech_rate', title: '발화 속도 안정화 훈련', description: longText, priority: true }, { id: 'gaze', title: '시선 분배 훈련', description: longText, type: 'VR 훈련' }]
	} };
	await page.route('**/odi/db/sessions/state-detail', route => route.fulfill({ json: { session: data } }));
	await page.route('**/odi/db/sessions/state-detail/qa-bookmarks', route => route.fulfill({ json: { question_keys: [] } }));
	await page.goto('/report/state-detail');
	await expect(page.locator('.hero')).toContainText('비교 표본 부족');
	await page.getByRole('tab', { name: /Q&A/ }).click();
	await expect(page.locator('.empty-card')).toBeVisible();
	await record(page, 'report-qa-zero');
	await page.getByRole('tab', { name: /타임라인/ }).click();
	await expect(page.locator('.timeline-empty')).toBeVisible();
	await record(page, 'report-timeline-empty');
	const first = { question_index: 0, question: longText, answer: longText, intent: longText, suggested_answer: longText, assessment_status: 'evaluated', scores: { understanding: 0, clarity: 0, evidence: 0 } };
	data.feedback.qa_feedback = { score: 0, questions: [first] };
	await page.reload();
	await page.getByRole('tab', { name: /Q&A/ }).click();
	await expect(page.locator('.qa-question-tabs button')).toHaveCount(1);
	await expect(page.locator('.qa-summary .score-value')).toContainText('0');
	await record(page, 'report-qa-one-zero-score');
	data.feedback.qa_feedback = { score: 100, questions: [first, { ...first, question_index: 1, question: '미평가 문항 ' + longText, assessment_status: 'failed', scores: null }, { ...first, question_index: 2, question: '마지막 문항 ' + longText, scores: { understanding: 100, clarity: 100, evidence: 100 } }] };
	await page.reload();
	await page.getByRole('tab', { name: /Q&A/ }).click();
	await expect(page.locator('.qa-summary .score-value')).toContainText('100');
	await page.locator('.qa-question-tabs button').nth(1).click();
	await expect(page.locator('.qa-question-group h3')).toContainText('미평가 문항');
	await record(page, 'report-qa-unassessed');
	await page.locator('.qa-question-tabs button').last().click();
	await expect(page.locator('.qa-question-group h3')).toContainText('마지막 문항');
	await expect(page.getByText('이 답변의 음성은 재생할 수 없습니다.')).toBeVisible();
	await record(page, 'report-qa-three-long');
	await page.getByRole('tab', { name: /맞춤 훈련/ }).click();
	await page.getByRole('button', { name: /다른 추천 훈련/ }).click();
	const gazeTraining = page.locator('.training-list').getByRole('link', { name: '훈련 시작하기' });
	await expect(gazeTraining).toBeVisible();
	await expect(gazeTraining).toHaveAttribute('href', '/session/presentation?training=gaze');
	await record(page, 'report-training-long');
});

suite('upload', 'presentation and interview file upload, failure, long filename and clearing', async ({ page }) => {
	const filename = '발표자료-'.repeat(22) + '.pdf';
	let status = 'loading';
	let release;
	await page.route('**/odi/files/upload-temp', async route => {
		if (status === 'loading') await new Promise(resolve => { release = resolve; });
		if (status === 'failed') return route.fulfill({ status: 503, json: { detail: longText } });
		return route.fulfill({ json: { success: true, file: { original_name: filename, storage_path: 'fixture/long.pdf', size: 12, status: 'temp', page_count: 1 } } });
	});
	for (const type of ['presentation', 'interview']) {
		if (type === 'interview') {
			await page.goto('/session/interview');
			await expect(page.getByRole('button', { name: '다음 단계' })).toBeDisabled();
			await page.getByLabel(/기업명/).fill('테스트 기업');
			await page.getByLabel(/지원 부서/).fill('제품 개발');
			await page.getByLabel(/지원 포지션/).fill(longText);
			await page.getByRole('slider', { name: '면접 시간' }).press('ArrowRight');
			await page.getByRole('button', { name: '일대일', exact: true }).click();
			await page.getByRole('combobox', { name: '사용 언어' }).selectOption('ko');
			await page.getByRole('combobox', { name: '면접관 수' }).selectOption('1');
			await page.getByRole('combobox', { name: '답변 순서' }).selectOption('sequential');
			await record(page, 'interview-basic-filled');
			await page.getByRole('button', { name: '다음 단계' }).click();
			await expect(page).toHaveURL(/\/session\/interview\/upload$/);
		} else await page.goto('/session/presentation/upload');
		const input = page.locator('input[type=file]').first();
		await expect(input).toBeAttached();
		const file = { name: filename, mimeType: 'application/pdf', buffer: Buffer.from('%PDF-1.4 fixture') };
		status = 'loading';
		await input.setInputFiles(file);
		await expect(page.getByText('업로드 중...', { exact: true }).first()).toBeVisible();
		await record(page, type + '-upload-pending');
		status = 'failed';
		release();
		await expect(page.getByText(longText.trim(), { exact: true }).first()).toBeVisible();
		await record(page, type + '-upload-error');
		status = 'ok';
		await input.setInputFiles(file);
		await expect(page.getByText(filename, { exact: true }).first()).toBeVisible();
		await record(page, type + '-upload-long-filename');
		await page.getByRole('button', { name: '파일 선택 해제' }).first().click();
		await expect(page.getByText(filename, { exact: true })).toHaveCount(0);
		await record(page, type + '-upload-cleared');
	}
});

const exercises = [
	['speech_rate', '발화 속도', 'delivery'], ['message_clarity', '메시지 명확성', 'content'],
	['structure_flow', '구조와 흐름', 'content'], ['evidence_use', '근거 활용', 'content'],
	['claim_evidence_link', '주장·근거 연결', 'content'], ['vocabulary_expression', '어휘와 표현', 'delivery'],
	['filler_words', '습관어 줄이기', 'delivery'], ['time_management', '시간 운영', 'delivery'],
	['qa_answer_structure', 'Q&A 답변 구조 강화', 'qa']
].map(([id, title, group]) => ({ id, title, group, task: longText, available: true }));
const catalog = [...exercises, { id: 'gaze', title: '시선 처리', group: 'delivery', task: '미제공', available: false }, { id: 'pronunciation', title: '발음 정확도', group: 'delivery', task: '미제공', available: false }];

suite('practice', 'supported exercises record audio, display results and preserve history', async ({ page }) => {
	const attempts = [];
	const progress = { metrics: {}, weekly_successes: 0, weekly_target: 5, completed_count: 0, total_seconds: 0 };
	await page.route('**/odi/coaching/practice', route => route.fulfill({ json: { catalog, attempts, progress } }));
	await page.route('**/odi/coaching/practice/runs?**', route => route.fulfill({ json: { runs: [] } }));
	await page.route('**/odi/coaching/practice/attempts', async route => {
		const request = route.request();
		const form = await new Request(request.url(), { method: 'POST', headers: { 'content-type': request.headers()['content-type'] }, body: request.postDataBuffer() }).formData();
		const audio = form.get('audio');
		const id = form.get('attempt_id');
		const metric = form.get('metric_id');
		expect(exercises.some(exercise => exercise.id === metric)).toBeTruthy();
		expect(audio.size).toBeGreaterThan(44);
		expect(form.get('target_seconds')).toBe('60');
		attempts.push({ attempt_id: id, metric_id: metric, state: 'completed', duration_seconds: 2, transcript: longText, score: 85, feedback: { score: 85, feedback: longText, evidence: '근거 문장' }, error: null, created_at: '2026-12-19T10:00:00Z', completed_at: '2026-12-19T10:00:02Z' });
		return route.fulfill({ json: { attempt_id: id } });
	});
	await page.goto('/practice');
	await expect(page.getByText('첫 훈련을 완료하면 나의 변화가 여기에 기록돼요.')).toBeVisible();
	await record(page, 'practice-history-empty');
	for (const exercise of exercises) {
		await page.goto('/practice?training=' + exercise.id, { waitUntil: 'networkidle' });
		const recorder = page.locator('.recorder');
		await expect(recorder.getByRole('heading', { name: exercise.title })).toBeVisible();
		await recorder.getByRole('button', { name: '녹음 시작' }).click();
		await expect(recorder.getByRole('button', { name: '녹음 마치기' })).toBeVisible();
		await record(page, 'practice-' + exercise.id + '-recording');
		await expect.poll(() => page.evaluate(() => {
			const probe = window.__rehearRecordedPcm;
			return probe ? probe.samples / probe.sampleRate : 0;
		}), { timeout: 30_000 }).toBeGreaterThanOrEqual(1.2);
		await recorder.getByRole('button', { name: '녹음 마치기' }).click();
		await expect(recorder.locator('audio, [role=alert]').first()).toBeVisible();
		if (await recorder.getByRole('alert').isVisible()) throw new Error('녹음 결과 오류: ' + await recorder.getByRole('alert').innerText());
		await expect(recorder.locator('audio')).toBeVisible();
		await recorder.getByRole('button', { name: '이 녹음 분석하기' }).click();
		await expect(recorder.getByRole('heading', { name: '85점' })).toBeVisible();
		await recorder.getByText('내가 말한 내용').click();
		await expect(recorder.getByText(longText.trim(), { exact: true }).last()).toBeVisible();
		await record(page, 'practice-' + exercise.id + '-result');
		await page.waitForLoadState('networkidle');
	}
	await page.goto('/practice', { waitUntil: 'networkidle' });
	await expect(page.locator('#practice-history details')).toHaveCount(exercises.length);
	await page.locator('#practice-history details summary').first().click();
	await record(page, 'practice-history-many');
	for (const id of ['gaze', 'pronunciation']) {
		await page.goto('/practice?training=' + id, { waitUntil: 'networkidle' });
		await expect(page.locator('.practice-overview')).toBeVisible();
		await expect(page.locator('[data-api-gap="practice-unavailable-' + id + '"]')).toBeDisabled();
		await record(page, 'practice-' + id + '-unavailable');
	}
});

suite('auth', 'protected report login modal and logout', async ({ page }) => {
	let signedIn = false;
	await page.route('**/auth/isjwt?key=mainauth', route => signedIn
		? route.fulfill({ json: { sub: userId, data: { id: userId, email: 'responsive@example.invalid' }, exp: Date.now() / 1000 + 300 } })
		: route.fulfill({ status: 401, json: { detail: 'unauthenticated' } }));
	await page.route('**/auth/login', route => {
		expect(route.request().postDataJSON().email).toBe('responsive@example.invalid');
		signedIn = true;
		return route.fulfill({ json: { success: true } });
	});
	await page.route('**/auth/logout', route => {
		signedIn = false;
		return route.fulfill({ json: { success: true } });
	});
	await page.route('**/odi/db/logout', route => route.fulfill({ json: { success: true } }));
	await page.route('**/auth/apple/status', route => route.fulfill({ json: { available: false } }));
	await page.goto('/report');
	const guest = page.getByRole('dialog');
	await expect(guest.getByRole('button', { name: '로그인', exact: true })).toBeVisible();
	await record(page, 'auth-protected-guest');
	await guest.getByRole('button', { name: '로그인', exact: true }).click();
	const login = page.getByRole('dialog');
	await login.locator('input[type=email]').fill('responsive@example.invalid');
	await login.locator('input[type=password]').fill('FixturePassword1!');
	await record(page, 'auth-login-filled');
	await login.getByRole('button', { name: '로그인', exact: true }).click();
	await expect(login).toHaveCount(0);
	await expect(page).toHaveURL(/\/report$/);
	const retry = page.getByRole('button', { name: '다시 시도' });
	if (await retry.isVisible()) await retry.click();
	await expect(page.getByText('아직 완료한 세션이 없어요')).toBeVisible();
	await record(page, 'auth-report-return');
	const openSidebar = page.getByRole('button', { name: /사이드바 열기/ });
	if (await openSidebar.isVisible()) await openSidebar.click();
	await page.locator('.my-page').click();
	await page.locator('.profile-dropdown').getByText('로그아웃', { exact: true }).click();
	await expect(page).toHaveURL(/\/$/);
	expect(signedIn).toBeFalsy();
	await page.goto('/report');
	await expect(page.getByRole('dialog').getByRole('button', { name: '로그인', exact: true })).toBeVisible();
	await record(page, 'auth-logout-guard');
});

suite('keyboard', 'modal keyboard focus, tab containment and escape return', async ({ page }) => {
	await page.route('**/odi/db/me/dashboard-activity', route => route.fulfill({ json: {
		schedule: Array.from({ length: 5 }, (_, index) => ({ pin_code: String(index), title: longText, state: 'waiting', expires_at: '2026-12-19T13:00:00Z' })),
		notifications: []
	} }));
	await page.goto('/');
	const trigger = page.getByRole('button', { name: '나의 일정' });
	await trigger.focus();
	await page.keyboard.press('Enter');
	const dialog = page.getByRole('dialog');
	await expect(dialog).toBeVisible();
	await expect(dialog.getByText('VR 연결 대기').first()).toBeVisible();
	await record(page, 'keyboard-long-modal');
	await expect.poll(() => dialog.evaluate(element => element.contains(document.activeElement))).toBeTruthy();
	for (let index = 0; index < 4; index++) {
		await page.keyboard.press(index % 2 ? 'Shift+Tab' : 'Tab');
		await expect.poll(() => dialog.evaluate(element => element.contains(document.activeElement))).toBeTruthy();
	}
	await page.keyboard.press('Escape');
	await expect(dialog).toHaveCount(0);
	await expect(trigger).toBeFocused();
	await record(page, 'keyboard-modal-return');
});
