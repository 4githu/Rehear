"""Public voice profiles and validation shared by question speech and operator settings."""
import json
import re


AZURE_VOICES = (
    "ko-KR-InJoonNeural", "ko-KR-BongJinNeural", "ko-KR-GookMinNeural",
    "ko-KR-SunHiNeural", "ko-KR-JiMinNeural", "ko-KR-SeoHyeonNeural",
    "ko-KR-SoonBokNeural", "ko-KR-YuJinNeural",
)
ENGLISH_AZURE_VOICES = ("en-US-GuyNeural", "en-US-JennyNeural")
ACTOR_VOICE_ALIASES = {
    "M01": "ko-KR-InJoonNeural", "M02": "ko-KR-BongJinNeural", "M03": "ko-KR-GookMinNeural",
    "M04": "ko-KR-InJoonNeural", "M05": "ko-KR-InJoonNeural",
    "W01": "ko-KR-SunHiNeural", "W02": "ko-KR-SoonBokNeural", "W03": "ko-KR-YuJinNeural",
    "W04": "ko-KR-SunHiNeural", "W05": "ko-KR-SunHiNeural",
}
DEFAULT_TYPECAST_VOICE_IDS = {
    "ko-KR-InJoonNeural": "tc_69fc0cff784968297fb45daa",
    "ko-KR-BongJinNeural": "tc_6b10f20be4467966f0f4780e",
    "ko-KR-GookMinNeural": "tc_6a6194d59eea84806aea652c",
    "ko-KR-SunHiNeural": "tc_6afe5f98176d7a1ba4cde0d0",
    "ko-KR-SoonBokNeural": "tc_6a4f2130d153a5cac8e19996",
    "ko-KR-YuJinNeural": "tc_6a7446c19f2d7dfed990a900",
}

_KNOWN_TYPECAST_GENDERS = {voice_id: ('male' if alias in AZURE_VOICES[:3] else 'female')
                           for alias, voice_id in DEFAULT_TYPECAST_VOICE_IDS.items()}


def voice_gender(profile: str) -> str | None:
    alias = resolve_azure_question_voice(profile)
    return ('male' if alias in AZURE_VOICES[:3] else 'female') if alias else None


def voice_mapping_status(profile: str, voice_id: str) -> str:
    gender = _KNOWN_TYPECAST_GENDERS.get(voice_id)
    if gender is None:
        return 'voice_unverified'
    return 'verified' if gender == voice_gender(profile) else 'voice_gender_mismatch'


def resolve_azure_question_voice(voice: str, language: str = "ko-KR") -> str | None:
    if voice in AZURE_VOICES:
        alias = voice
    else:
        alias = ACTOR_VOICE_ALIASES.get(voice)
    if alias is not None and language == "en-US":
        return ENGLISH_AZURE_VOICES[0 if alias in AZURE_VOICES[:3] else 1]
    return alias


def resolve_typecast_voice(voices: dict[str, str], voice: str) -> str | None:
    gender = voice_gender(voice)
    if gender is None:
        return None
    candidates = [voice, resolve_azure_question_voice(voice)]
    candidates.extend(alias for alias in DEFAULT_TYPECAST_VOICE_IDS if voice_gender(alias) == gender)
    for profile in candidates:
        voice_id = voices.get(profile)
        if voice_id and voice_mapping_status(profile, voice_id) != 'voice_gender_mismatch':
            return voice_id
    return None


def parse_typecast_voice_ids(raw: str) -> dict[str, str]:
    if not raw.strip():
        return {}

    def unique_object(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("Duplicate voice profile")
        return result

    mapping = json.loads(raw, object_pairs_hook=unique_object)
    if not isinstance(mapping, dict):
        raise ValueError("Voice mappings must be an object")
    normalized = {}
    for profile, voice_id in mapping.items():
        if (resolve_azure_question_voice(profile) is None or not isinstance(voice_id, str)
                or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", voice_id.strip())):
            raise ValueError("Invalid voice profile or voice ID")
        normalized[profile] = voice_id.strip()
    return normalized
