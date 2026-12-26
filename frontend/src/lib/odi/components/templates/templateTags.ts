import type { OdiTemplate } from '$lib/odi/stores/template';

export function templateTags(template: OdiTemplate) {
	const { environment } = template;
	const tags = template.type === 'presentation'
		? [template.environment.place, template.environment.purpose, template.environment.language]
		: [template.environment.interview_context, template.audience.interviewer_persona, environment.language];
	return [...new Set(tags.filter((tag) => typeof tag === 'string' && tag.trim()))];
}
