import asyncio
import io
import json
import wave

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from odi.EVC import router as routes
from odi.EVC.schema import GeneratedQuestion, SmartStartOptions
from odi.EVC.session_store import SessionStore


QUESTION = "마지막 슬라이드의 측정 결과는 어떤 기준과 비교했나요?"
VOICE = "ko-KR-InJoonNeural"
TYPECAST_KEY = "synthetic-typecast"
AZURE_KEY = "synthetic-azure"


def _wav(rate: int) -> bytes:
    output = io.BytesIO()
    with wave.open(output, "wb") as audio:
        audio.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        audio.writeframes(b"\x01\x00" * 1600)
    return output.getvalue()


@pytest.mark.parametrize(
    ("scenario", "expected_providers", "expected_rate"),
    [
        ("success", ["typecast"], 32000),
        ("unconfigured", ["azure"], 24000),
        ("unmapped voice", ["azure"], 24000),
        ("invalid voice settings", ["azure"], 24000),
        ("http error", ["typecast", "azure"], 24000),
        ("invalid wav", ["typecast", "azure"], 24000),
        ("timeout", ["typecast", "azure"], 24000),
        ("both fail", ["typecast", "azure"], None),
    ],
)
def test_unity_receives_question_wav_or_sanitized_provider_error(
    monkeypatch, scenario, expected_providers, expected_rate
):
    monkeypatch.setenv("REHEAR_DATA_ROOT", "")
    monkeypatch.setenv("TYPECAST_API_KEY", "" if scenario == "unconfigured" else TYPECAST_KEY)
    voices = {VOICE: "tc_configured", "ko-KR-SunHiNeural": "tc_other_voice"}
    if scenario == "unmapped voice":
        del voices[VOICE]
    monkeypatch.setenv("TYPECAST_VOICE_IDS", "{" if scenario == "invalid voice settings" else json.dumps(voices))
    monkeypatch.setenv("AZURE_SPEECH_KEY", AZURE_KEY)
    monkeypatch.setenv("AZURE_SPEECH_REGION", "koreacentral")
    providers = []

    async def outbound(request: httpx.Request) -> httpx.Response:
        assert request.method == "POST"
        assert "X-EVC-Session-Token" not in request.headers
        if request.url.host == "api.typecast.ai":
            providers.append("typecast")
            assert request.url.path == "/v1/text-to-speech"
            assert request.headers["X-API-KEY"] == TYPECAST_KEY
            assert json.loads(request.content) == {
                "voice_id": "tc_configured",
                "text": QUESTION,
                "model": "ssfm-v30",
                "language": "kor",
                "output": {"audio_format": "wav"},
            }
            if scenario == "timeout":
                raise httpx.ReadTimeout("simulated timeout")
            if scenario in ("http error", "both fail"):
                return httpx.Response(403, text=TYPECAST_KEY)
            return httpx.Response(
                200, content=b"RIFF-truncated" if scenario == "invalid wav" else _wav(32000)
            )

        providers.append("azure")
        assert request.url.host == "koreacentral.tts.speech.microsoft.com"
        assert request.headers["Ocp-Apim-Subscription-Key"] == AZURE_KEY
        assert "X-API-KEY" not in request.headers
        assert QUESTION in request.content.decode("utf-8")
        assert VOICE in request.content.decode("utf-8")
        if scenario == "both fail":
            return httpx.Response(503, text=AZURE_KEY)
        return httpx.Response(200, content=_wav(24000))

    monkeypatch.setattr(
        httpx, "AsyncClient", lambda **kwargs: AsyncClient(transport=httpx.MockTransport(outbound), **kwargs)
    )

    async def run():
        store = SessionStore()
        record, token = await store.create_session(SmartStartOptions(presentation_title="두 슬라이드 발표"))
        record.question_generation_status = "ready"
        record.generated_questions = [
            GeneratedQuestion(id="q1", order=1, question=QUESTION, intent="근거 요청", source_steps=[2])
        ]
        monkeypatch.setattr(routes, "session_store", store)
        app = FastAPI()
        app.include_router(routes.router)
        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
            response = await client.post(
                f"/xreal_rehear/evc/sessions/{record.session_id}/questions/0/speech",
                headers={
                    "X-EVC-Session-Token": token,
                    "X-Speech-Voice": VOICE,
                    "X-Audience-Id": "audience_01",
                },
            )
        assert providers == expected_providers
        if expected_rate is None:
            assert response.status_code == 502
            assert TYPECAST_KEY not in response.text
            assert AZURE_KEY not in response.text
            return
        assert response.status_code == 200
        assert response.headers["Content-Type"] == "audio/wav"
        assert response.headers["Cache-Control"] == "no-store"
        with wave.open(io.BytesIO(response.content), "rb") as audio:
            assert (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) == (1, 2, expected_rate)
            assert audio.readframes(audio.getnframes()) == b"\x01\x00" * 1600

    asyncio.run(run())
