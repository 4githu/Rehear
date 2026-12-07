"""Install the P2 source and prepared native files into a Unity checkout."""
import argparse
from hashlib import sha256
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parent
SCRIPTS = Path("Assets/02_Scripts/Evc")
MODEL_SHA256 = "f6f4407b41e05e277e7f5cfd9b9ae957b1dfe763c6076a934734c0b448e09b31"


def patch(project, name, entries, changes):
    path = project / SCRIPTS / name
    source = path.read_bytes()
    for old, new in entries:
        old, new = old.encode(), new.encode()
        if new in source:
            continue
        if source.count(old) != 1:
            raise ValueError(f"Unsupported Unity source: {path}")
        source = source.replace(old, new, 1)
    changes[path] = source


def install(project, model, native, mode, tests):
    if not (project / "ProjectSettings/ProjectVersion.txt").is_file():
        raise ValueError("Expected a Unity project.")
    weights = model.read_bytes()
    if sha256(weights).hexdigest() != MODEL_SHA256:
        raise ValueError("Silero model hash mismatch.")
    if native and not (native / "librehear_vad.dylib").exists() and not (native / "librehear_vad.so").exists():
        raise ValueError("Missing compiled Silero libraries.")
    changes = {}
    patch(project, "Audio/AudioSegmentCapture.cs", [(
        "        public BinaryFileDto FlushSegment()",
        """        internal bool TryGetLiveAudio(out AudioClip clip, out int writePosition)
        {
            clip = recording;
            writePosition = IsRecording ? Microphone.GetPosition(DeviceName) : -1;
            return writePosition >= 0;
        }

        public BinaryFileDto FlushSegment()""",
    )], changes)
    patch(project, "Presentation/PresentationFlowController.cs", [(
        "                clock.Start();\n                SetState(PresentationFlowState.Running, string.Empty);",
        """                clock.Start();
                LocalVoiceReaction.Attach(audioCapture, audienceCoordinator);
                SetState(PresentationFlowState.Running, string.Empty);""",
    )], changes)
    patch(project, "Audience/AudienceReactionCoordinator.cs", [
        ("    public sealed class AudienceReactionCoordinator", """    public interface ILocalListeningGazeReceiver
    {
        bool TryLocalListeningGaze(float duration);
    }

    public sealed class AudienceReactionCoordinator"""),
        ("        private int responseVersion;", """        private int responseVersion;
        private string lastLocalGazeLayer;
        private double lastLocalCueUntil;"""),
        ("        public void EnterQuestionPhase()", """        public bool TryLocalListeningCue()
        {
            if (!serverMode || clock == null || !clock.IsRunning || clock.IsPaused ||
                clock.ElapsedSeconds < lastLocalCueUntil)
                return false;

            var now = clock.ElapsedSeconds;
            foreach (var agent in agents)
            {
                if (!agent || !agent.isActiveAndEnabled)
                    continue;
                string key = agent.AgentId + "|GazeHead";
                if (activeLayers.TryGetValue(key, out var active) && active.EndTime > now)
                    continue;
                foreach (var component in agent.GetComponents<MonoBehaviour>())
                {
                    if (!(component is ILocalListeningGazeReceiver gaze) || !gaze.TryLocalListeningGaze(1.4f))
                        continue;
                    lastLocalGazeLayer = key;
                    lastLocalCueUntil = now + 1.4f;
                    return true;
                }
            }
            return false;
        }

        public void EnterQuestionPhase()"""),
        ("                var now = clock.ElapsedSeconds;\n                if (activeLayers", """                var now = clock.ElapsedSeconds;
                if (layerKey == lastLocalGazeLayer && now < lastLocalCueUntil &&
                    command.action_id == "gaze_head.neutral_listening")
                    continue;
                if (activeLayers"""),
        ("            activeLayers.Clear();", """            activeLayers.Clear();
            lastLocalGazeLayer = null;
            lastLocalCueUntil = 0;"""),
    ], changes)
    patch(project, "../AudienceGazeController.cs", [
        ("IAudienceQuestionPhaseReceiver\n", "IAudienceQuestionPhaseReceiver, ILocalListeningGazeReceiver\n"),
        ("    public void ApplyServerGaze(", """    public bool TryLocalListeningGaze(float duration)
    {
        if (!isActiveAndEnabled || !presenterTarget)
            return false;
        ApplyServerGaze("gaze_head.neutral_listening", duration);
        return true;
    }

    public void ApplyServerGaze("""),
    ], changes)
    for path, data in changes.items():
        path.write_bytes(data)

    for source in (ROOT / "Assets").rglob("*.cs"):
        relative = source.relative_to(ROOT)
        if "Tests" not in relative.parts or tests:
            shutil.copyfile(source, project / relative)
    resources = project / "Assets/Resources"
    resources.mkdir(exist_ok=True)
    (resources / "RehearSilero.bytes").write_bytes(weights)
    (resources / "RehearVadMode.txt").write_text(mode + "\n")
    if native:
        macos = project / "Assets/Plugins/macOS"
        android = project / "Assets/Plugins/Android/libs/arm64-v8a"
        for name in ("librehear_vad.dylib", "libonnxruntime.1.dylib", "librehear_vad.so", "libonnxruntime.so"):
            source = native / name
            if source.is_file():
                target = macos if source.suffix == ".dylib" else android
                target.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--native", type=Path)
    parser.add_argument("--mode", choices=("off", "observe", "play"), default="observe")
    parser.add_argument("--tests", action="store_true")
    arguments = parser.parse_args()
    install(arguments.project, arguments.model, arguments.native, arguments.mode, arguments.tests)
