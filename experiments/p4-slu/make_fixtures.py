"""Generate small Korean P4 replay cases with sample-aligned annotations."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import wave

import numpy as np

RATE = 24_000
CASES = {
    "inconsistent-number": (
        ("같은 삼월의 총 참가자는 칠십 명입니다.", "keep", 0.4),
        ("지금 같은 삼월의 총 참가자는 사십 명입니다.", "confusion", 2.0),
    ),
    "unclear-term": (
        ("이제 야간 버스의 새 기준을 설명하겠습니다.", "keep", 0.4),
        ("버스 점수는 정의하지 않은 제트 지표로 정합니다.", "confusion", 2.0),
    ),
    "delayed-conclusion": (
        ("다만 이 자료를 자세히 살펴보기 전에 배경을 먼저 정리하겠습니다.", "keep", 0.35),
        ("시간대에 따라 승객이 이용하는 구간과 노선이 조금씩 다릅니다.", "keep", 0.35),
        ("결론은 막차를 십 분 늦추는 것입니다.", "emphasis", 2.0),
    ),
    "emphasis": (
        ("지금까지 야간 승객의 이동을 살펴봤습니다.", "keep", 0.4),
        ("가장 중요한 핵심은 환승을 한 번으로 줄이는 것입니다.", "emphasis", 2.0),
    ),
    "ordinary-listening": (
        ("금요일에는 칠십 명이 야간 버스를 탔습니다.", "keep", 0.4),
        ("토요일에는 사십 명이 같은 노선을 이용했습니다.", "keep", 1.4),
    ),
}


def speech(text: str, voice: str, work: Path) -> np.ndarray:
    source, target = work / "phrase.aiff", work / "phrase.wav"
    for path in (source, target):
        path.unlink(missing_ok=True)
    subprocess.run(["/usr/bin/say", "-v", voice, "-o", str(source), text], check=True)
    subprocess.run(["/usr/bin/afconvert", "-f", "WAVE", "-d", "LEI16@24000", "-c", "1",
                    str(source), str(target)], check=True)
    with wave.open(str(target), "rb") as reader:
        if (reader.getframerate(), reader.getnchannels(), reader.getsampwidth()) != (RATE, 1, 2):
            raise ValueError("fixture format mismatch")
        pcm = np.frombuffer(reader.readframes(reader.getnframes()), dtype="<i2")
    # Keep breathing and quiet speech. Remove only exact or quantization-level
    # silence synthesized around each phrase.
    nonzero = np.flatnonzero(np.abs(pcm.astype(np.int32)) > 8)
    if not nonzero.size:
        raise ValueError("empty synthesized phrase")
    return pcm[nonzero[0]:nonzero[-1] + 1]


def make(output: Path, voice: str) -> None:
    output.mkdir(parents=True, exist_ok=True)
    manifest = {"rate_hz": RATE, "voice": voice, "cases": []}
    with tempfile.TemporaryDirectory() as temp:
        for case_id, phrases in CASES.items():
            chunks = [np.zeros(RATE // 2, dtype="<i2")]
            cursor = len(chunks[0])
            segments = []
            for text, expected, gap_s in phrases:
                pcm = speech(text, voice, Path(temp))
                end = cursor + len(pcm)
                segments.append({"text": text, "start": cursor, "end": end, "expected": expected})
                pause = np.zeros(round(gap_s * RATE), dtype="<i2")
                chunks.extend((pcm, pause))
                cursor = end + len(pause)
            path = output / f"{case_id}.wav"
            with wave.open(str(path), "wb") as writer:
                writer.setparams((1, 2, RATE, cursor, "NONE", "not compressed"))
                writer.writeframes(np.concatenate(chunks).tobytes())
            manifest["cases"].append({
                "case_id": case_id, "wav_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "end": cursor, "segments": segments,
            })
    (output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--voice", default="Yuna")
    args = parser.parse_args()
    make(args.output, args.voice)
