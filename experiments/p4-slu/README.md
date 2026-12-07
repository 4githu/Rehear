# P4 연속 청중 반응 비교

2026-12-03 KST · 비교군마다 동일한 한국어 합성 발표 5개 · 백엔드 기준 `34aef7d`

2026-12-04에 의미 후보를 받는 EVC 스케줄러와 Unity 재생을 추가로 검증했다. 아래 판정은 기존 스케줄러로 비교한 기준선이다. [변경 뒤 결과와 제한](../../docs/rehear-p1-p6-acceptance.md)

**판정.** 실시간 전사는 기존 고정 주기를 대조할 후보로 남긴다. 이번 규칙과 음성 모델은 제품 동작으로 전환하지 않는다. 전사 규칙은 합성 사례에서 후보를 제때 제안했지만, 현행 EVC 스케줄러에 연결하자 허용 시간 내 의미 동작이 선택된 사례가 없었다.

## 비교 방법

- **A · 현재 8초 주기.** WAV를 8초마다 보냈으며 발표 마지막 조각도 제출했다. 기존 ASGI `smart-start → update → reactions`에서 Deepgram Nova‑3 전사, GPT‑6 Luna 평가와 250ms 반응 조회를 실제로 실행했다. 6명, 시드 42, 기본 화제 관심도와 사전 지식을 사용했다.
- **B · 연속 전사.** 같은 WAV의 100ms PCM 조각을 Deepgram Nova‑3 WebSocket에 실시간 속도로 보냈다. 들어온 중간·확정 전사로 한국어 문장 종결, 동일 월의 참가 인원 모순, 명시적 미정의 용어, 발표자의 결론 표지를 확인하는 작은 규칙을 적용했다. 합성 사례와 같은 규칙 범주를 사용했으므로 일반화 평가로 볼 수 없다. [Deepgram 중간 전사와 endpointing](https://developers.deepgram.com/docs/understand-endpointing-interim-results)
- **C · 연속 음성.** 같은 PCM 조각을 `gpt-realtime-mini` WebSocket에 실시간 속도로 보냈다. 모델은 전사를 받지 않고 오디오를 들었다. 최대 1.5초마다 관측 기회를 만들었으며 모델이 `keep`, `confusion`, `emphasis` 중 하나를 선택했다. 이전 응답이 끝나지 않은 관측 기회에는 새 요청을 만들지 않았다. [OpenAI Realtime 이벤트](https://developers.openai.com/api/docs/guides/realtime-conversations)

B와 C의 전환 후보는 근거 시작·끝, 판단 시각, 희망 시작, 만료 시각을 가진다. `keep`이면 후보를 만들지 않는다. 최근 증거의 끝에서 1.5초를 넘기면 만료한다. 현행 Python EVC 스케줄러와 동작 카탈로그를 공통으로 사용했다. B와 C는 의미 후보를 고정 EVC 변화량과 이벤트 신호로 변환했다. 실제 A는 모델이 계산한 변화량을 썼다. B와 C의 스케줄러는 6명·시드 42로 가상 시계에서 재생했다. 클립 명령 시각은 렌더 첫 프레임이 아니다.

표시는 같은 범주의 반응이 합성 문장 끝 전 250ms부터 끝 뒤 1.5초 사이에 나온 경우에 적중으로 셌다. 혼란 동작 묶음은 `CT_05`~`CT_08`, 강조 묶음은 `EM_01`과 `ACT_01`이다. 일반 경청과 시선 이동은 의미 전환으로 세지 않았다. 문장 끝은 발화자가 의미를 알 수 있는 시점의 보수적인 대리 기준이다. 작성자가 붙인 표식이며 사람 평가자의 블라인드 결과는 없다.

## 관측 결과

| 경로 | 제때 나온 의미 후보 | 일찍 나온 후보 | 오탐 후보 | 제때 나온 의미 동작 명령 |
| --- | ---: | ---: | ---: | ---: |
| 현재 8초 업로드와 EVC | 해당 없음 | 해당 없음 | 해당 없음 | 0/4 |
| Deepgram 연속 전사와 규칙 | 4/4 | 0 | 0 | 0/4 |
| OpenAI 연속 음성과 분류 | 1/4 | 3 | 1 | 0/4 |

연속 전사 후보 4개의 지연 P50은 **0.350초**, P95는 **0.690초**였다. 음성 모델의 적중 표본은 한 건이다. 숫자 모순은 놓쳤고, 난해한 표현과 두 강조 사례에서는 문장이 끝나기 전에 후보를 내기도 했다. 응답 처리 중 겹친 관측 기회 2건을 생략했다.

현재 방식의 업로드 이후 처리와 응답은 10건에서 P50 **3.772초**, P95 **7.481초**였다. 음성 모델 요청 발행부터 응답 수신까지는 34건에서 P50 **0.693초**, P95 **1.000초**였다. 두 숫자는 측정 구간이 다르며, 동일 구간의 개선 폭으로 비교할 수 없다. 현재 경로는 일반 경청 등을 포함한 명령 42개를 반환했다. 연속 전사와 음성 후보를 기존 EVC에 적용한 재생에서는 각 1개와 4개의 명령이 기한 안에 남았으나, 정답으로 표시한 의미 동작은 허용 구간에 도착하지 않았다. 짧은 후보 유효 시간과 청중별 평가 주기를 함께 검증해야 한다. [측정 원시값](provider-results.json) · [재생과 채점 결과](results.json)

음성 모델의 응답 34건에서 입력 음성 2,077토큰, 입력 텍스트 5,328토큰, 출력 텍스트 111토큰을 기록했다. 캐시 적중 입력 3,904토큰은 앞선 입력 합계에 포함된다. 실청구액과 제공자 CPU·GPU 사용량은 미확인이다. 로컬 실행기 프로세스 CPU 시간은 세 경로 합계 약 4.03초였다. Unity·Quest에서의 가시 지연, 발열, 청중 프로필별 자연스러움과 사람 블라인드 평가는 미측정이다.

### OpenAI 후속 음성 모델

`gpt-realtime-mini`는 종료 예정이다. 공식 후속 모델 `gpt-realtime-2.1-mini`에 같은 5개 WAV를 보냈다. 기존 출력 한도 16토큰에서는 34회 모두 추론 중 미완료됐다. 추론 강도를 `minimal`, 출력 한도를 128로 설정한 실험에서는 34회가 완료됐고 2/4 후보가 제때 도착했다. 일찍 온 후보 1개가 있었고 오탐 후보는 없었다. 정답 후보의 P50/P95는 1.009/1.189초였다. 동일 EVC 스케줄러의 제때 도착한 의미 동작 명령은 0/4였다. [16토큰 관측값](realtime-2.1-mini-16.json) · [128토큰 관측값](realtime-2.1-mini-128.json) · [채점](realtime-2.1-mini-results.json) · [OpenAI 모델 종료 일정](https://developers.openai.com/api/docs/deprecations)

128토큰 실험의 응답 왕복 P50/P95는 0.682/1.049초였다. API가 반환한 오디오 입력 2,077토큰에는 캐시 입력 640토큰이 포함됐다. 텍스트 출력 1,244토큰에는 추론 1,070토큰이 포함됐다. 반환된 사용량에 공개 단가를 적용한 5개 사례의 비용 추정 합계는 USD 0.01755였으며 로컬 실행기 CPU 시간 합계는 0.73초였다. 자체 호스팅 비교 후보인 Qwen3‑Omni 30B는 한국어 음성 입력을 지원한다고 명시한다. 이번에는 자체 호스팅과 기기 실행을 검증하지 않았다. [OpenAI 모델과 단가](https://developers.openai.com/api/docs/models/gpt-realtime-2.1-mini) · [Qwen3‑Omni 모델 카드](https://huggingface.co/Qwen/Qwen3-Omni-30B-A3B-Instruct)

## 재실행

기존 백엔드 개발 의존성이 설치된 환경에서 저장한 API 관측값을 키 없이 다시 채점한다. 채점과 CPU 계측을 분리해, CPU 소수점 값은 실행마다 달라질 수 있다.

```sh
PYTHONPATH=backend python experiments/p4-slu/replay.py \
  experiments/p4-slu/manifest.json experiments/p4-slu/provider-results.json \
  --output /tmp/rehear-p4-results.json
PYTHONPATH=backend python -m pytest -q experiments/p4-slu/test_replay.py
```

설치된 macOS 한국어 Yuna 음성, Deepgram 및 OpenAI 키가 있으면 제공자 관측값도 새로 기록할 수 있다. 키 파일은 저장소 외부에 두고 경로를 넘긴다. 이 실행은 합성 오디오만 외부로 전송하며 실제 사용량이 발생한다. 음성 엔진 버전이 다르면 새 WAV의 해시와 시각이 달라질 수 있다. 새 측정에는 새로 생성한 manifest를 사용한다.

```sh
python experiments/p4-slu/make_fixtures.py /tmp/rehear-p4-wavs
PYTHONPATH=backend python experiments/p4-slu/probe.py /tmp/rehear-p4-wavs \
  --env-file ~/.secrets/rehear.env --output /tmp/rehear-p4-providers.json
```

후속 모델만 다시 측정하려면 같은 WAV 해시의 기존 API 관측값을 재사용한다.

```sh
PYTHONPATH=backend python experiments/p4-slu/probe.py /tmp/rehear-p4-wavs \
  --env-file ~/.secrets/rehear.env --model gpt-realtime-2.1-mini \
  --native-max-output-tokens 128 --native-reasoning minimal \
  --reuse-text-arms experiments/p4-slu/provider-results.json \
  --output /tmp/rehear-p4-realtime-2.1-mini.json
```

같은 녹음 관측값을 변경한 스케줄러로 채점하려면 `--deadline-aware`를 지정한다.

```sh
PYTHONPATH=backend python experiments/p4-slu/replay.py \
  experiments/p4-slu/manifest.json experiments/p4-slu/realtime-2.1-mini-128.json \
  --deadline-aware --output /tmp/rehear-p4-deadline.json
```

실제 백엔드 루프백을 재실행하려면 [P3 검증 서버](../../docs/rehear-p3-streaming.md#실제-api-재실행)를 `EVC_SEMANTIC_REACTIONS=1`과 `--port 8104`로 시작한다. 생성한 합성 WAV에서 전사와 EVC 평가를 실제로 호출한다.

```sh
PYTHONPATH=backend python experiments/p4-slu/measure_live.py /tmp/rehear-p4-wavs \
  --window-packets 32 --staged --output /tmp/rehear-p4-integrated.json
```
