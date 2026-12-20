// Browser isolation: keep the actual PIN flow and record the publication at the Firebase boundary.
export async function publishPresentationData(pin, template) {
	globalThis.__rehearTestHandoff ??= [];
	globalThis.__rehearTestHandoff.push({ pin, template: structuredClone(template) });
}

export async function deletePresentationData() {}
export async function updatePresentationStatus() {}
export function subscribeToPresentation() { return () => {}; }
