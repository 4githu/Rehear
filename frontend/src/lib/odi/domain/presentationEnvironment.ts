export const supportedPresentationPlace = '세미나실';

export function isSupportedPresentationPlace(place: unknown): boolean {
	return place === supportedPresentationPlace || place === '회의실';
}
