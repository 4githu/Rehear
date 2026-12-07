using System;
using System.Runtime.InteropServices;

namespace Rehear.Evc.Audio
{
    public enum VoiceCue { None, Start, Pause }

    public sealed class VoiceActivityDetector : IDisposable
    {
        public const int SampleRate = 16000;
        public const int FrameSamples = 512;
        private const float SpeechThreshold = .8f;
        private IntPtr handle;
        private bool speaking;
        private int consecutive;

        public VoiceActivityDetector(byte[] model)
        {
            handle = Native.Create(model, (UIntPtr)model.Length);
            if (handle == IntPtr.Zero)
                throw new InvalidOperationException("Silero VAD model could not be loaded.");
        }

        public VoiceCue Feed(float[] samples)
        {
            if (handle == IntPtr.Zero)
                throw new ObjectDisposedException(nameof(VoiceActivityDetector));
            if (samples.Length != FrameSamples)
                throw new ArgumentException("Expected 512 mono samples at 16 kHz.", nameof(samples));
            float score = Native.Score(handle, samples);
            if (float.IsNaN(score) || score < 0f || score > 1f)
                throw new InvalidOperationException("Silero VAD inference failed.");
            bool containsSpeech = score >= SpeechThreshold;
            if (containsSpeech == speaking)
            {
                consecutive = 0;
                return VoiceCue.None;
            }

            if (++consecutive < (speaking ? 8 : 2))
                return VoiceCue.None;
            consecutive = 0;
            speaking = containsSpeech;
            return speaking ? VoiceCue.Start : VoiceCue.Pause;
        }

        public void Reset()
        {
            if (handle == IntPtr.Zero)
                throw new ObjectDisposedException(nameof(VoiceActivityDetector));
            Native.Reset(handle);
            speaking = false;
            consecutive = 0;
        }

        public void Dispose()
        {
            if (handle == IntPtr.Zero)
                return;
            Native.Destroy(handle);
            handle = IntPtr.Zero;
        }

        private static class Native
        {
            [DllImport("rehear_vad", EntryPoint = "rehear_vad_create", CallingConvention = CallingConvention.Cdecl)]
            internal static extern IntPtr Create(byte[] model, UIntPtr size);
            [DllImport("rehear_vad", EntryPoint = "rehear_vad_score", CallingConvention = CallingConvention.Cdecl)]
            internal static extern float Score(IntPtr vad, [In] float[] input);
            [DllImport("rehear_vad", EntryPoint = "rehear_vad_reset", CallingConvention = CallingConvention.Cdecl)]
            internal static extern void Reset(IntPtr vad);
            [DllImport("rehear_vad", EntryPoint = "rehear_vad_destroy", CallingConvention = CallingConvention.Cdecl)]
            internal static extern void Destroy(IntPtr vad);
        }
    }
}
