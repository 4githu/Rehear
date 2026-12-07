# 헤드셋 없이 Unity Editor에서 Re:hear 테스트

## 열기

Finder에서 [desktop.command](../experiments/p1-live/editor/desktop.command)를 열거나 터미널에 아래 명령을 한 줄 붙여 넣는다. 처음 실행하면 Unity 프로젝트 복사본을 가져오고 에셋을 불러온다. Unity `6000.3.9f1`이 설치돼 있어야 한다. 발표 씬과 로컬 서버가 함께 열린다.

```sh
/Users/user1/Rehear/experiments/p1-live/editor/desktop.command
```

기본 모드는 준비된 한국어 WAV를 사용한다. 로컬 서버가 Deepgram으로 전사하고 OpenAI로 구간 평가, 질문, 꼬리 질문과 리포트를 생성한다. 샘플 세션에는 청중 6명과 질문 2개가 있다. 테스트를 반복하려면 Unity 상단의 Play 버튼을 껐다가 다시 켠다. `⌘Q`로 Editor를 종료하면 로컬 서버도 종료된다.

Unity가 열리면 **Game** 탭을 클릭한다. **Scene** 탭은 편집용 화면이다. **Game** 탭 왼쪽 위 **Rehear P1 Desktop** 패널에서 버튼을 누르거나 다음 키를 사용한다. [청중과 조작 패널 캡처](../experiments/p1-live/desktop-results/presentation.png)

| 조작 | 키 |
| --- | --- |
| 준비 확인, 발표 시작, 종료 확인, 답변 시작·완료 | `Enter` |
| 발표 종료 확인 열기 | `F` |
| 종료 확인 취소 | `Esc` |
| 발표 일시정지와 재개 | `P` |
| 이전·다음 슬라이드 | `←`, `→` |
| 시점 돌리기 | 마우스 오른쪽 버튼을 누르고 드래그 |
| 청중 쪽 다시 보기 | `R` |

## 첫 테스트

1. **Continue**를 누른 뒤 **Start presentation**을 누른다.
2. 마이크를 쓰지 않아도 합성 음성이 전송된다. 첫 청중 반응이 나올 때까지 약 15초 기다린다.
3. `→`로 슬라이드를 넘긴다. `F`를 눌러 종료 확인을 열고 `Enter`로 발표를 끝낸다.
4. 첫 질문이 끝날 때까지 기다린다. **응답 시작하기**를 누른 뒤 **응답 마치기**가 활성화되면 누른다. 두 번째 질문에서도 반복한다.
5. 마지막 답변을 저장하면 Feedback으로 넘어간다. 왼쪽 패널에서 종합 점수와 서술을 확인한다.

macOS에서 키 입력으로 위 흐름을 실행했다. 슬라이드 전환, 청중 반응, 두 답변 저장과 Feedback 진입을 확인했다. 화면에 표시된 종합 점수는 서버와 일치했다. [Feedback 캡처](../experiments/p1-live/desktop-results/feedback.png) · [요청 및 Unity 이벤트](../experiments/p1-live/desktop-results/verification.json)

## 내 목소리로 테스트

샘플 모드의 Unity를 종료한 뒤 터미널에서 다음 명령을 실행한다.

```sh
/Users/user1/Rehear/experiments/p1-live/editor/desktop.command --mic
```

macOS가 마이크 사용을 물으면 Unity를 허용한다. 이미 거부했다면 **시스템 설정 → 개인정보 보호 및 보안 → 마이크**에서 Unity를 허용한 뒤 다시 연다. 발표 중에는 한국어로 15초 이상 말한다. 질문이 끝나면 **응답 시작하기**를 누르고 답한 뒤 **응답 마치기**를 누른다. 발표·답변 음성은 Deepgram에, 전사 내용은 OpenAI에 전송된다.

이 모드는 헤드셋 없이 발표 흐름을 확인하기 위한 것이다. 테스트용 카메라와 컨트롤은 Unity 복사본에서 실행한다. Apple Silicon에서는 질문 음성 재생에 로컬 AudioSource를 사용하므로 입모양은 검증 대상에서 빠진다. [P1 자동 계측 결과](rehear-p1-backend-baseline.md#unity-editor에서-실제-api-통합-검증)
