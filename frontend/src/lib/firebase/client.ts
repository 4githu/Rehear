import { browser, dev } from '$app/environment';
import { env } from '$env/dynamic/public';
import {
	PUBLIC_FIREBASE_API_KEY,
	PUBLIC_FIREBASE_APP_ID,
	PUBLIC_FIREBASE_AUTH_DOMAIN,
	PUBLIC_FIREBASE_DATABASE_URL,
	PUBLIC_FIREBASE_MESSAGING_SENDER_ID,
	PUBLIC_FIREBASE_PROJECT_ID,
	PUBLIC_FIREBASE_STORAGE_BUCKET
} from '$env/static/public';
import { getApp, getApps, initializeApp, type FirebaseApp } from 'firebase/app';
import { connectDatabaseEmulator, getDatabase, type Database } from 'firebase/database';
import { connectStorageEmulator, getStorage, type FirebaseStorage } from 'firebase/storage';

const config = {
	apiKey: PUBLIC_FIREBASE_API_KEY,
	authDomain: PUBLIC_FIREBASE_AUTH_DOMAIN,
	databaseURL: PUBLIC_FIREBASE_DATABASE_URL,
	projectId: PUBLIC_FIREBASE_PROJECT_ID,
	storageBucket: PUBLIC_FIREBASE_STORAGE_BUCKET,
	messagingSenderId: PUBLIC_FIREBASE_MESSAGING_SENDER_ID,
	appId: PUBLIC_FIREBASE_APP_ID
};

const configNames: Record<keyof typeof config, string> = {
	apiKey: 'PUBLIC_FIREBASE_API_KEY',
	authDomain: 'PUBLIC_FIREBASE_AUTH_DOMAIN',
	databaseURL: 'PUBLIC_FIREBASE_DATABASE_URL',
	projectId: 'PUBLIC_FIREBASE_PROJECT_ID',
	storageBucket: 'PUBLIC_FIREBASE_STORAGE_BUCKET',
	messagingSenderId: 'PUBLIC_FIREBASE_MESSAGING_SENDER_ID',
	appId: 'PUBLIC_FIREBASE_APP_ID'
};

const emulatorEnabled = dev && env.PUBLIC_REHEAR_FIREBASE_EMULATOR === '1';
const emulatorConfig = {
	apiKey: 'demo-rehear-local',
	projectId: 'demo-rehear-local',
	databaseURL: 'https://demo-rehear-local-default-rtdb.firebaseio.com',
	storageBucket: 'demo-rehear-local.appspot.com',
	appId: 'demo-rehear-local'
};
let emulatorDatabase: Database | undefined;
let emulatorStorage: FirebaseStorage | undefined;

export function missingFirebaseConfigKeys() {
	return (Object.keys(config) as Array<keyof typeof config>)
		.filter((key) => typeof config[key] !== 'string' || config[key].length === 0)
		.map((key) => configNames[key]);
}

export function isFirebaseConfigured() {
	return emulatorEnabled || missingFirebaseConfigKeys().length === 0;
}

function app(): FirebaseApp {
	if (!browser) throw new Error('Firebase client is only available in the browser.');
	if (emulatorEnabled) {
		if (!['localhost', '127.0.0.1', '[::1]'].includes(window.location.hostname)) {
			throw new Error('Firebase Emulator는 로컬 브라우저에서만 사용할 수 있습니다.');
		}
		return getApps().find(candidate => candidate.name === emulatorConfig.projectId)
			?? initializeApp(emulatorConfig, emulatorConfig.projectId);
	}
	if (!isFirebaseConfigured()) {
		throw new Error(`Firebase 환경변수가 설정되지 않았습니다: ${missingFirebaseConfigKeys().join(', ')}`);
	}
	return getApps().length > 0 ? getApp() : initializeApp(config);
}

export function firebaseDatabase(): Database {
	const database = getDatabase(app());
	if (emulatorEnabled && emulatorDatabase !== database) {
		connectDatabaseEmulator(database, '127.0.0.1', 19000);
		emulatorDatabase = database;
	}
	return database;
}

export function firebaseStorage(): FirebaseStorage {
	const storage = getStorage(app());
	if (emulatorEnabled && emulatorStorage !== storage) {
		connectStorageEmulator(storage, '127.0.0.1', 19199);
		emulatorStorage = storage;
	}
	return storage;
}
