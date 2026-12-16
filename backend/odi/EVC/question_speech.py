from __future__ import annotations

import asyncio
import json
import logging
import os

import httpx
from fastapi import HTTPException

from odi.operator_secrets import provider_setting

from .azure_speech import validate_wav


logger = logging.getLogger(__name__)
TYPECAST_SPEECH_URL = "https://api.typecast.ai/v1/text-to-speech"
TYPECAST_TIMEOUT_S = 8.0


async def try_synthesize_typecast(text: str, voice: str) -> bytes | None:
    try:
        voices = json.loads(os.getenv("TYPECAST_VOICE_IDS") or "{}")
    except ValueError:
        logger.warning("Invalid TYPECAST_VOICE_IDS; using Azure")
        return None
    voice_id = voices.get(voice) if isinstance(voices, dict) else None
    if not isinstance(voice_id, str) or not voice_id.strip():
        return None
    api_key = provider_setting("TYPECAST_API_KEY").strip()
    if not api_key:
        return None

    try:
        async with asyncio.timeout(TYPECAST_TIMEOUT_S):
            async with httpx.AsyncClient(follow_redirects=False) as client:
                response = await client.post(
                    TYPECAST_SPEECH_URL,
                    headers={"X-API-KEY": api_key},
                    json={
                        "voice_id": voice_id.strip(),
                        "text": text,
                        "model": "ssfm-v30",
                        "language": "kor",
                        "output": {"audio_format": "wav"},
                    },
                )
                response.raise_for_status()
        validate_wav(response.content)
    except (httpx.HTTPError, TimeoutError, HTTPException) as exc:
        logger.warning("Typecast question speech failed (%s); using Azure", type(exc).__name__)
        return None

    return response.content
