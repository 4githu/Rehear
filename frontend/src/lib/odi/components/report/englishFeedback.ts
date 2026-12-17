import type { ReportFeedback, ReportDetailMetric, ReportInsightItem } from './reportTypes';
import { copy } from '../../i18n';

const korean = /[가-힣]/;
const names: Record<string, string> = {
	organization: 'organization', cer_validity: 'the link between claims and evidence',
	vocal_delivery: 'vocal delivery', message_clarity: 'message clarity',
	structure_flow: 'structure and flow', evidence_use: 'use of evidence',
	claim_evidence_link: 'the link between claims and evidence',
	vocabulary_expression: 'word choice', speech_rate: 'speaking pace',
	gaze: 'eye contact', filler_words: 'filler words', time_management: 'time management'
};
function name(id: string) {
	return names[id] ?? id.replaceAll('_', ' ');
}

const phrases: Record<string, string> = {
	'해당 평가가 가장 높았던 대표 구간을 근거로 선정했습니다.': 'This segment received the highest score for this skill.',
	'해당 평가가 가장 낮았던 대표 구간을 근거로 선정했습니다.': 'This segment received the lowest score for this skill.',
	'같은 구성과 전달 방식을 다음 발표에서도 유지해 보세요.': 'Keep this structure and delivery in your next presentation.',
	'근거를 짧게 제시하고 결론과 직접 연결하는 문장으로 다시 연습해 보세요.': 'Briefly state your evidence and explain how it supports your conclusion.',
	'질문과 답변 기록을 확인할 수 있습니다. 문항별 점수는 평가 근거가 있는 경우에만 표시됩니다.': 'Review your questions and answers. Scores appear only when there is enough evidence.',
	'세부 피드백을 확인해 보세요.': 'View the detailed feedback.'
};

function english(text: string | undefined | null, fallback: string) {
	if (!text || !korean.test(text)) return text ?? fallback;
	const translated = phrases[text] ?? copy('en', text);
	if (!korean.test(translated)) return translated;
	const match = text.match(/^전체 (\d+)개 발표 구간을 종합했습니다\. 강점인 ([\w-]+)은 유지하고 ([\w-]+)을 중심으로 다음 연습 목표를 설정해 보세요\.$/);
	if (match) return 'Based on ' + match[1] + (match[1] === '1' ? ' segment' : ' segments') +
		', keep up your work on ' + name(match[2]) + ' and focus next on ' + name(match[3]) + '.';
	const title = text.match(/^가장 강한 요소는 ([\w-]+), 우선 개선 요소는 ([\w-]+)입니다\.$/);
	if (title) return 'Strength: ' + name(title[1]) + '. Next priority: ' + name(title[2]) + '.';
	const strength = text.match(/^([\w-]+)이 안정적이었습니다\.$/);
	if (strength) return 'Consistent performance in ' + name(strength[1]);
	const priority = text.match(/^([\w-]+)을 먼저 다듬어 보세요\.$/);
	if (priority) return 'Focus first on ' + name(priority[1]);
	return fallback;
}

// Free-form Korean prose cannot be translated by a fixed dictionary. Label derived
// summaries explicitly and leave the full source available in the report.
export function englishSummary(text: string, score?: number | null) {
	return english(text, score == null ? 'View the original feedback in the report.' :
		'Overall score: ' + score + '/100. View the report for the original feedback.');
}

function metric(m: ReportDetailMetric): ReportDetailMetric {
	const label = english(m.label, name(m.id));
	const result = m.score == null ? 'Not assessed' : m.score + '/100';
	return { ...m, label, reason: english(m.reason ?? m.summary, label + ': ' + result),
		coaching: m.coaching && english(m.coaching, 'See the original feedback for coaching on ' + name(m.id) + '.') };
}

function insight(item: ReportInsightItem, heading: string) {
	return { ...item, title: english(item.title, heading),
		description: english(item.description, 'See the original feedback for details.'),
		action: english(item.action, '') };
}

function description(text: string | undefined, label: string, score?: number) {
	if (!text || !korean.test(text)) return text;
	if (text.endsWith('발표 전반에서 안정적으로 유지되었습니다.')) return label + ' was consistent throughout the presentation.';
	if (text.endsWith('일부 구간을 더 명확하게 다듬을 수 있습니다.')) return label + ' was generally good, with room to improve in some sections.';
	if (text.endsWith('발표의 전달 효과가 크게 좋아질 수 있습니다.')) return 'Focus on ' + label.toLowerCase() + ' to make your presentation more effective.';
	return english(text, score == null ? 'Not assessed' : label + ': ' + score + '/100');
}

export function englishFeedback(f: ReportFeedback): ReportFeedback {
	const a = f.ai_insight, card = f.score_card, d = card?.descriptions, s = card?.scores;
	const details = f.detail_analysis, qa = f.qa_feedback, audience = f.audience_analysis;
	return {
		...f,
		ai_insight: a && { ...a,
			title: a.title && english(a.title, 'Presentation overview'),
			description: a.description && englishSummary(a.description, f.score?.overall_score),
			strengths: a.strengths?.map(i => insight(i, 'Strength')),
			improvements: a.improvements?.map(i => insight(i, 'Area for improvement'))
		},
		score_card: card && { ...card, descriptions: d && {
			engagement: description(d.engagement, 'Audience engagement', s?.engagement),
			credibility: description(d.credibility, 'Credibility', s?.credibility),
			clarity: description(d.clarity, 'Clarity', s?.clarity)
		}},
		detail_analysis: details && { ...details,
			content_metrics: details.content_metrics?.map(metric),
			delivery_metrics: details.delivery_metrics?.map(metric)
		},
		timeline: f.timeline?.map(t => ({ ...t,
			title: english(t.title, t.type === 'positive' ? 'Strong moment' : 'Moment to review'),
			description: english(t.description, t.slide ? 'Review slide ' + t.slide + '.' : 'Replay this segment.')
		})),
		audience_analysis: audience && { ...audience, events: audience.events?.map(e => ({
			...e, label: english(e.label, e.type === 'positive' ? 'Positive reaction' : 'Audience reaction')
		}))},
		evidence: f.evidence?.map(e => ({ ...e, evaluation_summary: english(e.evaluation_summary, 'Slide ' + e.slide) })),
		qa_feedback: qa && { ...qa, summary: qa.summary && english(qa.summary, 'Review the questions and answers below.'),
			questions: qa.questions?.map(q => ({ ...q,
				intent: q.intent && english(q.intent, 'See the original question.'),
				strength: q.strength && english(q.strength, 'See the original feedback.'),
				improvement: q.improvement && english(q.improvement, 'See the original feedback.'),
				suggested_answer: q.suggested_answer && english(q.suggested_answer, '')
			}))
		}
	};
}
