<p align="center">
  <img src="docs/readme-assets/cover.jpg" alt="Re:hear 로고" width="60%" />
</p>

# Re:hear | AI·XR 발표 리허설

Re:hear는 가상 세미나실에서 자신의 발표 자료로 실전처럼 연습할 수 있는 서비스입니다. AI 청중이 발표 내용과 전달 방식에 따라 반응하고, 발표가 끝나면 맥락에 맞는 질문을 건넵니다. 사용자는 웹에서 분석 리포트를 확인하고 다음 연습에 적용할 개선점을 찾을 수 있습니다.

[주요 기능](#주요-기능) · [핵심 기술](#핵심-기술) · [시스템 아키텍처](#시스템-아키텍처) · [기술 스택](#기술-스택) · [사용자 테스트](#사용자-테스트)

## 개발 배경

실제 발표에서는 청중의 시선과 반응이 발표자의 긴장과 발표 수행에 영향을 줄 수 있습니다. 하지만 연습할 때마다 청중을 모으기는 어렵고, 혼자 대본을 읽거나 녹화 영상을 보며 연습할 때는 청중의 반응을 경험하기 어렵습니다.

Re:hear는 이러한 문제를 해결하기 위해 가상 청중의 실시간 반응과 발표 구간별 피드백을 결합했습니다. 사용자가 대학 발표, 학회 발표, 피칭, 기업 교육 등 다양한 발표 상황에 대비할 수 있도록 반복 훈련 과정을 설계했습니다.

## 서비스 이용 흐름

```mermaid
flowchart LR
    A["웹<br/>발표 설정"] -->|PIN| B["XR<br/>발표·질의응답"]
    B --> C["웹<br/>결과 리포트"]
    C --> D["맞춤 훈련"]
    D --> A
```

웹에서 준비한 발표 자료와 설정을 PIN으로 XR 앱에 연결합니다. XR에서 수집한 수행 데이터와 AI 분석 결과는 같은 발표 세션에 저장되므로, 발표 종료 후 웹에서 연습 결과를 확인하고 추천 훈련을 이어갈 수 있습니다.

## 주요 기능

아래 웹·XR 화면과 시연 영상은 2026년 12월 로컬 통합 검증 자료입니다. 이미지를 선택하면 원본을 확대해서 볼 수 있습니다.

<table>
  <tr>
    <td width="350" valign="top">
      <p><strong>1. 발표 세션 설정과 XR 연동</strong></p>
      <a href="docs/readme-assets/session-setup.png"><img src="docs/readme-assets/features/01-setup.png" alt="AI 청중과 발표 세션 설정" width="350" /></a>
      <p>발표 자료, 대본, 시간, 질의응답 및 AI 청중 조건을 설정하고 PIN으로 XR 앱에 연결합니다.</p>
      <sub><a href="docs/readme-assets/session-pin.png">세션 연결 PIN 화면</a></sub>
    </td>
    <td width="350" valign="top">
      <p><strong>2. XR 발표 리허설</strong></p>
      <a href="docs/readme-assets/xr-presentation.jpg"><img src="docs/readme-assets/features/02-rehearsal.png" alt="가상 세미나실에서 AI 청중을 마주하는 XR 발표 화면" width="350" /></a>
      <p>Meta Quest용 가상 세미나실에서 슬라이드와 대본을 활용해 발표하며 발화와 수행 기록을 수집합니다.</p>
    </td>
  </tr>
  <tr>
    <td width="350" valign="top">
      <p><strong>3. 실시간 AI 청중 반응</strong></p>
      <a href="docs/readme-assets/audience-reaction.gif"><img src="docs/readme-assets/features/03-reaction.gif" alt="발표 수행에 따라 변하는 AI 청중의 반응" width="350" /></a>
      <p>발표 구간별 평가에 따라 청중의 E·V·C 상태를 갱신하고 시선, 표정, 고개 및 자세를 변화시킵니다.</p>
    </td>
    <td width="350" valign="top">
      <p><strong>4. AI 질의응답</strong></p>
      <a href="docs/readme-assets/xr-qa.jpg"><img src="docs/readme-assets/features/04-qa.png" alt="가상 청중과의 음성 질의응답" width="350" /></a>
      <p>발표 자료와 전사문을 바탕으로 생성한 질문에 음성으로 답하고, 답변에 대한 피드백을 받습니다.</p>
    </td>
  </tr>
  <tr>
    <td width="350" valign="top">
      <p><strong>5. 발표 결과 리포트</strong></p>
      <a href="docs/readme-assets/report-timeline.png"><img src="docs/readme-assets/features/05-report.png" alt="발표 타임라인과 구간별 피드백" width="350" /></a>
      <p>발표 점수, 구간별 청중 상태, 세부 평가, 질의응답 피드백과 개선 방향을 웹에서 확인합니다.</p>
      <sub><a href="docs/readme-assets/report-summary.png">결과 요약 화면</a></sub>
    </td>
    <td width="350" valign="top">
      <p><strong>6. 개인 훈련과 연습 이력 관리</strong></p>
      <a href="docs/readme-assets/dashboard.png"><img src="docs/readme-assets/features/06-dashboard.png" alt="최근 세션, 점수 변화와 추천 훈련 대시보드" width="350" /></a>
      <p>최근 발표 이력과 점수 변화를 확인하고 분석 결과에 따른 맞춤 훈련을 반복합니다.</p>
    </td>
  </tr>
</table>

## 핵심 기술

### E·V·C 기반 AI 청중 상태 모델

Re:hear는 발표 내용을 평가한 점수와 전달 방식에 대한 측정값을 이용해 AI 청중의 내부 상태를 계산합니다. 청중의 상태는 다음 세 축으로 표현하며, 각 값은 -1에서 1 사이의 범위를 가집니다.

| 상태 | 의미 | 평가에 사용하는 정보의 예 |
| --- | --- | --- |
| E (Engagement) | 참여도 및 몰입 | 핵심 메시지, 음성 전달, 청중 방향 시선 |
| V (Evaluative Valence) | 부정적·긍정적 평가 방향 | 근거의 적절성, 주장과 논리의 연결, 전달 방식 |
| C (Cognitive Clarity) | 인지적 명료성 | 발표 구조, 메시지, 표현 명료성, 슬라이드와 발화의 정렬 |

```mermaid
flowchart TD
    Audio["발화 음성"] --> STT["STT 음성 전사"]
    STT --> Content["내용 평가 M(t)<br/>구성·메시지<br/>근거·논리"]
    STT --> Delivery["전달 평가 D(t)<br/>음성·시선<br/>표현·슬라이드"]
    Metrics["수행 로그<br/>시선·슬라이드<br/>시간"] --> Delivery
    Content --> State["청중별<br/>E·V·C 갱신"]
    Delivery --> State
    Profile["관심도·전문성"] --> State
    State --> Behavior["행동 선택<br/>성향·반응 이력"]
    Behavior --> Command["Unity 반응 명령"]
    Command --> Audience["청중 애니메이션<br/>시선·표정<br/>고개·자세"]
    State --> Evidence["평가·반응 근거<br/>저장"]
    Behavior --> Evidence
```

1. STT가 발표 음성을 텍스트로 전사합니다. OpenAI 기반 평가 모듈은 내용과 표현, 슬라이드 정렬을 평가하고 서버는 음성·헤드셋 방향 지표를 결합합니다.
2. 상태 엔진은 내용 평가와 전달 평가를 E·V·C 상태 변화량으로 변환합니다. 관심도와 전문성에 따라 청중별 민감도를 적용합니다.
3. 행동 엔진과 반응 스케줄러는 상태와 반응 이력을 고려해 행동을 선택합니다. 서버가 반환한 명령을 Unity에서 캐릭터별 애니메이션으로 재생합니다.

구현 위치는 [발화 평가](backend/odi/EVC/evaluation.py), [상태 엔진](backend/odi/EVC/state_engine.py), [행동 엔진](backend/odi/EVC/behavior_engine.py), [반응 스케줄러](backend/odi/EVC/reaction_scheduler.py), [Unity 명령 생성](backend/odi/EVC/command_builder.py)입니다.

### 맥락 기반 질문 생성 및 분석 리포트

발표 자료, 구간별 전사문과 평가 결과를 질문 생성에 활용합니다. 답변 이후에는 이전 질문과 답변의 맥락을 고려하고 유사한 질문을 피하도록 검토합니다. 발표 및 Q&A 결과는 리포트 생성 모듈에서 집계하며, 사용자가 확인할 수 있는 평가 근거와 개선 행동을 구성합니다.

구현 위치는 [질문 생성](backend/odi/EVC/question_generation.py)과 [리포트 생성](backend/odi/EVC/report_v2/report_service.py)입니다.

## 시스템 아키텍처

2026년 12월 기준 웹과 백엔드, Unity XR 앱의 코드에 따른 논리 구조입니다.

```mermaid
flowchart TB
    Web["Web<br/>SvelteKit"]
    XR["XR<br/>Unity<br/>Meta Quest"]
    LegacyAuth["Sushisite<br/>Google OAuth"]

    subgraph Firebase["Firebase"]
        direction LR
        RTDB["Realtime DB<br/>PIN·설정<br/>파일 URL"]
        Storage["Cloud Storage<br/>PDF·슬라이드"]
    end

    subgraph Backend["Re:hear Backend · FastAPI"]
        direction TB
        API["계정·세션·파일<br/>코칭·EVC·Q&A<br/>Report v2"]
        Memory["인메모리<br/>EVC 상태"]
        API <--> Memory
    end

    subgraph Data["백엔드 데이터 저장소"]
        direction LR
        SQLite[("SQLite<br/>세션·평가<br/>리포트")]
        Files[("파일 저장소<br/>자료·영상")]
    end

    subgraph Providers["외부 AI 서비스"]
        direction LR
        Azure["Azure Speech<br/>STT·발음·TTS"]
        OpenAI["OpenAI API<br/>질문·평가<br/>리포트"]
        Typecast["Typecast<br/>질문 음성 합성"]
    end

    Web <-->|"세션·PIN·리포트"| Backend
    XR <-->|"발화·반응·Q&A"| Backend
    Web -.->|"Google 로그인"| LegacyAuth
    Web -->|"PIN 데이터·자료 게시"| Firebase
    XR -->|"PIN 데이터·자료 조회"| Firebase
    Backend <--> Data
    Backend <--> Providers
```

### 구성 요소와 데이터 흐름

- **웹·XR 연동**. FastAPI가 PIN을 발급하면 웹은 발표 자료를 Firebase Cloud Storage에 게시하고 `presentation_data/{pin}`에 설정과 파일 URL을 등록합니다. XR 앱은 PIN으로 자료를 불러온 후 EVC API에 발화와 수행 기록을 전송합니다.
- **백엔드·저장소**. 진행 중인 EVC 상태는 메모리에서 관리합니다. SQLite는 계정, 템플릿, 평가 근거, Q&A 원본 음성 및 리포트를 저장하고 파일 저장소는 발표 자료와 첨부 영상을 보관합니다. Report v2가 생성한 결과는 웹에서 완료된 세션 ID로 조회합니다.
- **AI 서비스**. Azure Speech가 일반 발표의 음성을 전사하고 OpenAI가 발표 평가, 질문 및 리포트를 생성합니다. 질문 음성 합성에는 Typecast를 사용하며, 사용할 수 없는 경우 Azure Speech로 대체합니다. 평가와 Report v2는 `OPENAI_EVC_MODEL`, 질문 생성은 `OPENAI_QUESTION_MODEL`을 사용합니다.

### 현재 검증 범위

XR 발표 환경은 세미나실을 지원하며 면접 XR 연습과 청중 페르소나별 질문·반응 정책은 준비 중입니다. 일반 발표 흐름은 로컬 Unity와 실제 AI 공급자를 연결해 검증했고, 운영 Firebase 및 최신 코드의 Quest 실기기 검증은 남아 있습니다.

Google OAuth는 기존 공용 인증 서비스와 연결합니다. Apple 로그인은 연동 설정 및 실서비스 검증이 남아 있습니다.

## 기술 스택

- **Frontend**<br />
  ![Svelte 5 / SvelteKit](docs/readme-assets/badges/svelte.svg) ![TypeScript](docs/readme-assets/badges/typescript.svg) ![Tailwind CSS](docs/readme-assets/badges/tailwind.svg) ![Vite](docs/readme-assets/badges/vite.svg)
- **Backend**<br />
  ![Python](docs/readme-assets/badges/python.svg) ![FastAPI](docs/readme-assets/badges/fastapi.svg)<br />
  Pydantic · Uvicorn
- **XR**<br />
  ![Unity 6.3 LTS](docs/readme-assets/badges/unity.svg) ![C#](docs/readme-assets/badges/csharp.svg) ![Meta Quest 3](docs/readme-assets/badges/meta.svg)<br />
  Universal Render Pipeline · OpenXR · Meta XR SDK
- **AI 및 음성**<br />
  ![OpenAI API](docs/readme-assets/badges/openai.svg) ![Azure Speech](docs/readme-assets/badges/azure.svg)<br />
  Typecast · Deepgram 연동 모듈
- **Data & Storage**<br />
  ![Firebase](docs/readme-assets/badges/firebase.svg) ![SQLite](docs/readme-assets/badges/sqlite.svg)<br />
  Firebase Realtime Database · Firebase Cloud Storage · 파일 저장소
- **3D 및 디자인**<br />
  ![Blender](docs/readme-assets/badges/blender.svg) ![Figma](docs/readme-assets/badges/figma.svg)
- **개발 및 검증**<br />
  ![GitHub](docs/readme-assets/badges/github.svg) ![Vitest](docs/readme-assets/badges/vitest.svg) ![Playwright](docs/readme-assets/badges/playwright.svg)<br />
  pytest · Unity Test Framework

<sub>기술 로고는 <a href="https://github.com/gilbarbara/logos">SVG Logos</a>의 자료를 사용했습니다.</sub>

## 사용자 테스트

2026년 8월 15일, 형성적 사용자 테스트를 진행했습니다. 9명의 참가자가 Re:hear의 발표 준비, XR 리허설, 결과 확인을 체험했고 과업 관찰, 5점 척도 설문과 인터뷰를 진행했습니다.

<p align="center">
  <a href="docs/readme-assets/user-test.png"><img src="docs/readme-assets/user-test.png" alt="Meta Quest를 착용하고 Re:hear 발표 훈련을 체험하는 사용자" width="430" /></a>
  <br /><sub>경진대회 개발 과정에서 진행한 사용자 테스트</sub>
</p>

| 평가 항목 | 평균 점수 (5점 만점) |
| --- | ---: |
| 웹 세션 설정 | 4.44 |
| XR 튜토리얼 | 4.78 |
| 결과 피드백 이해 | 4.78 |
| 재사용 의향 | 4.67 |
| 표정·몸짓의 자연스러움 | 4.33 |
| 발표 내용에 따른 청중 반응 인식 | 3.33 |
| 말하기 방식·행동에 따른 청중 반응 인식 | 3.67 |

청중 반응의 원인을 사용자가 더 명확하게 확인할 수 있도록 보완할 필요가 있었습니다. 사용자 의견을 반영해 XR 튜토리얼의 조작 안내를 개선하고, 청중 반응 시점과 발표 구간을 연결했습니다. 결과 리포트에는 평가 근거와 개선 행동, 다음 훈련 목표를 함께 제공하도록 개선했습니다.

*출처는 2026년 AI·가상융합(XR) 서비스 개발자 경진대회 개발결과보고서 5~6쪽입니다. 위 점수는 대회 제출 당시 서비스의 사용성 평가 결과입니다.*

## 프로젝트 이력 및 팀원

Re:hear는 팀 오디(Team Audi)가 개발해 2026년 AI·가상융합(XR) 서비스 개발자 경진대회에 출품한 프로젝트입니다.

| 팀원 | 담당 역할 |
| --- | --- |
| 윤보라 (팀장) | 프로젝트 총괄 및 기획, XR 발표 환경·AI 청중 3D 모델링과 애니메이션, 청중 반응 및 LLM 평가 로직 설계 |
| 강지혜 | 웹·XR 및 리포트 UX/UI 설계, 정보 구조, 디자인 시스템, 프로토타입, 사용자 테스트 |
| 김세은 | 웹·XR 및 리포트 UX/UI 설계, 정보 구조, 디자인 시스템, 프로토타입, 사용자 테스트 |
| 이해정 | Unity XR 앱 개발 총괄, 튜토리얼·발표·질의응답·피드백 흐름 및 웹·AI API 연동 |
| 김지후 | 웹 서비스 및 리포트 개발, 세션·PIN 기반 웹·XR 연동, 발표 데이터 처리 |
| 강수련 | STT·LLM 기반 AI 기능, 발표 분석·질문 생성·평가 로직 및 API 연동 |

*팀원별 역할은 경진대회 개발결과보고서 기준입니다.*

## 저장소 구조

`Rehear-integration`은 Re:hear의 웹 프런트엔드와 FastAPI 백엔드를 관리하는 비공개 저장소입니다. Unity 클라이언트는 별도 `Rehear-unity` 프로젝트에서 관리합니다. 운영 환경 파일, 데이터베이스와 서비스 자격 증명은 저장소 외부에서 관리합니다.

```text
Rehear-integration/
├── frontend/                 # SvelteKit 웹 애플리케이션
│   └── src/lib/odi/          # Re:hear 화면, 상태 및 Firebase 연동
├── backend/                  # FastAPI 백엔드
│   ├── auth/                 # 계정 인증
│   ├── odi/
│   │   ├── EVC/              # 발화 평가, 청중 반응, 질문 생성
│   │   │   └── report_v2/    # 분석 리포트 생성 및 정책
│   │   ├── db/               # 세션, 템플릿 및 리포트 데이터
│   │   ├── files/            # 발표 자료 및 파일 관리
│   │   └── coaching/         # 개인 맞춤 훈련
│   └── rehear_ai/            # AI 평가 공통 모듈
├── ops/                      # 운영 및 개발 지원 도구
└── docs/                     # 프로젝트 문서 및 README 이미지
```

개발 및 검증에 관한 세부 정보는 아래 문서에서 확인할 수 있습니다.

- [프런트엔드 개발·연동 문서](frontend/REHEAR-CANDIDATE.md)
- [백엔드 구성 및 검증 문서](backend/README.md)
- [검증 기록](VALIDATION.md)

## 배포

### 1. 저장소 클론 후 직접 실행·배포하기

#### 사전 요구 사항
- Python 3.12+
- Node.js 22+ (`npm`)
- 외부 API 키 (운영 시 `/secret-settings` 또는 환경변수로 설정): OpenAI, Azure Speech, Typecast, Firebase 프로젝트 설정

#### 백엔드 실행 (FastAPI)

```bash
git clone https://github.com/4githu/Rehear.git
cd Rehear/backend

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# 데이터·DB 경로 지정 (저장소 외부 경로 권장)
export REHEAR_DATA_ROOT="$PWD/.local-data"
export REHEAR_ODI_DB_PATH="$REHEAR_DATA_ROOT/db/odi.db"
mkdir -p "$REHEAR_DATA_ROOT/db" "$REHEAR_DATA_ROOT/storage/odi"

uvicorn main:app --host 127.0.0.1 --port 8181
```

#### 프런트엔드 빌드·실행 (SvelteKit Node 어댑터)

```bash
cd Rehear/frontend
npm ci

# Firebase 공개 설정 환경변수 주입 후 Node 서버 빌드
# (PUBLIC_FIREBASE_API_KEY, PUBLIC_FIREBASE_AUTH_DOMAIN, PUBLIC_FIREBASE_DATABASE_URL,
#  PUBLIC_FIREBASE_PROJECT_ID, PUBLIC_FIREBASE_STORAGE_BUCKET,
#  PUBLIC_FIREBASE_MESSAGING_SENDER_ID, PUBLIC_FIREBASE_APP_ID)
BUILD_TARGET=node npm run build

SUSHI_HOST=127.0.0.1 SUSHI_PORT=5181 SUSHI_ORIGIN=https://rehear.kr node build-node/index.js
```

> 운영진 API 키 설정(`/secret-settings`)을 활성화하려면 `python ops/operator_access.py --data-root <DATA_ROOT>`로 초기 운영 비밀번호를 1회 등록합니다. 상세 운영 절차는 [ops/README.md](ops/README.md)를 참고하세요.

### 2. 현재 운영 인프라 아키텍처

현재 Re:hear는 **Mac mini 홈서버 + Cloudflare Tunnel + Caddy Blue/Green 슬롯 + 스테이징 승인 게이트** 구조로 운영됩니다.

```mermaid
flowchart LR
    User["사용자 / Quest XR"] --> CF["Cloudflare Tunnel"]
    CF -->|"rehear.kr"| Caddy["Caddy Ingress :5180"]
    CF -->|"rehear.chobab.app"| Caddy

    Caddy -->|"운영 트래픽"| Prod["Active Slot (A 또는 B)<br/>SvelteKit + FastAPI"]
    Caddy -->|"/approve"| Gate["승인 게이트 :5189<br/>(상시 초경량)"]
    Caddy -->|"스테이징 대기 시"| Stage["Staging Slot (유휴 슬롯)<br/>격리 DB 스냅샷"]
    Caddy -->|"/auth, /api"| Auth["공통 인증 백엔드 :8000"]

    Prod --> ProdData["영구 데이터<br/>odi.db · storage · secrets"]
    Stage --> StageData["격리 스테이징 데이터<br/>DB 백업 복사 · APFS 클론"]
```

- **불변 릴리스 & 데이터 분리**: 각 커밋 SHA별 빌드 결과는 저장소 외부 런타임 디렉터리에 불변 릴리스로 저장되고, DB·미디어·API 키는 릴리스 외부 영구 경로에 유지됩니다.
- **스테이징 우선 배포 & 승인 승격**:
  1. `main`에 PR이 병합되고 GitHub Actions(`Isolated validation`)가 통과하면 `ops/deploy.py poll`이 새 릴리스를 빌드해 **유휴 슬롯**에 격리된 스테이징 데이터로 띄우고 `https://rehear.chobab.app/`에 연결합니다.
  2. 팀원이 `https://rehear.chobab.app/`에서 화면·API를 검증한 뒤, `https://rehear.chobab.app/approve`에서 운영 비밀번호로 승인하면 `rehear.kr`이 새 슬롯으로 무중단 전환됩니다.
  3. 본섭 전환이 끝나면 이전 슬롯과 스테이징 슬롯을 종료해 평상시에는 본섭 1개 슬롯 + 초경량 승인 게이트만 유지합니다.
- **향후 계획**: SQLite(`odi.db`) → PostgreSQL 이전 준비를 진행 중이며, 전환 완료 후 클라우드 환경 이전 여부를 최종 검토합니다.

