#if UNITY_EDITOR
using System;
using System.Collections;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using NUnit.Framework;
using Rehear.Evc.Audience;
using Rehear.Evc.Audio;
using Rehear.Evc.Config;
using Rehear.Evc.Data;
using Rehear.Evc.Presentation;
using UnityEditor;
using UnityEngine;
using UnityEngine.Animations;
using UnityEngine.Playables;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;
using Object = UnityEngine.Object;

namespace Rehear.Evc.Tests
{
    public sealed class P1LiveSceneTests
    {
        const string Title = "야간 통학 버스 개선 발표";
        const BindingFlags Fields = BindingFlags.Instance | BindingFlags.Public | BindingFlags.NonPublic;

        [UnityTest]
        public IEnumerator PresentationToFeedback()
        {
            var priorHttp = PlayerSettings.insecureHttpOption;
            var priorLocal = EvcEnvironmentConfig.UseLocalRecordingServer;
            var priorSpeech = AzureSpeechConfig.EditorLoopbackBaseUrl;
            var output = Environment.GetEnvironmentVariable("REHEAR_P1_EDITOR_OUTPUT");
            string lastBody = null;
            double bodyAt = 0;
            Application.LogCallback observe = (message, _, kind) =>
            {
                if (kind == LogType.Log && message.StartsWith("[EVC 청중 애니메이션 재생]", StringComparison.Ordinal))
                {
                    lastBody = message;
                    bodyAt = Time.realtimeSinceStartupAsDouble;
                }
            };
            Application.logMessageReceived += observe;
            try
            {
                PlayerSettings.insecureHttpOption = InsecureHttpOption.DevelopmentOnly;
                EvcEnvironmentConfig.UseLocalRecordingServer = true;
                AzureSpeechConfig.EditorLoopbackBaseUrl = "http://127.0.0.1:8093/odi/xreal_rehear/evc";
                SeedSession();
                LogAssert.Expect(LogType.Exception, new Regex("^DllNotFoundException: OVRLipSync"));
                yield return SceneManager.LoadSceneAsync("Scene_02_Presentation");
                yield return null;
                yield return null;

                var controller = Find("PresentationController");
                var qa = Find("QuestionAnswerManager");
                var slides = Find("PresentationManager");
                var flow = Object.FindFirstObjectByType<PresentationFlowController>();
                Call(Find("PresentationSessionReady"), "Confirm");
                Click(Field(controller, "startPresentationButton"));
                yield return Until(() => flow.State == PresentationFlowState.Running, 25, "start");
                double begin = Time.realtimeSinceStartupAsDouble;
                Debug.Log("[P1 flow] running clock=" + begin.ToString("F3"));
                TakeScreenshot(output, "presentation-start.png");

                var players = Object.FindObjectsByType<MonoBehaviour>(FindObjectsSortMode.None)
                    .Where(p => p.GetType().Name == "AudienceAnimationPlayer").ToArray();
                yield return Until(() => lastBody != null, 30, "first reaction");
                var actorId = Regex.Match(lastBody, @"Agent ID: (\w+)").Groups[1].Value;
                var player = players.Single(p => p.GetComponent<AudienceAgent>()?.AgentId == actorId);
                yield return Until(() => HasWeightedClip(player), 3, "weighted audience clip");
                TakeScreenshot(output, "presentation-reaction.png");
                Debug.Log("[P1 flow] weighted clip clock=" + Time.realtimeSinceStartupAsDouble.ToString("F3")
                    + " play_call_clock=" + bodyAt.ToString("F3") + " presentation_elapsed=" + (bodyAt - begin).ToString("F3"));

                if (!(bool)Call(slides, "TryNextSlide"))
                {
                    var textures = new[] { Texture2D.blackTexture, Texture2D.whiteTexture };
                    slides.GetType().GetField("slides").SetValue(slides, textures);
                    Assert.That((bool)Call(slides, "TryNextSlide"), Is.True);
                }
                Assert.That(slides.GetType().GetProperty("CurrentSlideIndex").GetValue(slides), Is.EqualTo(1));
                Debug.Log("[P1 flow] slide=1 clock=" + Time.realtimeSinceStartupAsDouble.ToString("F3"));

                Click(Field(controller, "endPresentationButton"));
                var modal = GameObject.Find("Action confirmation");
                Assert.That(modal, Is.Not.Null, "End button did not show its confirmation.");
                var buttons = modal.GetComponentsInChildren<Component>().Where(c => c.GetType().Name == "Button").ToArray();
                Click(buttons[1]);
                yield return Until(() => State(qa) == "ReadyToAnswer", 70, "first question speech");
                Assert.That(flow.Questions.Count, Is.EqualTo(2));
                Assert.That(PresentationSessionContext.Current.Step, Is.EqualTo(2));
                Debug.Log("[P1 flow] first_question_ready clock=" + Time.realtimeSinceStartupAsDouble.ToString("F3")
                    + " final_step=" + PresentationSessionContext.Current.Step);

                var originalSecond = flow.Questions[1].question;
                Click(Field(qa, "actionButton"));
                yield return Until(() => State(qa) == "Answering" && Clickable(Field(qa, "actionButton")), 20, "first recording");
                yield return new WaitForSecondsRealtime(1f);
                Click(Field(qa, "actionButton"));
                yield return Until(() => (int)Field(qa, "currentIdx") == 1 && State(qa) == "ReadyToAnswer", 60, "follow-up speech");
                var texts = (string[])Field(qa, "questionContents");
                Assert.That(texts[1], Is.Not.Empty.And.Not.EqualTo(texts[0]));
                Debug.Log("[P1 flow] followup_ready clock=" + Time.realtimeSinceStartupAsDouble.ToString("F3")
                    + " changed_initial_second=" + (texts[1] != originalSecond));
                Click(Field(qa, "actionButton"));
                yield return Until(() => State(qa) == "Answering" && Clickable(Field(qa, "actionButton")), 20, "second recording");
                yield return new WaitForSecondsRealtime(1f);
                LogAssert.Expect(LogType.Error, new Regex(
                    @"^Some objects were not cleaned up when closing the scene\.[\s\S]*Blur texture retirement"));
                LogAssert.Expect(LogType.Exception, new Regex("^DllNotFoundException: OVRLipSync"));
                Click(Field(qa, "actionButton"));
                yield return Until(() => State(qa) == "ReadyToFinish", 60, "last answer");
                Debug.Log("[P1 flow] answers_saved clock=" + Time.realtimeSinceStartupAsDouble.ToString("F3"));
                yield return Until(() => SceneManager.GetActiveScene().name == "Scene_03_Feedback", 65, "feedback scene");
                yield return null;
                yield return null;
                var reportType = typeof(RuntimeReportData);
                var report = (Rehear.Evc.Contracts.ReportFeedback)reportType.GetProperty("Report").GetValue(null);
                var scoreText = Field(Find("Scene03Manager"), "scoreText");
                Assert.That(scoreText.GetType().GetProperty("text").GetValue(scoreText), Is.EqualTo(report.score.overall_score.ToString()));
                Assert.That(report.generation.source_segment_count, Is.EqualTo(2));
                Debug.Log("[P1 flow] feedback clock=" + Time.realtimeSinceStartupAsDouble.ToString("F3")
                    + " score=" + report.score.overall_score + " generator=" + report.generation.generator);
                TakeScreenshot(output, "feedback.png");
                if (!Application.isBatchMode)
                    yield return new WaitForSecondsRealtime(.5f);
            }
            finally
            {
                Application.logMessageReceived -= observe;
                EvcEnvironmentConfig.UseLocalRecordingServer = priorLocal;
                AzureSpeechConfig.EditorLoopbackBaseUrl = priorSpeech;
                PlayerSettings.insecureHttpOption = priorHttp;
                PresentationSessionContext.Current.ClearAll();
                AppType("RuntimeSessionData").GetMethod("Clear").Invoke(null, null);
                RuntimeReportData.Clear();
            }
        }

        [UnityTest]
        public IEnumerator NativeMicrophone()
        {
            Debug.Log("[P1 mic] enumerated_devices=" + Microphone.devices.Length);
            Assert.That(Microphone.devices.Length, Is.GreaterThan(0), "macOS exposed no microphone to Unity.");
            LogAssert.Expect(LogType.Exception, new Regex("^DllNotFoundException: OVRLipSync"));
            yield return SceneManager.LoadSceneAsync("Scene_02_Presentation");
            var capture = Object.FindFirstObjectByType<AudioSegmentCapture>();
            Assert.That(capture, Is.Not.Null);
            var source = new GameObject("P1 microphone tone").AddComponent<AudioSource>();
            var tone = AudioClip.Create("P1 530 Hz tone", 32000, 1, 16000, false);
            var samples = new float[32000];
            for (int i = 0; i < samples.Length; i++)
                samples[i] = .28f * Mathf.Sin(2 * Mathf.PI * 530 * i / 16000);
            tone.SetData(samples, 0);
            source.clip = tone;
            try
            {
                using var timeout = new System.Threading.CancellationTokenSource(TimeSpan.FromSeconds(10));
                var ready = capture.StartCaptureAsync(timeout.Token);
                yield return Until(() => ready.IsCompleted, 13, "microphone permission and start");
                bool started = ready.GetAwaiter().GetResult();
                Debug.Log("[P1 mic] started=" + started + " permission=" + capture.PermissionState
                    + " batchmode=" + Application.isBatchMode);
                Assert.That(started, Is.True, "Could not start the native microphone. Permission: " + capture.PermissionState);
                yield return Until(() => Microphone.GetPosition(null) > 0, 6, "native microphone buffer");
                Debug.Log("[P1 mic] sample_position=" + Microphone.GetPosition(null)
                    + " authorized=" + capture.PermissionState);
                yield return new WaitForSecondsRealtime(1.2f);
                capture.FlushSegment();
                source.Play();
                yield return new WaitForSecondsRealtime(2.2f);
                var signal = capture.FlushSegment();
                Assert.That(signal?.bytes?.Length ?? 0, Is.GreaterThan(44), "Captured audio did not pass the existing RMS gate.");
                using var wav = new BinaryReader(new MemoryStream(signal.bytes));
                wav.BaseStream.Position = 22;
                int channels = wav.ReadInt16();
                int rate = wav.ReadInt32();
                wav.BaseStream.Position = 44;
                int frames = (signal.bytes.Length - 44) / (2 * channels);
                double totalEnergy = 0, inPhase = 0, quadrature = 0;
                for (int i = 0; i < frames; i++)
                {
                    double value = 0;
                    for (int j = 0; j < channels; j++) value += wav.ReadInt16() / 32768.0;
                    value /= channels;
                    var angle = 2 * Math.PI * 530 * i / rate;
                    inPhase += value * Math.Cos(angle);
                    quadrature += value * Math.Sin(angle);
                    totalEnergy += value * value;
                }
                double toneFraction = 2 * (inPhase * inPhase + quadrature * quadrature) / (frames * totalEnergy);
                Debug.Log("[P1 mic] frames=" + frames + " rate=" + rate + " tone_energy_fraction=" + toneFraction.ToString("F4"));
                Assert.That(toneFraction, Is.GreaterThan(.05), "The recorded segment did not contain the local 530 Hz reference.");
            }
            finally
            {
                capture.StopCapture();
                Object.Destroy(source.gameObject);
                Object.Destroy(tone);
            }
        }

        static void SeedSession()
        {
            const string json = "{\"page_1\":{\"duration_minutes\":2,\"environment_type\":\"classroom\",\"qa_count\":2,"
                + "\"presentation_title\":\"" + Title + "\",\"used_language\":\"ko\"},\"page_2\":{\"presentation_script_content\":\""
                + Title + "\"},\"page_3\":{\"audience_expertise\":\"middle\",\"audience_interest\":\"middle\",\"audience_scale\":6}}";
            var seed = JsonUtility.FromJson<PresentationDataDto>(json);
            seed.pin = "0123";
            seed.presentation_title = Title;
            Assert.That(PresentationSessionContext.Current.BeginPresentation(seed).IsValid, Is.True);
            var runtime = JsonUtility.FromJson(json, AppType("SessionData"));
            AppType("RuntimeSessionData").GetMethod("Load").Invoke(null, new[] { (object)seed.pin, runtime });
        }

        static void TakeScreenshot(string output, string filename)
        {
            if (!Application.isBatchMode && !string.IsNullOrEmpty(output))
                ScreenCapture.CaptureScreenshot(Path.Combine(output, filename));
        }

        static IEnumerator Until(Func<bool> condition, float seconds, string stage)
        {
            var deadline = Time.realtimeSinceStartupAsDouble + seconds;
            while (!condition() && Time.realtimeSinceStartupAsDouble < deadline)
                yield return null;
            Assert.That(condition(), Is.True, "Timed out in " + stage);
        }

        static bool HasWeightedClip(MonoBehaviour player)
        {
            var mixer = (AnimationMixerPlayable)Field(player, "mixer");
            return mixer.IsValid() && mixer.GetInputCount() > 1 && mixer.GetInputWeight(1) > .01f;
        }

        static Type AppType(string name) => Type.GetType(name + ", Assembly-CSharp", true);
        static Object Find(string name) => Object.FindFirstObjectByType(AppType(name), FindObjectsInactive.Include);
        static object Field(object target, string name) => target.GetType().GetField(name, Fields).GetValue(target);
        static object Call(object target, string name) => target.GetType().GetMethod(name, Fields, null, Type.EmptyTypes, null).Invoke(target, null);
        static string State(object qa) => Field(qa, "state").ToString();

        static bool Clickable(object button)
        {
            var component = (Component)button;
            return component.gameObject.activeInHierarchy
                && (bool)button.GetType().GetProperty("interactable").GetValue(button);
        }

        static void Click(object button)
        {
            Assert.That(Clickable(button), Is.True, "Button inactive: " + ((Component)button).name);
            var onClick = button.GetType().GetProperty("onClick").GetValue(button);
            Call(onClick, "Invoke");
        }
    }
}
#endif
