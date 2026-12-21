type Choices = Record<string, readonly string[]>;

export const interviewChoices = {
	situation: {
		'one-to-one': ['일대일'],
		'one-to-many': ['일대다'],
		'many-to-many': ['다대다']
	},
	language: {
		ko: ['한국어'],
		en: ['영어']
	},
	count: {
		'1': ['1명'],
		'2': ['2명'],
		'3': ['3명']
	},
	answerOrder: {
		sequential: ['첫번째', '순서대로'],
		free: ['자유 순서'],
		'interviewer-led': ['면접관 지정']
	},
	persona: {
		hr: ['인사담당자(HR)', '인사담당자'],
		practical: ['실무자(Practical)', '실무자', '실무 면접관'],
		executive: ['임원(Executive)', '임원'],
		mixed: ['혼합(Mixed)', '혼합']
	},
	style: {
		friendly: ['우호적(Friendly)', '우호적'],
		neutral: ['일반적(Neutral)', '일반적'],
		critical: ['비판적(Critical)', '비판적'],
		pressure: ['압박형(Pressure)', '압박형']
	}
} satisfies Record<string, Choices>;

export function isInterviewChoice(value: string, choices: Choices): boolean {
	return Object.hasOwn(choices, value);
}

// Historical templates can also contain descriptions that have no exact match.
// Preserve those values for the editor to resolve explicitly.
export function normalizeInterviewChoice(value: string | undefined, choices: Choices): string {
	if (!value) return '';
	if (isInterviewChoice(value, choices)) return value;
	return Object.entries(choices).find(([, aliases]) => aliases.includes(value))?.[0] ?? value;
}

export const interviewDuration = { min: 10, max: 60, step: 5 };

export function isInterviewDuration(value: number): boolean {
	const { min, max, step } = interviewDuration;
	return Number.isFinite(value) && value >= min && value <= max && (value - min) % step === 0;
}
