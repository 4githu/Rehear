using System;
using UnityEngine;
using Rehear.Evc.Audience;

namespace Rehear.Evc.Audio
{
    internal sealed class LocalVoiceReaction : MonoBehaviour
    {
        private VoiceActivityDetector detector;
        private AudioSegmentCapture capture;
        private AudienceReactionCoordinator coordinator;
        private readonly LivePcmReader reader = new LivePcmReader();
        private bool playback;
        private int observedSamples;

        internal static void Attach(AudioSegmentCapture capture, AudienceReactionCoordinator coordinator)
        {
            if (capture.GetComponent<LocalVoiceReaction>())
                return;
            string mode = null;
#if UNITY_EDITOR
            mode = Environment.GetEnvironmentVariable("REHEAR_LOCAL_VAD");
#endif
            mode ??= Resources.Load<TextAsset>("RehearVadMode")?.text.Trim();
            if (mode != "observe" && mode != "play")
                return;
            var model = Resources.Load<TextAsset>("RehearSilero");
            if (!model)
            {
                Debug.LogWarning("[Rehear VAD] Silero model missing.");
                return;
            }

            try
            {
                var detector = new VoiceActivityDetector(model.bytes);
                var reaction = capture.gameObject.AddComponent<LocalVoiceReaction>();
                reaction.detector = detector;
                reaction.capture = capture;
                reaction.coordinator = coordinator;
                reaction.playback = mode == "play";
            }
            catch (Exception error) when (error is DllNotFoundException || error is EntryPointNotFoundException || error is InvalidOperationException)
            {
                Debug.LogWarning("[Rehear VAD] " + error.GetType().Name);
            }
        }

        internal static bool ApplyCue(AudienceReactionCoordinator coordinator, VoiceCue cue, bool playback)
        {
            return playback && cue != VoiceCue.None && coordinator && coordinator.TryLocalListeningCue();
        }

        private void Update()
        {
            if (!capture.TryGetLiveAudio(out var clip, out var writePosition))
            {
                if (reader.SetSource(null))
                    detector.Reset();
                return;
            }
            if (reader.SetSource(clip))
            {
                detector.Reset();
                observedSamples = 0;
            }

            try
            {
                for (int block = 0; block < 8 && reader.Read(writePosition) > 0; block++)
                {
                    observedSamples += VoiceActivityDetector.FrameSamples;
                    var cue = detector.Feed(reader.Frame);
                    if (cue == VoiceCue.None)
                        continue;
                    bool played = ApplyCue(coordinator, cue, playback);
                    Debug.Log($"[Rehear VAD] {cue} sample={observedSamples} played={played}");
                }
            }
            catch (InvalidOperationException error)
            {
                Debug.LogWarning("[Rehear VAD] " + error.Message);
                enabled = false;
            }
        }

        private void OnDestroy() => detector?.Dispose();
    }
}
