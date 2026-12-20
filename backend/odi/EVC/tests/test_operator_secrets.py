import json
import base64
import asyncio
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from auth import JMT
from odi.operator_secrets import router, provider_setting
from odi.operator_guard import derive
from odi.EVC.azure_speech import setting
from odi.EVC.jev_evaluation import JevSegmentEvaluationProvider
from odi.EVC.report_v2.report_generation import OpenAIReportInsightProvider


def test_operator_credentials_are_restricted_write_only_and_used(tmp_path, monkeypatch):
    monkeypatch.setenv('REHEAR_DATA_ROOT', str(tmp_path))
    monkeypatch.setattr(JMT, 'SECRET_KEY', 'unit-test-signing-key')
    monkeypatch.setattr(JMT, 'ALGORITHM', 'HS256')
    directory=tmp_path / 'operator-secrets'
    directory.mkdir()
    salt=b'0123456789abcdef'
    (directory/'access.json').write_text(json.dumps({'salt':base64.urlsafe_b64encode(salt).decode(), 'digest':base64.urlsafe_b64encode(derive('test-extra-password',salt)).decode()}))
    app=FastAPI(); app.include_router(router,prefix="/odi")
    client=TestClient(app,base_url='https://rehear.kr')
    token=JMT.make_jwt('41', {'id':41,'email':'xrealrehear@gmail.com'}, ['id','email'])
    other=JMT.make_jwt('42', {'id':42,'email':'user@example.com'}, ['id','email'])
    origin={'Origin':'https://rehear.kr'}
    url='/odi/db/operator/secrets'
    assert client.get(url).status_code == 401
    assert client.get(url, cookies={'mainauth':other}).status_code == 403
    client.cookies.set('mainauth', token)
    assert client.get(url).status_code == 428
    assert client.post('/odi/db/operator/unlock',headers=origin,json={'password':'wrong'}).status_code == 403
    assert client.post('/odi/db/operator/unlock',headers=origin,json={'password':'test-extra-password'}).status_code == 200
    assert client.post(url, json={'values':{'OPENAI_API_KEY':'synthetic-secret'}}).status_code == 403
    values={'AZURE_SPEECH_KEY':'synthetic-azure','AZURE_SPEECH_REGION':'koreacentral','TYPESAFE_API_KEY':'synthetic-jev','OPENAI_API_KEY':'synthetic-openai','TYPECAST_API_KEY':'synthetic-typecast'}
    saved = client.post(url, headers=origin, json={'values':values})
    if os.name == 'nt':
        # The endpoint deliberately requires the POSIX permission and locking contract.
        assert saved.status_code == 503
        assert not (directory/'providers.json').exists()
        assert all(value not in saved.text for value in values.values())
        return
    assert saved.json() == {'saved':True}
    response=client.get(url)
    assert response.headers['cache-control'] == 'no-store'
    assert 'synthetic-' not in response.text
    assert all(response.json()['configured'][name] for name in values)
    assert setting('AZURE_SPEECH_KEY') == 'synthetic-azure'
    assert JevSegmentEvaluationProvider().api_key == 'synthetic-jev'
    assert OpenAIReportInsightProvider().api_key == 'synthetic-openai'
    assert provider_setting('TYPECAST_API_KEY') == 'synthetic-typecast'
    assert client.post(url, headers=origin, json={'values': {'EVC_EVALUATION_PROVIDER': 'jev'}}).status_code == 200
    from odi.EVC.evaluation import default_segment_provider
    assert isinstance(default_segment_provider(), JevSegmentEvaluationProvider)
    path=tmp_path/'operator-secrets'/'providers.json'
    assert path.stat().st_mode & 0o777 == 0o600
    assert client.post(url,headers=origin,json={'values':{'OPENAI_API_KEY':'rotated'}}).status_code == 200
    assert provider_setting('OPENAI_API_KEY') == 'rotated'
    assert provider_setting('TYPESAFE_API_KEY') == 'synthetic-jev'
    bad=client.post(url,headers=origin,json={'values':{'unexpected':'sensitive-invalid'}})
    assert bad.status_code == 422 and 'sensitive-invalid' not in bad.text
    assert 'sensitive-invalid' not in json.dumps(response.json())


@pytest.fixture
def editable_operator(tmp_path, monkeypatch):
    monkeypatch.setenv('REHEAR_DATA_ROOT', str(tmp_path))
    monkeypatch.setenv('TYPECAST_API_KEY', 'synthetic-typecast-env-key')
    monkeypatch.setenv('TYPECAST_VOICE_IDS', '{"ko-KR-InJoonNeural":"tc_env"}')
    monkeypatch.setenv('AZURE_STT_MODE', 'continuous')
    monkeypatch.setenv('EVC_STT_PROVIDER', 'deepgram')
    monkeypatch.setattr(JMT, 'SECRET_KEY', 'unit-test-signing-key')
    monkeypatch.setattr(JMT, 'ALGORITHM', 'HS256')
    directory = tmp_path / 'operator-secrets'
    directory.mkdir()
    salt = b'abcdefghijklmnop'
    (directory / 'access.json').write_text(json.dumps({'salt': base64.urlsafe_b64encode(salt).decode(),
        'digest': base64.urlsafe_b64encode(derive('valid-password', salt)).decode()}))
    if os.name == 'nt':
        # Exercise real atomic file writes with a serialized test substitute for
        # POSIX flock. Its real permission and cross-process checks run on Mac/Linux.
        lock = threading.Lock()
        original_open = Path.open
        @contextmanager
        def locked_file(path, *args, **kwargs):
            with lock, original_open(path, *args, **kwargs) as file:
                yield file
        def patched_open(path, *args, **kwargs):
            return locked_file(path, *args, **kwargs) if path == directory / '.lock' else original_open(path, *args, **kwargs)
        monkeypatch.setattr(Path, 'open', patched_open)
        monkeypatch.setitem(sys.modules, 'fcntl', SimpleNamespace(LOCK_EX=1, flock=lambda *_: None))
        monkeypatch.setattr(os, 'fchmod', lambda *_: None, raising=False)
    app = FastAPI()
    app.include_router(router, prefix='/odi')
    client = TestClient(app, base_url='https://rehear.kr')
    client.cookies.set('mainauth', JMT.make_jwt('41', {'id': 41, 'email': 'xrealrehear@gmail.com'}, ['id', 'email']))
    headers = {'Origin': 'https://rehear.kr'}
    assert client.post('/odi/db/operator/unlock', headers=headers, json={'password': 'valid-password'}).status_code == 200
    return client, headers, directory


def test_public_voice_map_validation_and_atomic_partial_updates(editable_operator):
    client, headers, directory = editable_operator
    url = '/odi/db/operator/secrets'
    initial = client.get(url).json()
    assert initial['stt_provider'] == 'azure'
    assert initial['voice_ids'] == {'ko-KR-InJoonNeural': 'tc_env'}
    assert initial['voice_status']['M04'] == 'typecast_configured'
    assert initial['voice_status']['W01'] == 'voice_mapping_missing'
    assert len(initial['default_voice_ids']) == 6
    mapping = {'ko-KR-InJoonNeural': 'tc_new', 'M04': 'tc_override'}
    response = client.post(url, headers=headers, json={'values': {'TYPECAST_VOICE_IDS': json.dumps(mapping),
        'AZURE_SPEECH_ENDPOINT': 'https://test-resource.cognitiveservices.azure.com/', 'TYPECAST_API_KEY': 'synthetic-new-private-key'}})
    assert response.status_code == 200
    assert json.loads(provider_setting('TYPECAST_VOICE_IDS')) == mapping
    status = client.get(url)
    assert status.json()['voice_ids'] == mapping
    assert status.json()['voice_mapping_status']['M04'] == 'voice_unverified'
    wrong = initial['default_voice_ids']['ko-KR-SunHiNeural']
    assert client.post(url, headers=headers, json={'values':{'TYPECAST_VOICE_IDS':json.dumps({'M04':wrong})}}).status_code == 422
    assert status.json()['azure_endpoint'] == 'https://test-resource.cognitiveservices.azure.com'
    assert 'synthetic-new-private-key' not in status.text
    for invalid in ('{"M01":"a","M01":"b"}', '{"unknown":"tc_a"}', '{"M01":42}', '{"M01":""}', '{"M01":"a b"}', '[]', '{"M01":"' + 'x'*129 + '"}', 'bad'):
        assert client.post(url, headers=headers, json={'values': {'TYPECAST_VOICE_IDS': invalid}}).status_code == 422
    assert client.post(url, headers=headers, json={'values': {'AZURE_SPEECH_ENDPOINT': 'https://unrelated.example.com'}}).status_code == 422
    assert client.get(url).json()['voice_ids'] == mapping
    with ThreadPoolExecutor(max_workers=2) as pool:
        calls = [pool.submit(client.post, url, headers=headers, json={'values': values}) for values in
                 ({'OPENAI_API_KEY': 'synthetic-new-openai'}, {'AZURE_SPEECH_REGION': 'koreacentral'})]
        assert all(call.result().status_code == 200 for call in calls)
    stored = json.loads((directory / 'providers.json').read_text())
    assert stored['OPENAI_API_KEY'] == 'synthetic-new-openai'
    assert stored['AZURE_SPEECH_REGION'] == 'koreacentral'
    assert json.loads(stored['TYPECAST_VOICE_IDS']) == mapping
    assert client.post(url, headers=headers, json={'values': {'TYPECAST_VOICE_IDS': '{}'}}).status_code == 200
    assert not client.get(url).json()['voice_ids']
    assert client.get(url).json()['voice_status']['M01'] == 'voice_mapping_missing'


def test_fast_azure_uses_saved_validated_endpoint(editable_operator, monkeypatch):
    from odi.EVC import azure_speech
    client, headers, _ = editable_operator
    url = '/odi/db/operator/secrets'
    monkeypatch.setenv('AZURE_STT_MODE', 'fast')
    monkeypatch.setenv('AZURE_SPEECH_ENDPOINT', 'https://old-resource.cognitiveservices.azure.com')
    assert client.post(url, headers=headers, json={'values': {'AZURE_SPEECH_ENDPOINT': 'https://new-resource.cognitiveservices.azure.com', 'AZURE_SPEECH_KEY': 'synthetic-azure'}}).status_code == 200
    async def checked_request(method, endpoint, **kwargs):
        assert method == 'POST'
        assert endpoint.startswith('https://new-resource.cognitiveservices.azure.com/')
        assert kwargs['headers']['Ocp-Apim-Subscription-Key'] == 'synthetic-azure'
        return SimpleNamespace(json=lambda: {'combinedPhrases': [{'text': 'synthetic transcript'}]})
    monkeypatch.setattr(azure_speech, 'checked_request', checked_request)
    assert asyncio.run(azure_speech._transcribe(b'synthetic')) == 'synthetic transcript'
    assert client.post(url, headers=headers, json={'values': {'AZURE_SPEECH_ENDPOINT': ''}}).status_code == 422


def test_unlock_rate_limits_and_is_bound_to_login(tmp_path, monkeypatch):
    monkeypatch.setenv('REHEAR_DATA_ROOT', str(tmp_path))
    monkeypatch.setattr(JMT, 'SECRET_KEY', 'unit-test-signing-key')
    monkeypatch.setattr(JMT, 'ALGORITHM', 'HS256')
    directory=tmp_path / 'operator-secrets'; directory.mkdir()
    salt=b'abcdefghijklmnop'
    (directory/'access.json').write_text(json.dumps({'salt':base64.urlsafe_b64encode(salt).decode(),'digest':base64.urlsafe_b64encode(derive('valid-password',salt)).decode()}))
    app=FastAPI(); app.include_router(router,prefix='/odi')
    c=TestClient(app,base_url='https://rehear.kr')
    c.cookies.set('mainauth',JMT.make_jwt('41',{'id':41,'email':'xrealrehear@gmail.com'},['id','email']))
    origin={'Origin':'https://rehear.kr'}
    for _ in range(5):
        assert c.post('/odi/db/operator/unlock',headers=origin,json={'password':'wrong'}).status_code == 403
    assert c.post('/odi/db/operator/unlock',headers=origin,json={'password':'valid-password'}).status_code == 429
    (directory/'unlock-attempts.db').unlink()
    assert c.post('/odi/db/operator/unlock',headers=origin,json={'password':'valid-password'}).status_code == 200
    assert c.get('/odi/db/operator/secrets').status_code == 200
    c.cookies.set('mainauth',JMT.make_jwt('42',{'id':42,'email':'xrealrehear@gmail.com'},['id','email']))
    assert c.get('/odi/db/operator/secrets').status_code == 428
