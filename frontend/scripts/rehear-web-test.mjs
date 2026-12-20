import { spawn } from 'node:child_process';
import { once } from 'node:events';
import { createServer } from 'node:net';
import { join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';
import { build } from 'vite';

const frontend = fileURLToPath(new URL('../', import.meta.url));
process.chdir(frontend);
process.env.VITE_SUSHIFASTURL = '';
const output = resolve(process.env.REHEAR_TEST_BUILD ?? join(frontend, '.svelte-kit', 'rehear-e2e'));

if (!process.env.REHEAR_TEST_BUILD) {
	process.env.BUILD_TARGET = 'node';
	process.env.BUILD_OUT = output;
	process.env.REHEAR_E2E_FIREBASE_FIXTURE = '1';
	await build();
}

const port = await freePort();
const origin = 'http://127.0.0.1:' + port;
const server = spawn(process.execPath, [join(output, 'index.js')], {
	stdio: 'inherit',
	env: { ...process.env, SUSHI_HOST: '127.0.0.1', SUSHI_PORT: String(port), SUSHI_ORIGIN: origin }
});
try {
	await waitForApp();
	const testFiles = process.argv.slice(2);
	const test = spawn(process.execPath, ['--test', ...(testFiles.length ? testFiles : ['tests/rehear-web.test.mjs'])], {
		stdio: 'inherit',
		env: { ...process.env, REHEAR_TEST_URL: origin }
	});
	const [code] = await once(test, 'exit');
	process.exitCode = code ?? 1;
} finally {
	server.kill();
}

async function freePort() {
	const listener = createServer();
	await new Promise((resolve, reject) => {
		listener.once('error', reject);
		listener.listen(0, '127.0.0.1', resolve);
	});
	const { port } = listener.address();
	await new Promise((resolve, reject) => listener.close((error) => error ? reject(error) : resolve()));
	return port;
}

async function waitForApp() {
	const deadline = Date.now() + 25_000;
	while (server.exitCode === null && Date.now() < deadline) {
		try {
			const response = await fetch(origin + '/login', { signal: AbortSignal.timeout(1500) });
			if (response.ok) return;
		} catch {
			// Keep polling until the local build is listening.
		}
		await new Promise((resolve) => setTimeout(resolve, 300));
	}
	throw new Error('The locally built Re:hear app did not start');
}
