import { after, before, test } from 'node:test';
import { expect as playwrightExpect } from '@playwright/test';
import { PDFDocument } from 'pdf-lib';
import { chromium } from 'playwright';
import { mkdir } from 'node:fs/promises';
import { join } from 'node:path';

const baseURL = process.env.REHEAR_TEST_URL ?? 'http://localhost:5181';
const account = { id: 'web-test-user', email: 'web-test@example.test' };
const pin = '8732';
const sessionId = 'web-test-session';
const slide = {
	original_name: 'two-slides.pdf',
	storage_path: 'storage/odi/users/web-test-user/two-slides.pdf',
	status: 'temp',
	page_count: 2
};
const finalStatement = '두 번째 슬라이드의 마지막 주장은 같은 조건에서 다시 비교해야 한다는 것입니다.';
const answer = '효과가 있었지만 비교 조건은 설명하지 않았습니다.';
const answerQuote = '비교 조건은 설명하지 않았습니다.';
const improvement = '답변에 비교 조건을 넣어 보세요';
const expect = playwrightExpect.configure({ timeout: 12_000 });
let browser;

before(async () => {
	browser = await chromium.launch({ channel: process.env.REHEAR_TEST_BROWSER });
});

after(async () => {
	await browser?.close();
});

async function openWeb(t, viewport) {
	const context = await browser.newContext({ baseURL, viewport });
	t.after(() => context.close());
	const page = await context.newPage();
	const user = { user_id: account.id, config: {}, recent_template: null };
	await page.route('**/auth/isjwt?key=mainauth', (route) =>
		route.fulfill({ json: { sub: account.id, data: account, exp: Date.now() / 1000 + 300 } })
	);
	await page.route('**/odi/db/login', (route) => route.fulfill({ json: { user } }));
	await page.route('**/odi/db/me', (route) => route.fulfill({ json: { user } }));
	await page.route('**/odi/db/sessions/*/qa-bookmarks', (route) => route.fulfill({ json: { question_keys: [] } }));
	return { page, user };
}

const questApk = 'https://github.com/4githu/Rehear/releases/download/quest-v2/Rehear_Bora_Jev_V2.apk';

for (const width of [1920, 1280, 390]) {
	test(`Quest download, schedule and notifications remain accessible in English at ${width}px`, async t => {
		const { page } = await openWeb(t, { width, height: 900 });
		await page.addInitScript(() => localStorage.setItem('rehear.locale', 'en'));
		await page.route('**/odi/db/users/*/sessions?**', route => route.fulfill({ json: { sessions: [] } }));
		await page.route('**/odi/db/me/dashboard-activity', route => route.fulfill({ json: { schedule: [], notifications: [] } }));
		await page.goto('/');
		const download = page.getByRole('link', { name: /Meta Quest.*Download/i });
		await expect(download).toHaveAttribute('href', questApk);
		await expect(download).toBeVisible();
		const schedule = page.getByRole('button', { name: 'My schedule' });
		const notifications = page.getByRole('button', { name: 'Notifications', exact: true });
		await expect(schedule).toBeEnabled();
		await expect(notifications).toBeEnabled();
		for (const control of [download, schedule, notifications]) {
			const bounds = await control.boundingBox();
			if (!bounds || bounds.x < 0 || bounds.x + bounds.width > width + 1) throw new Error('Home action overflows the viewport');
		}
		const scheduleBounds = await schedule.boundingBox();
		const notificationBounds = await notifications.boundingBox();
		const downloadBounds = await download.boundingBox();
		if (!scheduleBounds || !notificationBounds || !downloadBounds) throw new Error('Home action bounds unavailable');
		expect(Math.abs(scheduleBounds.y - notificationBounds.y)).toBeLessThan(8);
		if (width >= 1280) expect(Math.abs(scheduleBounds.y - downloadBounds.y)).toBeLessThan(8);
		await schedule.click();
		await expect(page.getByText('No prepared VR sessions.')).toBeVisible();
		await page.getByRole('button', { name: 'Close', exact: true }).click();
		await notifications.click();
		await expect(page.getByText('No report notifications.')).toBeVisible();
	});
}

test('Quest download is available before sign-in on the login page and guest dialog', async t => {
	const context = await browser.newContext({ baseURL, viewport: { width: 1280, height: 900 } });
	t.after(() => context.close());
	const page = await context.newPage();
	await page.route('**/auth/isjwt?key=mainauth', route => route.fulfill({ status: 401, json: { detail: 'unauthenticated' } }));
	await page.route('**/odi/db/login', route => route.fulfill({ status: 401, json: { detail: 'unauthenticated' } }));
	await page.route('**/auth/apple/status', route => route.fulfill({ json: { available: false } }));
	await page.goto('/login');
	await expect(page.getByRole('link', { name: /Meta Quest.*앱 다운로드/i })).toHaveAttribute('href', questApk);
	await page.goto('/report');
	await expect(page.getByRole('dialog').getByRole('link', { name: /Meta Quest.*앱 다운로드/i })).toHaveAttribute('href', questApk);
});

test('legacy account settings use Azure for XR and preserve the other preferences', async (t) => {
	const { page, user } = await openWeb(t, { width: 1280, height: 900 });
	user.config = { preferences: { stt_provider: 'deepgram', report_view_version: 'v2', show_timeline_video: false, evaluation_provider: 'jev', other: 'preserved' } };
	await page.route('**/odi/db/users/*/sessions?**', route => route.fulfill({ json: { sessions: [] } }));
	let saved;
	await page.route('**/odi/db/users/*/config', route => {
		saved = route.request().postDataJSON().config;
		user.config = saved;
		return route.fulfill({ json: { user } });
	});
	await page.goto('/');
	await page.locator('button.my-page').click();
	await page.locator('.profile-dropdown').getByText('설정', { exact: true }).click();
	const dialog = page.getByRole('dialog');
	await expect(dialog.getByText('Azure Speech', { exact: true })).toBeVisible();
	await expect(dialog.locator('input[name="stt-provider"]')).toHaveCount(0);
	await expect(dialog.locator('input[name="report-version"][value="v2"]')).toBeChecked();
	await expect(dialog.locator('input[name="evaluation-provider"][value="jev"]')).toBeChecked();
	await dialog.getByRole('button', { name: '설정 저장' }).click();
	await expect.poll(() => saved?.preferences).toEqual({ stt_provider: 'azure', report_view_version: 'v2', show_timeline_video: false, evaluation_provider: 'jev', other: 'preserved' });
});

for (const width of [1920, 1280, 390]) {
	test(`secret settings validates and saves editable voice profiles at ${width}px`, async (t) => {
		const context = await browser.newContext({ baseURL, viewport: { width, height: 900 } });
		t.after(() => context.close());
		const page = await context.newPage();
		const aliases = { M01:'ko-KR-InJoonNeural', M02:'ko-KR-BongJinNeural', M03:'ko-KR-GookMinNeural', M04:'ko-KR-InJoonNeural', M05:'ko-KR-InJoonNeural', W01:'ko-KR-SunHiNeural', W02:'ko-KR-SoonBokNeural', W03:'ko-KR-YuJinNeural', W04:'ko-KR-SunHiNeural', W05:'ko-KR-SunHiNeural' };
		const defaults = Object.fromEntries([...new Set(Object.values(aliases))].map((alias, index) => [alias, `tc_default_${index}`]));
		let mapping = { M01: 'tc_existing_actor' }, endpoint = '', authenticationStatus = 401, provider = 'gpt', keyRegistered = false, failSave = true, submitted;
		await page.route('**/odi/db/operator/secrets', route => {
			if (route.request().method() === 'POST') {
				submitted = route.request().postDataJSON().values;
				if (failSave) return route.fulfill({ status: 500, json: { detail: 'test failure' } });
				if ('TYPECAST_VOICE_IDS' in submitted) mapping = JSON.parse(submitted.TYPECAST_VOICE_IDS);
				if ('AZURE_SPEECH_ENDPOINT' in submitted) endpoint = submitted.AZURE_SPEECH_ENDPOINT;
				if ('TYPECAST_API_KEY' in submitted) keyRegistered = true;
				if ('EVC_EVALUATION_PROVIDER' in submitted) provider = submitted.EVC_EVALUATION_PROVIDER;
				return route.fulfill({ json: { saved: true } });
			}
			if (authenticationStatus !== 200) return route.fulfill({ status: authenticationStatus, json: { detail: 'test authentication' } });
			return route.fulfill({ json: { configured: { AZURE_SPEECH_KEY: true, AZURE_SPEECH_REGION: true, AZURE_SPEECH_ENDPOINT: Boolean(endpoint), TYPESAFE_API_KEY: true, OPENAI_API_KEY: true, TYPECAST_API_KEY: keyRegistered, TYPECAST_VOICE_IDS: Boolean(Object.keys(mapping).length) }, region: 'koreacentral', azure_endpoint: endpoint, azure_stt_mode: 'continuous', stt_provider: 'azure', evaluation_provider: provider, voice_ids: mapping, default_voice_ids: defaults, voice_aliases: aliases, voice_status: Object.fromEntries(Object.keys(aliases).map(actor=>[actor, !keyRegistered ? 'api_key_missing' : (mapping[actor] || mapping[aliases[actor]]) ? 'typecast_configured' : 'voice_mapping_missing'])) } });
		});
		await page.route('**/odi/db/operator/unlock', route => {
			if (route.request().postDataJSON().password !== 'synthetic-test-password') return route.fulfill({ status: 403, json: {} });
			authenticationStatus = 200;
			return route.fulfill({ json: { ok: true } });
		});
		await page.goto('/secret-settings');
		await expect(page.getByText('운영 계정 로그인이 필요합니다.')).toBeVisible();
		authenticationStatus = 403; await page.reload();
		await expect(page.getByText('운영 계정 로그인이 필요합니다.')).toBeVisible();
		authenticationStatus = 428; await page.reload();
		await page.locator('#operator-password').fill('wrong-password');
		await page.getByRole('button', { name: '확인', exact: true }).click();
		await expect(page.getByText('추가 비밀번호를 확인해 주세요.')).toBeVisible();
		await page.locator('#operator-password').fill('synthetic-test-password');
		await page.getByRole('button', { name: '확인', exact: true }).click();
		await expect(page.locator('#TYPECAST_API_KEY')).toBeVisible();
		await expect(page.getByRole('heading', { name: '남성 음성' })).toBeVisible();
		await expect(page.getByRole('heading', { name: '여성 음성' })).toBeVisible();
		await expect(page.getByText('Q&A 질문 음성 합성에 사용합니다.')).toBeVisible();
		await expect(page.locator('#voice-override-M01')).toHaveValue('tc_existing_actor');
		await expect(page.getByText('Azure 대체 · 키 미등록').first()).toBeVisible();
		await page.getByRole('button',{name:'검증된 기본 음성 채우기'}).click();
		await expect(page.locator('#voice-base-M01')).toHaveValue(defaults[aliases.M01]);
		await page.locator('#voice-override-M04').fill('invalid voice');
		await page.getByRole('button',{name:'변경사항 저장'}).click();
		await expect(page.getByText('Typecast 음성 ID는 영문, 숫자, 밑줄, 하이픈으로 입력해 주세요.')).toBeVisible();
		expect(submitted).toBeUndefined();
		await page.locator('#voice-override-M04').fill(defaults[aliases.W01]);
		await page.getByRole('button',{name:'변경사항 저장'}).click();
		await expect(page.getByText('청중과 음성의 성별이 일치하지 않습니다.')).toBeVisible();
		await page.locator('#voice-override-M04').fill('tc_m04');
		await page.locator('#TYPECAST_API_KEY').fill('synthetic-typecast-key');
		await page.locator('#AZURE_SPEECH_ENDPOINT').fill('https://example.invalid');
		await page.getByRole('button',{name:'변경사항 저장'}).click();
		await expect(page.getByText('Azure HTTPS 리소스 endpoint를 확인해 주세요.')).toBeVisible();
		await page.locator('#AZURE_SPEECH_ENDPOINT').fill('https://test-resource.cognitiveservices.azure.com');
		await page.locator('#evaluation-provider').selectOption('jev');
		await page.getByRole('button',{name:'변경사항 저장'}).click();
		await expect(page.getByText('저장하지 못했습니다. 권한과 입력값을 확인한 뒤 다시 시도해 주세요.')).toBeVisible();
		failSave = false;
		await page.getByRole('button',{name:'변경사항 저장'}).click();
		await expect(page.getByText('저장했습니다. 이후 새로 시작하는 요청부터 적용됩니다.')).toBeVisible();
		expect(Object.keys(submitted).sort()).toEqual(['AZURE_SPEECH_ENDPOINT','EVC_EVALUATION_PROVIDER','TYPECAST_API_KEY','TYPECAST_VOICE_IDS']);
		await expect(page.locator('#TYPECAST_API_KEY')).toHaveValue('');
		await page.reload();
		await expect(page.locator('#voice-override-M04')).toHaveValue('tc_m04');
		await expect(page.locator('#voice-override-M01')).toHaveValue('tc_existing_actor');
		await expect(page.locator('#AZURE_SPEECH_ENDPOINT')).toHaveValue(endpoint);
		await expect(page.locator('#evaluation-provider')).toHaveValue('jev');
		await expect(page.getByText('Typecast 등록됨').first()).toBeVisible();
		expect(await page.evaluate(()=>document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
		if (process.env.REHEAR_SETTINGS_SCREENSHOT_DIR) {
			await mkdir(process.env.REHEAR_SETTINGS_SCREENSHOT_DIR, { recursive: true });
			await page.screenshot({ path:join(process.env.REHEAR_SETTINGS_SCREENSHOT_DIR, `secret-settings-${width}.png`), fullPage:true });
		}
	});
}

test('home shows actual session schedules and report notifications including empty states', async (t) => {
	const { page } = await openWeb(t, { width: 1280, height: 900 });
	await page.route('**/odi/db/users/*/sessions?**', (route) => route.fulfill({ json: { sessions: [] } }));
	let activity = { schedule: [], notifications: [] };
	await page.route('**/odi/db/me/dashboard-activity', (route) => route.fulfill({ json: activity }));
	await Promise.all([page.waitForResponse('**/odi/db/login'), page.goto('/')]);
	await page.getByRole('button', { name: '나의 일정' }).click();
	await expect(page.getByText('준비된 VR 세션이 없어요.')).toBeVisible();
	await page.getByRole('button', { name: '닫기', exact: true }).click();
	activity = {
		schedule: [{ pin_code: '1234', state: 'waiting', title: '두 슬라이드 발표', created_at: '2026-12-19T01:00:00Z', expires_at: '2026-12-19T01:30:00Z' }],
		notifications: [{ id: sessionId, session_id: sessionId, status: 'ready', title: '두 슬라이드 발표', created_at: '2026-12-19T01:00:00Z' }, { id: 'failed', session_id: null, status: 'failed', title: null, created_at: '2026-12-19T01:00:00Z' }]
	};
	await page.getByRole('button', { name: '나의 일정' }).click();
	await expect(page.getByTestId('dashboard-schedule')).toContainText('두 슬라이드 발표');
	await expect(page.getByTestId('dashboard-schedule')).toContainText('VR 연결 대기');
	await page.getByRole('button', { name: '닫기', exact: true }).click();
	await page.getByRole('button', { name: '알림', exact: true }).click();
	await expect(page.getByTestId('dashboard-notifications')).toContainText('리포트 생성 완료');
	await expect(page.getByTestId('dashboard-notifications')).toContainText('리포트 생성 실패');
	await expect(page.getByRole('link', { name: '리포트 보기' })).toHaveAttribute('href', `/report/${sessionId}`);
});

test('a legacy account can set and edit its weekly goal and see the saved value after reload', async (t) => {
	const { page, user } = await openWeb(t, { width: 1280, height: 900 });
	await page.route('**/odi/db/users/*/sessions?**', (route) => route.fulfill({ json: { sessions: [] } }));
	user.experience = { total_xp: 700, level: 3, current_exp: 100, next_level_exp: 300 };
	await page.route('**/odi/db/me/weekly-goal', (route) => {
		const frequency = route.request().postDataJSON().practice_frequency;
		user.config = { ...user.config, current_goal: { title: `주 ${frequency}회 연습 루틴 만들기`, practice_frequency: frequency } };
		return route.fulfill({ json: { user } });
	});
	await Promise.all([page.waitForResponse('**/odi/db/login'), page.goto('/')]);
	await expect(page.locator('.level-copy')).toHaveCount(1);
	await expect(page.locator('.level-copy dd')).toHaveText('새싹 보이스 Lv. 3');
	await expect(page.locator('.level-copy').getByText('다음 레벨업까지 200 Point', { exact: true })).toBeVisible();
	await expect(page.getByText('아직 설정된 주간 훈련 목표가 없어요.')).toBeVisible();
	await page.getByRole('button', { name: '주간 목표 수정' }).click();
	await page.getByRole('button', { name: '주 2회' }).click();
	await page.getByRole('button', { name: '목표 저장' }).click();
	await expect(page.getByText('0 / 2회 완료')).toBeVisible();
	await page.getByRole('button', { name: '주간 목표 수정' }).click();
	await page.getByRole('button', { name: '주 5회' }).click();
	await page.getByRole('button', { name: '목표 저장' }).click();
	await expect(page.getByText('0 / 5회 완료')).toBeVisible();
	await page.reload();
	await expect(page.getByText('0 / 5회 완료')).toBeVisible();
});

test('Favorites keeps usable templates visible when an older template lacks settings', async (t) => {
	const { page } = await openWeb(t, { width: 1440, height: 900 });
	const meta = { updated_at: '2026-12-20T12:00:00Z', version: 1, use_count: 0 };
	const legacy = { type: 'presentation', environment: { title: 'Earlier topic', audience_count: 5 } };
	const saved = {
		type: 'presentation',
		environment: { title: 'Project demo', duration_minutes: 5, language: ['한국어'] },
		audience: { audience_count: 3 }
	};
	await page.route('**/odi/db/users/*/templates', (route) => route.fulfill({ json: { templates: [
		{ ...meta, template_id: 'old', template: legacy },
		{ ...meta, template_id: 'saved', template: saved }
	] } }));

	await page.goto('/templates');
	await expect(page.getByRole('heading', { name: 'Project demo' })).toBeVisible();
	await expect(page.getByText('주제를 불러오는 중…')).toHaveCount(0);
	await expect(page.getByText('일부 템플릿은 설정이 누락되어 표시할 수 없습니다.')).toBeVisible();
	await page.getByRole('searchbox').fill('Project');
	await expect(page.locator('.template-card')).toHaveCount(1);
});

test('My Practice restores the ODI session before requesting history on direct entry', async (t) => {
	const { page, user } = await openWeb(t, { width: 1280, height: 900 });
	await page.route('**/odi/db/login', route => route.fulfill({
		json: { user }, headers: { 'Set-Cookie': 'odi_token=test; Path=/; HttpOnly' }
	}));
	await page.route('**/odi/db/users/*/sessions?**', route => route.fulfill({ json: { sessions: [] } }));
	await page.route('**/odi/coaching/practice/runs?**', route => route.fulfill({ json: { runs: [] } }));
	await page.route('**/odi/coaching/practice', async route => {
		if (!(await route.request().headerValue('cookie'))?.includes('odi_token=test')) {
			return route.fulfill({ status: 401, json: { detail: 'Sign in required' } });
		}
		return route.fulfill({ json: {
			catalog: [], attempts: [],
			progress: { metrics: {}, weekly_successes: 0, weekly_target: 5, completed_count: 0, total_seconds: 0 }
		} });
	});

	await page.goto('/practice');
	await expect(page.getByRole('heading', { name: /My Progress/ })).toBeVisible();
});

test('My Practice distinguishes server failures from expired sessions', async (t) => {
	const { page } = await openWeb(t, { width: 1280, height: 900 });
	await page.route('**/odi/db/users/*/sessions?**', route => route.fulfill({ json: { sessions: [] } }));
	let status = 500;
	await page.route('**/odi/coaching/practice', route => route.fulfill({ status, json: {} }));
	await page.goto('/practice');
	await expect(page.getByRole('alert')).toHaveText('훈련 기록을 불러오지 못했습니다. 잠시 후 다시 시도해 주세요.');
	status = 401;
	await page.getByRole('button', { name: '다시 시도' }).click();
	await expect(page.getByRole('alert')).toContainText('로그인 상태를 확인해 주세요.');
});

test('a supported Q&A training opens the answer structure recording exercise', async (t) => {
	const { page } = await openWeb(t, { width: 1280, height: 900 });
	await page.route('**/odi/db/users/*/sessions?**', (route) => route.fulfill({ json: { sessions: [] } }));
	await page.route('**/odi/coaching/practice', (route) => route.fulfill({ json: {
		catalog: [{ id: 'qa_answer_structure', title: 'Q&A 답변 구조 강화', group: 'qa', task: '질문: 발표에서 가장 중요한 주장은 무엇인가요?', axis: 'credibility', difficulty: 'normal', available: true }],
		attempts: [], progress: { metrics: {}, weekly_successes: 0, weekly_target: 5, completed_count: 0, total_seconds: 0 }
	} }));
	await page.route('**/odi/coaching/practice/runs?**', (route) => route.fulfill({ json: { runs: [] } }));
	await Promise.all([page.waitForResponse('**/odi/db/login'), page.goto('/practice?training=qa_answer_structure')]);
	await expect(page.getByRole('heading', { name: 'Q&A 답변 구조 강화' })).toBeVisible();
	await expect(page.getByText('질문: 발표에서 가장 중요한 주장은 무엇인가요?')).toBeVisible();
});

test('recommended missions and XR gaze training use their actual entry points', async (t) => {
	const { page } = await openWeb(t, { width: 1280, height: 900 });
	await page.route('**/odi/db/users/*/sessions?**', (route) => route.fulfill({ json: { sessions: [] } }));
	await page.route('**/odi/coaching/practice', (route) => route.fulfill({ json: {
		catalog: [{ id: 'speech_rate', title: '발화 속도', group: 'delivery', task: '속도를 조절해 말하세요.', difficulty: 'normal', available: true }, { id: 'gaze', title: '시선 처리', group: 'delivery', task: '청중을 바라보세요.', difficulty: 'normal', available: false, execution_mode: 'xr' }],
		attempts: [], progress: { metrics: {}, weekly_successes: 0, weekly_target: 5, completed_count: 0, total_seconds: 0 },
		missions: { current: [{ session_id: sessionId, metric_id: 'speech_rate', title: '발화 속도', state: 'pending' }], history: [] }
	} }));
	await page.route('**/odi/coaching/practice/runs?**', (route) => route.fulfill({ json: { runs: [] } }));
	await page.goto('/practice');
	await page.getByRole('region', { name: '맞춤 미션' }).getByRole('button', { name: '연습하기' }).click();
	await expect(page.locator('.recorder').getByText('속도를 조절해 말하세요.')).toBeVisible();
	await page.locator('.practice-card').filter({ hasText: '시선 처리' }).click();
	await expect(page).toHaveURL(/\/session\/presentation\?training=gaze/);
	await expect(page.locator('input').first()).toHaveValue('청중 시선 분배 훈련');
});

test('slide-mapped script edits are saved and restored on a direct reload', async (t) => {
	const { page, user } = await openWeb(t, { width: 1440, height: 900 });
	const first = '첫 슬라이드의 내용을 먼저 설명하겠습니다.';
	const second = '두 번째 슬라이드는 비교 결과입니다.';
	const replacement = '첫 슬라이드의 핵심을 설명합니다.';
	user.recent_template = { type: 'presentation', environment: { title: '슬라이드 검증' }, audience: {}, files: { slide, script_content: first + second } };
	await page.route('**/odi/db/users/*/recent-template', (route) => {
		user.recent_template = route.request().postDataJSON().template;
		return route.fulfill({ json: { user } });
	});
	await page.route('**/odi/coaching/script/check', (route) => {
		const body = route.request().postDataJSON();
		const sections = body.sections ?? [{ slide: 1, text: first }, { slide: 2, text: second }];
		return route.fulfill({ json: { source_text: body.text, source_hash: 'fixture', version: body.version, sections, page_count: 2, mapping_available: true, estimated_seconds: 12,
			suggestions: body.text.startsWith(first) ? [{ id: 'edit-1', category: 'length', start: 0, end: Array.from(first).length, original: first, replacement }] : [] } });
	});
	await page.goto('/session/presentation/script');
	await expect(page.getByText('슬라이드 2', { exact: true })).toBeVisible();
	await Promise.all([page.waitForResponse('**/odi/db/users/*/recent-template'), page.getByRole('button', { name: '모두 적용하기' }).click()]);
	await expect(page.getByText('제안을 적용했어요. 필요하면 다시 검사해 주세요.')).toBeVisible();
	await page.reload();
	await expect(page.getByText(replacement, { exact: true })).toBeVisible();
	await expect(page.getByText(second, { exact: true })).toBeVisible();
	await expect(page.getByText('슬라이드 2', { exact: true })).toBeVisible();
});

test('requires an explicit new audience choice for a legacy 50-person presentation', async (t) => {
	const { page, user } = await openWeb(t, { width: 1280, height: 900 });
	user.recent_template = { type: 'presentation', environment: { title: '기존 발표', duration_minutes: 2, question_count: 1 },
		audience: { audience_type: '일반 청중', audience_count: 50, expertise_level: '중간', interest_level: '중간' }, files: { slide } };
	await page.route('**/odi/db/users/*/recent-template', route => {
		user.recent_template = route.request().postDataJSON().template;
		return route.fulfill({ json: { user } });
	});
	await page.goto('/session/presentation/AIsetup');
	await expect(page.getByRole('alert')).toContainText('4~10명');
	await expect(page.getByRole('button', { name: '다음 단계' })).toBeDisabled();
	await page.getByLabel('청중 규모').selectOption('4');
	const range = page.getByRole('slider', { name: '청중 규모' });
	await expect(range).toHaveAttribute('min', '4');
	await expect(range).toHaveAttribute('max', '10');
	await expect(range).toHaveValue('4');
	if (process.env.REHEAR_AUDIENCE_SCREENSHOT_DIR) {
		await mkdir(process.env.REHEAR_AUDIENCE_SCREENSHOT_DIR, { recursive: true });
		for (const count of [4, 6, 10]) {
			await range.fill(String(count));
			await expect(range).toHaveValue(String(count));
			await page.screenshot({ path: join(process.env.REHEAR_AUDIENCE_SCREENSHOT_DIR, `audience-${count}.png`), fullPage: true });
		}
		await range.fill('4');
	}
	await page.getByRole('button', { name: '다음 단계' }).click();
	await expect(page).toHaveURL(/\/session\/presentation\/confirm/);
	await expect.poll(() => user.recent_template.audience.audience_count).toBe(4);
});

test('shows the selected question count and follows report generation through retry', async (t) => {
	const { page, user } = await openWeb(t, { width: 1280, height: 900 });
	const initialPin = '1580';
	let preSession = { pin_code: initialPin, state: 'waiting', session_id: null };
	let startDraft;
	const pinRequests = [];
	const cancelledPins = [];
	let retries = 0;
	await page.route('**/odi/files/upload-temp', (route) =>
		route.fulfill({ json: { success: true, file: slide } })
	);
	await page.route('**/odi/db/users/*/recent-template', (route) => {
		user.recent_template = route.request().postDataJSON().template;
		return route.fulfill({ json: { user } });
	});
	await page.route('**/odi/db/pre-sessions/start', (route) => {
		const { template, request_id } = route.request().postDataJSON();
		startDraft = template;
		pinRequests.push(request_id);
		const pinCode = pinRequests.length === 1 ? initialPin : pin;
		preSession = { ...preSession, pin_code: pinCode, template_snapshot: startDraft };
		return route.fulfill({ json: { pin_code: pinCode, pre_session: preSession, template: { template: startDraft } } });
	});
	await page.route(`**/odi/db/pre-sessions/${initialPin}`, (route) =>
		route.fulfill({ json: { pre_session: { ...preSession, pin_code: initialPin } } })
	);
	await page.route(`**/odi/db/pre-sessions/${initialPin}/state`, (route) => {
		expect(route.request().postDataJSON().state).toBe('cancelled');
		cancelledPins.push(initialPin);
		return route.fulfill({ json: { pre_session: { ...preSession, pin_code: initialPin, state: 'cancelled' } } });
	});
	await page.route(`**/odi/db/pre-sessions/${pin}`, (route) =>
		route.fulfill({ json: { pre_session: preSession } })
	);
	await page.route(`**/odi/db/pre-sessions/${pin}/report/retry`, (route) => {
		retries += 1;
		preSession = { ...preSession, state: 'finished', report_status: 'ready', session_id: sessionId };
		return route.fulfill({
			json: {
				session_id: 'd6a7b87e-9fe8-42dc-8ebe-41370bce2881',
				status: 'ready',
				generated_at: '2026-12-17T00:00:00Z',
				persistent_session_id: sessionId,
				report: feedback
			}
		});
	});
	await page.route(`**/odi/db/sessions/${sessionId}`, (route) =>
		route.fulfill({ json: { session: reportSession(startDraft, feedback) } })
	);

	await Promise.all([
		page.waitForResponse('**/odi/db/login'),
		page.goto('/session/presentation')
	]);
	await page.getByRole('textbox', { name: '발표 제목' }).fill('두 슬라이드 발표');
	await expect(page.getByRole('button', { name: /강의실.*준비 중/ })).toBeDisabled();
	await expect(page.getByRole('button', { name: /학회 발표장.*준비 중/ })).toBeDisabled();
	await page.getByRole('button', { name: '세미나실' }).click();
	const questions = page.getByRole('slider', { name: '질의 응답 개수' });
	await expect(questions).toHaveValue('0');
	await questions.press('ArrowRight');
	const next = page.getByRole('button', { name: '다음 단계' });
	await next.click();
	await expect(page).toHaveURL(/\/session\/presentation\/upload$/);

	const pdf = await PDFDocument.create();
	pdf.addPage();
	pdf.addPage();
	await page.locator('input[type=file]').first().setInputFiles({
		name: slide.original_name,
		mimeType: 'application/pdf',
		buffer: Buffer.from(await pdf.save())
	});
	await next.click();
	await expect(page).toHaveURL(/\/session\/presentation\/AIsetup$/);
	await page.getByRole('button', { name: /일반 청중/ }).click();
	await next.click();
	await expect(page.getByText('질의 응답 개수 1')).toBeVisible();
	await page.getByRole('button', { name: '시작하기', exact: true }).click();

	const heading = (name) => page.getByRole('heading', { name, exact: true });
	await expect(heading('설정한 세션이 준비되었습니다')).toBeVisible();
	await expect(page.getByText(initialPin, { exact: true })).toBeVisible();
	expect(await page.evaluate(() => globalThis.__rehearTestHandoff?.[0]?.pin)).toBe(initialPin);
	const reportButton = page.getByRole('button', { name: '리포트 보러가기', exact: true });
	await expect(reportButton).toBeDisabled();
	await page.getByRole('button', { name: 'PIN 번호 다시 생성하기' }).click();
	await expect(page.getByText(pin, { exact: true })).toBeVisible();
	expect(cancelledPins).toEqual([initialPin]);
	await expect(reportButton).toHaveCount(0);
	await page.getByRole('button', { name: '다음 화면으로 이동하지 않나요?' }).click();
	await expect(page.getByRole('dialog')).toBeVisible();
	await page.keyboard.press('Escape');
	await expect(page.getByRole('dialog')).toBeHidden();
	expect(new Set(pinRequests).size).toBe(2);
	expect(startDraft.environment.question_count).toBe(1);
	preSession = { ...preSession, state: 'running', report_status: 'not_started' };
	await expect(heading('VR 세션을 진행 중입니다')).toBeVisible();
	preSession.report_status = 'queued';
	await expect(heading('리포트 생성 대기 중입니다')).toBeVisible();
	preSession.report_status = 'generating';
	await expect(heading('결과 리포트를 생성하고 있습니다')).toBeVisible();
	await expect(page.getByRole('button', { name: '리포트 보러가기' })).toBeDisabled();
	await page.getByRole('button', { name: '버튼이 활성화되지 않나요?' }).click();
	await expect(page.getByRole('dialog')).toBeVisible();
	await page.keyboard.press('Escape');
	await expect(page.getByRole('dialog')).toBeHidden();
	preSession.report_status = 'failed';
	await expect(heading('리포트를 생성하지 못했어요')).toBeVisible();
	await page.getByRole('button', { name: '리포트 생성 다시 시도' }).click();
	const retryDialog = page.getByRole('dialog');
	await expect(retryDialog).toBeVisible();
	expect(retries).toBe(0);
	await retryDialog.getByRole('button', { name: '다시 시도하기' }).click();
	await expect(heading('리포트 생성이 완료되었습니다!')).toBeVisible();
	await page.getByRole('link', { name: '리포트 보러가기' }).click();
	await expect(page).toHaveURL(`${baseURL}/report/${sessionId}`);
	await expect(heading(improvement)).toBeVisible();
	expect(retries).toBe(1);
});

function reportSession(template, feedback) {
	return {
		session_id: sessionId,
		user_id: account.id,
		state: 'completed',
		created_at: '2026-12-17T00:00:00Z',
		template,
		feedback
	};
}

const feedback = {
	version: 'presentation-report-v2',
	ai_insight: {
		improvements: [
			{
				title: improvement,
				description: '마지막 주장에 답변의 근거를 연결하세요.',
				action: '두 집단에서 같았던 조건을 한 문장으로 설명하세요.',
				evidence_ids: ['segment-2', 'qa-0', 'segment-3']
			}
		]
	},
	evidence: [
		{
			evidence_id: 'segment-2',
			source_step: 2,
			start_sec: 19,
			end_sec: 22,
			slide: 2,
			transcript_excerpt: finalStatement
		}
	],
	qa_feedback: {
		questions: [
			{
				question_index: 0,
				question: '비교 조건은 무엇이었나요?',
				answer,
				answer_quote: answerQuote,
				evidence_id: 'qa-0',
				evidence_ids: ['segment-2']
			}
		]
	}
};

test('English Q&A report displays overall and per-question grades without changing the saved answer', async t => {
	const { page } = await openWeb(t, { width: 1280, height: 900 });
	await page.addInitScript(() => localStorage.setItem('rehear.locale', 'en'));
	const qa = { score: 85, questions: [{ question_index: 0, question: 'Why three?', answer: 'For comparison.', scores: { understanding: 85, clarity: 85, evidence: 85 }, assessment_status: 'evaluated' }] };
	const data = reportSession({ type: 'presentation', environment: { title: 'English presentation' } }, { ...feedback, qa_feedback: qa });
	await page.route(`**/odi/db/sessions/${sessionId}`, route => route.fulfill({ json: { session: data } }));
	await page.route(`**/odi/db/sessions/${sessionId}/qa-audio`, route => route.fulfill({ json: { question_indices: [] } }));
	await page.goto(`/report/${sessionId}`);
	await page.getByRole('tab', { name: /Q&A/ }).click();
	await expect(page.locator('.qa-summary-copy')).toBeVisible();
	await expect(page.locator('.qa-question-tabs')).toContainText('Why three?');
	await expect(page.locator('.qa-question-tabs')).toContainText('Excellent');
	await expect(page.locator('.score-ring.qa').last()).toContainText('Excellent');
	await expect(page.getByText('For comparison.', { exact: true })).toBeVisible();
});

test('question intent follows its source segment, bookmarks persist, and the same question opens in practice', async (t) => {
	const { page } = await openWeb(t, { width: 1440, height: 900 });
	const saved = structuredClone(feedback);
	const question = saved.qa_feedback.questions[0];
	question.question_id = 'q0';
	question.source_steps = [2];
	question.intent = '비교 조건의 근거 확인';
	saved.timeline = [{ source_step: 2, time_sec: 19, end_sec: 22, title: '근거 구간', description: '비교 조건 설명', type: 'warning', evidence_ids: ['segment-2'], audience_gaze_ratio: 0.625 }];
	question.answer_speech_rate_sps = 4.5;
	saved.qa_feedback.answer_speed_score = 100;
	saved.qa_feedback.answer_speed_measured_count = 1;
	await page.route(`**/odi/db/sessions/${sessionId}`, (route) => route.fulfill({ json: { session: reportSession({ type: 'presentation' }, saved) } }));
	await page.route(`**/odi/db/sessions/${sessionId}/qa-audio`, (route) => route.fulfill({ json: { question_indices: [0] } }));
	const wav = Buffer.alloc(44 + 32000);
	wav.write('RIFF'); wav.writeUInt32LE(wav.length - 8, 4); wav.write('WAVEfmt ', 8);
	wav.writeUInt32LE(16, 16); wav.writeUInt16LE(1, 20); wav.writeUInt16LE(1, 22);
	wav.writeUInt32LE(16000, 24); wav.writeUInt32LE(32000, 28); wav.writeUInt16LE(2, 32); wav.writeUInt16LE(16, 34);
	wav.write('data', 36); wav.writeUInt32LE(32000, 40);
	await page.route(`**/odi/db/sessions/${sessionId}/qa-audio/0`, (route) => route.fulfill({ contentType: 'audio/wav', body: wav }));
	let keys = [];
	await page.route(`**/odi/db/sessions/${sessionId}/qa-bookmarks`, (route) => route.fulfill({ json: { question_keys: keys } }));
	await page.route(`**/odi/db/sessions/${sessionId}/qa-bookmarks/0`, (route) => {
		const bookmarked = route.request().method() === 'PUT';
		keys = bookmarked ? ['id:q0'] : [];
		return route.fulfill({ json: { question_key: 'id:q0', bookmarked } });
	});
	const runId = 'd6a7b87e-9fe8-42dc-8ebe-41370bce2881';
	await page.route('**/odi/coaching/practice/runs', (route) => {
		const input = route.request().postDataJSON();
		if (input.source_session_id !== sessionId || input.source_question_index !== 0 || input.metric_id !== 'qa_answer_structure') throw new Error('Wrong source question');
		return route.fulfill({ json: { run_id: runId } });
	});
	await page.route(`**/odi/coaching/practice/runs/${runId}`, (route) => route.fulfill({ json: { run_id: runId, metric_id: 'qa_answer_structure', source_session_id: sessionId, source_question_key: 'id:q0', source_question: { index: 0, key: 'id:q0', text: question.question }, stages: [] } }));
	await page.route('**/odi/coaching/practice/runs?**', (route) => route.fulfill({ json: { runs: [] } }));
	await page.route('**/odi/db/users/*/sessions?**', (route) => route.fulfill({ json: { sessions: [] } }));
	await page.route('**/odi/coaching/practice', (route) => route.fulfill({ json: { catalog: [{ id: 'qa_answer_structure', title: 'Q&A 답변 구조 강화', group: 'qa', task: '일반 훈련 질문', available: true }], attempts: [], progress: { metrics: {}, weekly_successes: 0, weekly_target: 5, completed_count: 0, total_seconds: 0 } } }));
	await page.goto(`/report/${sessionId}`);
	await page.getByRole('tab', { name: /타임라인/ }).click();
	await expect(page.getByText(question.intent, { exact: true })).toBeVisible();
	await expect(page.getByText('63%', { exact: true })).toBeVisible();
	await page.getByRole('tab', { name: /Q&A/ }).click();
	await expect(page.locator('audio[aria-label="내 답변 녹음"]')).toBeVisible();
	await expect.poll(() => page.locator('audio[aria-label="내 답변 녹음"]').evaluate(element => element.duration)).toBeCloseTo(1);
	await expect(page.getByText(/4\.5 음절\/초/)).toBeVisible();
	await page.getByRole('button', { name: '질문 즐겨찾기 추가' }).click();
	await expect(page.getByRole('button', { name: '질문 즐겨찾기 해제' })).toHaveAttribute('aria-pressed', 'true');
	await page.reload();
	await page.getByRole('tab', { name: /Q&A/ }).click();
	await page.getByRole('button', { name: '질문 즐겨찾기 해제' }).click();
	await expect(page.getByRole('button', { name: '질문 즐겨찾기 추가' })).toHaveAttribute('aria-pressed', 'false');
	await page.getByTestId('report-qa-exact-practice').click();
	await expect(page).toHaveURL(new RegExp(`/practice\\?run=${runId}`));
	await expect(page.locator('.recorder').getByText(`질문: ${question.question}`, { exact: false })).toBeVisible();
});

for (const width of [1280, 390]) {
	test(`opens the last statement and answer from an improvement at ${width}px`, async (t) => {
		const { page } = await openWeb(t, { width, height: 900 });
		await page.route(`**/odi/db/sessions/${sessionId}`, (route) =>
			route.fulfill({
				json: { session: reportSession({ type: 'presentation' }, feedback) }
			})
		);
		await page.goto(`/report/${sessionId}`);
		const item = page.getByRole('article').filter({ hasText: improvement });
		await expect(item).toBeVisible();
		await item.getByText('근거 보기').click();
		await expect(item.getByText(finalStatement)).toBeVisible();
		await expect(item.getByText(answerQuote, {exact:true})).toBeVisible();
		await expect(item.getByText(answer, {exact:true})).toHaveCount(0);
		await expect(item.getByText('연결된 근거를 불러올 수 없습니다.')).toBeVisible();
		const nextAction = item.getByText('두 집단에서 같았던 조건을 한 문장으로 설명하세요.');
		await expect(nextAction).toBeHidden();
		await item.getByText('다음 행동', { exact: true }).click();
		await expect(nextAction).toBeVisible();
	});
}


test('shows partial report evidence, measured timing and a single safe retry', async (t) => {
	const { page } = await openWeb(t, {width: 390, height: 900});
	const saved = structuredClone(feedback);
	saved.score = {overall_score: 82, presenter_percentile: null, presenter_percentile_reason: 'insufficient_comparison_data'};
	saved.qa_feedback.answer_speed_score = null;
	saved.qa_feedback.answer_speed_reason = 'criteria_not_configured';
	saved.evaluation = {status:'partial', narrative_status:'complete', evaluated_questions:1, unassessable_questions:0, pending_questions:1, retryable:true};
	saved.qa_feedback.questions[0] = {...saved.qa_feedback.questions[0], assessment_status:'evaluated', evidence_ids:['qa-0'],
		scores:{understanding:75,clarity:100,evidence:50}, question_start_sec:22.1,question_end_sec:28.2,
		answer_start_sec:30.2,answer_end_sec:39.8,time_sec:30.2,answer_duration_sec:7.5};
	saved.qa_feedback.questions.push({question_index:1,question:'다른 사례는 무엇인가요?',answer:'두 번째 실제 답변입니다.',
		assessment_status:'failed',assessment_reason:'invalid_citation',assessment_retryable:true,scores:null});
	let retries = 0;
	await page.route(`**/odi/db/sessions/${sessionId}`, route => route.fulfill({json:{session:{...reportSession({type:'presentation'},saved),report_retry_pin:pin}}}));
	await page.route(`**/odi/db/pre-sessions/${pin}/report/retry`, async route => {
		retries++;
		saved.evaluation.status = 'retrying';
		await new Promise(resolve => setTimeout(resolve, 750));
		saved.evaluation = {...saved.evaluation,status:'complete',evaluated_questions:2,pending_questions:0,retryable:false};
		saved.qa_feedback.questions[1] = {...saved.qa_feedback.questions[1],assessment_status:'evaluated',assessment_reason:null,
			scores:{understanding:50,clarity:75,evidence:75},evidence_id:'qa-1',evidence_ids:['qa-1'],answer_quote:'두 번째 실제 답변'};
		return route.fulfill({json:{persistent_session_id:sessionId,report:saved}});
	});
	await page.goto(`/report/${sessionId}`);
	await expect(page.locator('.evaluation-notice')).toHaveAttribute('data-assessment-status','partial');
	await expect(page.locator('.hero-score').getByText('비교 표본 부족')).toBeVisible();
	await page.getByRole('tab',{name:/Q&A/}).click();
	const detail = page.locator('article.qa-detail-card');
	await expect(page.getByText('평가 기준 준비 중')).toBeVisible();
	await expect(detail.getByText('이 답변의 음성은 재생할 수 없습니다.')).toBeVisible();
	await expect(detail.locator('header time')).toHaveText('00:22–00:28');
	await expect(detail.locator('.answer-title span')).toContainText('00:30–00:39');
	await detail.getByText('근거 보기').click();
	await expect(detail.getByRole('blockquote')).toHaveText(answerQuote);
	await page.locator('.qa-question-tabs button').nth(1).click();
	await expect(detail.getByText('답변 평가의 근거를 확인하지 못했습니다.')).toBeVisible();
	await expect(detail.getByText('두 번째 실제 답변입니다.')).toBeVisible();
	await page.getByRole('button',{name:'누락 평가 다시 시도'}).click();
	await expect(page.getByRole('button',{name:'재평가 중'})).toBeDisabled();
	await expect(detail.getByText('두 번째 실제 답변입니다.')).toBeVisible();
	await expect(page.locator('.evaluation-notice')).toHaveCount(0);
	await expect(page.locator('.qa-assessment-count')).toHaveText('2개 중 2개 문항 평가 완료');
	await expect(detail.locator('.question-scores strong').first()).toContainText('50');
	await page.locator('.qa-question-tabs button').first().click();
	await expect(detail.locator('.question-scores strong').first()).toContainText('75');
	expect(retries).toBe(1);
});
