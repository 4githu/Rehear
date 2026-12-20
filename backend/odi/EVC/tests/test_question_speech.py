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
        ("rate limited", ["typecast", "typecast", "azure"], 24000),
        ("server error", ["typecast", "typecast", "azure"], 24000),
        ("invalid wav", ["typecast", "azure"], 24000),
        ("timeout", ["typecast", "typecast", "azure"], 24000),
        ("read recovered", ["typecast", "typecast"], 32000),
        ("connection recovered", ["typecast", "typecast"], 32000),
        ("deadline", ["typecast", "azure"], 24000),
        ("invalid fallback wav", ["typecast", "azure"], None),
        ("both fail", ["typecast", "azure"], None),
    ],
)
@pytest.mark.parametrize("requested_voice", [VOICE, "M01"])
def test_unity_receives_question_wav_or_sanitized_provider_error(
    monkeypatch, scenario, expected_providers, expected_rate, requested_voice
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
    if scenario == "deadline":
        from odi.EVC import question_speech
        monkeypatch.setattr(question_speech, "TYPECAST_TIMEOUT_S", 0.05)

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
            if scenario == "deadline":
                await asyncio.sleep(0.2)
            if scenario == "timeout" or (scenario == "read recovered" and providers.count("typecast") == 1):
                raise httpx.ReadTimeout("simulated timeout")
            if scenario == "connection recovered" and providers.count("typecast") == 1:
                raise httpx.ConnectError("simulated connection failure")
            if scenario in ("http error", "both fail", "invalid fallback wav"):
                return httpx.Response(403, text=TYPECAST_KEY)
            if scenario in ("rate limited", "server error"):
                return httpx.Response(429 if scenario == "rate limited" else 503)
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
        return httpx.Response(200, content=b"RIFF-truncated" if scenario == "invalid fallback wav" else _wav(24000))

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
            url = f"/xreal_rehear/evc/sessions/{record.session_id}/questions/0/speech"
            headers = {"X-EVC-Session-Token": token, "X-Speech-Voice": requested_voice, "X-Audience-Id": "audience_01"}
            if expected_rate is None:
                response = await client.post(url, headers=headers)
            else:
                response, duplicate = await asyncio.gather(client.post(url, headers=headers), client.post(url, headers=headers))
                assert duplicate.status_code == response.status_code == 200
                assert duplicate.content == response.content
                assert duplicate.headers["X-Rehear-Speech-Provider"] == response.headers["X-Rehear-Speech-Provider"]
        assert providers == expected_providers
        if expected_rate is None:
            assert response.status_code == 502
            assert TYPECAST_KEY not in response.text
            assert AZURE_KEY not in response.text
            return
        assert response.status_code == 200
        assert response.headers["Content-Type"] == "audio/wav"
        assert response.headers["Cache-Control"] == "no-store"
        assert response.headers["X-Rehear-Speech-Provider"] == expected_providers[-1]
        with wave.open(io.BytesIO(response.content), "rb") as audio:
            assert (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) == (1, 2, expected_rate)
            assert audio.readframes(audio.getnframes()) == b"\x01\x00" * 1600

    asyncio.run(run())


def test_actor_specific_typecast_mapping_takes_precedence_over_azure_alias(monkeypatch):
    from odi.EVC import question_speech
    monkeypatch.setenv("REHEAR_DATA_ROOT", "")
    monkeypatch.setenv("TYPECAST_API_KEY", TYPECAST_KEY)
    monkeypatch.setenv("TYPECAST_VOICE_IDS", json.dumps({"M01": "actor-specific", VOICE: "legacy"}))
    seen = []
    async def outbound(request):
        seen.append(json.loads(request.content)["voice_id"])
        return httpx.Response(200, content=_wav(32000))
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: AsyncClient(transport=httpx.MockTransport(outbound), **kwargs))
    audio, provider = asyncio.run(question_speech.synthesize_question(QUESTION, "M01", request_id="actor-test"))
    assert provider == "typecast" and audio == _wav(32000) and seen == ["actor-specific"]


def test_same_gender_default_only_and_known_mismatch():
    from odi.EVC.voice_profiles import DEFAULT_TYPECAST_VOICE_IDS, resolve_typecast_voice, voice_mapping_status
    male = DEFAULT_TYPECAST_VOICE_IDS['ko-KR-BongJinNeural']
    female = DEFAULT_TYPECAST_VOICE_IDS['ko-KR-SunHiNeural']
    assert resolve_typecast_voice({'ko-KR-BongJinNeural':male}, 'M05') == male
    assert resolve_typecast_voice({'ko-KR-BongJinNeural':male}, 'W05') is None
    assert resolve_typecast_voice({'M05':female, 'ko-KR-BongJinNeural':male}, 'M05') == male
    assert voice_mapping_status('M05', female) == 'voice_gender_mismatch'
    assert voice_mapping_status('W01', 'custom') == 'voice_unverified'


def test_speech_rejects_a_different_actual_actor(monkeypatch):
    async def run():
        store = SessionStore()
        record, token = await store.create_session(SmartStartOptions(presentation_title='Actor identity'))
        record.audiences[0].profile.actor_code = 'W04'
        record.audiences[1].profile.actor_code = 'M01'
        record.generated_questions = [GeneratedQuestion(id='q1',order=1,question=QUESTION,intent='근거 요청',source_steps=[1])]
        record.question_generation_status='ready'
        monkeypatch.setattr(routes, 'session_store', store)
        app=FastAPI(); app.include_router(routes.router)
        async with AsyncClient(transport=ASGITransport(app=app),base_url='http://test') as client:
            response=await client.post(f'/xreal_rehear/evc/sessions/{record.session_id}/questions/0/speech',headers={
                'X-EVC-Session-Token':token,'X-Speech-Voice':'M01','X-Audience-Id':record.audiences[0].agent_id})
            assert response.status_code==422
            assert not record.qa_audience_bindings
            record.qa_audience_bindings[0] = record.audiences[0].agent_id
            response=await client.post(f'/xreal_rehear/evc/sessions/{record.session_id}/questions/0/speech',headers={
                'X-EVC-Session-Token':token,'X-Speech-Voice':'M01','X-Audience-Id':record.audiences[1].agent_id})
            assert response.status_code==422
            assert record.qa_audience_bindings[0] == record.audiences[0].agent_id
    asyncio.run(run())


def test_active_session_preserves_voice_mapping_after_operator_change(monkeypatch):
    monkeypatch.setenv('REHEAR_DATA_ROOT', '')
    monkeypatch.setenv('TYPECAST_VOICE_IDS', json.dumps({'M01':'first'}))
    observed=[]
    async def synthetic_speech(*args, voice_ids, **kwargs):
        observed.append(voice_ids.copy())
        return _wav(24000),'typecast'
    monkeypatch.setattr(routes,'synthesize_question',synthetic_speech)
    async def run():
        store=SessionStore()
        record,token=await store.create_session(SmartStartOptions(presentation_title='Stable voice'))
        record.generated_questions=[GeneratedQuestion(id=f'q{i+1}',order=i+1,question=QUESTION,intent='근거 요청',source_steps=[1]) for i in range(2)]
        record.question_generation_status='ready'
        monkeypatch.setattr(routes,'session_store',store)
        app=FastAPI(); app.include_router(routes.router)
        async with AsyncClient(transport=ASGITransport(app=app),base_url='http://test') as client:
            url=f'/xreal_rehear/evc/sessions/{record.session_id}/questions'
            headers={'X-EVC-Session-Token':token,'X-Speech-Voice':'M01','X-Audience-Id':record.audiences[0].agent_id}
            assert (await client.post(url+'/0/speech',headers=headers)).status_code==200
            monkeypatch.setenv('TYPECAST_VOICE_IDS',json.dumps({'M01':'second'}))
            assert (await client.post(url+'/0/speech',headers=headers)).status_code==200
            record.qa_answers[0]={'response':{'saved':True}}
            assert (await client.post(url+'/1/speech',headers=headers)).status_code==200
            assert observed==[{'M01':'first'},{'M01':'first'}]
    asyncio.run(run())


@pytest.mark.parametrize('actor,voice', [('M01','en-US-GuyNeural'), ('W01','en-US-JennyNeural')])
def test_english_question_uses_english_typecast_and_azure_fallback(monkeypatch, actor, voice):
    from odi.EVC import question_speech
    monkeypatch.setenv('REHEAR_DATA_ROOT', '')
    monkeypatch.setenv('TYPECAST_API_KEY', TYPECAST_KEY)
    monkeypatch.setenv('TYPECAST_VOICE_IDS', json.dumps({actor:'voice-id'}))
    seen = []
    async def outbound(request):
        seen.append(json.loads(request.content)['language'])
        return httpx.Response(400)
    async def azure(text, selected):
        assert text == 'What changed?' and selected == voice
        return _wav(24000)
    monkeypatch.setattr(httpx, 'AsyncClient', lambda **kwargs: AsyncClient(transport=httpx.MockTransport(outbound), **kwargs))
    assert asyncio.run(question_speech.synthesize_question('What changed?', actor, request_id='english', language='en-US', azure_provider=azure))[1] == 'azure'
    assert seen == ['eng']


def test_persisted_typecast_mapping_wins_and_can_be_cleared(tmp_path, monkeypatch):
    from odi.EVC import question_speech
    monkeypatch.setenv("REHEAR_DATA_ROOT", str(tmp_path))
    monkeypatch.setenv("TYPECAST_API_KEY", TYPECAST_KEY)
    monkeypatch.setenv("TYPECAST_VOICE_IDS", json.dumps({VOICE: "tc_env"}))
    directory = tmp_path / "operator-secrets"
    directory.mkdir()
    saved = directory / "providers.json"
    saved.write_text(json.dumps({"TYPECAST_VOICE_IDS": json.dumps({VOICE: "tc_saved", "M04": "tc_override"})}))
    seen = []
    async def outbound(request):
        seen.append(json.loads(request.content)["voice_id"])
        return httpx.Response(200, content=_wav(32000))
    async def azure(_text, _voice):
        return _wav(24000)
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: AsyncClient(transport=httpx.MockTransport(outbound), **kwargs))
    async def scenario():
        assert (await question_speech.synthesize_question(QUESTION, "M01", request_id="saved"))[1] == "typecast"
        assert (await question_speech.synthesize_question(QUESTION, "M04", request_id="override"))[1] == "typecast"
        saved.write_text(json.dumps({"TYPECAST_VOICE_IDS": "{}"}))
        assert (await question_speech.synthesize_question(QUESTION, "M01", request_id="cleared", azure_provider=azure))[1] == "azure"
    asyncio.run(scenario())
    assert seen == ["tc_saved", "tc_override"]


@pytest.mark.parametrize("actor,expected", [("M01", VOICE), ("M02", "ko-KR-BongJinNeural"),
    ("M03", "ko-KR-GookMinNeural"), ("W01", "ko-KR-SunHiNeural"),
    ("W02", "ko-KR-SoonBokNeural"), ("W03", "ko-KR-YuJinNeural"), ("UNKNOWN", None)])
def test_question_voice_fallback_matches_unity_prefab_profiles(actor, expected):
    from odi.EVC.question_speech import resolve_azure_question_voice
    assert resolve_azure_question_voice(actor) == expected
