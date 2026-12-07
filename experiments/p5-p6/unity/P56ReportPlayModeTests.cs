#if UNITY_EDITOR
using System;
using System.Collections;
using System.Reflection;
using System.Threading;
using System.Threading.Tasks;
using NUnit.Framework;
using Rehear.Evc.Config;
using Rehear.Evc.Contracts;
using Rehear.Evc.Presentation;
using Rehear.Evc.Report;
using Rehear.Evc.Session;
using Rehear.Evc.Transport;
using Rehear.Evc.Update;
using UnityEditor;
using UnityEngine;
using UnityEngine.Networking;
using UnityEngine.TestTools;

namespace Rehear.Evc.Tests
{
    public sealed class P56ReportPlayModeTests
    {
        private const string Server = "http://127.0.0.1:8106";
        private const BindingFlags PrivateInstance = BindingFlags.Instance | BindingFlags.NonPublic;

        [UnityTest]
        public IEnumerator CoachingWaitsAndRestoresWithAnExplicitSourceApproval()
        {
            var previousHttp = PlayerSettings.insecureHttpOption;
            var config = ScriptableObject.CreateInstance<EvcEnvironmentConfig>();
            var context = PresentationSessionContext.Current;
            GameObject preview = null;
            try
            {
                PlayerSettings.insecureHttpOption = InsecureHttpOption.DevelopmentOnly;
                typeof(EvcEnvironmentConfig).GetField("serverBaseUrl", PrivateInstance).SetValue(config, Server);
                typeof(EvcEnvironmentConfig).GetField("timeoutSeconds", PrivateInstance).SetValue(config, 1);
                var client = new UnityWebRequestEvcApiClient(config);
                var start = client.StartSessionAsync(new StartSessionRequest { presentation_title = "P5 P6 fixture" }, CancellationToken.None);
                yield return WaitFor(start);
                var session = start.Result;
                context.ApplySmartStart(session);
                var sessionService = new EvcSessionService(client, context);
                using var updates = new EvcUpdateService(client, context, sessionService, null, 0);
                var setup = Loopback("/test/seed/" + session.session_id, post: true, token: session.session_token);
                yield return WaitFor(setup);

                var reports = new PresentationReportService(client, context, updates, maxTransientRetries: 0);
                var finish = reports.FinishAfterLastSegmentAsync(5, 0, CancellationToken.None);
                yield return new WaitForSecondsRealtime(1.5f);
                Assert.That(finish.IsCompleted, Is.False, "Coaching must outlast the ordinary request timeout.");
                var waiting = client.GetReportAsync(session.session_id, session.session_token, CancellationToken.None);
                yield return WaitFor(waiting);
                Assert.That(waiting.Result.status, Is.EqualTo("generating"));
                yield return WaitFor(Loopback("/test/release-report", post: true));
                yield return WaitFor(finish);

                var restoring = new PresentationReportService(client, context, updates).RestoreAsync(CancellationToken.None);
                yield return WaitFor(restoring);
                var restored = restoring.Result;
                Assert.That(restored.score.overall_score, Is.EqualTo(finish.Result.score.overall_score));
                Assert.That(restored.generation.source_segment_count, Is.EqualTo(1));
                Assert.That(restored.coaching.status, Is.EqualTo("ready"));
                Assert.That(restored.coaching.criteria, Has.Length.EqualTo(4));
                Assert.That(restored.coaching.criteria[0].score, Is.Zero, "A gap leaves structure unscored.");
                Assert.That(restored.coaching.criteria[1].citations[0].quote, Is.EqualTo("magnitude 9.3"));
                RuntimeReportData.Set(restored);

                var previewType = typeof(CoachingPreviewData).Assembly.GetType("Rehear.Evc.Report.CoachingPreview", true);
                previewType.GetMethod("Attach", BindingFlags.Static | BindingFlags.NonPublic).Invoke(null, new object[] {
                    config.BuildApiUrl("/sessions/" + session.session_id + "/report"), session.session_token,
                });
                preview = GameObject.Find("Rehear Coaching Preview");
                Assert.That(preview, Is.Not.Null);
                var panel = preview.GetComponent(previewType);
                var load = (Task)previewType.GetMethod("LoadClaims", PrivateInstance).Invoke(panel, null);
                yield return WaitFor(load);
                var candidates = (Array)previewType.GetField("claims", PrivateInstance).GetValue(panel);
                Assert.That(candidates, Has.Length.EqualTo(1));
                var before = Loopback("/test/search-calls");
                yield return WaitFor(before);
                Assert.That(before.Result, Is.EqualTo("0"), "Loading candidate claims must not trigger a search.");

                var approval = (Task)previewType.GetMethod("CheckClaim", PrivateInstance).Invoke(panel,
                    new[] { candidates.GetValue(0) });
                yield return WaitFor(approval);
                var after = Loopback("/test/search-calls");
                yield return WaitFor(after);
                Assert.That(after.Result, Is.EqualTo("1"));
                var result = previewType.GetField("result", PrivateInstance).GetValue(panel);
                Assert.That(result, Is.Not.Null);
                Assert.That(result.GetType().GetField("status").GetValue(result), Is.EqualTo("conflicting"));
                var sources = (Array)result.GetType().GetField("sources").GetValue(result);
                Assert.That(sources, Has.Length.EqualTo(2));
                foreach (var source in sources)
                {
                    var url = (string)source.GetType().GetField("url").GetValue(source);
                    Assert.That(new Uri(url).Scheme, Is.EqualTo(Uri.UriSchemeHttps));
                    Assert.That(source.GetType().GetField("excerpt").GetValue(source), Is.Not.Empty);
                    Assert.That(source.GetType().GetField("retrieved_on").GetValue(source), Is.EqualTo("2026-12-03"));
                }
                Assert.That(RuntimeReportData.Report, Is.SameAs(restored));
                Debug.Log("[P5 P6 VERIFIED] Report waited, restored with a gap, and the approved claim returned two HTTPS sources.");
            }
            finally
            {
                if (preview) UnityEngine.Object.Destroy(preview);
                RuntimeReportData.Clear();
                context.ClearEvcSession();
                UnityEngine.Object.Destroy(config);
                PlayerSettings.insecureHttpOption = previousHttp;
            }
        }

        private static async Task<string> Loopback(string path, bool post = false, string token = null)
        {
            using var request = post ? UnityWebRequest.Post(Server + path, "{}", "application/json") :
                UnityWebRequest.Get(Server + path);
            request.timeout = 5;
            if (token != null) request.SetRequestHeader("X-EVC-Session-Token", token);
            var operation = request.SendWebRequest();
            while (!operation.isDone) await Task.Yield();
            Assert.That(request.result, Is.EqualTo(UnityWebRequest.Result.Success), request.error);
            return request.downloadHandler.text;
        }

        private static IEnumerator WaitFor(Task task)
        {
            float deadline = Time.realtimeSinceStartup + 10;
            while (!task.IsCompleted && Time.realtimeSinceStartup < deadline) yield return null;
            Assert.That(task.IsCompleted, Is.True, "Loopback request timed out.");
            task.GetAwaiter().GetResult();
        }
    }
}
#endif
