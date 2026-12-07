#if UNITY_EDITOR
using System;
using System.Collections;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using NUnit.Framework;
using Rehear.Evc.Audience;
using Rehear.Evc.Audio;
using Rehear.Evc.Config;
using Rehear.Evc.Data;
using Rehear.Evc.Presentation;
using UnityEditor;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;
using Object = UnityEngine.Object;

namespace Rehear.Evc.Tests
{
    public sealed class RehearAcceptanceTests
    {
        private const BindingFlags Members = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;
        private static readonly Regex Played = new Regex(
            @"^\[Acceptance played\] clock=(?<clock>[\d.]+) actor=(?<actor>\S+) layer=(?<layer>\S+) request=(?<request>\S+) sync=(?<sync>\S+)");
        private static readonly FieldInfo PcmPosition = typeof(AudioSegmentCapture).GetField("FixturePosition", BindingFlags.Static | BindingFlags.NonPublic);
        private static string SessionToken => (string)typeof(PresentationSessionContext).GetProperty("SessionToken", Members)
            .GetValue(PresentationSessionContext.Current);
        private static string Output => Environment.GetEnvironmentVariable("REHEAR_ACCEPTANCE_OUTPUT");
        private InsecureHttpOption previousHttp;
        private bool previousLocal;
        private string previousSpeech;

        [SetUp]
        public void SetUp()
        {
            previousHttp = PlayerSettings.insecureHttpOption;
            previousLocal = EvcEnvironmentConfig.UseLocalRecordingServer;
            previousSpeech = AzureSpeechConfig.EditorLoopbackBaseUrl;
            PlayerSettings.insecureHttpOption = InsecureHttpOption.DevelopmentOnly;
            EvcEnvironmentConfig.UseLocalRecordingServer = true;
            AzureSpeechConfig.EditorLoopbackBaseUrl = "http://127.0.0.1:8093/odi/xreal_rehear/evc";
        }

        [TearDown]
        public void TearDown()
        {
            PlayerSettings.insecureHttpOption = previousHttp;
            EvcEnvironmentConfig.UseLocalRecordingServer = previousLocal;
            AzureSpeechConfig.EditorLoopbackBaseUrl = previousSpeech;
            Environment.SetEnvironmentVariable("REHEAR_LOCAL_VAD", null);
            Environment.SetEnvironmentVariable("REHEAR_AUDIO_STREAM", null);
            Environment.SetEnvironmentVariable("REHEAR_ACCEPTANCE_WAV", null);
            PresentationSessionContext.Current.ClearAll();
            AppType("RuntimeSessionData").GetMethod("Clear").Invoke(null, null);
            RuntimeReportData.Clear();
        }

        [UnityTest]
        public IEnumerator TheFinishButtonSealsFinalSamplesDespiteLostFrameAndCommitReplies()
        {
            yield return LoadScene("skip-fixture", 0, true, "boundary.wav");
            var size = (File.ReadAllBytes(Path.Combine(Output, "boundary.wav")).Length - 44) / 2;
            yield return Pace(size);
            string session = PresentationSessionContext.Current.SessionId;
            string token = SessionToken;
            ExpectLipSyncOnSceneLoad();
            EndWithButton();
            yield return Until(() => SceneManager.GetActiveScene().name == "Scene_03_Feedback", 40, "feedback after skipped Q&A");
            var report = RuntimeReportData.Report;
            Assert.That(report.generation.source_segment_count, Is.GreaterThan(0));
            yield return VerifySealed(session, token, size, 0, report.generation.source_segment_count);
            Debug.Log($"[Acceptance skip] session={session} expected_sample={size} report_segments={report.generation.source_segment_count} feedback=true");
        }

        [UnityTest]
        public IEnumerator SpeechOutageLeavesQuestionRetryAvailable()
        {
            yield return LoadScene("speech-fixture", 1, true, "boundary.wav");
            var size = (File.ReadAllBytes(Path.Combine(Output, "boundary.wav")).Length - 44) / 2;
            yield return Pace(size);
            string session = PresentationSessionContext.Current.SessionId;
            string token = SessionToken;
            EndWithButton();
            var flow = Object.FindFirstObjectByType<PresentationFlowController>();
            var qa = Find("QuestionAnswerManager");
            yield return Until(() => Field(qa, "state").ToString() == "QuestionAudioFailed", 35, "question speech failure");
            Assert.That(flow.Questions.Count, Is.EqualTo(1));
            Assert.That(flow.Questions[0].source_steps, Is.Not.Empty);
            var button = Field(qa, "actionButton");
            Assert.That(Clickable(button), Is.True);
            Click(button);
            yield return Until(() => Field(qa, "state").ToString() == "QuestionAudioFailed", 15, "question speech retry");
            Assert.That(Clickable(button), Is.True);
            yield return VerifySealed(session, token, size, 1, null);
            Debug.Log($"[Acceptance speech] session={session} expected_sample={size} retry_available=true");
        }

        [UnityTest]
        public IEnumerator NativeMicrophoneEndSealsTheLastCapturedSamples()
        {
            if (Environment.GetEnvironmentVariable("REHEAR_ACCEPTANCE_NATIVE") != "1")
                Assert.Ignore("Enable this hardware check explicitly on a desktop with microphone permission.");
            yield return LoadScene("native-end", 0, true, null);
            var source = new GameObject("Acceptance locally generated speech").AddComponent<AudioSource>();
            var clip = ReadFixture("boundary.wav", out var size);
            source.clip = clip;
            source.Play();
            yield return new WaitForSecondsRealtime(clip.length);
            string session = PresentationSessionContext.Current.SessionId;
            string token = SessionToken;
            ExpectLipSyncOnSceneLoad();
            EndWithButton();
            yield return Until(() => SceneManager.GetActiveScene().name == "Scene_03_Feedback", 40, "native microphone feedback");
            yield return VerifySealed(session, token, null, 0, RuntimeReportData.Report.generation.source_segment_count);
            Object.Destroy(clip);
            Debug.Log($"[Acceptance native] session={session} played_reference_samples={size}");
        }

        [UnityTest]
        public IEnumerator CompareFirstAudienceMotionOnIdenticalPacedPcm()
        {
            int pairs = int.Parse(Environment.GetEnvironmentVariable("REHEAR_ACCEPTANCE_PAIRS") ?? "5");
            var metadata = JsonUtility.FromJson<Fixture>(File.ReadAllText(Path.Combine(Output, "fixture.json")));
            try
            {
                for (int run = 0; run < pairs * 2; run++)
                    yield return ObserveMotion(run, metadata);
            }
            finally
            {
                PcmPosition.SetValue(null, -1);
            }
        }

        private static IEnumerator ObserveMotion(int run, Fixture fixture)
        {
            string mode = run % 2 == 0 ? "off" : "play";
            Environment.SetEnvironmentVariable("REHEAR_LOCAL_VAD", mode);
            yield return LoadScene($"motion-{run}", 0, false, "motion.wav");
            var flow = Object.FindFirstObjectByType<PresentationFlowController>();
            var poses = Object.FindObjectsByType<AudienceAgent>(FindObjectsSortMode.None)
                .Select(AudiencePose.TryCreate).Where(pose => pose != null).ToDictionary(pose => pose.Id);
            Assert.That(poses.Count, Is.GreaterThan(0));
            var presenter = Camera.main;
            Assert.That(presenter, Is.Not.Null);
            var observer = new GameObject("Acceptance audience view").AddComponent<Camera>();
            observer.enabled = false;
            observer.farClipPlane = presenter.farClipPlane;
            observer.aspect = 16f / 9f;
            observer.fieldOfView = 74f;
            observer.nearClipPlane = .05f;
            observer.cullingMask = presenter.cullingMask & ~(1 << 5);
            var audienceCenter = poses.Values.Aggregate(Vector3.zero, (position, pose) => position + pose.Gaze.transform.position) / poses.Count;
            var towardPresenter = Vector3.ProjectOnPlane(presenter.transform.position - audienceCenter, Vector3.up);
            if (towardPresenter.sqrMagnitude < .01f)
                towardPresenter = poses.Values.First().Gaze.transform.forward;
            observer.transform.position = audienceCenter + towardPresenter.normalized * 3.5f + Vector3.up * 1.65f;
            observer.transform.LookAt(audienceCenter + Vector3.up * 1.15f);
            foreach (var pose in poses.Values) pose.LookAway();
            yield return new WaitForSecondsRealtime(.65f);
            Match first = null;
            Application.LogCallback command = (message, _, __) =>
            {
                if (first == null && String.IsNullOrEmpty(message) == false && message.StartsWith("[Acceptance played]"))
                {
                    var match = Played.Match(message);
                    if (match.Success) first = match;
                }
            };
            double started = Time.realtimeSinceStartupAsDouble;
            double last = started;
            double largestFrameGap = 0;
            double visible = 0;
            double projection = 0;
            double rotation = 0;
            string session = PresentationSessionContext.Current.SessionId;
            var recorder = Environment.GetEnvironmentVariable("REHEAR_ACCEPTANCE_RECORD") == "1" ? new CaptureFrames(observer, run) : null;
            try
            {
                Application.logMessageReceived += command;
                while (Time.realtimeSinceStartupAsDouble < started + 16 && visible == 0)
                {
                    var now = Time.realtimeSinceStartupAsDouble;
                    largestFrameGap = Math.Max(largestFrameGap, now - last);
                    last = now;
                    var elapsed = now - started;
                    PcmPosition.SetValue(null, Math.Min(fixture.motion_frames, (int)(16000 * elapsed)));
                    if (first == null)
                    {
                        foreach (var pose in poses.Values) pose.Remember();
                    }
                    else if (poses.TryGetValue(first.Groups["actor"].Value, out var pose))
                    {
                        rotation = Quaternion.Angle(pose.PreviousRotation, pose.Head.rotation);
                        var previous = observer.WorldToViewportPoint(pose.PreviousPosition);
                        var position = observer.WorldToViewportPoint(pose.Head.position);
                        projection = Vector2.Distance(previous, position);
                        if (position.z > 0 && position.x >= 0 && position.x <= 1 && position.y >= 0 && position.y <= 1 &&
                            (rotation >= 1 || projection >= .002))
                        {
                            visible = now;
                            recorder?.MarkTarget(position);
                        }
                    }
                    if (recorder != null)
                        recorder.Sample(now - started);
                    yield return null;
                }
                Assert.That(first, Is.Not.Null, $"No command for {mode} in run {run}");
                Assert.That(visible, Is.GreaterThan(0), $"No camera-framed skeletal motion for {mode} in run {run}: {first}");
                var commandTime = double.Parse(first.Groups["clock"].Value, CultureInfo.InvariantCulture);
                var onset = started + fixture.speech_start_sample / 16000.0;
                var measurement = FormattableString.Invariant(
                    $"[Acceptance motion] pair={run / 2} mode={mode} session={session} request={first.Groups["request"].Value} sync={first.Groups["sync"].Value} actor={first.Groups["actor"].Value} layer={first.Groups["layer"].Value} onset_clock={onset:F6} command_ms={(commandTime - onset) * 1000:F2} motion_ms={(visible - onset) * 1000:F2} motion_degrees={rotation:F2} projected_distance={projection:F5} largest_frame_gap_ms={largestFrameGap * 1000:F1} recorded={recorder != null}");
                Debug.Log(measurement);
                File.AppendAllLines(Path.Combine(Output, "motion.log"), new[] { measurement });
                if (recorder != null)
                {
                    var until = Time.realtimeSinceStartupAsDouble + .7;
                    while (Time.realtimeSinceStartupAsDouble < until)
                    {
                        recorder.Sample(Time.realtimeSinceStartupAsDouble - started);
                        yield return null;
                    }
                }
            }
            finally
            {
                recorder?.Dispose();
                Object.Destroy(observer.gameObject);
                Application.logMessageReceived -= command;
                flow.StopFlow();
            }
        }

        private static IEnumerator LoadScene(string title, int questionCount, bool stream, string wav)
        {
            Environment.SetEnvironmentVariable("REHEAR_AUDIO_STREAM", stream ? "1" : "0");
            Environment.SetEnvironmentVariable("REHEAR_ACCEPTANCE_WAV", wav == null ? null : Path.Combine(Output, wav));
            if (stream)
                Environment.SetEnvironmentVariable("REHEAR_LOCAL_VAD", "off");
            PresentationSessionContext.Current.ClearAll();
            RuntimeReportData.Clear();
            const string tail = "\"used_language\":\"ko\"},\"page_2\":{\"presentation_script_content\":\"Synthetic evaluation fixture\"},"
                + "\"page_3\":{\"audience_expertise\":\"middle\",\"audience_interest\":\"middle\",\"audience_scale\":6}}";
            var json = "{\"page_1\":{\"duration_minutes\":2,\"environment_type\":\"classroom\",\"qa_count\":"
                + questionCount + ",\"presentation_title\":\"" + title + "\"," + tail;
            var seed = JsonUtility.FromJson<PresentationDataDto>(json);
            seed.pin = "0123";
            seed.presentation_title = title;
            Assert.That(PresentationSessionContext.Current.BeginPresentation(seed).IsValid, Is.True);
            var runtime = JsonUtility.FromJson(json, AppType("SessionData"));
            AppType("RuntimeSessionData").GetMethod("Load").Invoke(null, new[] { (object)seed.pin, runtime });

            ExpectLipSyncOnSceneLoad();
            UnityEngine.Random.InitState(2303);
            yield return SceneManager.LoadSceneAsync("Scene_02_Presentation");
            yield return null;
            yield return null;
            Call(Find("PresentationSessionReady"), "Confirm");
            var controller = Find("PresentationController");
            Click(Field(controller, "startPresentationButton"));
            var flow = Object.FindFirstObjectByType<PresentationFlowController>();
            yield return Until(() => flow.State == PresentationFlowState.Running || flow.State == PresentationFlowState.Failed,
                20, "presentation start");
            var capture = Object.FindFirstObjectByType<AudioSegmentCapture>();
            Assert.That(flow.State, Is.EqualTo(PresentationFlowState.Running), $"Presentation did not start. Microphone permission={capture.PermissionState}.");
            Debug.Log($"[Acceptance running] session={PresentationSessionContext.Current.SessionId} stream={stream} native={wav == null} permission={capture.PermissionState}");
        }

        private static IEnumerator Pace(int size)
        {
            double started = Time.realtimeSinceStartupAsDouble;
            while (true)
            {
                var sample = (int)((Time.realtimeSinceStartupAsDouble - started) * 16000);
                PcmPosition.SetValue(null, Math.Min(sample, size));
                if (sample >= size) yield break;
                yield return null;
            }
        }

        private static AudioClip ReadFixture(string name, out int size)
        {
            var bytes = File.ReadAllBytes(Path.Combine(Output, name));
            size = (bytes.Length - 44) / 2;
            var samples = new float[size];
            for (int index = 0; index < size; index++)
                samples[index] = BitConverter.ToInt16(bytes, 44 + index * 2) / 32768f;
            var clip = AudioClip.Create("Acceptance acoustic reference", size, 1, 16000, false);
            clip.SetData(samples, 0);
            return clip;
        }

        private static void EndWithButton()
        {
            Click(Field(Find("PresentationController"), "endPresentationButton"));
            var modal = GameObject.Find("Action confirmation");
            Assert.That(modal, Is.Not.Null);
            var buttons = modal.GetComponentsInChildren<Component>().Where(c => c.GetType().Name == "Button").ToArray();
            Click(buttons[1]);
        }

        private static IEnumerator VerifySealed(string session, string token, int? samples, int questions, int? step)
        {
            using var request = UnityWebRequest.Get("http://127.0.0.1:8093/acceptance/" + session);
            request.SetRequestHeader("X-EVC-Session-Token", token);
            request.timeout = 10;
            yield return request.SendWebRequest();
            Assert.That(request.result, Is.EqualTo(UnityWebRequest.Result.Success), request.error);
            var seal = JsonUtility.FromJson<Seal>(request.downloadHandler.text);
            Assert.That(seal.is_sealed, Is.True);
            if (samples.HasValue)
                Assert.That(seal.final_samples, Is.EqualTo(samples.Value));
            else
                Assert.That(seal.final_samples, Is.GreaterThan(0));
            Assert.That(seal.questions, Is.EqualTo(questions));
            if (step.HasValue)
                Assert.That(seal.step, Is.EqualTo(step.Value));
            Debug.Log($"[Acceptance seal] session={session} samples={seal.final_samples} final_seq={seal.last_seq} step={seal.step} questions={seal.questions}");
        }

        private static void ExpectLipSyncOnSceneLoad()
        {
            LogAssert.Expect(LogType.Exception, new Regex("^DllNotFoundException: OVRLipSync"));
        }

        private static IEnumerator Until(Func<bool> condition, float timeout, string stage)
        {
            var end = Time.realtimeSinceStartupAsDouble + timeout;
            while (!condition() && Time.realtimeSinceStartupAsDouble < end)
                yield return null;
            Assert.That(condition(), Is.True, "Timed out: " + stage);
        }

        private static Type AppType(string name) => Type.GetType(name + ", Assembly-CSharp", true);
        private static Object Find(string name) => Object.FindFirstObjectByType(AppType(name), FindObjectsInactive.Include);
        private static object Field(object target, string name) => target.GetType().GetField(name, Members).GetValue(target);
        private static void Call(object target, string name) => target.GetType().GetMethod(name, Members, null, Type.EmptyTypes, null).Invoke(target, null);
        private static bool Clickable(object button) => ((Component)button).gameObject.activeInHierarchy
            && (bool)button.GetType().GetProperty("interactable").GetValue(button);

        private static void Click(object button)
        {
            Assert.That(Clickable(button), Is.True, "Button inactive: " + ((Component)button).name);
            Call(button.GetType().GetProperty("onClick").GetValue(button), "Invoke");
        }

        [Serializable] private sealed class Seal { public bool is_sealed; public int final_samples, last_seq, step, questions; }
        [Serializable] private sealed class Fixture { public int motion_frames, speech_start_sample; }

        private sealed class AudiencePose
        {
            internal string Id;
            internal Transform Head;
            internal MonoBehaviour Gaze;
            internal Quaternion PreviousRotation;
            internal Vector3 PreviousPosition;

            internal void LookAway()
            {
                Gaze.GetType().GetMethod("ApplyServerGaze").Invoke(Gaze, new object[] { "gaze_head.off_target", 20f, -1f });
            }

            internal void Remember()
            {
                PreviousRotation = Head.rotation;
                PreviousPosition = Head.position;
            }

            internal static AudiencePose TryCreate(AudienceAgent agent)
            {
                var gaze = agent.GetComponents<MonoBehaviour>().FirstOrDefault(component => component.GetType().Name == "AudienceGazeController");
                if (!gaze || !agent.isActiveAndEnabled) return null;
                var head = (Transform)Field(gaze, "headBone");
                return head ? new AudiencePose { Id = agent.AgentId, Head = head, Gaze = gaze } : null;
            }
        }

        private sealed class CaptureFrames : IDisposable
        {
            private readonly string directory;
            private readonly Camera camera;
            private readonly RenderTexture target;
            private readonly Texture2D pixels;
            private int index;
            private double next;

            internal CaptureFrames(Camera observer, int run)
            {
                directory = Path.Combine(Output, "video-frames-" + run);
                Directory.CreateDirectory(directory);
                camera = observer;
                target = new RenderTexture(640, 360, 24);
                camera.targetTexture = target;
                pixels = new Texture2D(640, 360, TextureFormat.RGB24, false);
            }

            internal void MarkTarget(Vector3 viewport)
            {
                File.WriteAllText(Path.Combine(directory, "target.txt"),
                    FormattableString.Invariant($"{viewport.x:F6},{viewport.y:F6}"));
            }

            internal void Sample(double elapsed)
            {
                if (elapsed < next) return;
                next = elapsed + .065;
                camera.Render();
                var previous = RenderTexture.active;
                RenderTexture.active = target;
                pixels.ReadPixels(new Rect(0, 0, 640, 360), 0, 0);
                RenderTexture.active = previous;
                File.WriteAllBytes(Path.Combine(directory, $"{index++:D4}.png"), pixels.EncodeToPNG());
                File.AppendAllLines(Path.Combine(directory, "timestamps.txt"),
                    new[] { elapsed.ToString("F6", CultureInfo.InvariantCulture) });
            }

            public void Dispose()
            {
                camera.targetTexture = null;
                Object.Destroy(target);
                Object.Destroy(pixels);
            }
        }
    }
}
#endif
