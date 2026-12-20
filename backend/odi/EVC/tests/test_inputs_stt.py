import asyncio
import wave
import struct
from pathlib import Path

import pytest
from pydantic import ValidationError

from odi.EVC.inputs import (
    InputValidationError,
    PayloadTooLargeError,
    UnsupportedMediaTypeError,
    normalize_segment_context,
    save_slide_upload,
    temporary_audio_file,
)
from odi.EVC.schema import SpeechTextResult, SpeechWord
from odi.EVC.speech2text import (
    STTProviderConfigurationError,
    STTProviderError,
    STTUnverifiedEmptyTranscriptError,
    is_verified_quiet_wav,
    normalize_deepgram_response,
    normalize_provider_name,
    transcribe_audio,
    validate_provider_configuration,
)


class FakeUpload:
    def __init__(self, data: bytes, filename: str, content_type: str) -> None:
        self._data = data
        self._offset = 0
        self.filename = filename
        self.content_type = content_type

    async def read(self, size: int = -1) -> bytes:
        if size < 0:
            size = len(self._data) - self._offset
        chunk = self._data[self._offset : self._offset + size]
        self._offset += len(chunk)
        return chunk


def test_temporary_audio_is_validated_and_always_removed() -> None:
    async def scenario() -> None:
        upload = FakeUpload(b"RIFF-test", "voice.wav", "audio/wav")
        captured: Path | None = None
        async with temporary_audio_file(upload, max_bytes=100) as path:
            captured = path
            assert path.read_bytes() == b"RIFF-test"
        assert captured is not None
        assert not captured.exists()

    asyncio.run(scenario())


def test_upload_limits_and_media_types_fail_without_leaving_files(tmp_path: Path) -> None:
    async def scenario() -> None:
        with pytest.raises(PayloadTooLargeError):
            async with temporary_audio_file(
                FakeUpload(b"12345", "voice.wav", "audio/wav"),
                max_bytes=4,
            ):
                pass

        with pytest.raises(UnsupportedMediaTypeError):
            await save_slide_upload(
                FakeUpload(b"text", "slides.txt", "text/plain"),
                tmp_path,
            )
        assert list(tmp_path.iterdir()) == []

    asyncio.run(scenario())


def test_context_normalization_validates_slide_language_and_events() -> None:
    context = normalize_segment_context(
        slides=[],
        current_slide_index=0,
        utterance_position="slide_transition",
        language="ko-KR",
        gaze_delivery_score=None,
        slide_reference=False,
        event_signals='{"information_dense": 0.6}',
        client_time_s=2.5,
        audience_gaze_ratio=0.625,
    )
    assert context.slide_reference is True
    assert context.event_signals.slide_reference == 1.0
    assert context.event_signals.information_dense == 0.6
    assert context.audience_gaze_ratio == 0.625

    with pytest.raises(InputValidationError):
        normalize_segment_context(
            slides=[],
            current_slide_index=1,
            utterance_position="during_speech",
            language="ko-KR",
            gaze_delivery_score=None,
            slide_reference=False,
            event_signals=None,
            client_time_s=0.0,
        )

    with pytest.raises(InputValidationError):
        normalize_segment_context(
            slides=[],
            current_slide_index=0,
            utterance_position="during_speech",
            language="not a tag",
            gaze_delivery_score=None,
            slide_reference=False,
            event_signals=None,
            client_time_s=0.0,
        )

    with pytest.raises(ValidationError):
        normalize_segment_context(
            slides=[],
            current_slide_index=0,
            utterance_position="during_speech",
            language="ko-KR",
            gaze_delivery_score=None,
            slide_reference=False,
            event_signals='{"unknown": 1}',
            client_time_s=0.0,
        )


def test_deepgram_response_is_normalized_and_invalid_timing_is_rejected() -> None:
    result = normalize_deepgram_response(
        {
            "results": {
                "channels": [
                    {
                        "alternatives": [
                            {
                                "transcript": "안녕하세요",
                                "words": [
                                    {
                                        "word": "안녕하세요",
                                        "start": 0.1,
                                        "end": 0.8,
                                        "confidence": 0.95,
                                    }
                                ],
                            }
                        ]
                    }
                ]
            }
        }
    )
    assert result.transcript == "안녕하세요"
    assert result.words[0].confidence == 0.95

    with pytest.raises(STTProviderError):
        normalize_deepgram_response({"results": {"channels": []}})
    with pytest.raises(ValidationError):
        SpeechWord(word="bad", start=1.0, end=0.5, confidence=0.5)


def test_async_stt_boundary_supports_test_provider_and_retries(tmp_path: Path) -> None:
    class FlakyProvider:
        def __init__(self) -> None:
            self.calls = 0

        def transcribe(self, file_path: str | Path, language: str) -> SpeechTextResult:
            self.calls += 1
            if self.calls == 1:
                raise STTProviderError("temporary")
            return SpeechTextResult(transcript="ok", words=[])

    async def scenario() -> None:
        provider = FlakyProvider()
        result = await transcribe_audio(
            tmp_path / "audio.wav",
            provider=provider,
            timeout_s=1,
            retries=1,
        )
        assert result.transcript == "ok"
        assert provider.calls == 2

    asyncio.run(scenario())


def _pcm16_wav(path: Path, sample: int) -> Path:
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "not compressed"))
        wav.writeframes(struct.pack("<hh", sample, -sample) * 8000)
    return path


def test_empty_recognition_distinguishes_quiet_and_recoverable_audio(tmp_path) -> None:
    quiet = _pcm16_wav(tmp_path / "quiet.wav", 0)
    audible = _pcm16_wav(tmp_path / "audible.wav", 1800)
    assert is_verified_quiet_wav(quiet)
    assert not is_verified_quiet_wav(audible)
    assert not is_verified_quiet_wav(tmp_path / "unknown.mp3")

    class Provider:
        def __init__(self, recover=False):
            self.calls = 0
            self.recover = recover

        def transcribe(self, *_):
            self.calls += 1
            return SpeechTextResult(transcript="recognized" if self.recover and self.calls > 1 else "")

    async def scenario():
        silence = Provider()
        assert (await transcribe_audio(quiet, provider=silence, verify_empty_audio=True)).transcript == ""
        assert silence.calls == 1
        retry = Provider(recover=True)
        assert (await transcribe_audio(audible, provider=retry, verify_empty_audio=True)).transcript == "recognized"
        assert retry.calls == 2
        failed = Provider()
        with pytest.raises(STTUnverifiedEmptyTranscriptError):
            await transcribe_audio(audible, provider=failed, verify_empty_audio=True, retries=1)
        assert failed.calls == 2

    asyncio.run(scenario())


def test_stt_provider_preference_is_strict_and_validated_before_use(monkeypatch) -> None:
    assert normalize_provider_name("Azure") == "azure"
    assert normalize_provider_name("deepgram") == "deepgram"
    with pytest.raises(STTProviderConfigurationError):
        normalize_provider_name("automatic")

    monkeypatch.delenv("DEEPGRAM_API_KEY", raising=False)
    with pytest.raises(STTProviderConfigurationError, match="DEEPGRAM_API_KEY"):
        validate_provider_configuration("deepgram")

    monkeypatch.delenv("AZURE_SPEECH_KEY", raising=False)
    monkeypatch.delenv("AZURE_SPEECH_REGION", raising=False)
    with pytest.raises(STTProviderConfigurationError, match="AZURE_SPEECH"):
        validate_provider_configuration("azure")

    monkeypatch.setenv("AZURE_SPEECH_KEY", "test-key")
    monkeypatch.setenv("AZURE_SPEECH_REGION", "koreacentral")
    monkeypatch.setattr("odi.EVC.speech2text.importlib.util.find_spec", lambda _name: None)
    with pytest.raises(STTProviderConfigurationError, match="azure-cognitiveservices-speech"):
        validate_provider_configuration("azure")
