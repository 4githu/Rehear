from odi.EVC.answer_pace import answer_pace_score, measure_korean_answer_pace
from odi.EVC.schema import SpeechWord


def test_korean_answer_pace_uses_timed_syllables_excluding_recording_edges():
    words = [SpeechWord(word="발표의핵심은", start=1, end=2.5, confidence=0.9),
             SpeechWord(word="청중과소통", start=3, end=4, confidence=0.9),
             SpeechWord(word="하는것입니다", start=4.2, end=5, confidence=0.9)]
    rate = measure_korean_answer_pace(words, 10)
    assert rate == 4.25
    assert answer_pace_score(rate) == 100
    assert answer_pace_score(2) < 100
    assert answer_pace_score(8) < 100
    assert measure_korean_answer_pace([], 10) is None
    assert measure_korean_answer_pace(words, 1) is None
