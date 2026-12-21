"""Read the immutable presentation timing and question settings at the PIN boundary."""
import math


def normalize_presentation_language(value: str | None) -> str:
    if value is None:
        return "ko-KR"
    if isinstance(value, str):
        language = value.strip().lower().replace("_", "-")
        if language in {"ko", "ko-kr", "한국어", "korean"}:
            return "ko-KR"
        if language in {"en", "en-us", "영어", "english"}:
            return "en-US"
    raise ValueError("발표 언어는 한국어 또는 영어를 선택해 주세요.")


def read_presentation_timing(snapshot: dict) -> tuple[int | None, int | None]:
    environment = snapshot.get("environment") or {}
    minutes = environment.get("duration_minutes")
    seconds = environment.get("duration_seconds")
    if "duration_minutes" in environment:
        if type(minutes) not in (int, float) or not math.isfinite(minutes) or not 0 < minutes <= 1440:
            raise ValueError("Invalid presentation duration")
        seconds = math.floor(minutes * 60 + 0.5)
    if seconds is not None and (type(seconds) is not int or not 1 <= seconds <= 86400):
        raise ValueError("발표 시간은 1초~24시간이어야 합니다.")
    questions = environment.get("question_count", snapshot.get("qa_count"))
    if ("question_count" in environment or "qa_count" in snapshot) and (
        type(questions) is not int or not 0 <= questions <= 5
    ):
        raise ValueError("질문 개수는 0~5개의 정수여야 합니다.")
    return seconds, questions
