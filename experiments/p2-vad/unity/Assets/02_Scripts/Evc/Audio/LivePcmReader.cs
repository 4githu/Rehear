using System;
using UnityEngine;

namespace Rehear.Evc.Audio
{
    internal sealed class LivePcmReader
    {
        internal readonly float[] Frame = new float[VoiceActivityDetector.FrameSamples];
        private AudioClip source;
        private int readPosition;
        private double consumedFraction;
        private float[] interleaved = Array.Empty<float>();

        internal bool SetSource(AudioClip clip)
        {
            if (source == clip)
                return false;
            source = clip;
            readPosition = 0;
            consumedFraction = 0;
            return true;
        }

        internal int Read(int writePosition, bool flushPartial = false)
        {
            if (!source || writePosition < 0 || writePosition >= source.samples)
                return 0;
            var available = (writePosition - readPosition + source.samples) % source.samples;
            double stride = source.frequency / (double)VoiceActivityDetector.SampleRate;
            int monoCount = Math.Min(Frame.Length, (int)((available - consumedFraction) / stride));
            if (monoCount <= 0 || (!flushPartial && monoCount != Frame.Length))
                return 0;
            int inputFrames = (int)Math.Ceiling(consumedFraction + monoCount * stride);
            int required = inputFrames * source.channels;
            if (interleaved.Length != required)
                interleaved = new float[required];
            if (!source.GetData(interleaved, readPosition))
                return 0;

            for (int i = 0; i < monoCount; i++)
            {
                double position = consumedFraction + i * stride;
                int left = (int)position;
                int right = Math.Min(left + 1, inputFrames - 1);
                Frame[i] = Mathf.Lerp(Downmix(left), Downmix(right), (float)(position - left));
            }
            double consumed = consumedFraction + monoCount * stride;
            readPosition = (readPosition + (int)consumed) % source.samples;
            consumedFraction = consumed - (int)consumed;
            return monoCount;
        }

        private float Downmix(int position)
        {
            float total = 0;
            for (int channel = 0; channel < source.channels; channel++)
                total += interleaved[position * source.channels + channel];
            return total / source.channels;
        }
    }
}
