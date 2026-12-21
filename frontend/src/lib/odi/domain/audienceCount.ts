export const audienceCountMin = 4;
export const audienceCountMax = 10;
export const audienceCountDefault = 6;
export const audienceCounts = Array.from(
	{ length: audienceCountMax - audienceCountMin + 1 },
	(_, index) => audienceCountMin + index
);

export function isAudienceCount(value: unknown): value is number {
	return typeof value === 'number' && Number.isInteger(value) &&
		value >= audienceCountMin && value <= audienceCountMax;
}
