"""Create known audio boundaries from local macOS Korean speech and synthetic noise."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import wave

import numpy as np

RATE = 16_000
SPEECH = {
    "calibration": (
        "Yuna",
        [
            "오늘 발표의 주제는 좌석 예약입니다.",
            "먼저 관찰한 문제부터 설명하겠습니다.",
            "두 열람실에서 같은 기간 동안 자료를 모았습니다.",
            "다음 표에 주간 예약 건수를 정리했습니다.",
            "이제 저희가 제안하는 절차를 말씀드리겠습니다.",
            "마지막으로 개선 결과를 확인하겠습니다.",
        ],
    ),
    "evaluation": (
        "Flo (한국어(한국))",
        [
            "안녕하세요. 오늘 회의의 목적을 먼저 소개하겠습니다.",
            "이어서 야간 버스의 이용 현황을 살펴보겠습니다.",
            "저희는 금요일과 토요일의 수요를 따로 조사했습니다.",
            "평일에 비해 주말에는 대기 시간이 길었습니다.",
            "다음으로 설문 응답을 세 유형으로 나눠 보겠습니다.",
            "운행 간격을 줄이는 방안을 제안합니다.",
            "조사는 한 달 동안 진행했고 표본 수는 백 명이었습니다.",
            "질문을 받기 전에 핵심 내용을 다시 말씀드리겠습니다.",
        ],
    ),
}
CONDITIONS = {
    "clean": (-24, None),
    "quiet": (-37, None),
    "fan_snr8": (-24, "fan"),
    "keyboard_mix": (-24, "keyboard"),
}
NEGATIVES = ("silence", "fan", "keyboard", "music")


def samples(ms):
    return round(ms * RATE / 1_000)


def scale(audio, db):
    return audio * (10 ** (db / 20) / max(np.sqrt(np.mean(audio ** 2)), 1e-9))


def synthesize(text, voice, temp, index):
    aiff = temp / f"{index}.aiff"
    wav = temp / f"{index}.wav"
    subprocess.run(["/usr/bin/say", "-v", voice, "-r", "185", "-o", str(aiff), text], check=True)
    subprocess.run(["/usr/bin/afconvert", "-f", "WAVE", "-d", "LEI16@16000", "-c", "1", str(aiff), str(wav)],
                   check=True)
    with wave.open(str(wav), "rb") as stream:
        if (stream.getframerate(), stream.getnchannels(), stream.getsampwidth()) != (RATE, 1, 2):
            raise ValueError(f"Unexpected synthesizer format for sample {index}")
        pcm = np.frombuffer(stream.readframes(stream.getnframes()), dtype="<i2").astype(np.float64) / 32768
    sounding = np.flatnonzero(np.abs(pcm) >= 10 ** (-60 / 20))
    if not len(sounding):
        raise ValueError(f"Voice {voice} produced no audio")
    return pcm[sounding[0]:sounding[-1] + 1]


def background(kind, length, rng, fan_db=-32):
    if kind in (None, "silence"):
        return np.zeros(length)
    time = np.arange(length) / RATE
    if kind == "fan":
        noise = np.convolve(rng.normal(size=length), np.ones(12) / 12, mode="same")
        return scale(noise + 0.15 * np.sin(2 * np.pi * 120 * time), fan_db)
    if kind == "music":
        chord = sum(np.sin(2 * np.pi * f * time) for f in (220.0, 277.18, 329.63))
        return scale(chord * (.35 + .65 * np.sin(2 * np.pi * 1.6 * time) ** 2), -27)
    audio = scale(rng.normal(size=length), -55)
    for start in np.arange(.4, length / RATE - .3, .73):
        n = samples(rng.uniform(95, 185))
        index = round(start * RATE)
        tail = np.exp(-np.arange(n) / (n / 5))
        audio[index:index + n] += scale(rng.normal(size=n) * tail, -23)
    return audio


def write_example(out, name, split, condition, audio, bounds=()):
    if np.max(np.abs(audio)) >= 1:
        raise ValueError(f"Clipping in {name}")
    path = out / f"{name}.wav"
    with wave.open(str(path), "wb") as stream:
        stream.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        stream.writeframes(np.rint(audio * 32767).astype("<i2").tobytes())
    return {
        "wav": path.name, "split": split, "condition": condition, "frames": len(audio),
        "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        "events": [
            {"kind": kind, "sample": sample}
            for start, end in bounds for kind, sample in (("start", start), ("pause", end))
        ],
    }


def build(out):
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(2303)
    manifest = []
    with TemporaryDirectory(prefix="rehear-p2-speech-") as temp:
        for split, (voice, texts) in SPEECH.items():
            phrases = [synthesize(text, voice, Path(temp), i) for i, text in enumerate(texts)]
            for condition, (level, noise) in CONDITIONS.items():
                for pair in range(len(phrases) // 2):
                    first, second = (scale(x, level) for x in phrases[pair * 2:pair * 2 + 2])
                    a = samples(641 + 87 * pair)
                    b = a + len(first) + samples(660 + 243 * pair)
                    total = b + len(second) + samples(960)
                    audio = background(noise, total, rng)
                    audio[a:a+len(first)] += first
                    audio[b:b+len(second)] += second
                    manifest.append(write_example(out, f"{split}-{condition}-{pair}", split, condition, audio,
                                                  [(a, a+len(first)), (b, b+len(second))]))
            for kind in NEGATIVES:
                audio = background(kind, 15 * RATE, rng, fan_db=-28)
                manifest.append(write_example(out, f"{split}-{kind}-only", split, f"{kind}_only", audio))
    (out / "manifest.json").write_text(json.dumps(
        {"sample_rate": RATE, "seed": 2303, "voices_and_texts": SPEECH, "cases": manifest},
        ensure_ascii=False, indent=2,
    ) + "\n")
    print(f"Created {len(manifest)} WAVs and their reference events in {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("out", type=Path)
    build(parser.parse_args().out)
