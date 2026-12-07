"""Compare Deepgram pre-recorded and P3 Live windows over the same P2 fixtures."""

import argparse
import asyncio
import io
import json
import os
from pathlib import Path
import tempfile
import time
import wave
from zipfile import ZipFile

from dotenv import dotenv_values

from odi.EVC.audio_stream import transcribe_stream
from odi.EVC.speech2text import DeepgramSpeechToTextProvider, transcribe_audio


def edit_distance(left: str, right: str) -> int:
    previous = list(range(len(right) + 1))
    for index, char in enumerate(left, 1):
        current = [index]
        for offset, expected in enumerate(right, 1):
            current.append(min(
                current[-1] + 1, previous[offset] + 1,
                previous[offset - 1] + (char != expected),
            ))
        previous = current
    return previous[-1]


def normalize(text: str) -> str:
    return "".join(char for char in text.lower() if char.isalnum())


async def measure(archive, case_names, paced=False):
    with ZipFile(archive) as fixture:
        manifest = json.loads(fixture.read("manifest.json"))
        for index, name in enumerate(case_names):
            raw = fixture.read(name)
            split, _, pair = Path(name).stem.split("-")
            phrases = manifest["voices_and_texts"][split][1]
            reference = normalize(" ".join(phrases[int(pair) * 2:int(pair) * 2 + 2]))
            with wave.open(io.BytesIO(raw)) as source:
                assert (source.getnchannels(), source.getsampwidth(), source.getframerate()) == (1, 2, 16000)
                pcm = source.readframes(source.getnframes())
            frames = [pcm[start:start + 6400] for start in range(0, len(pcm), 6400)]
            pair_results = {}
            modes = ["prerecorded", "live"]
            if index % 2:
                modes.reverse()
            with tempfile.TemporaryDirectory(prefix="rehear-p3-") as directory:
                wav_path = Path(directory) / name
                wav_path.write_bytes(raw)
                for mode in modes:
                    start = time.perf_counter()
                    final_frame_at = None
                    if mode == "live":
                        async def paced_frames():
                            nonlocal final_frame_at
                            for chunk in frames:
                                await asyncio.sleep(len(chunk) / 32000)
                                yield chunk
                            final_frame_at = time.perf_counter()

                        result = await transcribe_stream(paced_frames() if paced else frames)
                    else:
                        result = await transcribe_audio(
                            wav_path, "ko", provider=DeepgramSpeechToTextProvider(), retries=0
                        )
                    elapsed = round((time.perf_counter() - start) * 1000)
                    pair_results[mode] = {
                        "provider_roundtrip_ms": elapsed,
                        "character_errors": edit_distance(reference, normalize(result.transcript)),
                    }
                    if final_frame_at is not None:
                        pair_results[mode]["after_last_frame_ms"] = round((time.perf_counter() - final_frame_at) * 1000)
            yield {
                "case": name, "reference_characters": len(reference),
                "audio_ms": round(len(pcm) * 1000 / 32000),
                **pair_results,
            }


async def main(args):
    key = dotenv_values(args.env_file).get("DEEPGRAM_API_KEY")
    if not key:
        raise SystemExit("DEEPGRAM_API_KEY is missing from the supplied env file")
    os.environ["DEEPGRAM_API_KEY"] = key
    rows = [row async for row in measure(args.fixtures, args.cases, args.paced)]
    print(json.dumps({"source": "P2 Korean fixtures", "paced_realtime": args.paced, "rows": rows},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--env-file", type=Path, required=True)
    parser.add_argument("--paced", action="store_true")
    parser.add_argument("--cases", nargs="+", default=[f"evaluation-clean-{i}.wav" for i in range(4)])
    asyncio.run(main(parser.parse_args()))
