"""Add WAV substitutes only to a disposable Unity project copy."""
import argparse
from pathlib import Path
import shutil
from zipfile import ZipFile

AUDIO = Path("Assets/02_Scripts/Evc/Audio")
RUNNER = Path(__file__).resolve().parent


def overlay(original, project, path, substitutions, restore):
    source, target = original / path, project / path
    assert target.resolve().is_relative_to(project.resolve()) and not target.samefile(source), target
    baseline = source.read_text(encoding="utf-8")
    if not restore:
        for before, after in substitutions:
            assert baseline.count(before) == 1, (path, before)
            baseline = baseline.replace(before, after, 1)
    target.write_text(baseline, encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("original", type=Path)
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("--desktop", action="store_true")
    parser.add_argument("--skip-fixtures", action="store_true")
    parser.add_argument("--restore", action="store_true")
    args = parser.parse_args()
    assert not args.project.resolve().is_relative_to(args.original.resolve())
    assert args.project.resolve().is_relative_to(Path("/tmp").resolve()), "Use a disposable copy under /tmp"
    fixture_setting = 'Environment.GetEnvironmentVariable("REHEAR_P1_EDITOR_FIXTURES")'
    overlay(args.original, args.project, AUDIO / "AudioSegmentCapture.cs", [
        ("        private int lastPosition;", """        private int lastPosition;
        private int fixtureIndex;"""),
        ("            if (IsRecording)\n", f"""            if (!string.IsNullOrEmpty({fixture_setting})) return true;
            if (IsRecording)
"""),
        ("            if (!IsRecording || recording == null)", f"""            var fixtures = {fixture_setting};
            if (!string.IsNullOrEmpty(fixtures))
            {{
                var path = Path.Combine(fixtures, "segment-" + fixtureIndex + ".wav");
                if (!File.Exists(path)) return null;
                fixtureIndex++;
                Debug.Log("[P1 capture] index=" + fixtureIndex + " clock=" + Time.realtimeSinceStartupAsDouble.ToString("F3"));
                return new BinaryFileDto {{ bytes = File.ReadAllBytes(path), file_name = Path.GetFileName(path), mime_type = "audio/wav" }};
            }}
            if (!IsRecording || recording == null)"""),
    ], args.restore)
    overlay(args.original, args.project, AUDIO / "QuestionAnswerRecorder.cs", [
        ("        private int lastFrame;", "        private int lastFrame;\n        private int fixtureIndex;"),
        ('            if (clip) throw new InvalidOperationException("이미 응답을 녹음 중입니다.");',
         f"""            if (!string.IsNullOrEmpty({fixture_setting})) return;
            if (clip) throw new InvalidOperationException("이미 응답을 녹음 중입니다.");"""),
        ("            int frequency = clip ? clip.frequency : Rate;", f"""            var fixtures = {fixture_setting};
            if (!string.IsNullOrEmpty(fixtures))
                return System.IO.File.ReadAllBytes(System.IO.Path.Combine(fixtures, "answer-" + fixtureIndex++ + ".wav"));
            int frequency = clip ? clip.frequency : Rate;"""),
    ], args.restore)
    scripts = Path("Assets/02_Scripts")
    overlay(args.original, args.project, scripts / "AudienceQuestionSpeaker.cs", [
        ("        Initialize(); StopSpeech();", f"""        if ((!string.IsNullOrEmpty({fixture_setting})
            || Environment.GetEnvironmentVariable("REHEAR_P1_EDITOR_DESKTOP") == "1")
            && SystemInfo.processorType.Contains("Apple"))
        {{
            StopSpeech();
            if (!voice) voice = gameObject.AddComponent<AudioSource>();
            voice.playOnAwake = false;
            voice.loop = false;
            voice.clip = clip;
            driving = true;
            voice.Play();
            Debug.Log("[P1 question audio] local AudioSource without native lip sync");
            return voice.isPlaying;
        }}
        Initialize(); StopSpeech();"""),
        ("        lock (lipsync)", f"""        if (lipsync == null && (!string.IsNullOrEmpty({fixture_setting})
            || Environment.GetEnvironmentVariable("REHEAR_P1_EDITOR_DESKTOP") == "1")) return;
        lock (lipsync)"""),
    ], args.restore)
    overlay(args.original, args.project, scripts / "Evc/Audience/AudienceReactionCoordinator.cs", [
        ("                activeLayers[layerKey] = new LayerReservation", """                if (!string.IsNullOrEmpty(System.Environment.GetEnvironmentVariable("REHEAR_P1_EDITOR_FIXTURES")))
                    Debug.Log("[P1 reaction] request_id=" + requestId + " sync_group=" + command.sync_group +
                        " actor=" + command.agent_id + " layer=" + command.layer + " clock=" +
                        Time.realtimeSinceStartupAsDouble.ToString("F3"));
                activeLayers[layerKey] = new LayerReservation"""),
    ], args.restore)
    target = args.project / "Assets/Tests/PlayMode/P1LiveSceneTests.cs"
    desktop = args.project / "Assets/RehearDesktopTest.cs"
    if args.restore:
        target.unlink(missing_ok=True)
        target.with_suffix(".cs.meta").unlink(missing_ok=True)
        if args.desktop:
            desktop.unlink(missing_ok=True)
            desktop.with_suffix(".cs.meta").unlink(missing_ok=True)
        return
    if args.desktop:
        assert not desktop.exists(), desktop
        shutil.copyfile(RUNNER / desktop.name, desktop)
    else:
        shutil.copyfile(RUNNER / target.name, target)
    if args.skip_fixtures:
        return
    wav_dir = args.output / "wav"
    wav_dir.mkdir(exist_ok=True)
    with ZipFile(args.fixtures) as bundle:
        prefixes = ("segment-0", "segment-1", "answer-0", "answer-1")
        for index, name in enumerate(prefixes):
            (wav_dir / (name + ".wav")).write_bytes(bundle.read(f"evaluation-clean-{index}.wav"))


if __name__ == "__main__":
    main()
