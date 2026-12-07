# Re:hear P1 백엔드 계측 기준선

2026-12-03 · 백엔드 기준 커밋 `34aef7d`와 P1 계측 작업분 · Unity `feature/lhj-dynamic-audience`의 `54d2536`

P1은 기존 경로의 서버 지연과 재생 동작을 기록한다. 가짜 제공자로 지연과 재시도를 재현하고, Unity Editor에서 서버 명령이 청중 클립을 재생하는지 확인했다. 실제 제공자 연결은 별도 구간으로 기록한다. Quest의 마이크 입력과 첫 렌더 프레임은 별도 계측 대상이다. [후속 아키텍처](rehear-audio-architecture.md)

## 재현

리포지터리의 백엔드 개발 의존성을 설치한 Python 환경에서 실행한다.

```bash
cd backend
python -m odi.EVC.tests.replay_playback_baseline > /tmp/rehear-p1-baseline.json
```

스크립트는 임시 포트에서 실제 EVC 라우터를 실행한다. `/smart-start`, multipart `/update`, `/reactions`에 요청하고 세션을 삭제한다. 소켓을 열 수 없는 환경에서는 `--transport asgi`를 사용한다. ASGI 모드는 같은 라우트를 프로세스 안에서 호출한다. 실행은 합성 STT와 평가 제공자를 사용하며, 자격증명이나 서비스 DB가 필요하지 않다. JSON에는 단계별 시간, 요청 ID, 재생 그룹 ID, 만료된 신호의 사유가 기록된다. [재현 스크립트](../backend/odi/EVC/tests/replay_playback_baseline.py)

## Unity 연결용 P1 재현 서버

백엔드 개발 의존성이 설치된 환경에서 고정 WAV를 만들고 서버를 실행한다.

```bash
cd backend
python -m odi.EVC.tests.playback_repro_server --write-wav /tmp/rehear-p1.wav
python -m odi.EVC.tests.playback_repro_server --port 8093 --scenario normal > /tmp/rehear-p1-events.jsonl
```

Unity의 **Rehear → PC Recording → Use Local AI Server** 메뉴는 Editor 세션에서 `http://127.0.0.1:8093`을 사용한다. 위 실행 명령은 이 포트에 키 없는 P1 서버를 띄운다. `smart-start`, `update`, 세션 조회·삭제, `reactions`를 제공한다. PIN 없이 세션을 만들고 반환된 토큰을 `X-EVC-Session-Token` 헤더에 넣는다. 테스트 세션은 메모리에 있다. `--write-wav`는 서버 실험용 16kHz 모노 PCM16 무음 30초를 만든다. 실제 씬의 키 없는 재생 시험은 PIN 화면을 거치지 않고 고정 WAV를 직접 보냈다. 질문과 리포트는 이 서버가 제공하는 경로에 포함되지 않는다. [재현 서버](../backend/odi/EVC/tests/playback_repro_server.py) · [Unity 메뉴](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/Editor/RehearLocalRecording.cs#L24)

| `--scenario` | 응답 |
| --- | --- |
| `normal` | 기본 모드는 `/update`에서 명령을 반환한다. `independent_reactions=true`이면 `/reactions`에서 명령을 반환한다. |
| `delayed` | STT 2초와 구간 평가 3초 대기를 주입한다. |
| `stt-error` | `502 stt_provider_error` |
| `evaluation-error` | `502 evaluation_provider_error` |
| `evaluation-unavailable` | `503 evaluation_provider_configuration_error` |

첫 업로드에서 `expected_step=0`, `client_time_s=30`, `utterance_position=utterance_boundary`를 보낸다. 동일 요청 ID와 본문을 다시 보내면 같은 응답과 재생 그룹이 돌아온다. 독립 모드의 지연 시나리오에서 클라이언트 시각 35초 부근에 폴하면 문장 경계 신호의 만료를 확인할 수 있다. 근거를 아직 소비하지 않은 청중이 46초의 폴에서 평가되면 오래된 재생 명령이 생략된다.

서버 로그에는 업로드 요청의 `request_id`, `step`, `sync_groups`와 독립 폴의 `request_id`, `sequence`, `source_steps`, `sync_groups`가 있다. Unity에서 같은 재생 그룹에 첫 동작이나 생략 사유를 기록하면 로그를 연결할 수 있다. `client_time_s`는 세션 상대 시간이고 서버 계측은 서버의 단조 시계로 계산한다. [업데이트 로그](../backend/odi/EVC/observability.py#L25) · [독립 폴 로그](../backend/odi/EVC/router.py#L196)

## 지연 주입 결과

고정 입력은 30초 PCM WAV이며, 요청의 발화 시각은 세션 시계의 30초로 설정했다. STT에 2초, 평가에 3초 대기를 넣어 두 모드를 각각 한 번 실행했다.

| 모드 | 관찰 결과 |
| --- | --- |
| 기본 | 약 5.02초 뒤 명령을 응답했다. 명령에 담긴 시작 시각은 세션 시계의 30.05초였다. |
| 독립 | STT 대기 중 폴은 증거와 명령 없이 응답했다. 약 5.02초 뒤 평가 근거가 소비됐을 때 문장 경계 신호는 `event_expired`였다. 기본 경청 동작은 여전히 나올 수 있었다. 세션 시계 46초에 보낸 후속 폴은 `stale_playback`으로 명령을 생략했다. |

두 모드에서 동일 업로드 요청을 재전송해도 응답과 재생 그룹 ID가 같고 제공자가 한 번씩만 호출됐다. 독립 모드의 폴도 동일 요청 ID로 다시 보내면 같은 응답이 돌아왔다. 이 실험의 WAV 길이는 30초다. 확인한 Unity 발표 씬에는 8초 주기 실행이 설정되어 있다. 실제 업로드 간격은 마이크와 음성 큐를 실행해 관측해야 한다.

## 로컬 HTTP 기준선

macOS arm64, 논리 CPU 8개, Python 3.13.15에서 대기를 주입하지 않은 합성 제공자로 측정했다. 960,044바이트 WAV를 새 6인 세션에 보내고, 두 모드의 실행 순서를 바꾸며 5묶음에서 모드별 20회씩 반복했다. 표의 단위는 ms다. P95는 각 항목의 100개 표본에서 nearest-rank 방식으로 계산했다. 지연 주입 요청과 캐시 재시도는 집계에서 제외했다.

| 구간 | 기본 P50 / P95 | 독립 P50 / P95 |
| --- | --- | --- |
| 로컬 `/update` HTTP 왕복 | 3.52 / 4.25 | 3.25 / 4.01 |
| HTTP 핸들러 진입 후 파이프라인 시작까지 | 0.41 / 0.59 | 0.41 / 0.59 |
| 파이프라인 시작 후 세션 락 획득까지 | 0.01 / 0.02 | 0.01 / 0.02 |
| STT 완료까지 | 0.37 / 0.43 | 0.36 / 0.46 |
| 구간 평가 완료까지 | 0.10 / 0.13 | 0.10 / 0.13 |
| 청중 상태 갱신과 명령 생성 | 0.46 / 0.53 | 0.25 / 0.30 |
| 응답 모델과 근거 저장 | 0.02 / 0.03 | 0.04 / 0.05 |
| 파이프라인 내부 전체 | 0.97 / 1.15 | 0.76 / 0.93 |
| 독립 `/reactions` HTTP 왕복 | 해당 없음 | 3.10 / 3.69 |
| 독립 폴의 재생 결정 처리 | 해당 없음 | 2.40 / 2.81 |

`/update` 왕복의 묶음별 중앙값 범위는 기본 3.28~3.79ms, 독립 3.09~3.52ms였다. 200개 요청은 모두 성공했다. 기존 커밋을 같은 방식으로 실행해 응답·만료·재시도가 재현되는지도 확인했다. 전후 시간 차이는 성능 개선으로 해석하지 않는다.

HTTP 핸들러 시각은 FastAPI가 요청 데이터를 파싱한 뒤다. 로컬 HTTP 왕복에는 파싱, 응답 직렬화, 루프백 전송이 포함된다. 파이프라인의 기존 STT 구간은 락 획득 뒤의 준비시간과 STT 호출을 포함한다. 평가 구간은 지표 계산과 평가 호출을 포함한다. 세션은 PIN 연결 없이 실행했으므로 근거 저장은 메모리에서 일어났다. 독립 모드의 `/update` 행에서는 청중 상태를 계산하고, 명령 선택은 `/reactions`에서 관측한다. 폴의 재생 결정 처리 시간은 반응 스케줄러 실행 구간이다. 응답 준비 시각은 서버 내부 시각이다. 실제 재생을 관측하지 않은 요청의 `unity_clock_s`는 계속 비어 있다. [시간 필드](../backend/odi/EVC/playback_policy.py#L60) · [HTTP 계측](../backend/odi/EVC/router.py#L194)

## 로컬 검증 범위

API 응답 스키마는 기존 계약을 사용한다. 기존 EVC 테스트는 기준 코드와 계측 추가 코드에서 각각 280개 통과했고, 제품에 포함되지 않는 연구 CLI 테스트 12개는 건너뛰었다.

## Unity Editor 재생 검증

macOS arm64의 Unity `6000.3.9f1`에서 LFS 에셋을 전부 복원한 프로젝트 복사본으로 확인했다. PlayMode 기존 테스트 9개와 P1 재생 시험 1개가 통과했다. 재생 시험은 `Scene_02_Presentation`을 열고, Unity의 실제 `UnityWebRequestEvcApiClient`로 키 없는 P1 서버에 고정 8초 WAV를 보냈다. 테스트가 발표 시계와 코디네이터를 직접 연결했다.

서버의 `/reactions` 명령과 Unity 로그의 요청 ID·`sync_group`이 일치했다. `audience_05`의 `AL_01.stable_attention` 몸동작 클립은 믹서 가중치가 생긴 뒤 재생 시간이 진행됐다. 같은 요청의 캐시 응답을 다시 전달하고 0.658초 동안 추가 재생이 없는 것을 확인했다. `OVRLipSync.bundle`은 Intel용이라 Apple Silicon에서 로드되지 않았다. 시험은 해당 예외 한 건을 예상하고 몸동작을 검증했다. 마이크 캡처, 질문 음성, 실제 Quest 렌더와 사건에서 첫 프레임까지의 지연은 미측정이다. [P1 PlayMode 결과와 테스트 목록](../experiments/p1-live/editor-replay.json)

## 운영 백엔드 측정

2026-12-03 11:57~12:01 KST에 `rehear.kr`의 배포 리비전 `34aef7d`에서 실행했다. 기존 라우터에 16 kHz 모노 PCM 30초 WAV를 한 요청씩 보냈다. 합성 한국어 음성과 같은 크기의 무음 파일을 사용했다. `/smart-start`의 실제 응답은 STT 제공자를 `azure`로 반환했다. PIN 없이 생성한 테스트 세션 4개는 모두 종료했고, 실행 전후 배포 리비전은 같았다.

| 요청 | 결과 | 클라이언트 HTTP 왕복 |
| --- | --- | --- |
| 무음 30초, 서로 다른 요청 ID로 5회 | 모두 200. `empty_transcript`, 구간 순번 0 유지, 명령 없음 | P50 **14.51초**, P95 **15.05초**, 범위 13.60~15.05초 |
| 별도 무음 30초와 동일 요청 ID 재시도 | 둘 다 200. 재시도 응답은 최초 응답과 동일 | 최초 **14.69초**, 캐시 **0.93초**, 관측값 차이 **13.76초** |
| 합성 한국어 음성 30초, 새 세션 2회 | 모두 503. `evaluation_provider_configuration_error` | **17.03초**, **14.96초**에 오류 응답 |

무음 경로는 Azure STT를 호출하고 텍스트가 비어 있으면 구간 평가를 생략한다. P95 방식은 nearest-rank다. 이 소표본에서는 최댓값을 가리킨다. 캐시 대조는 같은 multipart 업로드를 보내면서 제공자 처리를 건너뛴 경우를 한 번 확인한 결과다. 최초와 캐시의 차이에는 Azure 호출 왕복과 서버 처리, 요청별 전송 변동이 섞여 있다. Azure 단계의 내부 시간과 운영 서버의 타이밍 로그는 공개 응답에서 확인할 수 없었다. [STT 선택과 호출](../backend/odi/EVC/speech2text.py#L37) · [빈 전사의 평가 생략](../backend/odi/EVC/evaluation.py#L289)

### 운영에서 재현된 평가 설정 오류

합성 음성 두 건에서 같은 오류를 재현했다. 두 번째 응답은 `Configured evaluation model is unavailable`을 반환했다. 배포 소스에서 OpenAI의 `model_not_found`를 이 응답으로 변환한다. 전사에 이어 평가 호출까지 도달했지만 평가·명령 생성에 성공한 표본은 없었다. 운영에 설정된 모델 ID와 해당 프로젝트의 모델 접근 권한은 미확인이다. 서버 운영자가 로그와 대조할 요청 ID는 `1fae5d23-9eff-4ec3-9bb4-61485590fa21`, `e089eaab-ba16-426c-916e-bedc1e61814a`다. [OpenAI 오류 변환](../backend/odi/EVC/evaluation.py#L85) · [HTTP 오류 매핑](../backend/odi/EVC/router.py#L430)

### 제공자 비용

STT 경로에 제출한 신규 입력은 8건, 오디오 합계 **4분**이다. 동일 요청 ID로 보낸 캐시 재시도 한 건은 제외했다. Azure의 Korea Central 공개 소매가에서 `Azure Speech / S1 Speech To Text` 항목은 **USD 1.00/오디오 시간**이다. 이 요금 항목으로 제출한 오디오 전체가 한 번씩 과금된다고 가정하면 실험 입력 4분은 약 **USD 0.067**, 발표 10분은 약 **USD 0.167**이다. F0의 월 5시간 무료 한도 내라면 STT 요금은 0이다. 실제 계약, 리전, 제공자 재시도 횟수, 청구 초수, 실패한 평가 요청의 사용량은 공개 EVC 응답에서 확인되지 않았다. [Azure Speech 요금](https://azure.microsoft.com/en-us/pricing/details/speech/) · [Azure Retail Prices API](https://learn.microsoft.com/en-us/rest/api/cost-management/retail-prices/azure-retail-prices) · [OpenAI 비용 API](https://developers.openai.com/api/reference/resources/admin/subresources/organization/subresources/usage/methods/costs)

정상 평가 P50/P95와 모델 비용은 현재 운영 오류를 해소한 환경에서 측정해야 한다. 제공자 내부 처리 시간은 제공자 측 타임스탬프나 내부 로그가 있는 범위에서 확인할 수 있다. OpenAI는 `openai-processing-ms` 헤더를 문서화한다. Re:hear의 공개 EVC 응답 계약에는 이 값이 없다. [OpenAI 응답 헤더](https://developers.openai.com/api/reference/overview)

## Deepgram과 OpenAI 모델 선정

2026-12-03에 별도 키로 로컬 EVC를 실행했다. Deepgram Nova-3에는 16 kHz 모노 PCM WAV를 `language=ko`로 보냈다. OpenAI 후보의 JSON 응답은 기존 `SegmentEvaluation` 스키마로 검증했다. 합성 한국어 구간 8건은 목적, 방법, 결과, 배경, 근거 없는 예측, 불완전한 발화, 마무리, 슬라이드 불일치를 포함한다. 세 후보에 같은 전사와 문맥을 주고 순서를 바꿔 순차 호출했다. [구간 평가 코드](../backend/odi/EVC/evaluation.py#L50) · [Deepgram 언어 코드](https://developers.deepgram.com/docs/models-languages-overview)

| 후보 | 구간 평가 | 샘플 리포트 |
| --- | --- | --- |
| `gpt-6-luna`, `none` | 8/8 성공. 호출 중앙값 1.80초, 범위 1.68~2.60초 | 1/1 성공. 6.28초 |
| `gpt-6.1-terra`, `none` | 0/8 성공. `credit_balance_exhausted` | 생성 실패 |
| `gpt-6.2-sol`, `low` | 0/8 성공. `credit_balance_exhausted` | 생성 실패 |

**로컬 P1과 첫 통합 후보는 `OPENAI_EVC_MODEL=gpt-6-luna`, `OPENAI_EVC_REASONING_EFFORT=none`이다.** Luna는 제공된 키로 두 가지 현재 응답 스키마를 모두 통과했다. 리포트와 구간 평가는 현재 같은 모델 설정을 읽는다. 이 선택의 근거는 해당 키의 접근성, 합성 구간과 샘플 리포트 결과, 공개 요금이다. 두 실패 후보와 상대 품질·속도를 비교할 수 있는 정상 응답은 없었다. [모델 설정](../backend/odi/EVC/config.py#L32) · [리포트 제공자](../backend/odi/EVC/report_v2/report_generation.py#L70) · [OpenAI 모델 요금](https://developers.openai.com/api/docs/pricing)

모델명을 가린 검토에서 Luna의 발표 구간 분류 8건이 모두 허용 범주에 들었다. 불완전한 발화는 `Unknown`과 신뢰도 0.15를 반환했다. 결과를 요약할 때 비교 집단 수치와 두 열람실이라는 범위 제약을 보존했다. 샘플 리포트의 유효한 인용과 구조를 확인했다. 슬라이드 불일치 사례에서는 발화가 명확하다는 설명과 명료도 0.0이 일치하지 않았다. 리포트에서 소규모 관측 결과를 인과적 효과로 표현할 위험도 남는다. 실제 한국어 발표 전체의 점수 품질은 이 표본의 범위를 벗어난다.

### 선택 모델의 로컬 전체 경로

합성 한국어 30초 WAV를 같은 로컬 EVC 세션에 20회 순차 입력했다. 총 제출 오디오는 10분이다. 별도 1회 확인 후 시작했으며, 반복 실행은 같은 녹음 파일과 점차 쌓이는 구간 문맥을 사용했다. 20건 모두 전사·평가에 성공했고, 20건에서 합계 105개 레이어 명령이 만들어졌다. P95는 20개 표본에 nearest-rank를 적용했다.

| 측정 구간 | P50 | P95 | 범위 |
| --- | ---: | ---: | ---: |
| 로컬 `/update` 응답 전체 | 3.84초 | 4.41초 | 3.25~4.85초 |
| Deepgram 포함 전사 구간 | 1.96초 | 2.50초 | 1.51~2.54초 |
| OpenAI 포함 구간 평가 | 1.89초 | 2.19초 | 1.65~2.35초 |
| OpenAI 보고 처리 시간 | 1.45초 | 1.64초 | 1.24~1.78초 |

전체 응답은 로컬 ASGI 요청으로 측정했다. Deepgram과 OpenAI 호출은 실제 외부 연결을 사용했다. OpenAI의 `openai-processing-ms`는 20건 모두 수집했다. 이 값은 OpenAI가 보고한 요청 처리 시간이다. Deepgram 내부 처리 시간은 수집하지 못해 전체 경로에서 네트워크를 제외한 시간은 남아 있다. 같은 클립을 반복한 이 측정은 운영의 Azure STT와 다른 구성이다. [OpenAI 처리 시간 헤더](https://developers.openai.com/api/reference/overview)

20개 구간에 OpenAI가 보고한 입력은 21,875토큰, 출력은 3,263토큰이다. 입력 중 16,216토큰은 캐시 쓰기로 집계됐다. 표준 30분 캐시 쓰기 요금으로 계산한 10분 분량의 구간 평가 비용은 **약 USD 0.00422**다. 리포트 샘플 한 건은 **약 USD 0.00065**였다. 이 값은 OpenAI 공개 단가를 적용한 추정이며, Deepgram 실제 청구액과 계정 할인은 포함되지 않았다. [GPT-6 Luna 표준 요금](https://developers.openai.com/api/docs/models/gpt-6-luna)

## 실제 API 재측정

2026-12-03 후속 실행에서 로컬 자격증명 파일의 Deepgram과 OpenAI 키를 읽어 기존 라우터를 로컬 ASGI로 호출했다. **전사는 Deepgram Nova‑3, 구간 평가·질문·후속 질문·리포트 서술은 GPT‑6 Luna**를 사용했다. 모델 설정은 이 실행 프로세스에만 적용했다. 구간 평가·리포트에는 `reasoning_effort=none`을 지정했다. 질문 제공자에는 이 설정을 전달하는 경로가 없어 API 기본값을 사용했다. [측정 코드](../experiments/p1-live/measure.py) · [원시 결과](../experiments/p1-live/results.json)

질문 기본 설정인 `gpt-4.1-mini`로 사전 확인했을 때 구간 평가와 반응 조회는 성공했고 질문 요청은 502로 종료됐다. OpenAI는 해당 모델 요청에 429 `credit_balance_exhausted`를 반환했다. 질문 모델을 Luna로 지정한 다음 사전 실행에서는 질문과 후속 질문이 생성됐다. 이때 리포트는 OpenAI HTTP 200 응답 두 건을 받은 뒤 `ai_insight_fallback`으로 기본 집계를 반환했다. 그 사전 실행에서는 서술 생성 또는 검증 실패의 세부 원인을 기록하지 못했다. 아래 다섯 세션에서는 서술이 모두 통과했다. [기본 질문 모델 사전 확인](../experiments/p1-live/default-question-preflight.json) · [Luna 사전 확인](../experiments/p1-live/luna-preflight.json)

### 측정 조건과 결과

새 세션을 5회 순서대로 만들었다. 네 개의 합성 한국어 WAV를 순환 사용해 매 세션에 발표 음성 두 조각과 답변 음성 두 조각을 보냈다. 발표 음성 합계는 107.41초, 답변 음성은 108.82초였다. PIN 없이 생성한 세션에서 독립 반응을 요청하고 마지막 업로드 뒤 질문 두 개를 생성했다. 첫 답변의 전사와 새 후속 질문, 마지막 답변의 전사, 리포트의 두 Q&A 기록을 확인했다. 리포트 조회 응답과 동일 `request_id` 재요청의 응답은 완성본과 같았고 재요청에서 OpenAI 호출을 관측하지 않았다. 5세션을 종료했고 10번의 반응 조회에서 명령 20개가 돌아왔다.

| 구간 | 성공 | P50 | P95 | 범위 |
| --- | ---: | ---: | ---: | ---: |
| 발표 구간 `/update` 응답 | 10/10 | 3.46초 | 4.62초 | 3.16–4.62초 |
| Deepgram 호출을 포함한 전사 구간 | 10/10 | 1.61초 | 1.97초 | 1.27–1.97초 |
| OpenAI 호출을 포함한 구간 평가 | 10/10 | 1.91초 | 2.80초 | 1.67–2.80초 |
| 청중 `/reactions` 응답 | 10/10 | 5.53ms | 10.16ms | 4.64–10.16ms |
| 질문 두 개 생성 | 5/5 | 3.31초 | 3.78초 | 2.71–3.78초 |
| 첫 답변 전사와 후속 질문 생성 | 5/5 | 4.02초 | 4.37초 | 3.82–4.37초 |
| 마지막 답변 전사·저장 | 5/5 | 1.86초 | 2.01초 | 1.28–2.01초 |
| 리포트 `/finish` 최초 응답 | 5/5 | 7.79초 | 9.27초 | 6.92–9.27초 |

P95는 nearest-rank로 계산했다. 5건 또는 10건의 소표본에서 P95는 관측 최댓값이다. `/update`의 P50에는 녹음 대기, Unity의 전송 큐, 반응 조회 간격과 실제 재생이 빠져 있다. 전사와 평가에는 외부 제공자 왕복이 포함된다. OpenAI의 `openai-processing-ms` 기준 중앙값은 구간 평가 1.42초, 첫 질문 묶음 2.69초, 첫 답변에 붙는 질문 1.88초, 리포트 서술 7.37초였다. 따라서 이 실험에서 리포트 응답을 기다리는 시간의 대부분은 서술 호출 구간이었다. Deepgram 내부 처리 시간과 전체 경로의 네트워크 제외 지연은 측정하지 못했다. [OpenAI 응답 헤더](https://developers.openai.com/api/reference/overview)

측정 본실험에서 OpenAI 호출 25건의 입력은 28,019토큰, 출력은 10,545토큰이었다. 입력 중 15,867토큰은 캐시 쓰기였다. GPT‑6 Luna 공개 표준 단가를 적용한 합계는 **약 USD 0.00847**이다. 사전 실행, Deepgram 청구액, 계정 할인은 이 합계에서 제외했다. 합성 발화와 가능한 응답 형식을 검증한 실험이며 질문이나 평가의 교육적 품질, Azure 질문 음성, Unity Feedback 화면과 Quest 성능의 기준선은 별도로 측정한다. [GPT-6 Luna 표준 단가](https://developers.openai.com/api/docs/models/gpt-6-luna)

### 실제 API 재실행

백엔드 개발 의존성이 설치된 환경에서 실행한다. 자격증명 파일에는 `DEEPGRAM_API_KEY`와 `OPENAI_API_KEY`를 넣는다. 명령은 해당 파일의 값을 읽어 실제 API를 호출한다. 테스트 입력은 [P2 실험](../experiments/p2-vad/README.md#재실행)의 합성 WAV 묶음을 사용한다.

```sh
cd backend
PYTHONPATH="$PWD" python ../experiments/p1-live/measure.py \
  --env-file "$HOME/.secrets/rehear.env" \
  --fixtures ../experiments/p2-vad/dist/fixtures.zip \
  --question-model gpt-6-luna --runs 5 \
  --output /tmp/rehear-p1-live.json
```

## 교체한 OpenAI 키로 재측정

2026-12-03 17:35~17:38 KST에 로컬에서 Deepgram Nova‑3와 GPT‑6 Luna를 다시 실행했다. 이전 결과를 보관하고 같은 네 개의 합성 한국어 WAV를 사용했다. WAV 묶음의 SHA-256은 `370064fb0eb903ce82c42a0c225f46ec8a947fcb353c8ebe7e36971527f0e9ea`다. 사전 실행 한 세션과 본실험 다섯 세션을 분리했다. [사전 실행](../experiments/p1-live/key-refresh/preflight.json) · [본실험](../experiments/p1-live/key-refresh/live-results.json)

| 구간 | 성공 | P50 | P95 | 관측 범위 |
| --- | ---: | ---: | ---: | ---: |
| 발표 구간 업로드 응답 | 10/10 | 3.74초 | 4.82초 | 3.24~4.82초 |
| 전사 구간 | 10/10 | 1.31초 | 1.77초 | 1.18~1.77초 |
| 구간 평가 | 10/10 | 2.39초 | 3.35초 | 1.97~3.35초 |
| 반응 명령 조회 | 10/10 | 9.39ms | 13.15ms | 3.63~13.15ms |
| 첫 질문 두 개 생성 | 5/5 | 2.93초 | 4.04초 | 2.54~4.04초 |
| 첫 답변 전사와 꼬리 질문 | 5/5 | 4.31초 | 4.87초 | 3.53~4.87초 |
| 마지막 답변 전사와 저장 | 5/5 | 1.24초 | 1.80초 | 1.13~1.80초 |
| 리포트 최초 응답 | 5/5 | 9.69초 | 21.81초 | 8.26~21.81초 |

P95는 각 구간의 관측 최댓값이다. 업로드 응답은 음성이 서버에 제출된 시점부터 계산한다. 전사와 구간 평가에는 제공자 네트워크 왕복이 들어간다. OpenAI가 응답 헤더에 보고한 처리 시간의 중앙값은 구간 평가 1.63초와 리포트 서술 시도 9.22초다. 구간 평가가 전사보다 오래 걸렸고, 리포트 최장 응답은 근거 검증 실패로 서술 생성을 재시도한 요청이었다. 소표본과 외부 API 변동을 고려해 이전 측정과의 속도 차이는 판단하지 않았다.

5세션에서 청중 명령은 총 20개였다. 리포트 5건은 각각 답변 두 개와 점수를 반환했고, 조회 및 동일 요청 ID 재요청 결과가 최초 완성본과 일치했다. OpenAI 서술까지 포함된 리포트는 **4/5건**이다. 그중 1건은 첫 시도의 근거 ID 검증에 실패한 뒤 재시도에서 성공했다. 나머지 1건과 별도 사전 실행 1건은 두 번 모두 검증 실패 후 기본 집계를 반환했다. OpenAI 응답은 모두 HTTP 200이었다. [근거 ID 검증](../backend/odi/EVC/report_v2/report_generation.py#L56)

본실험의 OpenAI 호출은 재시도 포함 27건이다. 입력 31,899토큰 중 3,746토큰이 캐시 조회, 15,985토큰이 캐시 쓰기였다. 출력은 13,917토큰이다. 표준 공개 단가로 약 **USD 0.01021**이다. 실계정 청구액과 사전 실행, Deepgram, Editor 실행 비용은 포함하지 않았다. [GPT-6 Luna 단가](https://developers.openai.com/api/docs/models/gpt-6-luna)

키 없는 로컬 HTTP 재현도 두 모드에서 각각 100회 다시 실행했다. 기본·독립 모드의 업로드 P50/P95는 각각 3.28/3.62ms, 3.04/3.45ms였다. 지연·이벤트 만료·중복 재시도 확인을 통과했다. EVC 자동 테스트는 280개 통과와 12개 건너뜀이다. [로컬 HTTP 재현 결과](../experiments/p1-live/key-refresh/loopback.json)

## Unity Editor에서 실제 API 통합 검증

헤드셋 없이 Game 뷰에서 직접 조작할 때는 별도 Editor 실행기를 사용한다. [Unity Desktop 테스트 사용법](rehear-p1-unity-desktop.md)

Apple Silicon Mac의 Unity `6000.3.9f1`에서 발표 씬을 열고 청중 6명으로 실행했다. 임시 프로젝트의 녹음 경계에만 기존 합성 WAV를 넣었다. UI 버튼, 8초 주기, 마지막 전송, HTTP, 청중 몸동작, Q&A 상태 전환, 리포트 요청과 Feedback 씬은 기존 흐름을 실행했다. 질문 음성의 Azure 공급자 자리는 macOS의 Yuna 음성으로 대체했다. Intel용 OVRLipSync를 우회한 AudioSource로 질문을 재생했다. 운영 배포와 원래 Unity 체크아웃에는 이 대체 코드를 적용하지 않았다. [실험 실행 코드](../experiments/p1-live/editor/run.sh) · [PlayMode 결과](../experiments/p1-live/key-refresh/editor-playmode.xml)

| 관찰 항목 | 결과 |
| --- | --- |
| 첫 업로드 | 발표 시작 7.981초 뒤 첫 WAV 제출 |
| 첫 몸동작 | 첫 WAV 제출 4.407초 뒤 재생 호출. 0.083초 뒤 재생 믹서에 가중치 관측 |
| 명령과 재생 연결 | 서버와 Unity의 요청 ID 및 재생 그룹 ID 일치. `audience_02`의 `CT_01.stable_comprehension` |
| 마지막 음성 | 슬라이드 전환 후 발표 종료 시 두 번째 조각 전송. 질문 두 개가 두 번째 조각을 근거로 참조 |
| Q&A | 첫 답변 뒤 두 번째 질문이 바뀌었고, 마지막 답변도 저장됨. 리포트의 두 질문이 실제 질문과 꼬리 질문에 일치 |
| Feedback 화면 | 마지막 답변 저장 10.923초 뒤 Feedback 씬 점수 필드에 반영. Unity UI 텍스트와 서버 응답의 종합 점수 60 일치. OpenAI 서술 포함 |

이 실행에서 **발표 시작부터 첫 몸동작의 믹서 반영까지 12.471초**였다. 그중 7.981초가 최초 업로드 대기였다. 음성이 발생한 시점을 재현한 값이나 화면의 첫 렌더 프레임이 아니라 Editor의 한 세션에서 관측한 시작, 전송과 재생 시각이다. [요청과 재생 그룹이 연결된 원시 로그](../experiments/p1-live/key-refresh/editor-results.json)

슬라이드는 Editor에서 넘어갔지만 EVC 서버에 등록된 슬라이드는 0장이었다. 현재 Unity는 AI 세션 시작 시 슬라이드 자료를 보내지 않는다. 이 실행에서 슬라이드 내용과 발표의 일치 여부, 시선 데이터는 확인할 수 없었다. Feedback 씬 진입 시 Unity가 `Blur texture retirement` 오브젝트 정리 오류를 기록했다. 오류를 기대 로그로 명시하고 점수 일치 확인까지 실행했다. 실제 사용자 체감과 Quest에서의 반응 지연 및 자원 사용량은 미측정이다. [Unity 슬라이드 전달 경로](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/Evc/Presentation/PresentationFlowController.cs#L295)

화면을 띄운 Editor에서도 정확히 같은 청중의 재생 믹서와 Feedback UI 값 검증을 통과했다. 첫 WAV 제출까지 7.981초, 발표 시작부터 해당 청중의 믹서 반영까지 14.373초였다. Game View에서 발표 카메라는 청중을 향하지 않았고 Feedback 캡처는 검은 화면이었다. 따라서 점수 검증은 UI 텍스트 값에 대한 결과이며, 렌더된 첫 청중 움직임과 화면 가독성은 미측정이다. [화면이 있는 Editor 실행 결과](../experiments/p1-live/key-refresh/editor-window-results.json) · [발표 화면 캡처](../experiments/p1-live/key-refresh/editor-window-presentation.png) · [Feedback 캡처](../experiments/p1-live/key-refresh/editor-window-feedback.png)

### 키 없는 재생과 실제 마이크 점검

같은 Unity Editor에서 키 없는 PlayMode 10개를 재실행했다. 고정 WAV 실험은 서버가 준 몸동작 클립의 시간이 0.0218초 진행됐음을 확인했다. 캐시 응답을 다시 보내도 0.658초 관찰 구간에 추가 재생은 없었다. [키 없는 PlayMode 결과](../experiments/p1-live/key-refresh/editor-keyless-playmode.xml)

별도 마이크 테스트에서 Unity가 입력 장치 두 개를 찾았다. 배치 모드와 화면을 띄운 모드 모두 녹음 시작이 실패했다. 화면을 띄운 모드에서 Unity 권한 상태는 `Denied`였다. 실제 마이크 입력으로 발표를 마치는 사용성 검증에는 Editor의 마이크 권한이 필요하다. [마이크 권한 테스트](../experiments/p1-live/key-refresh/editor-native-mic-window.xml)

### Editor 통합 실험 재실행

Unity Editor `6000.3.9f1`, 전체 LFS 에셋을 내려받은 Unity 소스, 백엔드 개발용 Python 환경이 필요하다. Unity 소스의 `Assets`, `Packages`, `ProjectSettings`를 `/tmp` 아래 임시 Editor 프로젝트에 복사한다. 아래 명령에는 Unity 원본과 임시 프로젝트를 각각 전달한다. 실행기가 임시 복사본에 테스트용 코드를 넣고 실행 뒤 복원한다.

```sh
export REHEAR_P1_PYTHON=/path/to/venv/bin/python
zsh experiments/p1-live/editor/run.sh \
  /Users/user1/Rehear-unity /tmp/rehear-editor-copy \
  "$HOME/.secrets/rehear.env" /tmp/rehear-p1-editor-output
"$REHEAR_P1_PYTHON" experiments/p1-live/editor/verify.py /tmp/rehear-p1-editor-output
```

에디터에서 마이크 시작만 확인하려면 `REHEAR_P1_EDITOR_NATIVE=1`을 설정하고 위 실행기의 자격증명 파일 자리에 `/dev/null`을 넣는다. 이 경로는 마이크를 짧게 캡처하고 로컬 시험음이 들어왔는지 확인한다. 오디오 파일을 저장하거나 API로 보내지 않는다.

### 사용자 수동 테스트 결과

2026-12-03 KST에 사용자가 Unity Editor 테스트를 마쳤다. 같은 날 수동 실행 로그에서 합성 WAV와 실제 마이크 세션을 각각 확인했다. 마이크 세션은 발표 음성 13구간을 전사하고 청중 애니메이션을 재생했다. 두 세션 모두 첫 질문과 꼬리 질문의 음성 재생 요청, 답변 두 건 저장, OpenAI 서술이 포함된 리포트 생성, Feedback 씬 진입을 완료했다. 실제 마이크 세션에서 표시된 종합 점수 70은 서버 결과와 일치했다. 슬라이드 전환은 합성 WAV 세션에서 기록됐다. 이전 자동 시험의 마이크 권한 거부 기록은 당시 실행 조건에 해당한다. 발표자가 느낀 반응 타이밍과 조작 편의성은 로그로 확인할 수 없다. [수동 실행 요약](../experiments/p1-live/desktop-results/manual-verification.json)
