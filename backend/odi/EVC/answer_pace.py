import re


def measure_korean_answer_pace(words, recording_seconds: float) -> float | None:
    """Korean syllables per second between the first and last recognized word."""
    timed = [word for word in words if 0 <= word.start < word.end <= recording_seconds + 0.1]
    if not timed:
        return None
    text = " ".join(word.word for word in timed)
    syllables = len(re.findall(r"[가-힣]", text))
    letters = sum(character.isalnum() for character in text)
    if syllables < 12 or syllables < 0.8 * letters:
        return None
    span = min(recording_seconds, max(word.end for word in timed)) - min(word.start for word in timed)
    return round(syllables / span, 2) if span >= 2 else None


def answer_pace_score(rate: float) -> int:
    # Initial coaching band based on Korean speaking-rate observations. This is
    # a feedback rubric, not a population percentile or a validated examination.
    return round(max(0, 100 - 20 * max(0, 4.0 - rate, rate - 5.8)))
