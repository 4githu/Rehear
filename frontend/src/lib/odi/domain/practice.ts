export type PracticeExercise = {
	id: string;
	title: string;
	group: string;
	task: string;
	available: boolean;
	execution_mode?: 'web' | 'xr';
	axis?: 'engagement' | 'credibility' | 'clarity' | null;
	difficulty?: 'easy' | 'normal' | 'hard' | null;
};

export const practiceAxisLabels = { engagement: '몰입도 훈련', credibility: '신뢰도 훈련', clarity: '명확도 훈련' } as const;
export const practiceDifficultyLabels = { easy: '난이도 : 쉬움', normal: '난이도 : 보통', hard: '난이도 : 어려움' } as const;
export type PracticeMission = { session_id: string; metric_id: string; title: string; created_at: string; completed_at: string | null; state: 'pending' | 'completed' | 'expired' };
export type PracticeAttempt = {
	attempt_id: string;
	metric_id: string;
	state: 'queued' | 'analyzing' | 'completed' | 'failed';
	duration_seconds: number;
	transcript: string | null;
	score: number | null;
	feedback: { score: number; feedback: string; evidence: string } | null;
	error: string | null;
	created_at: string;
	completed_at: string | null;
};
export type PracticeData = {
	catalog: PracticeExercise[];
	attempts: PracticeAttempt[];
	missions?: { current: PracticeMission[]; history: PracticeMission[] };
	progress: {
		metrics: Record<string, { level: number; successes: number; next_progress: number }>;
		weekly_successes: number;
		weekly_target: number;
		completed_count: number;
		total_seconds: number;
	};
};
