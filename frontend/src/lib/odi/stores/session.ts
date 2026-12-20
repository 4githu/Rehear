// src/lib/odi/stores/session.ts

import { withTemplateMutation } from '../domain/templateMutation';
import { audienceCountDefault, isAudienceCount } from '../domain/audienceCount';
import { isSupportedPresentationPlace } from '../domain/presentationEnvironment';
import { API_BASE as API } from '$lib/config/api';

import { get, writable } from 'svelte/store';
import { goto } from '$app/navigation';
import { odiuser, type JsonObject } from './odiuser';
import { template, type OdiTemplate } from './template';
import {
	deletePresentationData,
	publishPresentationData
} from '$lib/odi/firebase/session-materials';

export type PreSessionState = 'waiting' | 'running' | 'finished' | 'expired' | 'cancelled';
type PinOrigin = 'initial' | 'regenerated';

export type OdiPreSession = {
	pin_code: string;
	template_id: string;
	session_id: string | null;
	state: PreSessionState;
	expires_at: string;
	created_at: string;
	template_snapshot?: OdiTemplate | null;
	report_status?: 'not_started' | 'queued' | 'generating' | 'ready' | 'failed';
	report_error?: string | null;
	provisional_scores?: { source_segment_count: number; overall_score: number; engagement: number; clarity: number; credibility: number } | null;
};

export type OdiSessionState = 'running' | 'completed' | 'failed' | 'cancelled';

export type OdiSession = {
	session_id: string;
	user_id: string;
	template_id: string | null;
	template: JsonObject;
	feedback: JsonObject | null;
	state: OdiSessionState;
	started_at: string | null;
	ended_at: string | null;
	created_at: string;
	updated_at: string;
	comparison?: JsonObject;
	report_retry_pin?: string | null;
};

export type OdiFileBundle = {
	file_bundle_id: string;
	file_bundle_path: string;
	expires_at: string;
	files: JsonObject;
};

export type EvcReportFinishPayload = {
	request_id: string;
	planned_seconds?: number;
	qa_seconds?: number;
};

export type SessionMediaInput = {
	video_url: string;
	title?: string;
	source?: 'demo' | 'recording' | 'upload' | 'external';
};

type SessionStoreState = {
	pin_code: string | null;
	pinOrigin: PinOrigin;
	pre_session: OdiPreSession | null;
	current_session: OdiSession | null;
	sessions: OdiSession[];
	file_bundle: OdiFileBundle | null;
	polling: boolean;
};

const initialState: SessionStoreState = {
	pin_code: null,
	pinOrigin: 'initial',
	pre_session: null,
	current_session: null,
	sessions: [],
	file_bundle: null,
	polling: false
};

const store = writable<SessionStoreState>(initialState);
let pollingGeneration = 0;
const preparedPinKey = 'rehear.prepared-pin.v1';

function rememberPreparedPin(userId: string, pin: string, origin: PinOrigin) {
	try {
		globalThis.sessionStorage?.setItem(preparedPinKey, JSON.stringify({ userId, pin, origin }));
	} catch {
		// The in-memory flow remains usable when browser storage is disabled.
	}
}

function forgetPreparedPin() {
	try { globalThis.sessionStorage?.removeItem(preparedPinKey); } catch {}
}

function readPreparedPin(): { userId: string; pin: string; origin: PinOrigin } | null {
	try {
		const saved = JSON.parse(globalThis.sessionStorage?.getItem(preparedPinKey) ?? 'null');
		if (saved && typeof saved.userId === 'string' && typeof saved.pin === 'string' && /^\d{4}$/.test(saved.pin) &&
			(saved.origin === 'initial' || saved.origin === 'regenerated')) return saved;
	} catch {}
	return null;
}

async function fetchJson(res: Response) {
	const data = await res.json().catch(() => null);

	if (!res.ok) {
		const rawMessage = data?.detail?.message ?? data?.detail ?? data?.message ?? '요청 실패';
		const message = typeof rawMessage === 'string' ? rawMessage : JSON.stringify(rawMessage);
		throw new Error(message);
	}

	return data;
}

function sleep(ms: number) {
	return new Promise((resolve) => setTimeout(resolve, ms));
}

async function ensureSessionContext() {
	let user = odiuser.get();

	if (user === null) {
		const access = await odiuser.checkAccess();
		user = access.user;
	}

	if (user === null) {
		throw new Error('로그인 정보를 확인하지 못했습니다. 다시 로그인해 주세요.');
	}

	let currentTemplate = template.get();

	if (currentTemplate === null) {
		currentTemplate = template.loadFromRecent();
	}

	if (currentTemplate === null) {
		throw new Error('저장된 발표 설정을 찾지 못했습니다. 발표 설정 화면에서 다시 확인해 주세요.');
	}

	return { user, currentTemplate };
}

let startRequestId = '';
let startFingerprint = '';
export const session = {
	subscribe: store.subscribe,

	get() {
		return get(store);
	},

	clear() {
		pollingGeneration += 1;
		store.set(initialState);
		startRequestId = '';
		startFingerprint = '';
		forgetPreparedPin();
	},

	async restorePreparedPin() {
		const saved = readPreparedPin();
		if (!saved) return false;
		const user = odiuser.get() ?? (await odiuser.checkAccess()).user;
		if (!user || user.user_id !== saved.userId) {
			forgetPreparedPin();
			return false;
		}
		const preSession = await this.refreshPreSession(saved.pin);
		store.update(state => ({ ...state, pinOrigin: saved.origin }));
		return Boolean(preSession);
	},

	async saveCurrentTemplateForHandoff() {
		await ensureSessionContext();
		return template.saveToRecent();
	},

	async startFromCurrentTemplate(expires_minutes = 30, pinOrigin: PinOrigin = 'initial') {
		return withTemplateMutation(async () => {
			const { user } = await ensureSessionContext();

			const draft = template.get();
			if (draft?.type === 'interview') throw new Error('면접 VR 연습은 준비 중입니다.');
			if (draft?.type === 'presentation' && !isSupportedPresentationPlace(draft.environment.place)) throw new Error('지원되는 발표 환경인 세미나실을 선택해 주세요.');
			if (draft?.type === 'presentation' && !isAudienceCount(draft.audience?.audience_count === undefined ? audienceCountDefault : draft.audience.audience_count)) {
				throw new Error('청중 규모를 4~10명으로 다시 선택해 주세요.');
			}
			const fingerprint = JSON.stringify(draft);
			if (startFingerprint !== fingerprint) {
				startRequestId = crypto.randomUUID();
				startFingerprint = fingerprint;
			}

			const res = await fetch(`${API}/odi/db/pre-sessions/start`, {
				method: 'POST',
				credentials: 'include',
				headers: {
					'Content-Type': 'application/json'
				},
				body: JSON.stringify({
					user_id: user.user_id,
					template: draft,
					template_id: draft?.id,
					request_id: startRequestId,
					expires_minutes
				})
			});

			const data = await fetchJson(res);
			const preSession = data.pre_session as OdiPreSession;

			if (data.template?.template) {
				template.set(data.template.template);
			}

			const preparedTemplate = data.template?.template;
			if (draft?.type === 'presentation') {
				try {
					if (preparedTemplate?.type !== 'presentation') throw new Error('서버에서 준비된 발표 세션을 받지 못했습니다.');
					await publishPresentationData(String(data.pin_code), preparedTemplate);
				} catch (error) {
					await this.updatePreSessionState(String(data.pin_code), 'cancelled').catch(
						() => undefined
					);
					// Cancellation updates the store too: hide that unusable PIN and
					// let a retry issue a fresh request rather than reuse a cancelled PIN.
					this.clear();
					throw error;
				}
			}

			// Firebase 행까지 준비된 뒤에만 PIN을 노출합니다. XR이 PIN으로 조회할 때
			// 아직 데이터가 없는 경쟁 상태를 만들지 않습니다.
			store.update((state) => ({
				...state,
				pin_code: data.pin_code,
				pinOrigin,
				pre_session: preSession,
				current_session: null,
				file_bundle: data.file_bundle ?? null
			}));
			rememberPreparedPin(user.user_id, String(data.pin_code), pinOrigin);

			return preSession;
		});
	},

	async startExperiencePresentation(expires_minutes = 30, pinOrigin: PinOrigin = 'initial') {
		const { currentTemplate } = await ensureSessionContext();
		if (currentTemplate.type !== 'presentation' || !currentTemplate.files.slide?.storage_path) {
			throw new Error('발표 자료와 청중 설정을 먼저 완료해주세요.');
		}
		// Experience uses the same immutable PIN and Firebase handoff as regular VR.
		return this.startFromCurrentTemplate(expires_minutes, pinOrigin);
	},

	async regeneratePin(experience: boolean) {
		const previous = get(store).pre_session;
		if (previous?.state === 'waiting') {
			await this.updatePreSessionState(previous.pin_code, 'cancelled');
			await deletePresentationData(previous.pin_code).catch(error => console.warn('취소한 Firebase 발표 데이터를 정리하지 못했습니다.', error));
		}
		this.clear();
		return experience ? this.startExperiencePresentation(30, 'regenerated') : this.startFromCurrentTemplate(30, 'regenerated');
	},

	async refreshPreSession(pinCode?: string) {
		const current = get(store);
		const targetPin = pinCode ?? current.pin_code;
		const generation = pollingGeneration;

		if (!targetPin) {
			throw new Error('조회할 pin_code가 없습니다.');
		}

		const res = await fetch(`${API}/odi/db/pre-sessions/${targetPin}`, {
			credentials: 'include'
		});

		const data = await fetchJson(res);
		const preSession = data.pre_session as OdiPreSession;

		if (generation === pollingGeneration) {
			store.update((state) => ({
				...state,
				pin_code: preSession.pin_code,
				pinOrigin: state.pin_code === preSession.pin_code ? state.pinOrigin : 'initial',
				pre_session: preSession
			}));
		}

		return preSession;
	},

	async updatePreSessionState(pinCode: string, nextState: PreSessionState) {
		const res = await fetch(`${API}/odi/db/pre-sessions/${pinCode}/state`, {
			method: 'PUT',
			credentials: 'include',
			headers: {
				'Content-Type': 'application/json'
			},
			body: JSON.stringify({
				state: nextState
			})
		});

		const data = await fetchJson(res);
		const preSession = data.pre_session as OdiPreSession;

		store.update((state) => ({
			...state,
			pin_code: preSession.pin_code,
			pre_session: preSession
		}));

		return preSession;
	},

	async pollUntilFinished(pinCode?: string, intervalMs = 1500, timeoutMs = 30 * 60 * 1000) {
		const generation = ++pollingGeneration;
		const startedAt = Date.now();
		let handoffCleared = false;

		store.update((state) => ({
			...state,
			polling: true
		}));

		try {
			while (generation === pollingGeneration && get(store).polling) {
				if (Date.now() - startedAt >= timeoutMs) {
					throw new Error(
						'분석 완료를 기다리는 시간이 길어지고 있습니다. 잠시 후 다시 시도해 주세요.'
					);
				}

				const preSession = await this.refreshPreSession(pinCode);
				if (generation !== pollingGeneration) return null;

				if (
					preSession.report_status === 'failed' ||
					preSession.state === 'expired' ||
					preSession.state === 'cancelled'
				) {
					return preSession;
				}

				if (preSession.state === 'finished' && preSession.session_id) {
					if (!handoffCleared) {
						handoffCleared = true;
						await deletePresentationData(preSession.pin_code).catch((error) => {
							console.warn('완료된 Firebase 발표 데이터를 삭제하지 못했습니다.', error);
						});
					}
					// Older sessions may not have a report job. Keep their report accessible.
					if (preSession.report_status !== 'queued' && preSession.report_status !== 'generating') {
						return preSession;
					}
				}

				await sleep(intervalMs);
			}

			return null;
		} finally {
			if (generation === pollingGeneration) {
				store.update((state) => ({
					...state,
					polling: false
				}));
			}
		}
	},

	stopPolling() {
		pollingGeneration += 1;
		store.update((state) => ({
			...state,
			polling: false
		}));
	},

	async finishPreSession(pinCode: string, feedback: JsonObject) {
		const user = odiuser.get();

		if (user === null) {
			throw new Error('ODI 유저가 없습니다.');
		}

		const res = await fetch(`${API}/odi/db/pre-sessions/${pinCode}/finish`, {
			method: 'POST',
			credentials: 'include',
			headers: {
				'Content-Type': 'application/json'
			},
			body: JSON.stringify({
				user_id: user.user_id,
				feedback
			})
		});

		const data = await fetchJson(res);
		await deletePresentationData(pinCode).catch((error) => {
			console.warn('완료된 Firebase 발표 데이터를 삭제하지 못했습니다.', error);
		});

		store.update((state) => ({
			...state,
			pin_code: data.pre_session?.pin_code ?? state.pin_code,
			pre_session: data.pre_session,
			current_session: data.session
		}));

		return data.session as OdiSession;
	},

	async finishEvcPresentation(
		evcSessionId: string,
		evcToken: string,
		payload: EvcReportFinishPayload
	) {
		const res = await fetch(`${API}/odi/xreal_rehear/evc/sessions/${evcSessionId}/finish`, {
			method: 'POST',
			headers: {
				'Content-Type': 'application/json',
				'X-EVC-Session-Token': evcToken
			},
			body: JSON.stringify(payload)
		});
		return fetchJson(res);
	},

	async getEvcReportStatus(evcSessionId: string, evcToken: string) {
		const res = await fetch(`${API}/odi/xreal_rehear/evc/sessions/${evcSessionId}/report`, {
			headers: { 'X-EVC-Session-Token': evcToken }
		});
		return fetchJson(res);
	},

	async retryReport(pinCode: string, plannedSeconds = 0, qaSeconds = 0, requestId: string = crypto.randomUUID()) {
		const res = await fetch(`${API}/odi/db/pre-sessions/${pinCode}/report/retry`, {
			method: 'POST',
			credentials: 'include',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify({
				request_id: requestId,
				planned_seconds: plannedSeconds,
				qa_seconds: qaSeconds
			})
		});
		return fetchJson(res);
	},

	async getReport(sessionId: string) {
		await odiuser.requireUser();

		const res = await fetch(`${API}/odi/db/sessions/${sessionId}`, {
			credentials: 'include'
		});

		const data = await fetchJson(res);
		const currentSession = {
			...(data.session as OdiSession),
			comparison: data.comparison ?? undefined
		} as OdiSession;

		store.update((state) => ({
			...state,
			current_session: currentSession
		}));

		return currentSession;
	},

	async updateSessionMedia(sessionId: string, media: SessionMediaInput) {
		const res = await fetch(`${API}/odi/db/sessions/${sessionId}/media`, {
			method: 'PUT',
			credentials: 'include',
			headers: { 'Content-Type': 'application/json' },
			body: JSON.stringify(media)
		});

		const data = await fetchJson(res);
		const updatedSession = data.session as OdiSession;
		store.update((state) => ({
			...state,
			current_session:
				state.current_session?.session_id === sessionId ? updatedSession : state.current_session,
			sessions: state.sessions.map((item) =>
				item.session_id === sessionId ? updatedSession : item
			)
		}));

		return updatedSession;
	},

	async uploadSessionVideo(sessionId: string, file: File) {
		const formData = new FormData();
		formData.append('file', file);

		const res = await fetch(`${API}/odi/db/sessions/${sessionId}/media/upload`, {
			method: 'POST',
			credentials: 'include',
			body: formData
		});

		const data = await fetchJson(res);
		const updatedSession = data.session as OdiSession;
		store.update((state) => ({
			...state,
			current_session:
				state.current_session?.session_id === sessionId ? updatedSession : state.current_session,
			sessions: state.sessions.map((item) =>
				item.session_id === sessionId ? updatedSession : item
			)
		}));

		return updatedSession;
	},

	async getTranscript(sessionId: string) {
		const res = await fetch(`${API}/odi/db/sessions/${sessionId}/transcript`, {
			credentials: 'include'
		});
		return fetchJson(res);
	},

	async deleteSourceData(sessionId: string) {
		const res = await fetch(`${API}/odi/db/sessions/${sessionId}/source-data`, {
			method: 'DELETE',
			credentials: 'include'
		});
		return fetchJson(res);
	},

	async listAllSessions() {
		const user = await odiuser.requireUser();
		const records: OdiSession[] = [];
		for (let offset = 0; ; offset += 200) {
			const res = await fetch(
				`${API}/odi/db/users/${user.user_id}/sessions?limit=200&offset=${offset}`,
				{ credentials: 'include' }
			);
			const batch = (await fetchJson(res)).sessions as OdiSession[];
			records.push(...batch);
			if (batch.length < 200) break;
		}
		return [...new Map(records.map((row) => [row.session_id, row])).values()];
	},

	async listMySessions(limit = 20) {
		const user = await odiuser.requireUser();

		const res = await fetch(`${API}/odi/db/users/${user.user_id}/sessions?limit=${limit}`, {
			credentials: 'include'
		});

		const data = await fetchJson(res);
		const sessions = data.sessions as OdiSession[];

		store.update((state) => ({
			...state,
			sessions
		}));

		return sessions;
	},

	async openReport(sessionId: string, path = `/report/${sessionId}`) {
		await this.getReport(sessionId);
		goto(path);
	},

	async deleteSession(sessionId: string) {
		await odiuser.requireUser();

		const res = await fetch(`${API}/odi/db/sessions/${sessionId}`, {
			method: 'DELETE',
			credentials: 'include'
		});
		await fetchJson(res);
		store.update((state) => ({
			...state,
			sessions: state.sessions.filter((item) => item.session_id !== sessionId),
			current_session:
				state.current_session?.session_id === sessionId ? null : state.current_session
		}));
	}
};
