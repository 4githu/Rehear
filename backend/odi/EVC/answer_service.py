"""Answer-driven Q&A, using the existing question provider and session authentication."""
from __future__ import annotations

import hashlib
import io
import logging
import wave
from uuid import UUID

from fastapi import HTTPException

from .question_generation import generate_questions, QuestionGenerationProviderError, is_spoken_question, is_repeated_question
from .question_context import presentation_question_context
from .session_store import session_store
from .qa_persistence import persist_qa_state
from .schema import GeneratedQuestion, QuestionAnswerTiming
from .answer_pace import measure_korean_answer_pace

logger = logging.getLogger(__name__)
MAX_QUESTIONS_WITH_FOLLOWUP = 2


def checked_question(record, index):
    if record.question_generation_status != "ready" or not 0 <= index < len(record.generated_questions):
        raise HTTPException(404, "Question not found")
    return record.generated_questions[index]


def _normalized_question(text: str) -> str:
    return " ".join(text.lower().split())


async def submit_answer(*, session_id, token, index, request_id: UUID, audio: bytes,
                        next_audience_id="", limit_followup=False, timing: QuestionAnswerTiming | None = None, provider=None, transcriber=None, store=session_store):
    from .azure_speech import validate_wav
    from .speech2text import transcribe_wav_bytes
    # Authenticate before accepting work; serialize only this session's Q&A requests.
    record = await store.get_authorized_session(session_id, token)
    digest = hashlib.sha256(audio).hexdigest()
    timing_data = timing.model_dump(mode="json") if timing else None
    validate_wav(audio)
    with wave.open(io.BytesIO(audio), "rb") as stream:
        answer_duration_s = round(stream.getnframes() / stream.getframerate(), 3)
    async with record.qa_lock:
        async with store.locked_session(session_id, token) as record:
            question = checked_question(record, index)
            total = len(record.generated_questions)
            if limit_followup:
                total = min(total, MAX_QUESTIONS_WITH_FOLLOWUP)
            if index >= total:
                raise HTTPException(404, "Question not found")
            entry = record.qa_answers.get(index)
            if any(v["request_id"] == str(request_id) for k, v in record.qa_answers.items() if k != index):
                raise HTTPException(409, "Request id already used")
            if entry and (entry["request_id"] != str(request_id) or entry["audio_hash"] != digest or
                          entry["next_audience_id"] != next_audience_id or
                          entry.get("limit_followup", False) != limit_followup or entry.get("timing") != timing_data):
                raise HTTPException(409, "Answer already submitted with different data")
            if entry and entry.get("response"):
                return entry["response"]
            if (record.report_generation_status in ("generating", "ready")
                    or (record.pre_session_pin and record.report_generation_status == "failed")):
                raise HTTPException(409, "Session is already finishing")
            if index != sum(bool(v.get("response")) for v in record.qa_answers.values()):
                raise HTTPException(409, "Answer the current question first")
            next_actor = next((a for a in record.audiences if a.agent_id == next_audience_id), None)
            if next_actor is None and (next_audience_id or index + 1 < total):
                raise HTTPException(422, "Next question audience is required")
            if entry is None:
                if timing:
                    previous = record.qa_answers.get(index - 1, {}).get("timing") or {}
                    presentation_end = record.accepted_client_time_s
                    if timing.question_start_sec + 0.5 < presentation_end or timing.question_start_sec < previous.get("answer_end_sec", 0):
                        raise HTTPException(422, "Question timing precedes the presentation or previous answer")
                entry = {"request_id": str(request_id), "audio_hash": digest,
                         "question_index": index, "question": question.question,
                         "question_id": question.id, "source_steps": list(question.source_steps),
                         "source_evidence": [item.model_dump() for item in question.source_evidence],
                         "audience_id": record.qa_audience_bindings.get(index) or record.qa_answers.get(index - 1, {}).get("next_audience_id") or None,
                         "intent": question.intent,
                         "next_audience_id": next_audience_id, "transcript": "",
                         "limit_followup": limit_followup,
                         "answer_duration_s": answer_duration_s,
                         **({"timing": timing_data} if timing_data else {})}
                persist_qa_state(record, answers={**record.qa_answers, index: entry})
                record.qa_answers[index] = entry

        if not entry["transcript"]:
            pace = None
            if transcriber is not None:
                transcript = (await transcriber(audio)).strip()
            else:
                result = await transcribe_wav_bytes(
                    audio,
                    **({"language": record.speech_language} if record.speech_language == "en-US" else {}),
                    provider_name=record.stt_provider_name,
                )
                transcript = result.transcript.strip()
                if record.speech_language != "en-US":
                    pace = measure_korean_answer_pace(result.words, answer_duration_s)
            if not transcript:
                async with store.locked_session(session_id, token) as record:
                    persist_qa_state(record, answers={k: v for k, v in record.qa_answers.items() if k != index})
                    del record.qa_answers[index]
                return {"question_index": index, "request_id": str(request_id),
                        "saved": False, "transcript": "", "next_question": None}
            # Keep recognized text even if the LLM fails. Retrying must not re-transcribe.
            async with store.locked_session(session_id, token) as record:
                recognized = {**entry, "transcript": transcript, "answer_speech_rate_sps": pace}
                persist_qa_state(record, answers={**record.qa_answers, index: recognized},
                                 answer_audio=(index, question.id, audio))
                entry.update(recognized)

        async with store.locked_session(session_id, token) as record:
            planned_question = record.generated_questions[index + 1] if index + 1 < total else None
            later_questions = record.generated_questions[index + 2:total]
            history = [
                {"question_index": k, "question": v["question"], "answer": v["transcript"],
                 "source_steps": v.get("source_steps", []), "intent": v.get("intent")}
                for k, v in sorted(record.qa_answers.items()) if v["transcript"]
            ]
            payload = {
                "qa_history": history,
                **presentation_question_context(record),
                "planned_question": planned_question.model_dump(mode="json", exclude={"source_evidence"}) if planned_question else None,
                "question_count": 1, "language": record.speech_language or "ko-KR",
                "next_question_order": index + 2, "total_question_count": total,
                "next_audience": next_actor.model_dump() if next_actor else None,
                "mode": "adaptive_next_question",
            }
            if limit_followup:
                payload["allow_end"] = True
        next_question = None
        if planned_question is not None:
            if "pending_next_question" in entry:
                pending = entry["pending_next_question"]
                candidate = GeneratedQuestion.model_validate(pending) if pending is not None else None
            else:
                try:
                    generated = await generate_questions(payload, provider=provider)
                    candidate = next(iter(generated.questions), None)
                except QuestionGenerationProviderError:
                    logger.warning("Adaptive question generation failed; checking previously accepted question.")
                    candidate = planned_question

                reserved_questions = {
                    _normalized_question(turn["question"]) for turn in history
                } | {_normalized_question(question.question) for question in later_questions}
                if candidate is not None and (not is_spoken_question(candidate.question)
                        or is_repeated_question(candidate.question, reserved_questions)):
                    candidate = planned_question if (is_spoken_question(planned_question.question)
                        and not is_repeated_question(planned_question.question, reserved_questions)) else None
            if candidate is None:
                total = index + 1
            elif _normalized_question(candidate.question) == _normalized_question(planned_question.question):
                next_question = planned_question
            else:
                next_question = candidate.model_copy(update={"id": f"q{index + 2}", "order": index + 2})
            # Keep this candidate for a retry if the final DB commit fails.
            entry["pending_next_question"] = next_question.model_dump(mode="json") if next_question else None

        async with store.locked_session(session_id, token) as record:
            response = {"question_index": index, "request_id": str(request_id), "saved": True,
                        "transcript": entry["transcript"], "total": total,
                        "next_question": next_question.model_dump() if next_question else None}
            questions = record.generated_questions[:total]
            if next_question:
                questions[index + 1] = next_question
            completed = {**entry, "response": response}
            completed.pop("pending_next_question", None)
            persist_qa_state(record, questions=questions, answers={**record.qa_answers, index: completed})
            if next_question or len(questions) != len(record.generated_questions):
                record.question_response_cache.clear()
            record.generated_questions = questions
            record.qa_speech_cache.pop(index, None)
            entry.pop("pending_next_question", None)
            entry["response"] = response
            return response
