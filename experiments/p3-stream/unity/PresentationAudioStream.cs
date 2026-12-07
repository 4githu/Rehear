using System;
using System.Collections.Generic;
using System.IO;
using System.Net.WebSockets;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using UnityEngine;

namespace Rehear.Evc.Audio
{
    internal sealed class PresentationAudioStream : IDisposable
    {
        private const int PacketSamples = 4096;
        private const int MaxQueuedMessages = 96;
        private readonly Uri endpoint;
        private readonly string token;
        private readonly CancellationToken lifetime;
        private readonly bool stageEvaluation;
        private readonly LivePcmReader reader = new LivePcmReader();
        private readonly byte[] packet = new byte[PacketSamples * 2];
        private readonly Queue<Request> requests = new Queue<Request>();
        private ClientWebSocket socket;
        private Task sending = Task.CompletedTask;
        private Exception sendError;
        private int packetSize, nextSequence, nextSample;
        private int lastEnqueuedCommit = -1;
        private bool disposed;
        private bool sealedStream;

        internal PresentationAudioStream(string endpoint, string token, CancellationToken lifetime)
        {
            var url = new UriBuilder(endpoint);
            url.Scheme = url.Scheme == "https" ? "wss" : "ws";
            if (url.Scheme == "ws" && !url.Uri.IsLoopback)
                throw new InvalidOperationException("Presentation audio streaming requires HTTPS.");
            this.endpoint = url.Uri;
            this.token = token;
            this.lifetime = lifetime;
#if UNITY_EDITOR
            stageEvaluation = Environment.GetEnvironmentVariable("REHEAR_SEMANTIC_REACTIONS") == "1";
#endif
        }

        internal async Task ConnectAsync()
        {
            socket?.Dispose();
            socket = new ClientWebSocket();
            socket.Options.SetRequestHeader("X-EVC-Session-Token", token);
            using var timeout = CancellationTokenSource.CreateLinkedTokenSource(lifetime);
            timeout.CancelAfter(TimeSpan.FromSeconds(12));
            await socket.ConnectAsync(endpoint, timeout.Token);
            var hello = await ReceiveAsync(timeout.Token);
            if (hello.type != "ready")
                throw new IOException("Audio stream handshake failed.");
        }

        internal bool Capture(AudioSegmentCapture capture, int slideIndex, bool flush)
        {
            if (!capture.TryGetLiveAudio(out var clip, out var position))
                return false;
            reader.SetSource(clip);
            int limit = flush ? clip.samples : 8;
            for (int block = 0; block < limit; block++)
            {
                int samples = reader.Read(position, flush);
                if (samples == 0)
                    break;
                QueueSamples(reader.Frame, samples, slideIndex);
            }
            if (flush)
                QueuePacket(slideIndex);
            StartSender();
            return true;
        }

        internal void QueueSamples(float[] audio, int samples, int slideIndex)
        {
            for (int i = 0; i < samples; i++)
            {
                var pcm = (short)Mathf.RoundToInt(Mathf.Clamp(audio[i], -1f, 1f) * 32767f);
                packet[packetSize++] = (byte)pcm;
                packet[packetSize++] = (byte)(pcm >> 8);
                if (packetSize == packet.Length)
                    QueuePacket(slideIndex);
            }
        }

        private void QueuePacket(int slideIndex)
        {
            if (packetSize == 0)
                return;
            if (requests.Count >= MaxQueuedMessages)
                throw new IOException("Audio cannot be queued while the connection is unavailable.");
            var frame = new FrameMessage { type = "audio", seq = nextSequence, sample_start = nextSample,
                slide_index = slideIndex, pcm = Convert.ToBase64String(packet, 0, packetSize) };
            requests.Enqueue(new Request(JsonUtility.ToJson(frame), "ack", nextSequence));
            nextSequence++;
            nextSample += packetSize / 2;
            packetSize = 0;
            if (nextSequence - 1 - lastEnqueuedCommit >= (stageEvaluation ? 32 : 12))
                QueueCommit(slideIndex);
        }

        private void QueueCommit(int slideIndex)
        {
            int last = nextSequence - 1;
            if (last <= lastEnqueuedCommit)
                return;
            var commit = new CommitMessage { type = stageEvaluation ? "stage" : "commit",
                last_seq = last, slide_index = slideIndex };
            requests.Enqueue(new Request(JsonUtility.ToJson(commit), stageEvaluation ? "staged" : "committed", last));
            lastEnqueuedCommit = last;
        }

        internal void FlushWindow(int slideIndex)
        {
            QueuePacket(slideIndex);
            QueueCommit(slideIndex);
            StartSender();
        }

        internal async Task SealAsync(int slideIndex, CancellationToken cancellation)
        {
            if (sealedStream)
                return;
            sendError = null;
            FlushWindow(slideIndex);
            await sending;
            cancellation.ThrowIfCancellationRequested();
            if (sendError != null)
                throw new IOException("Presentation audio could not be finalized.", sendError);

            var message = new SealMessage { type = "seal", last_seq = nextSequence - 1 };
            var reply = await ExchangeAsync(new Request(JsonUtility.ToJson(message), "sealed", message.last_seq));
            sealedStream = true;
            Debug.Log("[Rehear Stream] sealed final_step=" + reply.final_step);
        }

        private void StartSender()
        {
            if (!disposed && sending.IsCompleted && sendError == null && requests.Count > 0)
                sending = SendQueuedAsync();
        }

        private async Task SendQueuedAsync()
        {
            try
            {
                while (!disposed && requests.Count > 0)
                {
                    await ExchangeAsync(requests.Peek());
                    requests.Dequeue();
                }
            }
            catch (Exception error) when (error is IOException || error is WebSocketException || error is OperationCanceledException)
            {
                sendError = error;
                if (!disposed)
                    Debug.LogWarning("[Rehear Stream] " + error.GetType().Name);
            }
        }

        private async Task<Reply> ExchangeAsync(Request request)
        {
            for (int attempt = 0; ; attempt++)
            {
                try
                {
                    if (socket == null || socket.State != WebSocketState.Open)
                        await ConnectAsync();
                    using var timeout = CancellationTokenSource.CreateLinkedTokenSource(lifetime);
                    timeout.CancelAfter(TimeSpan.FromSeconds(40));
                    var segment = new ArraySegment<byte>(Encoding.UTF8.GetBytes(request.Json));
                    await socket.SendAsync(segment, WebSocketMessageType.Text, true, timeout.Token);
                    var response = await ReceiveAsync(timeout.Token);
                    if (response.type == "error")
                        throw new IOException("Audio stream rejected the request: " + response.code);
                    int sequence = response.type == "ack" ? response.seq : response.last_seq;
                    if (response.type != request.ResponseType || sequence != request.Sequence)
                        throw new IOException("Audio stream response does not match the request.");
                    return response;
                }
                catch (Exception error) when (attempt < 2 && !lifetime.IsCancellationRequested &&
                    (error is IOException || error is WebSocketException || error is OperationCanceledException))
                {
                    socket?.Dispose();
                    socket = null;
                }
            }
        }

        private async Task<Reply> ReceiveAsync(CancellationToken cancellation)
        {
            var buffer = new byte[4096];
            using var body = new MemoryStream();
            WebSocketReceiveResult piece;
            do
            {
                piece = await socket.ReceiveAsync(new ArraySegment<byte>(buffer), cancellation);
                if (piece.MessageType != WebSocketMessageType.Text || body.Length + piece.Count > 65536)
                    throw new IOException("Invalid audio stream response.");
                body.Write(buffer, 0, piece.Count);
            } while (!piece.EndOfMessage);
            var reply = JsonUtility.FromJson<Reply>(Encoding.UTF8.GetString(body.ToArray()));
            return reply ?? throw new IOException("Empty audio stream response.");
        }

        public void Dispose()
        {
            disposed = true;
            socket?.Dispose();
        }

        private sealed class Request
        {
            internal readonly string Json, ResponseType;
            internal readonly int Sequence;

            internal Request(string json, string responseType, int sequence)
            {
                Json = json;
                ResponseType = responseType;
                Sequence = sequence;
            }
        }

        [Serializable] private sealed class FrameMessage { public string type, pcm; public int seq, sample_start, slide_index; }
        [Serializable] private sealed class CommitMessage { public string type; public int last_seq, slide_index; }
        [Serializable] private sealed class SealMessage { public string type; public int last_seq; }
        [Serializable] private sealed class Reply { public string type, code; public int seq, last_seq, final_step; }
    }
}
