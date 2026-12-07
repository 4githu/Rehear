# Re:hear 발표 음성·청중 반응·질의응답·리포트 아키텍처

2026-12-03 · 설계안 · 백엔드 기준 `34aef7d`와 P1 계측 작업분 · Unity `feature/lhj-dynamic-audience`의 `54d2536`

발표 중에는 **SLU가 음성을 계속 듣고 동작을 유지할지, 바꾼다면 언제 어떤 반응이 자연스러운지** 판단한다. SLU는 음성에서 말의 뜻과 문맥을 파악하는 모델이다. 청중마다 EVC 상태와 관심사·사전 지식이 달라 같은 말에도 다른 반응을 보일 수 있다. 발표 후에는 확정 전사로 질문하고, 답변을 듣고 꼬리 질문을 한다. 최종 리포트는 항목별 평가 기준과 실제 발언을 연결해 다음 연습 과제를 제시한다.

| 제품에서 확인할 동작 | 현재 확보한 증거 |
| --- | --- |
| 발언 내용에 맞춰 각 청중의 동작이 자연스러운 시점에 바뀐다 | P1에서 기존 EVC 서버 명령이 Unity Editor의 몸동작을 재생했다. P2 WAV 실험에서 발화 시작·쉼을 감지했다. 연속 SLU의 의미 판단, 시점 선택, 발표자의 체감은 검증 대상이다. |
| 발표 내용에 맞는 질문을 하고, 답변에 맞춰 꼬리 질문을 한다 | 실제 API로 첫 질문과 답변 기반 후속 질문을 생성했다. 질문이 발언을 정확히 짚는지와 실제 질의응답의 체감은 별도 평가한다. |
| 발표를 기준별로 평가하고 개선할 행동을 알려준다 | 실제 API로 집계 점수와 OpenAI 서술이 포함된 리포트를 생성했다. 전체 발표 기준의 점수와 피드백을 사람 평가와 대조해야 한다. |

[P1 측정과 Editor 검증](rehear-p1-backend-baseline.md) · [P2 로컬 실험](../experiments/p2-vad/README.md)

## 1. Unity와 서버의 현재 경로

| 단계 | Unity | 백엔드 |
| --- | --- | --- |
| 발표 시작 | PIN에서 읽은 발표 데이터로 `/smart-start`를 호출한다. 이 브랜치는 `independent_reactions=true`를 요청한다. 돌아온 청중 프로필을 좌석에 배치하고 세션 시계를 시작한다. [Unity API](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/Evc/Transport/UnityWebRequestEvcApiClient.cs#L25) · [발표 시작](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/Evc/Presentation/PresentationFlowController.cs#L265) | 세션 토큰과 청중을 생성한다. PIN 연결 시 저장된 발표 자료와 사용자 설정에서 STT 제공자를 읽는다. [세션 시작](../backend/odi/EVC/router.py#L88) |
| 발표 음성 | 발표 씬은 **8초마다** 녹음 조각을 꺼내게 설정되어 있다. 마이크에서 읽은 구간 중 너무 짧거나 조용한 것은 건너뛴다. 20ms 음량 창으로 조각 끝의 쉼을 표시하고 WAV, 구간 번호, 발표 시각, 슬라이드 인덱스를 직렬 큐로 보낸다. 슬라이드 변경은 이 브랜치에서 별도 업로드를 일으키지 않는다. [씬 설정](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/01_Scene/Scene_02_Presentation.unity#L98608) · [마이크 캡처](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/Evc/Audio/AudioSegmentCapture.cs#L73) · [전송 큐](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/Evc/Update/EvcUpdateService.cs#L93) | `/update`는 전사와 텍스트 구간 평가를 순서대로 실행한다. 기본 반응 모드에서는 Python 정책이 클립 명령을 응답에 넣고, 독립 반응에서는 평가·저장이 끝난 뒤 반응용 근거를 발행한다. [전사와 평가](../backend/odi/EVC/pipeline.py#L189) · [근거 발행](../backend/odi/EVC/pipeline.py#L378) |
| 청중 재생 | 독립 반응 조회가 끝나면 **250ms**를 기다렸다가 다음 조회를 보낸다. `AudienceReactionCoordinator`는 겹치는 명령을 걸러내고 늦게 들어온 묶음의 첫 재생 시각을 현재 발표 시각으로 옮긴다. 청중의 재생기가 동작 ID를 기존 클립으로 해석한다. [조회 루프](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/Evc/Audience/AudienceReactionPoller.cs#L23) · [재생 예약](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/Evc/Audience/AudienceReactionCoordinator.cs#L123) · [클립 실행](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/AudienceAnimationPlayer.cs#L372) | `/reactions`가 발행된 근거로 청중별 상태와 명령을 고른다. 기본 문장 끝·쉼 신호의 유효 시간은 2초다. 만료된 신호로 강한 반응을 트리거하는 것을 막되 기본 경청 동작은 나올 수 있다. [반응 스케줄러](../backend/odi/EVC/reaction_scheduler.py) · [유효 시간](../backend/odi/EVC/playback_policy.py#L14) |
| 질문 생성 | 질의응답에 들어갈 때 진행 중인 반응 조회와 재생 예약을 취소한다. 남은 녹음이 있으면 큐에 넣고 질문을 요청하기 전에 큐가 비기를 기다린다. 먼저 생성된 질문을 복원할 수 있고, 없으면 `/questions/generate`를 요청한다. Q&A가 0개인 종료는 앞선 일시정지 호출에 마지막 전송을 맡긴다. `PrepareFinishWithoutQuestions`에서 오디오를 다시 꺼내 보내는 단계는 없다. [종료와 질문](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/Evc/Presentation/PresentationFlowController.cs#L150) · [질문 요청과 재시도](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/Evc/Questions/PresentationQuestionService.cs#L49) · [질문 생략](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/PresentationController.cs#L459) | 누적 전사, 슬라이드 개요, 최근 구간 노트, 청중 프로필로 질문을 생성한다. 최소 전사는 기본 100자다. 질문 모델 설정은 `OPENAI_QUESTION_MODEL`을 읽는다. [질문 서비스](../backend/odi/EVC/question_service.py#L29) · [모델 설정](../backend/odi/EVC/config.py#L32) |
| 질문 음성·답변 | 청중과 목소리를 골라 `/questions/{index}/speech`에서 WAV를 받고, 사용자 답변은 `/questions/{index}/answer`에 WAV 본문으로 보낸다. 새 후속 질문이 오면 다음 차례에 사용한다. [Unity 음성 요청](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/Evc/Audio/AzureQuestionSpeechClient.cs#L28) · [답변 처리](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/QuestionAnswerManager.cs#L504) | 질문 읽기는 Azure TTS를 사용한다. 답변 전사는 해당 세션의 STT 제공자를 사용한다. 답변 전사를 저장한 뒤, 다음 차례가 남아 있으면 질문 모델이 기존 다음 질문을 새 후속 질문으로 교체한다. 전사에 성공하고 질문 모델에서 실패한 경우 같은 요청을 재시도하면 저장된 전사를 쓴다. [음성·답변 라우트](../backend/odi/EVC/router.py#L463) · [답변 처리](../backend/odi/EVC/answer_service.py#L62) |
| 최종 리포트 | 음성 큐를 닫고 `/finish`에서 보고서를 받는다. 재시도 중에는 `GET /report`에서 완성본을 복원한다. 받은 데이터를 `RuntimeReportData`에 넣고 Feedback 씬을 연다. [리포트 요청](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/Evc/Report/PresentationReportService.cs#L38) · [화면 전환](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/QuestionAnswerManager.cs#L398) | 발표 전사·평가·반응과 저장된 Q&A로 보고서를 만든다. 구간 평가와 OpenAI 리포트 서술은 현재 `OPENAI_EVC_MODEL`을 공유한다. 서술을 생성할 수 없으면 집계와 기본 설명을 제공한다. [리포트 서비스](../backend/odi/EVC/report_v2/report_service.py#L118) · [서술 모델](../backend/odi/EVC/report_v2/report_generation.py#L70) |

8초는 이 Unity 씬의 설정이다. 실제 업로드 간격은 무음 필터, 전송 중이면 다음 실행을 건너뛰는 조건, 발표 중지의 영향을 받는다. 백엔드의 30초는 STT 호출 제한 시간이다. P1에서 8초 WAV를 주입해 Editor가 몸동작을 재생하는 경우는 확인했다. 실제 마이크의 업로드 간격과 Quest 화면의 첫 동작 시각은 남아 있다. [주기 실행](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/PresentationController.cs#L616) · [STT 설정](../backend/odi/EVC/config.py#L49) · [Editor 재생 결과](rehear-p1-backend-baseline.md#unity-editor-재생-검증)

## 2. 하이브리드 구조와 데이터 계약

```mermaid
flowchart LR
    MIC["Unity 마이크"] --> LOCAL["Quest VAD"]
    LOCAL --> PLAY["Unity 청중 재생"]
    SLIDE["슬라이드 전환"] --> PLAY
    MIC --> STT["서버 스트리밍 전사"]
    MIC --> SLU["연속 SLU · 동작 유지 또는 전환 시점 판단"]
    STT --> SLU
    SLIDE --> SLU
    STT --> EVC["서버 EVC · 청중별 상태 갱신"]
    SLU --> CHOICE["청중별 동작 후보 선택"]
    EVC --> CHOICE
    CHOICE --> PLAY
    STT --> EVID["시간표가 있는 발표 자료"]
    SLIDE --> EVID
    PLAY --> EVID
    EVID --> CLOSED["발표 마감"]
    CLOSED --> QA["질문과 답변"]
    CLOSED --> REPORT["전체 발표 리포트"]
    QA --> REPORT
    REPORT --> FACT["선택적 주장 검증"]
```

| 소유자 | 제안 계약 | 처리 기준 |
| --- | --- | --- |
| Unity 오디오 입력 | `AudioFrame(epoch, seq, sample_range, pcm)` | 캡처한 오디오를 한 번만 16kHz 모노로 변환한다. 마이크를 재시작하거나 샘플 시계가 끊기면 epoch를 바꾼다. 실시간 분류 작업이 밀려도 전사용 입력은 샘플 순서와 누락 범위를 유지한다. |
| 로컬 VAD와 서버의 연속 SLU | `ReactionCue(id, revision, epoch, kind, evidence_range, decided_at_sample, preferred_start_sample, valid_until_sample, confidence, origin, slide_revision, evidence_ids)` | VAD는 시작·쉼 신호를 보낸다. SLU는 음성을 이어서 읽고 동작을 유지하거나 새 후보를 낸다. 새 후보에는 관련 발언 구간과 전환을 원하는 시점, 전환이 자연스러운 마지막 시점을 담는다. 유지 판단은 동작 후보를 발행하지 않는다. |
| 서버 EVC 평가와 청중별 선택 | 기존 `AudienceDecision`과 `ReactionCue`에 대응하는 청중별 동작 후보 | 개별 청중의 E·V·C와 관심사·사전 지식에 SLU 후보를 적용한다. 청중마다 받을 후보, 강도, 시작 시각의 작은 차이를 계산한다. 이미 확인한 발표 근거로 EVC를 중복 갱신하지 않는다. Unity는 상태를 시선 제어에도 쓴다. |
| Unity 동작 선택 | `PlaybackReceipt(cue_id, request_id, sync_group, action_ids, first_motion_at, drop_reason)` | Unity의 `AudienceReactionCoordinator`에 연결해 중복 제거, 좌석 제약, 레이어 우선순위와 기존 재생기를 재사용한다. 렌더 첫 프레임을 관측할 수 없으면 재생 시작과 별도 필드로 기록한다. |
| 서버 전사 | `EvidenceSpan(id, epoch, seq_range, sample_range, slide_revision, text, words, quality, source, revision)` | 확정 전사를 샘플 순서로 저장한다. 질문과 보고서는 확정 전사 ID를 사용한다. 분석과 애니메이션에 실패해도 확보한 확정 전사는 보존한다. |
| 서버 발표 종료 | `PresentationSeal(id, last_audio_seq, ended_at, evidence_revision, missing_ranges)` | 마지막 음성 순번까지 정해진 시간만 기다린다. 마감 뒤에는 고정된 전사 버전과 누락 범위를 질문에 넘긴다. 질문을 생략하는 흐름에서도 같은 마감을 사용한다. |
| 서버 질문과 리포트 | `QuestionDraft(seal_id, order, evidence_ids)`, `ReportJob(session_id, seal_id, qa_revision, rubric_version)` | 첫 질문은 확정한 발표 자료를 사용하고 후속 질문은 저장된 답변을 추가로 읽는다. 리포트는 같은 발표 버전과 마감된 Q&A 버전을 사용한다. |

### 모델이 반응을 바꿀 시점을 결정하는 방식

1. **계속 듣고 상태를 이어간다.** 연속 SLU는 들어온 음성에 최근 발언, 부분 전사, 현재 슬라이드를 더해 문맥을 업데이트한다. 오디오 프레임이나 짧은 겹침 창을 고정 간격으로 처리해도, 그 간격은 모델이 다시 소리를 읽는 주기다. 모델은 새 근거가 생기거나 충분한 확신을 얻었을 때 전환을 제안한다. 설명이 이어지고 있거나 판단이 이르면 현재 동작을 유지한다.
2. **어떤 반응이 언제 자연스러운지 판단한다.** 예를 들어 앞의 수치와 모순되는 말을 했을 때, 모순을 알아차릴 수 있는 마지막 단어를 듣고 의아함을 제안한다. 설명 중 “다만”이라고 말한 뒤 아직 결론을 내리지 않았다면 더 기다린다. 모델은 후보 종류, 확신, 근거 범위, 전환 희망 시각과 유효 종료 시각을 낸다. 근거 범위는 과거 발언을 가리킬 수 있다. 희망 시작 시각은 판단 시각과 같거나 그 이후로 두고, 유효 종료 시각은 그보다 뒤로 둔다. 후보가 늦게 도착하면 유효한 남은 시간 안에서 재생하거나 기한이 끝났으면 생략한다.
3. **청중별로 동작에 반영한다.** EVC와 청중 프로필을 반응 후보에 적용한다. 같은 설명도 사전 지식이 적은 청중은 고개를 갸웃할 수 있고, 익숙한 청중은 기존 자세를 유지할 수 있다. EVC는 최근 확정 평가까지 반영한 상태를 사용하므로 같은 발언의 서버 평가가 끝날 때까지 SLU 후보를 기다리게 하지 않는다. 서버가 새 구간을 평가하면 확정 근거 ID마다 한 번만 EVC를 갱신해 이후 동작과 시선에 반영한다.
4. **Unity가 충돌을 처리한다.** 재생기는 현재 클립, 시선·몸동작 레이어, 동작 간 최소 간격, 좌석 제약을 반영한다. 모델이 같은 사건의 판단을 갱신하면 같은 후보 ID에 새 버전을 붙인다. 재생 전에 도착한 갱신이나 취소를 반영한다. 이미 재생한 ID는 다시 재생하지 않는다. 여러 청중의 시작 시각에 차이를 줄 때도 후보의 유효 시간 안에서 적용한다.

**로컬 음성 감지의 범위.** P2의 Silero VAD v6.3은 32ms 프레임에서 시작과 쉼을 감지하는 기준선이다. 해당 결과는 내용의 이상함, 혼란, 전환 시점에 대한 SLU 판단을 검증한 결과와 구분한다. 다음 로컬 분류 후보는 causal DS-CNN 또는 작은 TCN으로 문장 끝이나 강조 신호를 낼 수 있다. 마이크 콜백은 오디오 복사만 맡기고 추론은 작업 스레드에서 처리한다. [P2 측정 범위](../experiments/p2-vad/README.md)

첫 학습 자료는 동의를 받은 한국어 발표 음성에 사람이 표시한 사건, 허용 동작 집합, 적절한 시작 구간, 무반응 사례다. NPC 음성, 잔향, 호흡, 잡음, 영어 혼용을 포함한다. 현재 EVC 출력은 약한 라벨로 비교하고, 평가는 화자·발표·주제를 나눈 독립 자료로 한다. 확률은 클래스별로 보정하고 신뢰도가 낮으면 재생을 보류한다. 질문·예시·결론을 직접 분류하는 두 번째 모델 헤드는 한국어를 포함한 사전학습 음성 인코더나 Native Audio LLM·전사 교사의 도움으로 학습한다. 더 길게 들어야 뜻이 드러나는 라벨은 별도로 평가하고, 기기 성능과 정확도가 기준에 도달한 라벨부터 활성화한다.

**단기 의미 분석 모델.** 서버는 같은 인증된 음성 스트림을 전사와 SLU에 공급한다. 스트리밍 전사와 연속 텍스트 분류를 비교 기준으로 삼고, 음성과 문맥을 읽는 SLU가 같은 자료에서 반응 시점을 얼마나 개선하는지 본다. 경량 SLU와 Native Audio LLM을 함께 쓰는 구성에서는 억양과 전사가 다르게 해석되거나 뜻이 모호한 경우에만 최근 2~6초 음성과 슬라이드·직전 요약으로 추가 판단을 요청한다. 깊은 판단이 먼저 고른 반응을 갱신할 수 있는 시간은 재생 시작 전의 유효 구간까지다. 모델 호출 빈도와 동시 실행 수를 제한하고, 전사·실시간 추론·리포트의 작업 큐를 분리한다.

**장기 문맥.** 슬라이드가 바뀌거나 일정한 주기로 확정 전사에서 주제, 주장, 보충 근거, 미해결 질문을 갱신한다. 누적 문맥은 이후 반응 후보의 우선순위를 조정한다. 이미 재생한 동작은 다시 실행하지 않는다. 발표가 끝나면 전사와 슬라이드 근거로 전체 구성을 평가한다. 지금의 `qwen_local.py`는 텍스트 메시지용 연구 엔진이므로, 오디오 입력은 모델별 전처리와 추론 런타임을 가진 별도 제공자가 담당한다. [현재 Qwen 연구 엔진](../backend/rehear_ai/engines/qwen_local.py#L37)

**기존 EVC 재사용.** 서버는 이미 청중별 E(몰입도), V(내용에 대한 평가), C(이해 명료도)로 경청·혼란·딴짓 등 후보를 좁힌다. Unity도 E와 C로 시선 확률과 혼합 강도를 조절한다. 이 경로를 재사용하면 SLU가 제안하는 시점과 반응 종류가 실제로 개선됐는지 같은 EVC 모델로 비교할 수 있다. [서버 후보 선택](../backend/odi/EVC/reaction_scheduler.py#L196) · [Unity 시선 제어](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/AudienceGazeController.cs#L453)

**프로토콜 전환.** `smart-start`에서 `playback_mode`와 카탈로그 버전을 협상하고 세션 중 재생 권한을 고정한다. 기존 Quest는 기존 REST 명령을 사용한다. P2에서는 `/update`로 기존 구간 평가를 유지하면서 로컬 시작·쉼 반응을 비교한다. 제품 모드에서는 작은 오디오 조각을 연속해서 전달하고, SLU가 후보를 발행할 때 스트림으로 바로 보낸다. Unity는 서버 후보와 로컬 경청 반응이 같은 사건이나 레이어에서 겹치면 하나를 선택하고 재생 결과를 남긴다. 인증된 스트림에서 `epoch/seq`별 마지막 저장 위치를 확인해 재접속을 지원한다. 짧은 재연결 동안에는 제한된 버퍼에 자료를 보관하고 한도를 넘긴 구간은 누락으로 표시한다. 오프라인에서는 로컬 경청 반응을 유지한다. [현재 질문 생성의 전사 사용](../backend/odi/EVC/question_service.py#L29)

## 3. Hugging Face 후보와 Quest 온디바이스 가능성

| 역할 | 후보 | 판단 |
| --- | --- | --- |
| 로컬 기준선 | Silero VAD + 규칙 | 발화 시작과 멈춤을 빠르게 감지하는 첫 기준선. 시간과 슬라이드 전환만으로 얻는 개선을 확인한다. [Silero VAD](https://github.com/snakers4/silero-vad) |
| 로컬 음성 분류 | 맞춤 DS-CNN/TCN과 `qualcomm/YamNet` + 분류 헤드 | DS-CNN/TCN을 첫 배포 후보로 둔다. YAMNet은 AudioSet의 환경음 분류 모델이라 Re:hear 라벨로 학습한 헤드가 필요하다. Qualcomm 카드의 ONNX/TFLite 내보내기를 참고하고 Quest CPU 성능을 따로 측정한다. [YAMNet 모델 카드](https://huggingface.co/qualcomm/YamNet) |
| 학습용 인코더 | `microsoft/wavlm-base-plus` | 표현 추출이나 오프라인 교사 비교군이다. 모델 카드의 영어 학습 범위와 한국어 결과를 구분한다. [WavLM 모델 카드](https://huggingface.co/microsoft/wavlm-base-plus) |
| 전사 기준선 | `openai/whisper-tiny`, `moonshine-ai/moonshine-tiny-ko` | Whisper tiny는 다국어 39M 모델이다. Moonshine 한국어 모델은 경량 ASR 후보로 두고 라이선스와 한국어 정확도를 확인한다. 두 모델 모두 ASR와 텍스트 분류 대조군에 사용한다. [Whisper 모델 카드](https://huggingface.co/openai/whisper-tiny) · [Moonshine 한국어 모델 카드](https://huggingface.co/moonshine-ai/moonshine-tiny-ko) |
| 서버 Native Audio LLM | `google/gemma-4-E2B-it` | 첫 음성 입력 비교군. Apache 2.0이며 최대 30초 오디오 입력을 지원한다. 한국어 발표의 의미 분류 성능은 자체 평가한다. [Gemma 4 모델 카드](https://huggingface.co/google/gemma-4-E2B-it) |
| 서버 정확도 비교 | `Qwen/Qwen3-Omni-30B-A3B-Instruct` | Apache 2.0이며 모델 카드에 한국어 음성 입력을 명시한다. 30B 전체 모델을 전제로 GPU 메모리와 비용을 측정한다. Qwen2.5-Omni-3B는 `qwen-research` 조건을 확인해야 하므로 연구용 비교 후보로 둔다. [Qwen3-Omni 모델 카드](https://huggingface.co/Qwen/Qwen3-Omni-30B-A3B-Instruct) · [Qwen2.5-Omni-3B 모델 카드](https://huggingface.co/Qwen/Qwen2.5-Omni-3B) |

**Quest 3와 Quest Pro 모두 경량 분류기를 온디바이스 검증할 가치가 있다.** 두 기기는 모델이 다르다. Quest 3는 XR2 Gen 2와 8GB, Quest Pro는 XR2+ Gen 1과 12GB를 탑재한다. 두 기기에서 고정 입력 길이 ONNX를 내보내고 원본 대비 출력 오차와 클래스별 양자화 성능을 확인한다. Android ARM64의 ONNX Runtime CPU에서 INT8을 먼저 시험하고, 비양자화 모델은 XNNPACK을 비교한다. Unity Inference Engine을 쓰면 대상 Unity 버전의 ONNX 연산 호환성과 CPU/GPU 전환 비용을 먼저 확인한다. Meta 문서상 Quest의 Unity Inference Engine은 NPU를 활용하지 않는다. Qualcomm 다른 기기의 수치를 Quest 결과로 환산할 근거는 없다. [Meta Quest 3 사양](https://developers.meta.com/horizon/essentials/compare-devices/) · [Qualcomm Quest Pro 사양](https://www.qualcomm.com/snapdragon/news/all-treats--no-tricks--new-devices-and-vr-experiences) · [ONNX Runtime 모바일](https://onnxruntime.ai/docs/tutorials/mobile/) · [Meta Unity Inference Engine](https://developers.meta.com/vr/documentation/unity/unity-pca-sentis/)

Gemma 4 E2B에는 Android용 LiteRT-LM 아티팩트도 있다. 오프라인 의미 처리가 필요할 때 시험할 후보이며, 배포용 경량 반응 모델은 CPU에서 먼저 확정한다. Android용 모델이 있다는 사실과 Quest 앱이 청중을 렌더링하면서 오디오 추론을 계속 실행할 수 있다는 판단은 별도다. Quest 빌드에서 마이크 권한, IL2CPP 플러그인 로딩, 30분 장면 렌더링 중 피크 메모리·온도·동작 지연을 확인한다. [Gemma 4 LiteRT-LM](https://huggingface.co/litert-community/gemma-4-E2B-it-litert-lm) · [Meta OVR Metrics Tool](https://developers.meta.com/vr/documentation/native/android/ts-ovrmetricstool/)

## 4. 실시간 청중 체감과 비교 지표

청중은 발표자의 첫 발화에 한두 명씩 시선을 돌리고, 문장 끝이나 자연스러운 휴지에는 작은 경청 동작을 한다. 슬라이드를 넘기면 Unity의 전환 이벤트로 시선을 옮긴다. 약한 신호에서는 기존 자세를 유지한다. 동의, 놀람, 혼란처럼 의미가 강한 표현은 확정된 의미 후보와 적절한 재생 타이밍이 있을 때 적용한다. 짧은 창은 **관측 빈도**를 올리는 설정이다. **재생 빈도**는 캐릭터별 쿨다운, 레이어 충돌 규칙, 집단 동작 한도로 정한다.

| 비교군 | 실제로 비교할 질문 |
| --- | --- |
| A · 현재 업로드 + STT + 텍스트 평가 | 녹음 대기, 서버 직렬 처리, 렌더링이 각각 지연을 얼마나 차지하는가 |
| B · VAD + 스트리밍 STT + 연속 텍스트 분류 | 연속 전사와 텍스트만으로 반응을 바꿀 시점을 얼마나 잘 결정하는가 |
| C · Quest VAD·경량 음성 분류 | 시작·쉼·강조 신호만으로 얻는 반응 품질을 확인한다. |
| D · 서버에서 음성을 직접 읽는 연속 SLU | 같은 EVC와 재생 정책에서 음성이 반응 종류와 전환 시점을 얼마나 개선하는가 |
| E · 연속 SLU + Quest 경량 감지 + 조건부 Native Audio LLM + 장기 문맥 | 시작 반응과 문맥 반응의 개선을 함께 얻을 수 있는가. 조건부 모델과 장기 문맥은 각각 켜고 꺼서 기여도를 확인한다. |

- **P50/P95 지연.** 동일 Quest 시계에서 사건을 판별할 수 있는 샘플과 사용자가 볼 수 있는 첫 동작 프레임 사이를 잰다. 발화 시작과 문장 후 의미 반응을 따로 집계한다. `capture → cue → scheduled → first_motion`과 서버의 큐·STT·모델 구간을 기록하고 이벤트 ID로 조인한다. 공급자 내부 추론이 공개되지 않으면 서버 대기와 공급자 왕복을 분리해 보고한다. Unity의 Animator 진입과 렌더된 자세 변화의 차이는 일부 세션의 영상으로 교차 확인한다.
- **선택 정확도와 적절한 타이밍.** 평가자가 발언별로 뜻을 알아차릴 수 있는 시점, 자연스러운 전환 구간, 청중 프로필별로 가능한 동작과 무반응 구간을 표시한다. 모델의 전환 제안과 Unity의 첫 동작을 각각 대조해 너무 이른 반응, 늦음, 누락, 오반응을 센다. 내용은 유지하고 청중 프로필만 바꾼 사례에서 차이가 자연스러운지도 본다. 실기기 블라인드 비교에서는 이해하기 어려운 발언, 결론 전의 긴 설명, 의미 있는 강조, 평범한 문장 끝을 섞어 청중이 실제로 듣고 있는 느낌을 평가한다.
- **비용과 자원.** 발표 10분당 STT 청구 시간, 텍스트/오디오 토큰, 청구 요청 수, 검색 호출, 서버 GPU 초·CPU 초와 GPU/메모리 피크를 기록한다. 자체 호스팅 비교에 유휴 GPU 배분 비용을 포함한다. Quest는 CPU·GPU 사용량과 프레임 시간 P95, 드롭 프레임, 피크 메모리, 배터리와 발열을 같은 장면에서 비교한다.
- **초기 통과 기준 제안.** 발화 시작에 대한 첫 시선 동작 P50 ≤250ms, P95 ≤500ms. 의미 반응은 판별 가능 시점 기준 P95 ≤1.5초. 현행 앱이 쓰는 재생률에서 렌더링 프레임 시간 P95 증가 ≤1ms, 30분 후에도 프레임 목표를 유지한다. 분류·타이밍은 같은 자료에서 기준선 대비 macro-F1과 허용 창 적중률을 개선하고 오반응/분을 늘리지 않을 때 활성화한다. 수치는 실험의 판정 기준이며 하드웨어나 모델 실측값과 구분한다.

동일 한국어 발표와 장면으로 비교하고 영어 혼용, 소음·잔향, 침묵, NPC TTS, 슬라이드 타이밍, 네트워크 단절, 시작 직후와 발열 이후를 포함한다. 기본 장면과 최대 지원 청중 장면을 따로 측정한다.

## 5. 질문과 리포트가 공유하는 발표 자료

### 발표 마감과 질문 생성

1. Unity는 발표 종료와 Q&A 생략에서 같은 종료 함수를 호출한다. 녹음을 멈추기 전에 마지막 조각과 순번을 확보한다. 현재 큐가 비어도 실패한 조각까지 서버가 받았다는 보장은 없다. 서버가 마지막으로 받은 구간과 누락 범위를 응답하게 한다. 마감 요청을 재전송하면 같은 발표 버전을 돌려준다. [현재 큐 대기](https://github.com/leehj-aaa/Rehear/blob/54d253677e688a718b0ff2c4346144f5dc19f896/Assets/02_Scripts/Evc/Update/EvcUpdateService.cs#L119)
2. 질문 생성에 필요한 후보 주제는 발표 중 확정 전사에서 준비할 수 있다. 실제 질문은 마감된 전사와 슬라이드 버전에 고정하고, `evidence_ids`로 원문을 연결한다. 고유명사나 수치의 전사 신뢰도가 낮으면 확인 질문으로 바꾼다. 지금 서버는 잘못된 `source_steps`를 전체 구간 ID로 보정할 수 있으므로, 근거의 존재와 질문을 뒷받침하는지를 각각 평가한다. [현재 질문 검증](../backend/odi/EVC/question_generation.py#L86)
3. 답변 전사를 저장한 뒤 발표에서 이미 말한 내용과 답변으로 해소된 내용을 확인한다. 답변에 새로 나온 조건을 구체화하거나 아직 해결되지 않은 근거를 묻는 꼬리 질문을 만든다. 새로 물을 내용이 없거나 대기 한도를 넘으면 다음에 준비한 질문으로 넘어간다. 같은 답변 요청은 저장한 전사를 재사용한다. 질문 음성 합성에 실패하면 질문 텍스트와 순서를 유지한다.
4. 마지막 답변 저장이 끝나거나 사용자가 Q&A를 생략하면 Q&A 버전을 닫는다. 리포트 생성은 그 버전을 참조한다. 답변 전사, 후속 질문 생성, TTS, 리포트 서술은 서로 다른 단계로 기록하고 타임아웃을 적용한다. 질문과 꼬리 질문은 생성 성공률과 함께 관련성, 발언 근거, 이미 답한 질문의 반복 여부를 평가한다.

### 현재 리포트가 평가하는 내용

`/finish`는 구간 점수, 전사, 슬라이드, 반응 기록, Q&A를 복사한다. `report_v2`의 집계기가 점수를 만들고, 설정된 OpenAI 제공자는 `chat.completions.parse`로 구조화된 강점·개선점·코칭 문구를 만든다. OpenAI 서술이 실패하면 고정 집계와 설명을 돌려준다. 이 구조는 폴백과 구조화된 응답에 쓸 수 있다. 점수의 해석에는 다음 제약이 있다. [리포트 서비스](../backend/odi/EVC/report_v2/report_service.py#L118) · [OpenAI 서술 제공자](../backend/odi/EVC/report_v2/report_generation.py#L70)

- 내용 점수는 구간 점수를 평가 모델 신뢰도와 단어 수로 가중 평균한다. 구간 평균은 발표 전반의 주장·근거·결론 연결을 직접 평가하기 어렵다. 가상 청중의 E/V가 참여도·신뢰도와 종합 점수에 들어간다. 전사 신뢰도는 발성 점수에도 반영돼, 잡음이나 인식기의 언어 차이를 발성 평가에 섞을 수 있다. [가중치 계산](../backend/odi/EVC/report_v2/report_aggregation.py#L39) · [종합점수](../backend/odi/EVC/report_v2/report_aggregation.py#L291) · [발성 지표](../backend/odi/EVC/evaluation.py#L160)
- 서술에 전달하는 자료에는 구간 수와 문자 수 제한이 있다. 제한에 걸리면 시작·중간·끝과 구간 평균 점수가 양극단에 가까운 자료를 고른다. 한 구간에서 평가 항목의 양수와 음수가 상쇄될 수 있고, 텍스트가 잘리면서 근거가 빠질 수 있다. ID 검증은 인용 대상이 입력에 있는지를 확인한다. 인용이 서술을 뒷받침하는지, 발표 내용이 외부 사실과 일치하는지는 별도 확인이 필요하다. [근거 선택과 자르기](../backend/odi/EVC/report_v2/report_generation.py#L119) · [인용 ID 검증](../backend/odi/EVC/report_v2/report_generation.py#L56)

### 수정 설계

1. **리포트 입력을 고정한다.** 질문에 사용한 발표 마감 정보와 종결된 Q&A 버전을 읽는다. 각각의 누락 범위와 실제로 분석한 시간을 리포트에 표시한다. 슬라이드와 Q&A도 시간 범위와 출처를 기록한다. PIN 연결 세션의 소유권과 기존 저장 경로를 사용한다. 리포트 작업은 `session_id + seal_id + qa_revision + rubric_version`으로 식별해 같은 요청의 작업이 중복 생성되지 않게 한다. 평가에 쓴 모델·프롬프트 버전을 기록하고, 재시작 후 같은 스냅샷에서 재개한다. 새 앱에는 `202 + GET /report` 흐름을 협상한다. 만료된 세션의 저장 결과는 인증된 소유자 경로로 조회한다. 기존 앱은 기존 `/finish` 응답을 계속 읽는다. [현재 종료 요청 스키마](../backend/odi/EVC/report_v2/report_schema.py#L289) · [기존 리포트 잡 테이블](../backend/odi/db/schema.sql#L101)
2. **항목마다 적합한 자료로 점수를 낸다.** 구성·주장·근거는 발표 전체와 슬라이드를 기준표에 대조한다. 발화 속도, 휴지, 반복은 시간 정렬된 전사와 오디오 지표에서 계산한다. 시선은 센서 종류와 관측 범위를 표시한다. 전사가 불확실하면 자료 품질에 표시하고, 관측 근거가 부족한 항목은 미평가로 남긴다. 가상 청중 반응은 사용자가 되돌아볼 시점에 표시한다. 발표 실력 점수는 발언·슬라이드·관측한 전달 지표로 계산한다. 각 주요 피드백은 **기준 → 발언과 시점 → 다음 연습 행동**을 연결한다. 예를 들어 근거 설명 항목에서 비교 기간을 빠뜨린 발언을 표시하고, 다음 번에는 수치를 말하기 전에 비교 기간과 대상을 밝히는 연습을 제시한다.
3. **코칭과 사실 확인을 독립 작업으로 실행한다.** 코칭은 위 평가 자료로 생성한다. 사실 확인은 동의한 발표에서 중요한 수치·날짜·비교·인과 주장만 한정해 실행한다. 전사 신뢰도가 낮은 고유명사나 수치는 슬라이드·원 음성과 대조하고 불명확하면 보류한다. 웹에는 확인에 필요한 비민감 주장과 시점만 보내고, 세션 원문은 서버 평가에 둔다. 검색 작업이 실패하면 코칭을 먼저 제공하고 사실 확인은 상태와 함께 남긴다.
4. **출처를 주장별로 검증한다.** 사용자 자료를 우선 사용하고, 필요한 경우 공공기관·표준·원논문·공식 발표 문서에서 검색한다. 현재 Chat Completions 서술과 별도 제공자로 OpenAI Responses API의 `web_search`를 연결할 수 있다. 허용 도메인 필터, `url_citation`, `web_search_call.action.sources`를 사용한다. 주장별로 발화 타임코드, 원문, 근거 문장, URL, 발표일·조회일, 판정을 저장한다. 검색 결과와 발표문은 평가 작업의 입력 자료로 취급한다. 판정은 **지지**, **반박**, **상충**, **근거 부족**, **검증 범위 밖**을 구분한다. 검색 실패와 근거 부족은 발표 점수와 독립 상태이며 UI에서 클릭 가능한 출처를 표시한다. [OpenAI Web search 가이드](https://developers.openai.com/api/docs/guides/tools-web-search)

리포트 실험에서는 같은 발표에 대해 사람이 합의한 항목별 루브릭과 새 점수를 비교한다. 인용문이 평가를 실제로 뒷받침하는 비율, 저품질 구간 표시율, 반복 실행 일치도와 사실검증 판정의 정확도 및 보류율을 함께 평가한다. 전사 오류, 서로 충돌하는 출처, 근거가 없거나 최신 자료가 필요한 주장도 포함한다.

## 6. 단계별 적용과 검증

```mermaid
flowchart LR
    A["P1 현행 계측과 재현"] --> B["P2 Quest 경량 반응"]
    A --> C["P3 스트리밍 전사와 근거"]
    B --> D["P4 연속 SLU와 청중별 반응"]
    C --> D
    C --> E["P5 장기 평가 리포트"]
    E --> F["P6 외부 주장 검증"]
```

| 단계 | 변경 파일·모듈 | 완료 확인 |
| --- | --- | --- |
| P1 · 현행 계측과 재현 | Quest 캡처·Unity 재생기, `playback_policy.py`, `observability.py` | Editor에서 고정 WAV의 요청 ID와 재생 그룹을 서버 로그에 연결했고 중복 재생을 확인했다. 실기기에서는 녹음·업로드 간격, 사건에서 실제 동작까지의 P50/P95, CPU·GPU, 비용을 확보한다. 계측 on/off 렌더 P95 차이는 1ms 이내를 목표로 한다. |
| P2 · Quest 경량 반응 | Quest 캡처, 로컬 분류, 재생 정책, 서버 `smart-start` 협상 | catalog·레이어·중복 재생 테스트를 통과한다. 같은 발표 중 네트워크를 끊어도 즉시 동작이 유지된다. 관찰 전용으로 기록한 뒤 P1 대비 4절의 시선·프레임 기준과 허용 창 적중률을 확인하고 사용자 체감 검토를 거친다. |
| P3 · 전사·발표 마감·질문 | Unity 오디오·종료 흐름, EVC 스트림 전사, 증거 저장, `question_service.py`, `answer_service.py` | 분실·중복·재접속·끝 구간 중단에서 마감 버전과 질문 근거가 유지된다. Q&A 생략, 후속 질문 실패, 답변 재전송, TTS 실패를 확인한다. 실환경에서 실제 발표의 마지막 문장이 보고서 근거에 도착한다. P1 대비 단어 오류율과 최종 전사 지연을 보고하며 중복·유실을 의도적 단절 범위 밖에서 허용하지 않는다. |
| P4 · 연속 SLU와 청중별 반응 | 연속 SLU, 기존 EVC 동작 선택, Unity 후보 수신과 재생 | 같은 발표의 전환·유지 판단을 사람 라벨과 비교한다. 모순·난해한 설명에서 근거 전에 반응하지 않고, 다른 청중 프로필에 맞는 동작을 낸다. 만료·중복·낮은 신뢰도·슬라이드 변경 때 생략을 확인한다. 4절의 반응 품질과 비용·지연 기준으로 도입을 판정한다. |
| P5 · 장기 평가 | `report_v2`, 마감된 발표와 Q&A, 잡 워커, Unity Feedback과 웹 리포트 | 기존 결과와 새 루브릭을 같은 발표에 적용한다. 마지막 구간 지연, 부분 입력, 중복 종료·워커 재시작을 검증한다. 사람 합의도와 인용 타당성이 기존 리포트보다 개선될 때 노출한다. 코칭 완료 지연 P95와 발표당 비용도 비교한다. |
| P6 · 외부 주장 검증 | 검색 제공자, 주장 판정 저장, 리포트 출처 UI | 정답·반박·상충·근거 부족 사례로 검증한다. 출처 링크가 열리고 인용이 판정을 뒷받침한다. 검색 장애 시 코칭 완료 시간은 P5와 동일한 예산을 적용한다. 검증당 비용과 판정별 정확도를 기록한다. |

P2와 P3는 P1의 계측·세션 계약 위에서 독립 진행할 수 있다. P5도 P3의 확정 증거에 의존하며 P4의 의미 반응 배포를 기다리지 않는다. P2와 P4의 재생 변경, P5와 P6의 리포트 표현 변경은 실제 앱 화면을 검토한 뒤 활성화한다. 실제 Quest 빌드, 한국어 음성 자료, 공급자 및 운영 비용 계측은 이 설계의 성능 판단에 필요한 후속 검증이다.
