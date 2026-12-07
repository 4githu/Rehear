"""Add the opt-in sequenced stream sender after the P2 PCM reader is installed."""
import argparse
from pathlib import Path
import shutil
import sys

SELF = Path(__file__).resolve().parent
sys.path.insert(0, str(SELF.parents[1] / "p2-vad/unity"))
from install import patch


def install(project):
    if not (project / "Assets/02_Scripts/Evc/Audio/LivePcmReader.cs").is_file():
        raise ValueError("Install the P2 audio sources first.")
    changes = {}
    patch(project, "Presentation/PresentationFlowController.cs", [
        ("        private int lastSlideIndex;", """        private int lastSlideIndex;
        [SerializeField] private bool streamPresentationAudio;
        private PresentationAudioStream liveStream;
        private Exception streamCaptureError;

        public void SetStreamSlide(int index)
        {
            if (liveStream != null)
            {
                int nextSlide = NormalizeServerSlideIndex(index);
                if (nextSlide != lastSlideIndex)
                    CaptureStreamRemainder(commitWindow: true);
                lastSlideIndex = nextSlide;
            }
        }

        private void Update()
        {
            if (liveStream == null || State != PresentationFlowState.Running || streamCaptureError != null)
                return;
            try
            {
                liveStream.Capture(audioCapture, lastSlideIndex, false);
            }
            catch (System.IO.IOException error)
            {
                streamCaptureError = error;
                Debug.LogWarning("[Rehear Stream] Audio capture stopped because the queue is full.");
            }
        }

        private async Task SealStreamAsync(CancellationToken cancellationToken)
        {
            if (liveStream == null)
                return;
            if (streamCaptureError != null)
                throw new System.IO.IOException("Presentation audio exceeded the stream buffer.", streamCaptureError);
            await liveStream.SealAsync(lastSlideIndex, cancellationToken);
        }

        private void CaptureStreamRemainder(bool commitWindow = false)
        {
            if (liveStream == null || !audioCapture || !audioCapture.IsRecording || streamCaptureError != null)
                return;
            try
            {
                liveStream.Capture(audioCapture, lastSlideIndex, true);
                if (commitWindow)
                    liveStream.FlushWindow(lastSlideIndex);
            }
            catch (System.IO.IOException error)
            {
                streamCaptureError = error;
            }
        }"""),
        ("            var audio = audioCapture.FlushSegment();", """            if (liveStream != null)
            {
                if (!string.IsNullOrEmpty(utterancePosition))
                    CaptureStreamRemainder();
                return;
            }

            var audio = audioCapture.FlushSegment();"""),
        ("                if (isActivePresentation)\n                {\n                    if (!presentationFinalizedForQuestions", """                if (liveStream != null)
                {
                    if (isActivePresentation)
                    {
                        SetStreamSlide(currentSlideIndex);
                        cancellationToken.ThrowIfCancellationRequested();
                        CaptureStreamRemainder();
                        audioCapture?.StopCapture();
                        presentationFinalizedForQuestions = true;
                    }
                    await SealStreamAsync(cancellationToken);
                }
                else if (isActivePresentation)
                {
                    if (!presentationFinalizedForQuestions"""),
        ("            audioCapture?.StopCapture();\n            updateService?.StopAccepting();\n            clock.Stop();", """            CaptureStreamRemainder();
            audioCapture?.StopCapture();
            updateService?.StopAccepting();
            clock.Stop();"""),
        ("                FindFirstObjectByType<AudienceSeating>()?.ApplyServerProfiles(startResponse.audiences);", """                var enableStream = streamPresentationAudio;
#if UNITY_EDITOR
                enableStream |= Environment.GetEnvironmentVariable("REHEAR_AUDIO_STREAM") == "1";
#endif
                if (enableStream)
                {
                    var current = PresentationSessionContext.Current;
                    liveStream?.Dispose();
                    streamCaptureError = null;
                    liveStream = new PresentationAudioStream(environmentConfig.BuildApiUrl(
                        "/sessions/" + current.SessionId + "/audio-stream"), current.SessionToken, cancellationToken);
                    await liveStream.ConnectAsync();
                }
                FindFirstObjectByType<AudienceSeating>()?.ApplyServerProfiles(startResponse.audiences);"""),
        ("                audioCapture?.StopCapture();\n                audienceCoordinator?.SetServerMode(false);", """                liveStream?.Dispose();
                liveStream = null;
                audioCapture?.StopCapture();
                audienceCoordinator?.SetServerMode(false);"""),
        ('            Debug.Log(\n                "[EVC] AI 리포트 생성 요청"','''            await SealStreamAsync(cancellationToken);
            Debug.Log(
                "[EVC] AI 리포트 생성 요청"'''),
        ("            lifetimeCancellation?.Cancel();", """            liveStream?.Dispose();
            liveStream = null;
            lifetimeCancellation?.Cancel();"""),
    ], changes)
    patch(project, "../PresentationController.cs", [(
        "        // 슬라이드 전환은 현재 슬라이드 상태만 바꾼다.\n        // 음성은 8초 주기 전송 한 경로에서만 분할한다.",
        "        flowController?.SetStreamSlide(slideIndex);",
    )], changes)
    for path, data in changes.items():
        path.write_bytes(data)
    source = SELF / "PresentationAudioStream.cs"
    shutil.copyfile(source, project / "Assets/02_Scripts/Evc/Audio" / source.name)


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("project", type=Path)
    install(args.parse_args().project)
