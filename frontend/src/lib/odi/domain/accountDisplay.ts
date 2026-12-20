export function resolveDisplayName(nickname: unknown, accountName: unknown, fallback: string): string {
	const clean = (value: unknown) => typeof value === 'string' ? value.trim() : '';
	return clean(nickname) || clean(accountName) || fallback;
}

export function formatProfileLevel(title: string, level?: number): string {
	return typeof level === 'number' && Number.isInteger(level) && level > 0
		? title + ' Lv. ' + level
		: title;
}
