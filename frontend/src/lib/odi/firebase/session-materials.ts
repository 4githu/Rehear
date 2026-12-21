import { deleteObject, getDownloadURL, ref as storageRef, uploadBytes } from 'firebase/storage';
import { onValue, ref as databaseRef, remove, set, update } from 'firebase/database';
import { firebaseDatabase, firebaseStorage } from '$lib/firebase/client';
import type { PresentationTemplate, OdiFileRef } from '$lib/odi/stores/template';
import { API_BASE as API } from '$lib/config/api';
import { presentationDurationSeconds } from '$lib/odi/utils/duration';


export type PresentationFirebaseData = {
	created_at: string;
	file_bundle_id?: string;
	page_1: {
		duration_minutes: number;
		duration_seconds: number;
		environment_type: string;
		presentation_purpose: string;
		presentation_title: string;
		qa_count: number;
		used_language: string;
	};
	page_2: {
		paper_pdf_path: string | null;
		presentation_script_content: string;
		slide_image: { image_len: number; image_urls: string[] };
		slide_pdf_path: string;
	};
	page_3: {
		audience_expertise: string;
		audience_interest: string;
		audience_scale: number;
		audience_type: string;
	};
	status: string;
};

type SlideManifest = {
	page_count: number;
	images?: Array<{ index: number; storage_path: string }>;
};

const presentationPath = (pinCode: string) => `presentation_data/${pinCode}`;

async function readBackendFile(path: string): Promise<Blob> {
	if (!path.startsWith('storage/odi/users/')) {
		throw new Error(
			'이전 데모 자료의 원본 파일을 찾을 수 없습니다. 자료 업로드 화면에서 슬라이드와 논문을 다시 업로드한 뒤 세션을 시작해주세요.'
		);
	}

	const response = await fetch(`${API}/odi/files/read?path=${encodeURIComponent(path)}`, {
		credentials: 'include'
	});
	if (!response.ok) {
		const body = await response.json().catch(() => null);
		throw new Error(body?.detail ?? `세션 파일을 읽지 못했습니다: ${path}`);
	}
	return response.blob();
}

async function uploadBackendFile(path: string, firebasePath: string, uploaded: string[], contentType?: string) {
	const blob = await readBackendFile(path);
	return uploadBlob(blob, firebasePath, uploaded, contentType);
}

async function uploadBlob(blob: Blob, firebasePath: string, uploaded: string[], contentType?: string) {
	const target = storageRef(firebaseStorage(), firebasePath);
	uploaded.push(firebasePath);
	await uploadBytes(target, blob, { contentType: contentType ?? blob.type });
	return getDownloadURL(target);
}

async function convertToJpeg(blob: Blob): Promise<Blob> {
	const bitmap = await createImageBitmap(blob);
	const canvas = document.createElement('canvas');
	canvas.width = bitmap.width;
	canvas.height = bitmap.height;
	try {
		const context = canvas.getContext('2d');
		if (!context) throw new Error('슬라이드 이미지를 변환하지 못했습니다.');
		context.drawImage(bitmap, 0, 0);
	} finally {
		bitmap.close();
	}

	return new Promise((resolve, reject) => {
		canvas.toBlob(
			(result) => result ? resolve(result) : reject(new Error('슬라이드 이미지를 JPEG로 변환하지 못했습니다.')),
			'image/jpeg',
			0.92
		);
	});
}

async function uploadSlideImages(bundle: string, slide: OdiFileRef, uploaded: string[]): Promise<string[]> {
	if (!slide.image_manifest_path) throw new Error('슬라이드 이미지 목록이 없습니다. PDF를 다시 업로드해 주세요.');

	const manifestBlob = await readBackendFile(slide.image_manifest_path);
	const manifest = JSON.parse(await manifestBlob.text()) as SlideManifest;
	const images = [...(manifest.images ?? [])].sort((a, b) => a.index - b.index);
	if (!Number.isInteger(manifest.page_count) || manifest.page_count < 1 || slide.page_count !== manifest.page_count || images.length !== manifest.page_count || images.some((image, index) => image.index !== index + 1 || !image.storage_path)) {
		throw new Error('슬라이드 페이지 목록이 불완전합니다. PDF를 다시 업로드해 주세요.');
	}
	const results = await Promise.allSettled(images.map(async (image, index) => {
		const source = await readBackendFile(image.storage_path);
		const jpeg = await convertToJpeg(source);
		return uploadBlob(jpeg, `slides/${bundle}/page_${index + 1}.jpg`, uploaded, 'image/jpeg');
	}));
	return results.map(result => {
		if (result.status === 'rejected') throw result.reason;
		return result.value;
	});
}

function languageCode(language: string | undefined) {
	const code = language?.trim().toLowerCase().replace('_', '-');
	if (!code || ['한국어', 'ko', 'ko-kr', 'korean'].includes(code)) return 'ko';
	if (['영어', 'en', 'en-us', 'english'].includes(code)) return 'en';
	throw new Error('발표 언어는 한국어 또는 영어를 선택해 주세요.');
}

export async function publishPresentationData(pinCode: string, template: PresentationTemplate) {
	const slide = template.files.slide;
	if (!slide?.storage_path) throw new Error('Firebase로 전송할 발표 PDF가 없습니다.');
	const durationSeconds = template.environment.duration_seconds ?? presentationDurationSeconds(template.environment.duration_minutes);
	if (durationSeconds === null || !Number.isInteger(durationSeconds) || durationSeconds < 1 || durationSeconds > 86400) {
		throw new Error('발표 시간을 1초~24시간 범위로 설정해 주세요.');
	}
	const speechLanguage = languageCode(template.environment.speech_language ?? template.environment.language);

	const bundle = `${pinCode}/${crypto.randomUUID()}`;
	const uploaded: string[] = [];
	const tasks = [
		uploadBackendFile(slide.storage_path, `slides/${bundle}/presentation.pdf`, uploaded, 'application/pdf'),
		uploadSlideImages(bundle, slide, uploaded),
		template.files.paper?.storage_path
			? uploadBackendFile(template.files.paper.storage_path, `papers/${bundle}/research_paper.pdf`, uploaded, 'application/pdf')
			: Promise.resolve(null)
	] as const;
	try {
		const [slidePdfPath, imageUrls, paperPdfPath] = await Promise.all(tasks);

		const payload: PresentationFirebaseData = {
			created_at: new Date().toISOString(),
			...(template.file_bundle_id ? { file_bundle_id: template.file_bundle_id } : {}),
			page_1: {
				duration_minutes: durationSeconds / 60,
				duration_seconds: durationSeconds,
				environment_type: template.environment.place,
				presentation_purpose: template.environment.purpose ?? '',
				presentation_title: template.environment.title,
				qa_count: template.environment.question_count,
				used_language: speechLanguage
			},
			page_2: {
				paper_pdf_path: paperPdfPath,
				presentation_script_content: template.files.script_content ?? '',
				slide_image: { image_len: imageUrls.length, image_urls: imageUrls },
				slide_pdf_path: slidePdfPath
			},
			page_3: {
				audience_expertise: template.audience.expertise_level ?? '중간',
				audience_interest: template.audience.interest_level ?? '중간',
				audience_scale: template.audience.audience_count,
				audience_type: template.audience.audience_type ?? ''
			},
			status: 'ready'
		};

		await set(databaseRef(firebaseDatabase(), presentationPath(pinCode)), payload);
		return payload;
	} catch (error) {
		await Promise.allSettled(tasks);
		await Promise.allSettled(uploaded.map(path => deleteObject(storageRef(firebaseStorage(), path))));
		throw error;
	}
}

export async function updatePresentationStatus(pinCode: string, status: string) {
	await update(databaseRef(firebaseDatabase(), presentationPath(pinCode)), { status });
}

export async function deletePresentationData(pinCode: string) {
	await remove(databaseRef(firebaseDatabase(), presentationPath(pinCode)));
}

export function subscribeToPresentation(pinCode: string, callback: (data: PresentationFirebaseData | null) => void) {
	return onValue(databaseRef(firebaseDatabase(), presentationPath(pinCode)), (snapshot) => {
		callback(snapshot.exists() ? (snapshot.val() as PresentationFirebaseData) : null);
	});
}
