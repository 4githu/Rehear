import asyncio
import base64
from threading import Event
from uuid import UUID, uuid4, uuid5

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from odi.EVC import audio_stream, pipeline, question_service
from odi.EVC.router import router
from odi.EVC.schema import GeneratedQuestion, GeneratedQuestionSet, SpeechTextResult, SpeechWord
from odi.EVC.speech2text import STTProviderError
from odi.EVC.tests.test_answer_service import wav
from odi.EVC.tests.test_command_pipeline_api import EvaluationProvider

PREFIX = "/odi/xreal_rehear/evc"
PCM = b"\x01\x00" * 1600
TRANSCRIPT = " ".join(
    ("발표 목표는 야간 버스 안전 개선입니다. 조사한 표본은 백 명입니다.",) * 5
)


def frame(seq, pcm=PCM):
    return {"type": "audio", "seq": seq, "sample_start": seq * 1600,
            "pcm": base64.b64encode(pcm).decode()}


def send(socket, message):
    socket.send_json(message)
    return socket.receive_json()


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("EVC_AUDIO_STREAM_ENABLED", "1")
    monkeypatch.setenv("DEEPGRAM_API_KEY", "local-test-key")
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(pipeline, "default_segment_provider", EvaluationProvider)
    app = FastAPI()
    app.include_router(router, prefix="/odi")
    with TestClient(app) as client:
        yield client


def start(api):
    response = api.post(PREFIX + "/smart-start", data={"presentation_title": "발표", "seed": 42})
    assert response.status_code == 200
    data = response.json()
    return f'{PREFIX}/sessions/{data["session_id"]}', {"X-EVC-Session-Token": data["session_token"]}


def test_stream_reconnect_missing_frames_idempotent_seal_shared_with_qa_and_report(api, monkeypatch):
    stt_calls = []
    question_sources = []

    async def transcribe(frames):
        stt_calls.append(frames)
        return SpeechTextResult(transcript=TRANSCRIPT, words=[])

    async def generate(payload, **kwargs):
        question_sources.extend(payload["transcript_segments"])
        return GeneratedQuestionSet(questions=[
            GeneratedQuestion(id="q-1", order=1, question="표본을 어떻게 모집했나요?",
                              intent="표본 검토", source_steps=[1])
        ])

    monkeypatch.setattr(audio_stream, "transcribe_stream", transcribe)
    monkeypatch.setattr(question_service, "generate_questions", generate)
    path, headers = start(api)
    with api.websocket_connect(path + "/audio-stream", headers=headers) as socket:
        assert socket.receive_json() == {"type": "ready", "committed_seq": -1,
                                         "received_seqs": [], "sealed": None}
        assert send(socket, frame(0)) == {"type": "ack", "seq": 0}
        assert send(socket, frame(2)) == {"type": "ack", "seq": 2}
        assert send(socket, {"type": "commit", "last_seq": 2}) == {
            "type": "error", "code": "missing_frames", "missing": [[1, 1]]
        }

    with api.websocket_connect(path + "/audio-stream", headers=headers) as socket:
        assert socket.receive_json()["received_seqs"] == [0, 2]
        assert send(socket, frame(0)) == {"type": "ack", "seq": 0}
        conflict = send(socket, frame(0, b"\x02\x00" * 1600))
        assert conflict["code"] == "frame_conflict"
        assert send(socket, frame(1)) == {"type": "ack", "seq": 1}
        assert send(socket, {"type": "seal", "last_seq": 2})["code"] == "uncommitted_audio"
        commit = {"type": "commit", "last_seq": 2}
        committed = {"type": "committed", "last_seq": 2, "final_step": 1}
        assert send(socket, commit) == committed
        assert send(socket, commit) == committed
        session_id = path.rsplit("/", 1)[-1]
        legacy_request = api.post(
            PREFIX + "/update", headers=headers,
            data={"session_id": session_id, "request_id": str(uuid5(UUID(session_id), "audio-stream:2")),
                  "expected_step": 1, "client_time_s": 1},
            files={"audio": ("legacy.wav", wav(), "audio/wav")},
        )
        assert legacy_request.status_code == 409
        assert legacy_request.json()["detail"]["code"] == "stream_in_use"
        questions = {"request_id": str(uuid4()), "question_count": 1}
        report = {"request_id": str(uuid4()), "planned_seconds": 10}
        for route, payload in (("/questions/generate", questions), ("/finish", report)):
            response = api.post(path + route, headers=headers, json=payload)
            assert response.status_code == 409
            assert response.json()["detail"]["code"] == "stream_unsealed"
        seal = send(socket, {"type": "seal", "last_seq": 2})
        assert {key: seal[key] for key in ("type", "final_step", "missing")} == {
            "type": "sealed", "final_step": 1, "missing": [],
        }
        assert send(socket, frame(3))["code"] == "stream_finalized"

    with api.websocket_connect(path + "/audio-stream", headers=headers) as socket:
        assert socket.receive_json()["sealed"]["seal_id"] == seal["seal_id"]
        assert send(socket, {"type": "seal", "last_seq": 2}) == seal
    assert stt_calls == [[PCM] * 3]
    question_response = api.post(path + "/questions/generate", headers=headers, json=questions)
    assert question_response.status_code == 200, question_response.json()
    assert [item["text"] for item in question_sources] == [TRANSCRIPT]
    report_response = api.post(path + "/finish", headers=headers, json=report)
    assert report_response.status_code == 200, report_response.json()
    assert report_response.json()["report"]["generation"]["source_segment_count"] == 1


def test_provider_failure_retries_and_explicit_gap_preserves_incomplete_seal(api, monkeypatch):
    calls = 0

    async def transcribe(frames):
        nonlocal calls
        calls += 1
        if calls == 1:
            raise STTProviderError("test disconnection")
        return SpeechTextResult(transcript=TRANSCRIPT, words=[])

    monkeypatch.setattr(audio_stream, "transcribe_stream", transcribe)
    path, headers = start(api)
    with api.websocket_connect(path + "/audio-stream", headers=headers) as socket:
        socket.receive_json()
        send(socket, frame(0))
        assert send(socket, {"type": "commit", "last_seq": 0})["code"] == "transcription_unavailable"

    with api.websocket_connect(path + "/audio-stream", headers=headers) as socket:
        assert socket.receive_json()["received_seqs"] == [0]
        assert send(socket, {"type": "commit", "last_seq": 0})["final_step"] == 1
        assert send(socket, {"type": "seal", "last_seq": 2})["missing"] == [[1, 2]]
        seal = send(socket, {"type": "seal", "last_seq": 2, "allow_missing": True})
        assert seal["missing"] == [[1, 2]]
        assert send(socket, frame(1))["code"] == "stream_finalized"
    response = api.post(path + "/finish", headers=headers,
                        json={"request_id": str(uuid4()), "planned_seconds": 10})
    assert response.status_code == 200, response.json()
    assert calls == 2


def test_websocket_is_opt_in_and_requires_session_token(api, monkeypatch):
    path, headers = start(api)
    with pytest.raises(WebSocketDisconnect), api.websocket_connect(path + "/audio-stream"):
        pass
    monkeypatch.setenv("EVC_AUDIO_STREAM_ENABLED", "0")
    with pytest.raises(WebSocketDisconnect), api.websocket_connect(path + "/audio-stream", headers=headers):
        pass


def test_semantic_cue_reaches_reaction_poll_before_finalizing_the_audio(api, monkeypatch):
    enabled = Event()
    monkeypatch.setenv("EVC_AUDIO_STREAM_EAGER", "1")
    monkeypatch.setenv("EVC_SEMANTIC_REACTIONS", "1")

    async def transcribe(frames, *, observe):
        async for _ in frames:
            observation = SpeechTextResult(transcript="결론은 막차를 늦추는 것입니다.",
                words=[SpeechWord(word="결론은", start=0, end=.1, confidence=.9)])
            observe(observation, False)
            observe(observation, True)
            enabled.set()
        return SpeechTextResult(transcript=TRANSCRIPT, words=[])

    monkeypatch.setattr(audio_stream, "transcribe_stream", transcribe)
    response = api.post(PREFIX + "/smart-start", data={"presentation_title": "발표", "seed": 42,
                                                       "independent_reactions": "true"})
    assert response.status_code == 200
    started = response.json()
    headers = {"X-EVC-Session-Token": started["session_token"]}
    path = f'{PREFIX}/sessions/{started["session_id"]}'
    with api.websocket_connect(path + "/audio-stream", headers=headers) as socket:
        assert socket.receive_json()["type"] == "ready"
        assert send(socket, {**frame(0), "slide_index": 0})["type"] == "ack"
        assert enabled.wait(2)
        request = {"request_id": str(uuid4()), "client_time_s": .2}
        first = api.post(path + "/reactions", headers=headers, json=request).json()
        assert first["source_steps"] == []
        assert len(first["audiences"]) == 1
        assert first["audiences"][0]["state"] == first["audiences"][0]["previous_state"]
        assert {command["selected_behavior_id"] for command in first["commands"]} == {"EM_01"}
        assert {command["valid_until_s"] for command in first["commands"]} == {1.6}
        assert api.post(path + "/reactions", headers=headers, json=request).json() == first
        assert send(socket, {"type": "commit", "last_seq": 0})["final_step"] == 1
        assert send(socket, {"type": "seal", "last_seq": 0})["type"] == "sealed"


def test_staged_evaluation_keeps_receiving_audio_and_seal_awaits_analysis(api, monkeypatch):
    evaluation_entered, allow_evaluation, second_window = Event(), Event(), Event()
    monkeypatch.setenv("EVC_AUDIO_STREAM_EAGER", "1")
    monkeypatch.setenv("EVC_SEMANTIC_REACTIONS", "1")
    windows = []

    async def transcribe(frames, *, observe):
        audio = []
        windows.append(audio)
        async for chunk in frames:
            audio.append(chunk)
            if len(windows) == 2:
                second_window.set()
        return SpeechTextResult(transcript=TRANSCRIPT)

    evaluate = pipeline.evaluate_presentation_segment

    async def blocked_evaluation(**kwargs):
        evaluation_entered.set()
        if not await asyncio.to_thread(allow_evaluation.wait, 5):
            raise RuntimeError("test did not release evaluation")
        return await evaluate(**kwargs)

    monkeypatch.setattr(audio_stream, "transcribe_stream", transcribe)
    monkeypatch.setattr(pipeline, "evaluate_presentation_segment", blocked_evaluation)
    response = api.post(PREFIX + "/smart-start", data={"presentation_title": "발표", "seed": 42,
                                                       "independent_reactions": "true"})
    response.raise_for_status()
    started = response.json()
    path = f'{PREFIX}/sessions/{started["session_id"]}'
    headers = {"X-EVC-Session-Token": started["session_token"]}
    try:
        with api.websocket_connect(path + "/audio-stream", headers=headers) as socket:
            assert socket.receive_json()["type"] == "ready"
            assert send(socket, frame(0))["type"] == "ack"
            stage = {"type": "stage", "last_seq": 0}
            assert send(socket, stage) == {"type": "staged", "last_seq": 0}
            assert evaluation_entered.wait(2)
            assert send(socket, stage) == {"type": "staged", "last_seq": 0}
        with api.websocket_connect(path + "/audio-stream", headers=headers) as socket:
            assert socket.receive_json()["committed_seq"] == -1
            assert send(socket, frame(1))["type"] == "ack"
            assert second_window.wait(2)
            allow_evaluation.set()
            assert send(socket, {"type": "stage", "last_seq": 1})["type"] == "staged"
            assert send(socket, {"type": "seal", "last_seq": 1})["final_step"] == 2
            assert windows == [[PCM], [PCM]]
    finally:
        allow_evaluation.set()


def test_eager_provider_receives_before_commit_and_resumes_same_window(api, monkeypatch):
    received, opened = Event(), []
    monkeypatch.setenv("EVC_AUDIO_STREAM_EAGER", "1")

    async def transcribe(frames):
        audio = []
        opened.append(audio)
        async for chunk in frames:
            audio.append(chunk)
            received.set()
        return SpeechTextResult(transcript=TRANSCRIPT, words=[])

    monkeypatch.setattr(audio_stream, "transcribe_stream", transcribe)
    path, headers = start(api)
    with api.websocket_connect(path + "/audio-stream", headers=headers) as socket:
        socket.receive_json()
        assert send(socket, frame(0))["type"] == "ack"
        assert received.wait(2)
    with api.websocket_connect(path + "/audio-stream", headers=headers) as socket:
        assert socket.receive_json()["received_seqs"] == [0]
        assert send(socket, frame(0))["type"] == "ack"
        assert send(socket, frame(1))["type"] == "ack"
        assert send(socket, {"type": "commit", "last_seq": 1})["final_step"] == 1
        assert send(socket, {"type": "seal", "last_seq": 1})["type"] == "sealed"
    assert opened == [[PCM, PCM]]
