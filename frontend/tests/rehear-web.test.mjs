import { after, before, test } from 'node:test';
import { expect as playwrightExpect } from '@playwright/test';
import { PDFDocument } from 'pdf-lib';
import { chromium } from 'playwright';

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
	return { page, user };
}

test('shows the selected question count and follows report generation through retry', async (t) => {
	const { page, user } = await openWeb(t, { width: 1280, height: 900 });
	const initialPin = '1580';
	let preSession = { pin_code: initialPin, state: 'waiting', session_id: null };
	let startDraft;
	const pinRequests = [];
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
		return route.fulfill({ json: { pin_code: pinCode, pre_session: preSession } });
	});
	await page.route(`**/odi/db/pre-sessions/${initialPin}`, (route) =>
		route.fulfill({ json: { pre_session: { ...preSession, pin_code: initialPin } } })
	);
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
	const reportButton = page.getByRole('button', { name: '리포트 보러가기', exact: true });
	await expect(reportButton).toBeDisabled();
	await page.getByRole('button', { name: 'PIN 번호 다시 생성하기' }).click();
	await expect(page.getByText(pin, { exact: true })).toBeVisible();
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
				evidence_id: 'qa-0',
				evidence_ids: ['segment-2']
			}
		]
	}
};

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
		await expect(item.getByText(answer)).toBeVisible();
		await expect(item.getByText('연결된 근거를 불러올 수 없습니다.')).toBeVisible();
		const nextAction = item.getByText('두 집단에서 같았던 조건을 한 문장으로 설명하세요.');
		await expect(nextAction).toBeHidden();
		await item.getByText('다음 행동', { exact: true }).click();
		await expect(nextAction).toBeVisible();
	});
}
