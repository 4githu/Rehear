# P3 전사 스트림과 발표 마감

P3는 기존 EVC 발표 세션에 선택적으로 오디오 스트림을 연다. 서버가 `EVC_AUDIO_STREAM_ENABLED=1`이고 세션의 전사 제공자가 Deepgram일 때 사용할 수 있다. 기존 앱은 기존 `/update`를 사용한다. 한 세션에서 두 입력 경로를 섞으면 서버가 거절한다.

## Unity 요청 순서

1. 기존 `/smart-start`에서 세션 ID와 토큰을 받는다.
2. WebSocket `/odi/xreal_rehear/evc/sessions/{session_id}/audio-stream`에 연결한다. 토큰은 `X-EVC-Session-Token` 헤더로 보낸다. 서버의 `ready`에는 `committed_seq`와 미확정 `received_seqs`가 있다. 연결을 다시 열면 같은 세션의 수신 상태로 돌아간다.
3. `{"type":"audio","seq":0,"sample_start":0,"pcm":"…"}`을 보낸다. PCM은 16kHz 모노 부호 있는 16비트 리틀엔디언이며 Base64로 인코딩한다. 프레임당 최대 1초다. `seq`와 `sample_start`는 0에서 시작해 일시정지나 재연결 후에도 이어간다. 같은 프레임을 재전송하면 기존 `ack`를 반환한다. 같은 순번의 내용이 달라지면 오류를 반환한다.
4. `{"type":"commit","last_seq":9,"slide_index":0}`으로 전사 창을 확정한다. Deepgram Live WebSocket으로 창의 PCM을 보내고 확정 문장만 기존 EVC 파이프라인에 전달한다. `EVC_AUDIO_STREAM_EAGER=1`이면 창을 확정하기 전에 들어온 PCM부터 Deepgram으로 전송한다. 버퍼는 최대 20초이고 전체 발표는 최대 30분이다. `committed` 응답의 `final_step`은 마지막 EVC 순번이다. 전사나 평가 호출이 실패하면 같은 `commit`을 재시도한다. 이미 확정된 창은 전사하거나 평가를 반복하지 않는다.
5. 마지막 프레임까지 확정하고 `{"type":"seal","last_seq":9}`를 보낸다. 동일한 발표에 대해 같은 `seal_id`가 돌아온다. 수신하지 못한 순번은 `missing_frames`와 구간 목록을 반환한다. 해당 프레임을 다시 보내거나, 의도적으로 누락을 남길 경우 `allow_missing:true`로 확정과 마감을 요청한다. 서버에 이미 도착한 프레임은 먼저 확정해야 한다.
6. 마감 후 기존 `/questions/generate` 또는 Q&A 없는 `/finish`를 호출한다. 하나의 세션에서 마감 후에 새로운 발표 프레임이 들어오는 것을 막아 두 소비자가 같은 확정 발표를 읽게 한다.

P4 실험에서만 `stage`로 전사 창을 제출한다. `staged`는 서버 수신을 확인하며 전사와 평가는 별도로 진행된다. 평가는 순서대로 처리하고, `seal`은 마지막 평가까지 기다린다. 슬라이드가 바뀌면 Unity는 이전 창을 이전 슬라이드 번호로 제출한다. 다음 오디오 프레임부터 새 슬라이드 번호를 보낸다.

## 검증 범위

```sh
cd backend
python -m pytest -q odi/EVC/tests/test_audio_stream.py odi/EVC/tests/test_deepgram_live_window.py
```

오프라인 검증은 FastAPI 라우트에서 인증, 재연결, 누락 복구, 재전송, 공급자 실패 후 재시도, 마감 후 입력 차단, 질문과 리포트가 읽는 전사를 확인한다. 전사 창마다 Deepgram 연결을 새로 연다. P4 실험에서는 중간 전사를 반응 판단에만 사용한다. 진행 상태와 마감 메타데이터는 현재 EVC 세션의 메모리에 있다. 서버 재시작 뒤의 연결 복구에는 상태 저장소가 필요하다. [Deepgram Live API](https://developers.deepgram.com/reference/speech-to-text/listen-streaming)

## 실제 API 재실행

저장소 루트에서 백엔드 개발 의존성이 설치된 Python을 사용한다. 첫 명령으로 서버를 열고 별도 터미널에서 두 번째 명령을 실행한다. 합성 오디오가 Deepgram으로, 전사가 OpenAI로 전달되며 API 사용량이 발생한다.

```sh
EVC_AUDIO_STREAM_ENABLED=1 EVC_AUDIO_STREAM_EAGER=1 PYTHONPATH=backend:experiments/p1-live \
  python experiments/p1-live/editor/server.py --port 8098 \
  --env-file ~/.secrets/rehear.env --redact-content
```

```sh
python experiments/p3-stream/measure_session.py \
  --fixtures experiments/p2-vad/dist/fixtures.zip > /tmp/rehear-p3-live-session.json
```

발표 최소 길이를 맞추기 위해 기본 입력은 한국어 합성 WAV 4개를 이어서 사용한다. 질문과 리포트가 마감 범위를 참조했는지 검증한다. [통합 실측](../experiments/p3-stream/p3-live-session.json)

같은 발표와 첫 질문에 두 답변을 비교하려면 다음 명령을 실행한다. 고정 답변 전사와 발표 예문을 실제 질문 모델에 보내고 다음 질문을 기록한다. [꼬리 질문 비교](../experiments/p3-stream/p3-followup.json)

```sh
PYTHONPATH=backend python experiments/p3-stream/measure_followup.py \
  --env-file ~/.secrets/rehear.env > /tmp/rehear-p3-followup.json
```
