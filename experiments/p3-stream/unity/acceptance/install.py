"""Install generated-fixture and measurement hooks into a disposable Unity copy."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import shutil
import wave
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
SCRIPTS = Path("Assets/02_Scripts")
CAPTURE = SCRIPTS / "Evc/Audio/AudioSegmentCapture.cs"
COORDINATOR = SCRIPTS / "Evc/Audience/AudienceReactionCoordinator.cs"
UPDATE = SCRIPTS / "Evc/Update/EvcUpdateService.cs"
POLLER = SCRIPTS / "Evc/Audience/AudienceReactionPoller.cs"
PLAY_MODE = Path("Assets/Tests/PlayMode")
BLUR = Path("Assets/Le Tai's Asset/TranslucentImage/Script/BlurTextureRetirement.cs")


def substitute(path, changes):
    source = path.read_text(encoding="utf-8")
    for before, after in changes:
        if after in source:
            continue
        if source.count(before) != 1:
            raise ValueError(f"Unsupported Unity source {path}: {before!r}")
        source = source.replace(before, after)
    path.write_text(source, encoding="utf-8")


def install(project):
    if not project.resolve().is_relative_to(Path("/tmp").resolve()):
        raise ValueError("Run these instrumentation hooks in a disposable Unity copy under /tmp only.")
    substitute(project / CAPTURE, [
        ("        private bool starting;", """        private bool starting;
#if UNITY_EDITOR
        private bool fixtureActive;
        internal static int FixturePosition = -1;
        private int Position => fixtureActive ? FixturePosition : Microphone.GetPosition(DeviceName);
#else
        private int Position => Microphone.GetPosition(DeviceName);
#endif"""),
        ("        public bool IsRecording => recording != null && Microphone.IsRecording(DeviceName);",
         """        public bool IsRecording => recording != null &&
#if UNITY_EDITOR
            (fixtureActive || Microphone.IsRecording(DeviceName));
#else
            Microphone.IsRecording(DeviceName);
#endif"""),
        ("            starting = true;", """#if UNITY_EDITOR
            var fixture = Environment.GetEnvironmentVariable("REHEAR_ACCEPTANCE_WAV");
            if (!string.IsNullOrEmpty(fixture))
            {
                var bytes = File.ReadAllBytes(fixture);
                var samples = new float[(bytes.Length - 44) / 2];
                for (int i = 0; i < samples.Length; i++)
                    samples[i] = BitConverter.ToInt16(bytes, 44 + i * 2) / 32768f;
                recording = AudioClip.Create("Synthetic acceptance PCM", samples.Length + 16000, 1, 16000, false);
                recording.SetData(samples, 0);
                lastPosition = 0;
                FixturePosition = 0;
                fixtureActive = true;
                SetPermissionState(MicrophonePermissionState.Granted);
                return true;
            }
#endif
            starting = true;"""),
        ("writePosition = IsRecording ? Microphone.GetPosition(DeviceName) : -1;",
         "writePosition = IsRecording ? Position : -1;"),
        ("var currentPosition = Microphone.GetPosition(DeviceName);", "var currentPosition = Position;"),
        ("            if (Microphone.IsRecording(DeviceName))", """#if UNITY_EDITOR
            fixtureActive = false;
#endif
            if (Microphone.IsRecording(DeviceName))"""),
    ])
    capture = project / CAPTURE
    substitute(capture, [
        ("            LastUtterancePosition = ClassifyUtterancePosition(",
         """#if UNITY_EDITOR
            if (fixtureActive)
                Debug.Log($"[Acceptance captured] clock={Time.realtimeSinceStartupAsDouble:F6} samples={samples.Length}");
#endif
            LastUtterancePosition = ClassifyUtterancePosition("""),
    ])
    substitute(project / COORDINATOR, [
        ("                    lastLocalGazeLayer = key;",
         """#if UNITY_EDITOR
                    Debug.Log($"[Acceptance played] clock={Time.realtimeSinceStartupAsDouble:F6} actor={agent.AgentId} layer=GazeHead request=local sync=local");
#endif
                    lastLocalGazeLayer = key;"""),
        ("                activeLayers[layerKey] = new LayerReservation",
         """#if UNITY_EDITOR
                Debug.Log($"[Acceptance played] clock={Time.realtimeSinceStartupAsDouble:F6} actor={command.agent_id} layer={command.layer} request={requestId} sync={command.sync_group}");
#endif
                activeLayers[layerKey] = new LayerReservation"""),
    ])
    substitute(project / UPDATE, [
        ("                            response = await apiClient.SendSegmentAsync(request, cancellationToken);",
         """#if UNITY_EDITOR
                            UnityEngine.Debug.Log($"[Acceptance send] clock={UnityEngine.Time.realtimeSinceStartupAsDouble:F6} request={requestId}");
#endif
                            response = await apiClient.SendSegmentAsync(request, cancellationToken);"""),
    ])
    substitute(project / POLLER, [
        ("                        deliver?.Invoke(response);", """#if UNITY_EDITOR
                        if (response.commands != null && response.commands.Length > 0)
                            UnityEngine.Debug.Log($"[Acceptance received] clock={UnityEngine.Time.realtimeSinceStartupAsDouble:F6} request={response.request_id}");
#endif
                        deliver?.Invoke(response);"""),
    ])
    substitute(project / BLUR, [
        ("        if (!instance)", """#if UNITY_EDITOR
        if (Application.isBatchMode)
        {
            Destroy(texture);
            return;
        }
#endif
        if (!instance)"""),
    ])
    shutil.copyfile(HERE / "RehearAcceptanceTests.cs", project / PLAY_MODE / "RehearAcceptanceTests.cs")


def fixtures(archive, output):
    output.mkdir(parents=True, exist_ok=True)
    with ZipFile(archive) as bundle:
        manifest = json.loads(bundle.read("manifest.json"))
        case = next(case for case in manifest["cases"] if case["wav"] == "evaluation-clean-0.wav")
        wav = bundle.read(case["wav"])
    if hashlib.sha256(wav).hexdigest() != case["sha256"]:
        raise ValueError("Audio fixture hash mismatch.")
    if wav[36:40] != b"data":
        raise ValueError("The paced Unity fixture expects PCM at byte 44.")
    (output / "motion.wav").write_bytes(wav)
    boundary = case["events"][-1]["sample"] + 113
    with wave.open(io.BytesIO(wav)) as source, wave.open(str(output / "boundary.wav"), "wb") as target:
        target.setparams(source.getparams())
        target.writeframes(source.readframes(boundary))
    manifest = {"motion_frames": case["frames"], "speech_start_sample": case["events"][0]["sample"],
                "boundary_frames": boundary, "sample_rate": manifest["sample_rate"],
                "motion_sha256": case["sha256"], "boundary_sha256": hashlib.sha256((output / "boundary.wav").read_bytes()).hexdigest()}
    (output / "fixture.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("archive", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    install(args.project)
    fixtures(args.archive, args.output)
