#if UNITY_EDITOR
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using NUnit.Framework;
using Rehear.Evc.Audio;
using Rehear.Evc.Audience;
using Rehear.Evc.Contracts;
using Rehear.Evc.Presentation;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;
using Object = UnityEngine.Object;

namespace Rehear.Evc.Tests
{
    public sealed class P2LocalVoiceReactionTests
    {
        [UnityTest]
        public IEnumerator SileroCueAppliesOneGazeAndSuppressesIdenticalServerGaze()
        {
            var wav = File.ReadAllBytes(Environment.GetEnvironmentVariable("REHEAR_P2_TEST_WAV"));
            var expected = Environment.GetEnvironmentVariable("REHEAR_P2_TEST_CUES")
                .Split(',').Select(int.Parse).ToArray();
            LogAssert.Expect(LogType.Exception, new Regex("^DllNotFoundException: OVRLipSync"));
            yield return SceneManager.LoadSceneAsync("Scene_02_Presentation");
            yield return null;
            var coordinator = Object.FindFirstObjectByType<AudienceReactionCoordinator>();
            Assert.That(coordinator, Is.Not.Null);
            var gaze = Object.FindObjectsByType<MonoBehaviour>(FindObjectsSortMode.None)
                .Where(item => item.GetType().Name == "AudienceGazeController").ToArray();
            var clock = new PresentationClock(() => 1);
            coordinator.SetClock(clock);
            clock.Start();
            coordinator.SetServerMode(true);
            var endTime = gaze[0].GetType().GetField("serverOverrideEndTime", BindingFlags.Instance | BindingFlags.NonPublic);
            var clearState = gaze.Select(item => (float)endTime.GetValue(item)).ToArray();
            var frames = new List<int>();
            var cueKinds = new List<VoiceCue>();
            var model = Resources.Load<TextAsset>("RehearSilero");
            using var detector = new VoiceActivityDetector(model.bytes);
            var samples = new float[VoiceActivityDetector.FrameSamples];
            for (int offset = 44, sample = 0; offset + samples.Length * 2 <= wav.Length; offset += samples.Length * 2)
            {
                for (int index = 0; index < samples.Length; index++)
                    samples[index] = BitConverter.ToInt16(wav, offset + index * 2) / 32768f;
                sample += samples.Length;
                var cue = detector.Feed(samples);
                if (cue == VoiceCue.None)
                    continue;
                frames.Add(sample);
                cueKinds.Add(cue);
            }

            Assert.That(frames, Is.EqualTo(expected));
            Assert.That(cueKinds.Take(2), Is.EqualTo(new[] { VoiceCue.Start, VoiceCue.Pause }));
            Assert.That(gaze.Select(item => (float)endTime.GetValue(item)), Is.EqualTo(clearState));
            Assert.That(coordinator.TryLocalListeningCue(), Is.True);
            var changed = gaze.Select((item, index) => new { item, index })
                .Single(entry => (float)endTime.GetValue(entry.item) != clearState[entry.index]);
            var agent = changed.item.GetComponent<AudienceAgent>();
            Assert.That(agent, Is.Not.Null);
            float localEnd = (float)endTime.GetValue(changed.item);
            Assert.That(coordinator.TryLocalListeningCue(), Is.False);
            coordinator.HandleIndependentReaction(new AudienceReactionResponse
            {
                request_id = "p2-duplicate",
                commands = new[] { new UnityCommandDto
                {
                    agent_id = agent.AgentId, layer = "GazeHead", action_id = "gaze_head.neutral_listening",
                    selected_variation_id = "BL_01.neutral_listening", priority = 1, duration = 10f,
                    blend_mode = "override", intensity = .25f
                } }
            });
            yield return null;
            Assert.That((float)endTime.GetValue(changed.item), Is.EqualTo(localEnd));
            coordinator.EnterQuestionPhase();
            Assert.That(coordinator.TryLocalListeningCue(), Is.False);
            Debug.Log("[P2 VERIFIED] samples=" + string.Join(",", frames) + " gaze_actor=" + agent.AgentId
                + " identical_server_gaze=suppressed");
        }
    }
}
#endif
