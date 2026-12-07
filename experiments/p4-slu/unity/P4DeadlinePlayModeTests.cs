#if UNITY_EDITOR
using System;
using System.Collections;
using System.IO;
using System.Linq;
using System.Reflection;
using System.Text.RegularExpressions;
using NUnit.Framework;
using Rehear.Evc.Audience;
using Rehear.Evc.Contracts;
using Rehear.Evc.Presentation;
using UnityEngine;
using UnityEngine.SceneManagement;
using UnityEngine.TestTools;
using Object = UnityEngine.Object;

namespace Rehear.Evc.Tests
{
    public sealed class P4DeadlinePlayModeTests
    {
        [UnityTest]
        public IEnumerator ScenePlaysFreshServerCueAndDropsExpiredCue()
        {
            string fixture = Environment.GetEnvironmentVariable("REHEAR_P4_REACTION_FIXTURE");
            var reaction = JsonUtility.FromJson<AudienceReactionResponse>(File.ReadAllText(fixture));
            Assert.That(reaction.commands.Length, Is.GreaterThan(0));
            Assert.That(reaction.commands.All(command => command.valid_until_s > command.start_time), Is.True);
            LogAssert.Expect(LogType.Exception, new Regex("^DllNotFoundException: OVRLipSync"));
            yield return SceneManager.LoadSceneAsync("Scene_02_Presentation");
            yield return null;
            var coordinator = Object.FindFirstObjectByType<AudienceReactionCoordinator>();
            Assert.That(coordinator, Is.Not.Null);
            double elapsed = 0;
            var clock = new PresentationClock(() => elapsed);
            clock.Start();
            coordinator.SetClock(clock);
            coordinator.SetServerMode(true);
            var activeLayers = (IDictionary)typeof(AudienceReactionCoordinator)
                .GetField("activeLayers", BindingFlags.Instance | BindingFlags.NonPublic).GetValue(coordinator);
            Assert.That(activeLayers.Count, Is.Zero);
            coordinator.HandleIndependentReaction(reaction);
            elapsed = reaction.commands.Max(command => command.start_time) + .005;
            yield return null;
            yield return null;
            Assert.That(activeLayers.Count, Is.EqualTo(1));
            Assert.That(activeLayers.Contains(reaction.commands[0].agent_id + "|Body|core"), Is.True);
            coordinator.CancelPendingCommands();

            reaction.request_id = "stale-" + reaction.request_id;
            elapsed = reaction.commands.Max(command => command.valid_until_s) + .01;
            coordinator.HandleIndependentReaction(reaction);
            yield return null;
            Assert.That(activeLayers.Count, Is.Zero);

            clock.Stop();
            elapsed = 0;
            clock.Start();
            reaction.request_id = "later-" + reaction.request_id;
            coordinator.HandleIndependentReaction(reaction);
            elapsed = reaction.commands.Max(command => command.valid_until_s) + .01;
            yield return null;
            yield return null;
            Assert.That(activeLayers.Count, Is.Zero);
        }
    }
}
#endif
