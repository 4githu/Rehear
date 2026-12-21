import { beforeEach, describe, expect, it, vi } from 'vitest';

const harness = vi.hoisted(() => ({
	draft: null as any,
	writes: [] as Array<{ path: string; payload: any }>,
	failPublish: false,
	missingManifest: false,
	missingPreparedTemplate: false,
	beforePublish: null as (() => void) | null
}));
vi.mock('$app/navigation', () => ({ goto: vi.fn() }));
vi.mock('$lib/config/api', () => ({ API_BASE: 'https://backend.test' }));
vi.mock('./odiuser', () => ({ odiuser: { get: () => ({ user_id: 'owner' }) } }));
vi.mock('./template', () => ({ template: {
	get: () => harness.draft,
	set: (value: any) => { harness.draft = value; }
} }));
vi.mock('firebase/storage', () => ({
	ref: (_: unknown, path: string) => path,
	uploadBytes: vi.fn(async () => undefined),
	deleteObject: vi.fn(async () => undefined),
	getDownloadURL: async (path: string) => `https://storage.test/${path}`
}));
vi.mock('firebase/database', () => ({
	ref: (_: unknown, path: string) => path,
	set: async (path: string, payload: any) => {
		harness.beforePublish?.();
		if (harness.failPublish) throw new Error('publish failed');
		harness.writes.push({ path, payload });
	},
	remove: vi.fn(), update: vi.fn(), onValue: vi.fn()
}));
vi.mock('$lib/firebase/client', () => ({ firebaseDatabase: () => ({}), firebaseStorage: () => ({}) }));

import { session } from './session';

let requests: Array<{ url: string; body: any }>;
beforeEach(() => {
	session.clear();
	harness.writes = [];
	harness.failPublish = false;
	harness.missingManifest = false;
	harness.missingPreparedTemplate = false;
	harness.beforePublish = null;
	harness.draft = {
		type: 'presentation',
		environment: { title: 'Selected presentation', language: '한국어', duration_minutes: 3, place: '세미나실' },
		audience: { audience_count: 6, expertise_level: '중간', interest_level: '높음' },
		files: { slide: { storage_path: 'storage/odi/users/owner/slides.pdf', page_count: 1,
			image_manifest_path: 'storage/odi/users/owner/manifest.json' } }
	};
	requests = [];
	vi.stubGlobal('createImageBitmap', async () => ({ width: 1, height: 1, close() {} }));
	vi.stubGlobal('document', { createElement: () => ({ width: 1, height: 1,
		getContext: () => ({ drawImage() {} }), toBlob: (callback: (blob: Blob) => void) => callback(new Blob(['image'], { type: 'image/jpeg' }))
	}) });
	vi.stubGlobal('fetch', vi.fn(async (url: string, options?: RequestInit) => {
		if (url.includes('/odi/files/read')) {
			if (url.includes('manifest.json')) return Response.json({ page_count: 1, images: harness.missingManifest ? [] : [{ index: 1, storage_path: 'storage/odi/users/owner/image_1.png' }] });
			if (url.includes('image_1.png')) return new Response('image');
			return new Response('PDF');
		}
		const body = JSON.parse(options?.body as string);
		requests.push({ url, body });
		if (url.endsWith('/state')) return Response.json({ pre_session: { pin_code: '8732', state: 'cancelled' } });
		return Response.json({
			pin_code: '8732', pre_session: { pin_code: '8732', state: 'waiting', session_id: null },
			...(harness.missingPreparedTemplate ? {} : { template: { template: structuredClone(body.template) } })
		});
	}));
});

describe.each(['experience', 'regular'])('%s Unity handoff', (mode) => {
	it.each(Array.from({ length: 7 }, (_, i) => i + 4))('preserves %i listeners in PIN and Firebase', async (count) => {
		harness.draft.audience.audience_count = count;
		harness.beforePublish = () => expect(session.get().pin_code).toBeNull();
		if (mode === 'experience') await session.startExperiencePresentation();
		else await session.startFromCurrentTemplate();
		expect(requests).toHaveLength(1);
		expect(requests[0].body.template.audience.audience_count).toBe(count);
		expect(requests[0].body.template.environment.title).toBe('Selected presentation');
		expect(harness.writes[0].path).toBe('presentation_data/8732');
		expect(harness.writes[0].payload.page_3.audience_scale).toBe(count);
		expect(harness.writes[0].payload.status).toBe('ready');
		expect(session.get().pin_code).toBe('8732');
		expect(session.get().pre_session?.state).toBe('waiting');
		expect(requests.some((r) => r.url.endsWith('/finish'))).toBe(false);
	});
});

it.each([3, 11, 50])('requires a valid new choice for a previous %i-listener template', async (count) => {
	harness.draft.audience.audience_count = count;
	await expect(session.startFromCurrentTemplate()).rejects.toThrow('4~10');
	expect(requests).toHaveLength(0);
	expect(harness.writes).toHaveLength(0);
});

it.each([[0.5, 30], [1.5, 90], [2.5, 150], [5, 300]])('publishes %s minutes as exactly %i seconds', async (minutes, seconds) => {
	harness.draft.environment.duration_minutes = minutes;
	await session.startFromCurrentTemplate();
	expect(harness.writes[0].payload.page_1.duration_seconds).toBe(seconds);
});

it('uses the prepared canonical duration and language for Firebase', async () => {
	harness.draft.environment.duration_seconds = 90;
	harness.draft.environment.speech_language = 'en-US';
	await session.startFromCurrentTemplate();
	expect(harness.writes[0].payload.page_1).toMatchObject({ duration_seconds:90, duration_minutes:1.5, used_language:'en' });
});

it('does not display a usable PIN if Firebase publishing fails', async () => {
	harness.failPublish = true;
	await expect(session.startExperiencePresentation()).rejects.toThrow('publish failed');
	expect(session.get().pin_code).toBeNull();
	expect(requests.at(-1)?.body.state).toBe('cancelled');
});

it('rejects an incomplete page manifest before displaying a PIN', async () => {
	harness.missingManifest = true;
	await expect(session.startFromCurrentTemplate()).rejects.toThrow(/슬라이드/);
	expect(session.get().pin_code).toBeNull();
	expect(harness.writes).toHaveLength(0);
	expect(requests.at(-1)?.body.state).toBe('cancelled');
});

it('rejects a PIN response without a prepared presentation snapshot', async () => {
	harness.missingPreparedTemplate = true;
	await expect(session.startFromCurrentTemplate()).rejects.toThrow(/세션/);
	expect(session.get().pin_code).toBeNull();
	expect(harness.writes).toHaveLength(0);
	expect(requests.at(-1)?.body.state).toBe('cancelled');
});

it('prevents an unsupported environment or interview from issuing a PIN', async () => {
	harness.draft.environment.place = '학회 발표장';
	await expect(session.startFromCurrentTemplate()).rejects.toThrow('세미나실');
	harness.draft.type = 'interview';
	await expect(session.startFromCurrentTemplate()).rejects.toThrow('준비 중');
	expect(requests).toHaveLength(0);
});

it('uses a new request ID when the user clears and regenerates the PIN', async () => {
	await session.startExperiencePresentation();
	const first = requests[0].body.request_id;
	session.clear();
	await session.startExperiencePresentation();
	expect(requests[1].body.request_id).not.toBe(first);
});

it('restores a published PIN after reload without starting or republishing it', async () => {
	const stored = new Map<string, string>();
	vi.stubGlobal('sessionStorage', {
		getItem: (key: string) => stored.get(key) ?? null,
		setItem: (key: string, value: string) => stored.set(key, value),
		removeItem: (key: string) => stored.delete(key)
	});
	await session.startFromCurrentTemplate();
	const saved = [...stored.entries()];
	session.clear();
	for (const [key, value] of saved) stored.set(key, value);
	const fetchStatus = vi.fn(async () => Response.json({ pre_session: { pin_code: '8732', state: 'running' } }));
	vi.stubGlobal('fetch', fetchStatus);
	await expect(session.restorePreparedPin()).resolves.toBe(true);
	expect(session.get().pin_code).toBe('8732');
	expect(session.get().pre_session?.state).toBe('running');
	expect(fetchStatus).toHaveBeenCalledExactlyOnceWith('https://backend.test/odi/db/pre-sessions/8732', { credentials: 'include' });
	expect(harness.writes).toHaveLength(1);
	session.clear();
	vi.unstubAllGlobals();
});

it('does not restore another account’s prepared PIN', async () => {
	const read = vi.fn(() => JSON.stringify({ userId: 'other-owner', pin: '8732', origin: 'initial' }));
	const forget = vi.fn();
	vi.stubGlobal('sessionStorage', { getItem: read, removeItem: forget });
	const fetchStatus = vi.fn();
	vi.stubGlobal('fetch', fetchStatus);
	await expect(session.restorePreparedPin()).resolves.toBe(false);
	expect(fetchStatus).not.toHaveBeenCalled();
	expect(forget).toHaveBeenCalledOnce();
	vi.unstubAllGlobals();
});

it.each(['ready', 'failed'] as const)('polls through report generation until %s', async (status) => {
	const pending = { pin_code: '8732', state: 'running', session_id: null };
	const terminal = status === 'ready'
		? { ...pending, state: 'finished', session_id: 'session-1', report_status: status }
		: { ...pending, report_status: status };
	const getStatus = vi.fn()
		.mockResolvedValueOnce(Response.json({ pre_session: { ...pending, report_status: 'queued' } }))
		.mockResolvedValueOnce(Response.json({ pre_session: { ...pending, report_status: 'generating' } }))
		.mockResolvedValueOnce(Response.json({ pre_session: terminal }));
	vi.stubGlobal('fetch', getStatus);

	await expect(session.pollUntilFinished('8732', 0, 1000)).resolves.toEqual(terminal);
	expect(session.get().pre_session).toEqual(terminal);
	expect(session.get().polling).toBe(false);
	expect(getStatus).toHaveBeenCalledTimes(3);
});

it('keeps a new PIN when the previous poll responds late', async () => {
	await session.startFromCurrentTemplate();
	let respond!: (response: Response) => void;
	const previousResponse = new Promise<Response>((resolve) => {
		respond = resolve;
	});
	const originalFetch = globalThis.fetch;
	vi.stubGlobal('fetch', vi.fn()
		.mockReturnValueOnce(previousResponse)
		.mockImplementation(async (url: string, options?: RequestInit) => url.includes('/odi/files/read') ? originalFetch(url, options) : Response.json({
			pin_code: '2345',
			pre_session: { pin_code: '2345', state: 'waiting', session_id: null },
			template: { template: harness.draft }
		})));

	const oldPoll = session.pollUntilFinished('8732');
	session.clear();
	await session.startFromCurrentTemplate();
	respond(Response.json({
		pre_session: { pin_code: '8732', state: 'finished', session_id: 'previous-session' }
	}));

	await expect(oldPoll).resolves.toBeNull();
	expect(session.get().pin_code).toBe('2345');
	expect(session.get().pre_session?.session_id).toBeNull();
});
