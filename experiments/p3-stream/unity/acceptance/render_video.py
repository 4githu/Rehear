"""Encode timestamped Unity camera PNGs alongside the exact synthetic WAV."""
import argparse
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory


def render(directory, run, ffmpeg):
    frames = directory / f"video-frames-{run}"
    times = [float(line) for line in (frames / "timestamps.txt").read_text().splitlines()]
    pngs = sorted(frames.glob("*.png"))
    if len(times) < 2 or len(times) != len(pngs):
        raise ValueError("Expected one timestamp per rendered frame.")
    durations = [end - start for start, end in zip(times, times[1:])]
    if min(durations) <= 0:
        raise ValueError("Camera frame timestamps must increase.")
    manifest = "ffconcat version 1.0\n" + "".join(
        f"file {file.name}\nduration {duration:.8f}\n"
        for file, duration in zip(pngs, durations)
    ) + f"file {pngs[-1].name}\n"
    with TemporaryDirectory(dir=frames) as work:
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
            "-f", "concat", "-protocol_whitelist", "file,pipe", "-i", "-", "-i", str(directory / "motion.wav"),
            "-map", "0:v:0", "-map", "1:a:0", "-t", f"{times[-1]:.8f}",
            "-fps_mode", "vfr", "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-movflags", "+faststart", str(Path(work) / "camera.mp4"),
        ]
        # Use a generated local manifest so relative PNG paths resolve against
        # the frame directory and can be passed safely to the concat demuxer.
        manifest_path = frames / "timeline.ffconcat"
        manifest_path.write_text(manifest)
        try:
            command[command.index("-")] = str(manifest_path)
            subprocess.run(command, check=True)
        finally:
            manifest_path.unlink()
        (Path(work) / "camera.mp4").replace(directory / f"motion-recording-{run}.mp4")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("run", type=int, choices=(0, 1))
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    render(args.directory.resolve(), args.run, args.ffmpeg)
