import json
import base64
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
    assert client.post(url, headers=origin, json={'values':values}).json() == {'saved':True}
    response=client.get(url)
    assert response.headers['cache-control'] == 'no-store'
    assert 'synthetic-' not in response.text
    assert all(response.json()['configured'].values())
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
