# Re:hear 발표 연습 개선 계획

발표의 마지막 발언까지 질문에 반영하고, 레포트에서 피드백의 근거가 된 발언과 답변을 확인할 수 있게 한다.

## 작업 시작과 병합 순서

1. `codex/rehear-integration`에서 아래 API 계약과 공용 테스트 시나리오를 읽는다. 계약 변경은 이 브랜치에 먼저 반영한다.
2. 아래 네 브랜치에서 병렬로 작업한다. 브랜치별 PR 대상은 `codex/rehear-integration`이다. 파일 경계가 겹치면 통합 담당자에게 필요한 변경을 전달한다.
3. 네 브랜치를 합친 후 같은 발표를 Unity Editor와 웹에서 재현한다. 통합 브랜치의 검증된 커밋을 AWS 검증 환경에 배포한 뒤 `main` PR을 연다.

| 브랜치 | 담당 범위 | 완료 확인 |
| --- | --- | --- |
| `codex/rehear-reactions` | `pipeline.py`, `reaction_scheduler.py`, `playback_policy.py`와 재생 테스트 | 지연 및 중복 응답을 재현한다. 만료된 동작은 재생되지 않고 마지막 발언은 전사에 남는다. Unity 재생 변경이 필요하면 Unity PR을 연결한다. |
| `codex/rehear-qa` | `question_*.py`, `answer_service.py`, `qa_persistence.py`, 질문 TTS | 마지막 구간을 근거로 질문한다. Typecast WAV를 Unity에서 듣고 대체 음성 경로를 확인한다. 같은 답변 요청의 재시도가 저장 건수와 순서를 바꾸지 않는다. |
| `codex/rehear-report` | `report_v2/`의 집계, 서술, 근거 조회 | 저장된 Q&A와 발언이 피드백에 연결된다. 누락된 측정값은 미측정으로 표시한다. 근거 조회나 AI 서술 실패 시 집계 결과를 열 수 있다. |
| `codex/rehear-web` | 발표 설정, `waitvr`, 레포트 화면 및 관련 Svelte 컴포넌트 | 대기, 생성, 성공, 실패 화면에서 다음 행동을 확인한다. 데스크톱과 모바일에서 개선 항목과 근거를 열 수 있다. |

각 터미널을 해당 worktree에서 열고 `codex`를 실행한다. 첫 메시지에 다음 내용을 넣는다.

> `docs/rehear-work-plan.md`를 읽고 현재 브랜치의 작업을 진행해. 공용 계약 변경은 요구하는 필드와 영향을 통합 담당자에게 전달해. 완료하면 실행한 검증과 커밋 SHA를 알려줘.

## 공용 API 계약과 검증 시나리오

- 현재 FastAPI 계약을 시작점으로 사용한다. EVC의 `/smart-start`, `/update`, `/reactions`, `/sessions/{session_id}/questions/generate`, `/questions/{index}/speech`, `/questions/{index}/answer`, `/finish`, `/report`를 검증한다. 세션별 요청에는 기존 `X-EVC-Session-Token`을 사용한다.
- 발표 구간은 `step`, `client_time_s`, `slide_index`, 확정 `text`로 연결한다. `GeneratedQuestion.source_steps`는 해당 질문이 참조한 발표 구간 목록이다. 레포트의 서술은 같은 세션의 `evidence_id`를 사용한다.
- 웹 대기 화면은 기존 pre-session의 `report_status`를 사용한다. 기본, `queued`, `generating`, `ready`, `failed` 각각을 재현한다. Unity 질문 음성 응답은 기존 `audio/wav`를 유지한다.
- 발표는 두 슬라이드로 진행한다. 두 번째 슬라이드에서 새 주장을 한 직후 종료한다. 질문 하나의 `source_steps`에 마지막 발언이 있어야 한다. 근거가 빠진 답변을 한 뒤 꼬리 질문을 확인한다. 웹 레포트에서 마지막 발언과 답변을 근거로 열어 본다. 중복 요청, TTS 실패, 레포트 재시도도 확인한다.
- 변경 전후에 같은 오디오와 네트워크 조건으로 반응 지연, 질문 음성 재생까지의 시간, 레포트 완료 시간을 기록한다. Unity와 웹·백엔드의 커밋 SHA를 함께 남긴다.

## Windows에서 서버 실행

Python 3.12와 Node.js를 설치한다. 해당 worktree 루트에서 아래 명령을 한 번 실행한다.

```powershell
python -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci
```

통합 worktree의 PowerShell 탭 두 개에서 아래 명령을 각각 실행한다. 브라우저에서 `http://localhost:5173`을 연다. API 상태는 `http://127.0.0.1:8093/_ops/health`에서 확인한다.

```powershell
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ops/local-dev.ps1 api
powershell.exe -NoProfile -ExecutionPolicy Bypass -File ops/local-dev.ps1 web
```

- DB와 미디어는 `%LOCALAPPDATA%\RehearDev\<worktree 이름>`에 저장한다. 백엔드 전용 설정이 필요하면 이 폴더에 `backend.env`를 만들고 사용 가능한 개발용 제공자 설정을 넣는다. `web` 명령은 `frontend/.env`가 없으면 빈 Firebase 설정을 만들고, 실제 Firebase 공개 개발 설정은 `frontend/.env.local`에서 읽는다. `backend/tests/test_ingress_contract.py`는 프론트 환경 파일을 만들기 전의 깨끗한 worktree에서 실행한다.
- 웹 worktree를 따로 볼 때 `ops/local-dev.ps1 web -WebPort 5181`로 실행한다. 기본값으로 통합 API를 사용한다. 작업용 API를 추가로 띄울 때 `-ApiPort 8094`를 지정하고 같은 작업을 보는 웹과 Unity의 API 주소도 변경한다.
- API 재시작은 발표를 끝낸 뒤 한다. 진행 중인 EVC 세션은 서버 메모리에 있다.

## Unity Editor에서 확인

Unity 저장소는 웹·백엔드와 나란히 둔다. `ProjectSettings/ProjectVersion.txt`의 버전으로 열고 Game 탭에서 실행한다. `feature/lhj-dynamic-audience`의 **Rehear → PC Recording → Use Local AI Server** 메뉴는 `http://127.0.0.1:8093`을 사용하고 시작 요청에서 PIN을 제거한다. 이 모드는 Editor에서 청중과 Q&A를 확인할 때 사용한다. 기존 macOS 실험 기록은 `origin/codex/ai-pipeline`의 `docs/rehear-p1-unity-desktop.md`에서 읽을 수 있다.

브라우저에서 발급한 PIN으로 웹 레포트까지 검증하려면 테스트 사용자와 템플릿을 준비한다. Unity의 PIN 조회, 음성, EVC 요청을 같은 로컬 환경으로 보내고 시작 요청에 PIN을 유지하는 Editor 전용 설정을 Unity에서 검증한다. 운영 서버에서 발급한 PIN은 로컬 통합 검증에 사용하지 않는다.
