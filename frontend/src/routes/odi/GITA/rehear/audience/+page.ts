import { redirect } from '@sveltejs/kit';

export function load() {
	throw redirect(307, '/GITA/rehear/presentation/setup/audience');
}
