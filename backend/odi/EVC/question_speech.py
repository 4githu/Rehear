from __future__ import annotations

import asyncio
import json
import logging
import time
from uuid import uuid4

import httpx
from fastapi import HTTPException

from odi.operator_secrets import provider_setting
from .azure_speech import synthesize, validate_wav
from .voice_profiles import parse_typecast_voice_ids, resolve_azure_question_voice, resolve_typecast_voice


logger = logging.getLogger(__name__)
TYPECAST_SPEECH_URL = "https://api.typecast.ai/v1/text-to-speech"
TYPECAST_TIMEOUT_S = 12.0
TYPECAST_READ_TIMEOUT_S = 8.0
AZURE_FALLBACK_TIMEOUT_S = 20.0

def _record(request_id, provider, outcome, started, *, attempt=1, error=None):
    logger.info(json.dumps({"event": "evc_question_speech_provider", "request_id": request_id,
        "provider": provider, "outcome": outcome, "attempt": attempt, "error": error,
        "latency_ms": round((time.perf_counter()-started)*1000, 3), "usage": None}, separators=(",", ":")))


async def try_synthesize_typecast(text: str, voice: str, *, request_id: str | None = None, language: str = "ko-KR",
                                  voice_ids: dict[str, str] | None = None) -> bytes | None:
    request_id = request_id or uuid4().hex
    started = time.perf_counter()
    try:
        voices = voice_ids if voice_ids is not None else parse_typecast_voice_ids(provider_setting("TYPECAST_VOICE_IDS"))
    except ValueError:
        _record(request_id, "typecast", "unconfigured", started, error="invalid_voice_mapping")
        return None
    voice_id = resolve_typecast_voice(voices, voice)
    api_key = provider_setting("TYPECAST_API_KEY").strip()
    if not voice_id or not api_key:
        _record(request_id, "typecast", "unconfigured", started, error="api_key_missing" if not api_key else "voice_mapping_missing")
        return None

    deadline = time.perf_counter() + TYPECAST_TIMEOUT_S
    for attempt in (1, 2):
        remaining = deadline - time.perf_counter()
        if remaining < 2.0 and attempt > 1:
            break
        attempt_started = time.perf_counter()
        retryable = False
        try:
            timeout = httpx.Timeout(connect=min(3.0, remaining), read=min(TYPECAST_READ_TIMEOUT_S, remaining),
                                    write=min(3.0, remaining), pool=min(3.0, remaining))
            async with asyncio.timeout(remaining):
                async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
                    response = await client.post(TYPECAST_SPEECH_URL, headers={"X-API-KEY": api_key}, json={
                        "voice_id": voice_id, "text": text, "model": "ssfm-v30", "language": "eng" if language == "en-US" else "kor",
                        "output": {"audio_format": "wav"},
                    })
                    response.raise_for_status()
            validate_wav(response.content)
        except asyncio.CancelledError:
            _record(request_id, "typecast", "cancelled", attempt_started, attempt=attempt)
            raise
        except (httpx.HTTPError, TimeoutError, HTTPException) as exc:
            if isinstance(exc, httpx.HTTPStatusError):
                error = f"http_{exc.response.status_code}"
                retryable = exc.response.status_code in {429, 500, 502, 503, 504}
            else:
                error = "invalid_wav" if isinstance(exc, HTTPException) else type(exc).__name__
                retryable = isinstance(exc, (httpx.TimeoutException, httpx.NetworkError))
            _record(request_id, "typecast", "deadline_exceeded" if isinstance(exc, TimeoutError) else "failed",
                    attempt_started, attempt=attempt, error=error)
            if not retryable:
                break
        else:
            _record(request_id, "typecast", "ok", attempt_started, attempt=attempt)
            return response.content
    logger.warning("Typecast question speech unavailable; using Azure (request_id=%s)", request_id)
    return None


async def synthesize_question(text: str, voice: str, *, request_id: str, azure_provider=synthesize, language: str = "ko-KR",
                              voice_ids: dict[str, str] | None = None) -> tuple[bytes, str]:
    fallback_voice = resolve_azure_question_voice(voice, language)
    if fallback_voice is None:
        raise HTTPException(422, "Unsupported question voice")
    audio = await try_synthesize_typecast(text, voice, request_id=request_id, language=language, voice_ids=voice_ids)
    if audio is not None:
        return audio, "typecast"
    started = time.perf_counter()
    try:
        async with asyncio.timeout(AZURE_FALLBACK_TIMEOUT_S):
            audio = await azure_provider(text, fallback_voice)
        validate_wav(audio)
    except asyncio.CancelledError:
        _record(request_id, "azure", "cancelled", started)
        raise
    except (HTTPException, TimeoutError, httpx.HTTPError) as exc:
        _record(request_id, "azure", "deadline_exceeded" if isinstance(exc, TimeoutError) else "failed",
                started, error=type(exc).__name__)
        raise HTTPException(502, "Question speech dependency unavailable") from exc
    _record(request_id, "azure", "ok", started)
    return audio, "azure"
