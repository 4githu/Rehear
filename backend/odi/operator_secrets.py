"""Restricted, write-only service credential settings."""
from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

from fastapi import APIRouter, HTTPException, Request, Response
from auth import JMT
from odi.operator_guard import require_unlock, verify_unlock
from odi.EVC.config import PRODUCT_STT_PROVIDER
from odi.EVC.voice_profiles import (ACTOR_VOICE_ALIASES, DEFAULT_TYPECAST_VOICE_IDS,
    parse_typecast_voice_ids, resolve_typecast_voice, voice_mapping_status)

NAMES = frozenset({'AZURE_SPEECH_KEY', 'AZURE_SPEECH_REGION', 'TYPESAFE_API_KEY', 'OPENAI_API_KEY', 'TYPECAST_API_KEY'})
NAMES = NAMES | {'EVC_EVALUATION_PROVIDER', 'TYPECAST_VOICE_IDS', 'AZURE_SPEECH_ENDPOINT'}
ORIGINS = frozenset({'https://rehear.kr', 'https://rehear.chobab.app'})
router = APIRouter(prefix='/db/operator', tags=['operator'])


def _directory() -> Path:
    root = os.environ.get('REHEAR_DATA_ROOT')
    if not root:
        raise RuntimeError('Persistent Rehear data directory is not configured')
    return Path(root) / 'operator-secrets'


def _stored() -> dict[str, str]:
    try:
        data = json.loads((_directory() / 'providers.json').read_text())
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict) or any(k not in NAMES or not isinstance(v, str) for k, v in data.items()):
        raise RuntimeError('Invalid provider settings')
    return data


def provider_setting(name: str, default: str = '') -> str:
    if name not in NAMES:
        return os.getenv(name, default)
    # Do not require persistent storage in test/development environments.
    if os.getenv('REHEAR_DATA_ROOT'):
        saved = _stored()
        if name in saved:
            return saved[name]
    return os.getenv(name, default)


def normalize_azure_endpoint(value: str) -> str:
    endpoint = value.strip().rstrip('/')
    if not re.fullmatch(r'https://[a-zA-Z0-9-]+\.cognitiveservices\.azure\.com', endpoint):
        raise ValueError('Invalid Azure resource endpoint')
    return endpoint


def _authorize(request: Request) -> None:
    payload = JMT.check_jwt(request, 'mainauth')
    data = payload.get('data') or {}
    if (str(payload.get('sub', '')) != str(data.get('id', '')) or not payload.get('sub')
            or str(data.get('email', '')).strip().lower() != 'xrealrehear@gmail.com'):
        raise HTTPException(403, '운영 계정으로 로그인해 주세요.')



@router.get('/secrets')
def status(request: Request, response: Response):
    _authorize(request)
    require_unlock(request)
    response.headers["Cache-Control"] = "no-store"
    saved = _stored() if os.getenv('REHEAR_DATA_ROOT') else {}
    settings = {name: saved.get(name, os.getenv(name, '')) for name in NAMES}
    configured = {name: bool(value.strip()) for name, value in settings.items() if name != 'EVC_EVALUATION_PROVIDER'}
    invalid_mapping = False
    try:
        voice_ids = parse_typecast_voice_ids(settings['TYPECAST_VOICE_IDS'])
    except ValueError:
        voice_ids = {}
        invalid_mapping = True
    configured['TYPECAST_VOICE_IDS'] = bool(voice_ids)
    voice_status = {
        actor: ('invalid_voice_mapping' if invalid_mapping else 'api_key_missing' if not configured['TYPECAST_API_KEY']
                else 'typecast_configured' if resolve_typecast_voice(voice_ids, actor) else 'voice_mapping_missing')
        for actor in ACTOR_VOICE_ALIASES
    }
    mapping_status = {profile: voice_mapping_status(profile, voice_id) for profile, voice_id in voice_ids.items()}
    endpoint = settings['AZURE_SPEECH_ENDPOINT'].strip()
    try:
        endpoint = normalize_azure_endpoint(endpoint) if endpoint else ''
    except ValueError:
        endpoint = ''
        configured['AZURE_SPEECH_ENDPOINT'] = False
    return {'configured': configured, 'region': settings['AZURE_SPEECH_REGION'], 'azure_endpoint': endpoint,
            'azure_stt_mode': os.getenv('AZURE_STT_MODE', 'continuous').strip().lower(),
            'evaluation_provider': (settings['EVC_EVALUATION_PROVIDER'] or 'gpt').lower(),
            'stt_provider': PRODUCT_STT_PROVIDER, 'voice_ids': voice_ids, 'default_voice_ids': DEFAULT_TYPECAST_VOICE_IDS,
            'voice_aliases': ACTOR_VOICE_ALIASES, 'voice_status': voice_status, 'voice_mapping_status': mapping_status,
            'invalid_voice_mapping': invalid_mapping}


@router.post('/secrets')
async def update(request: Request):
    _authorize(request)
    require_unlock(request)
    if request.headers.get('origin') not in ORIGINS:
        raise HTTPException(403, '요청 출처를 확인해 주세요.')
    if request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'application/json':
        raise HTTPException(415, 'JSON 요청이 필요합니다.')
    body = await request.body()
    if len(body) > 40000:
        raise HTTPException(413, '입력값이 너무 깁니다.')
    try:
        payload = json.loads(body)
        values = payload['values']
        if set(payload) != {'values'} or not isinstance(values, dict) or not 1 <= len(values) <= len(NAMES):
            raise ValueError()
    except (ValueError, TypeError, KeyError):
        raise HTTPException(422, '입력값을 확인해 주세요.') from None
    clean = {}
    for key, value in values.items():
        if not isinstance(value, str):
            raise HTTPException(422, '입력값을 확인해 주세요.')
        value = value.strip()
        if key not in NAMES or len(value) > 4096:
            raise HTTPException(422, '입력값을 확인해 주세요.')
        if key == 'TYPECAST_VOICE_IDS':
            try:
                if not value:
                    raise ValueError('Expected JSON object')
                mapping = parse_typecast_voice_ids(value)
                if any(voice_mapping_status(profile, voice_id) == 'voice_gender_mismatch' for profile, voice_id in mapping.items()):
                    raise ValueError('Voice gender mismatch')
                clean[key] = json.dumps(mapping, sort_keys=True, separators=(',', ':'))
            except ValueError:
                raise HTTPException(422, 'Typecast 음성 매핑을 확인해 주세요.') from None
            continue
        if key == 'AZURE_SPEECH_ENDPOINT':
            try:
                if value or os.getenv('AZURE_STT_MODE', 'continuous').strip().lower() == 'fast':
                    value = normalize_azure_endpoint(value)
                clean[key] = value
            except ValueError:
                raise HTTPException(422, 'Azure HTTPS 리소스 endpoint를 확인해 주세요.') from None
            continue
        if not value or any(ord(c) < 32 for c in value):
            raise HTTPException(422, '입력값을 확인해 주세요.')
        if key == 'AZURE_SPEECH_REGION' and not re.fullmatch(r'[a-z0-9]+', value):
            raise HTTPException(422, 'Azure 지역 코드를 확인해 주세요.')
        if key == 'EVC_EVALUATION_PROVIDER' and value not in ('gpt', 'jev'):
            raise HTTPException(422, '평가 방식을 확인해 주세요.')
        clean[key] = value
    try:
        import fcntl
    except ImportError as exc:
        raise HTTPException(503, '이 환경에서는 운영 설정을 저장할 수 없습니다.') from exc
    directory = _directory()
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(directory, 0o700)
    with (directory / '.lock').open('a') as lock:
        os.chmod(directory / '.lock', 0o600)
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = _stored()
        if clean.get('EVC_EVALUATION_PROVIDER') == 'jev' and not (clean.get('TYPESAFE_API_KEY') or current.get('TYPESAFE_API_KEY') or os.getenv('TYPESAFE_API_KEY', '').strip()):
            raise HTTPException(422, 'Jev 키를 먼저 입력해 주세요.')
        current.update(clean)
        fd, temp = tempfile.mkstemp(prefix='.provider-', dir=directory)
        try:
            os.fchmod(fd, 0o600)
            with os.fdopen(fd, 'w') as stream:
                json.dump(current, stream)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp, directory / 'providers.json')
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
    return {'saved': True}


@router.post('/unlock')
async def unlock(request: Request, response: Response):
    _authorize(request)
    if request.headers.get('origin') not in ORIGINS or request.headers.get('content-type', '').split(';', 1)[0].strip().lower() != 'application/json':
        raise HTTPException(403, '요청을 확인해 주세요.')
    body = await request.body()
    if len(body) > 1024:
        raise HTTPException(413, '입력값이 너무 깁니다.')
    try:
        data = json.loads(body)
        password = data['password']
        if set(data) != {'password'} or not isinstance(password, str) or not 1 <= len(password) <= 256:
            raise ValueError()
    except (ValueError, TypeError, KeyError):
        raise HTTPException(422, '입력값을 확인해 주세요.') from None
    verify_unlock(request, response, password)
    return {'ok': True}
