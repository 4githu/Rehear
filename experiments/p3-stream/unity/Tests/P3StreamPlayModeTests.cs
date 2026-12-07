#if UNITY_EDITOR
using System;
using System.Collections;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using NUnit.Framework;
using Rehear.Evc.Audio;
using Rehear.Evc.Config;
using Rehear.Evc.Contracts;
using Rehear.Evc.Transport;
using UnityEditor;
using UnityEngine;
using UnityEngine.TestTools;

namespace Rehear.Evc.Tests
{
    public sealed class P3StreamPlayModeTests
    {
        [UnityTest]
        public IEnumerator UnityStreamSendsFinalPacketAndSharesItWithCoaching()
        {
            var prior = PlayerSettings.insecureHttpOption;
            var local = EvcEnvironmentConfig.UseLocalRecordingServer;
            var config = ScriptableObject.CreateInstance<EvcEnvironmentConfig>();
            IDisposable stream = null;
            try
            {
                PlayerSettings.insecureHttpOption = InsecureHttpOption.DevelopmentOnly;
                EvcEnvironmentConfig.UseLocalRecordingServer = true;
                var client = new UnityWebRequestEvcApiClient(config);
                var start = client.StartSessionAsync(new StartSessionRequest { presentation_title = "P3 P5 fixture" }, CancellationToken.None);
                yield return WaitFor(start);
                var session = start.Result;
                var url = config.BuildApiUrl("/sessions/" + session.session_id + "/audio-stream");
                var type = typeof(VoiceActivityDetector).Assembly.GetType("Rehear.Evc.Audio.PresentationAudioStream", true);
                const BindingFlags instance = BindingFlags.Instance | BindingFlags.NonPublic;
                stream = (IDisposable)Activator.CreateInstance(type, instance, null,
                    new object[] { url, session.session_token, CancellationToken.None }, null);
                yield return WaitFor((Task)type.GetMethod("ConnectAsync", instance).Invoke(stream, null));
                var samples = new float[4400];
                for (int i = 0; i < samples.Length; i++)
                    samples[i] = .05f * Mathf.Sin(i * .2f);
                type.GetMethod("QueueSamples", instance).Invoke(stream, new object[] { samples, samples.Length, 0 });
                yield return WaitFor((Task)type.GetMethod("SealAsync", instance).Invoke(stream, new object[] { 0, CancellationToken.None }));
                var report = client.FinishSessionAsync(session.session_id, session.session_token, Guid.NewGuid().ToString("D"),
                    10, 0, CancellationToken.None);
                yield return WaitFor(report);
                Assert.That(report.Result.report.generation.source_segment_count, Is.EqualTo(1));
                var coaching = report.Result.report.coaching;
                Assert.That(coaching.status, Is.EqualTo("ready"));
                Assert.That(coaching.criteria.Length, Is.EqualTo(4));
                Assert.That(coaching.criteria[0].citations[0].quote, Does.Contain("공개 발표"));
                Debug.Log("[P3 P5 VERIFIED] partial packet sealed, one final segment, four coaching criteria received.");
            }
            finally
            {
                stream?.Dispose();
                UnityEngine.Object.Destroy(config);
                EvcEnvironmentConfig.UseLocalRecordingServer = local;
                PlayerSettings.insecureHttpOption = prior;
            }
        }

        private static IEnumerator WaitFor(Task task)
        {
            float deadline = Time.realtimeSinceStartup + 25f;
            while (!task.IsCompleted && Time.realtimeSinceStartup < deadline)
                yield return null;
            Assert.That(task.IsCompleted, Is.True, "Loopback request timed out.");
            task.GetAwaiter().GetResult();
        }
    }
}
#endif
