# Re:hear 인수인계 · jihoo

담당은 서버 배포 및 백엔드 개발이다. Mac mini와 Cloudflare 테스트 환경에서 아래 작업을 마무리하고 hyejung에게 연동 가능한 서버를 전달한다.

## 인수 대상

| 저장소 | 브랜치 | 제품 코드 기준 커밋 |
| --- | --- | --- |
| Rehear-integration | `codex/rehear-integration` | 이 문서를 포함한 최신 main 통합 머지 커밋 |
| Rehear-unity | `dev/bora` | `01f9451a` |

반응형 변경을 통합한 제품 코드에서 웹 검증을 완료했다. 실제 배포 대상이 확정되면 해당 SHA를 다시 기록한다.

원격 main `5f262a5`의 영어 번역 및 Meta Quest 다운로드까지 통합했다. 기존 검증과 신규 검증의 결과는 [VALIDATION.md](VALIDATION.md)에 기록했다.

## 로컬에서 확인한 결과

- 기존 통합 제품의 백엔드 회귀 612개 통과. 최종 반응형 통합 제품 코드 `24dc121`에 해당하는 검증에서 백엔드 집중 회귀 176개, 웹 단위 189개, 기존 웹 E2E 15개 및 반응형 E2E 40개가 통과했다. Svelte 검사 오류·경고 0개, Node 빌드 성공. Mac 전용 배포 시험 및 Windows 심볼릭 링크 시험은 분리했다.
- 제공된 발표 WAV 6개로 Azure 전사, OpenAI 질문·보고서, Typecast 질문 음성을 호출했다. 보고서 6/6 완료, 답변 17/17 평가·저장을 확인했다.
- 실제 로컬 Firebase에서 4~10명, 3페이지 PDF, 웹 PIN 게시 및 부분 게시 실패·재발급·새로고침 복구를 검증했다. 실제 Unity 네이티브 Firebase 및 Quest 검증은 남아 있다.
- 공급자 대역을 사용한 격리 서버에서 보고서 생성 중 프로세스를 종료했다. 재시작 및 중복 요청 시 보고서 1개, 답변 WAV 1개, 100 XP 보존을 확인했다.

[최종 검증 요약](VALIDATION.md)

## 1. Mac mini와 Cloudflare 배포

- [ ] 통합 리비전을 확정하고 Node 프런트 빌드, Python 의존성 설치 및 백엔드 기동을 확인한다. `/_rehear/deployment`의 SHA를 대조한다.
- [ ] 기존 DB·미디어 백업, 새 DB 스키마 마이그레이션, 인증 연결 및 롤백을 검증한다. 기존 [운영 절차](ops/README.md)를 사용한다.
- [ ] Mac에서 `backend/tests/test_home_deploy.py`, `backend/tests/test_external_storage.py`, `backend/odi/EVC/tests/test_operator_secrets.py`, `backend/tests/test_operator_access.py`, `backend/tests/test_ingress_contract.py`를 실행한다. 로컬 Windows에서 심볼릭 링크 생성은 `WinError 1314`로 실패했고 POSIX 권한 검증은 남았다.
- [ ] Cloudflare 테스트 도메인에서 로그인, PIN 발급·조회, Q&A, 보고서 생성 및 원본 WAV 재생을 확인한다. 타 계정의 자료와 음성 접근이 거절되는지 검사한다.
- [ ] 실제 데스크톱·모바일 브라우저에서 홈, 세션 설정, PIN, 연습, 보고서 및 Q&A 화면을 확인한다. 방문자 환경의 INP 측정값과 뷰포트를 기록한다.
- [ ] 보호된 운영 경로의 접근 범위와 공개 도메인에서의 인증 경계를 검사한다.

## 2. 운영 API 설정

- [ ] `/secret-settings`의 기존 운영 계정과 별도 운영 비밀번호를 확인한다. 활성 런타임의 `data/operator-secrets/access.json`이 없다면 `python ops/operator_access.py --data-root <runtime>/data`로 초기화한다.
- [ ] Azure Speech 키·지역, OpenAI 키, Typecast 키 및 필요한 TypeSafe 키를 등록한다. Azure fast 모드를 사용한다면 HTTPS Speech resource endpoint도 지정한다. 신규 STT는 Azure Speech를 사용한다.
- [ ] Typecast 남성·여성 그룹과 필요한 청중별 개별 음성 ID를 저장한다. 실제 질문 합성 응답의 `X-Rehear-Speech-Provider=typecast` 및 올바른 화자 음성을 확인한다.
- [ ] 운영 인증이 없는 계정의 비밀 설정 접근 차단, `operator-secrets` 디렉터리 0700, `access.json` 및 `providers.json` 0600 권한과 프로세스 재시작 이후 설정 보존을 확인한다.

비밀값은 운영 런타임에 보관한다. Git과 공개 검증 자료에는 키 값을 넣지 않는다.

[운영 API 설정 절차](ops/README.md#운영-api-설정)

## 3. 장애 복구와 보고서 일관성

- [ ] 공급자 타임아웃 및 보고서 생성 도중 서버 프로세스 재시작을 재현한다. 실제 작업 임대 기한과 `/waitvr`의 상태 및 재시도 표시를 확인한다.
- [ ] 동일 요청 ID로 재전송했을 때 답변 WAV, 보고서, 100 XP가 각각 한 번만 저장·적립되는지 확인한다. 실행 중인 PIN이 만료 정리에서 보존되는지 검증한다.
- [ ] hyejung과 앱 종료·재연결 시 동일 PIN 및 EVC 세션 토큰이 유지되는지 확인한다. 복구 실패 시 정확한 안내와 다음 행동을 표시하는지 확인한다.
- [ ] Q&A 원본 음성에 대한 소유자 권한과 보고서 삭제 시 음성 삭제를 테스트 계정으로 검증한다.

관련 구현은 [세션 DB](backend/odi/db/odidb.py), [세션 API](backend/odi/db/router.py), [파일 처리](backend/odi/files/service.py), [코칭 API](backend/odi/coaching/router.py), [보고서 서비스](backend/odi/EVC/report_v2/report_service.py)다. 기존 검증 PC에서 로컬 재현 스크립트 `verification/web-unity-integration/WU8/firebase-local/verify_report_restart.py`를 전달받을 수 있다.

## 4. 제공받을 자료가 필요한 기능

- [ ] Apple Developer의 Services ID, Team ID, Key ID, 서명 키, HTTPS 콜백을 확보하면 실제 신규 로그인, 기존 계정 연결, 릴레이 메일 및 계정 삭제 시 토큰 철회를 검증한다.
- [ ] 승인된 이용약관·개인정보 처리방침 원문, 버전 및 시행일을 받으면 전문 표시와 서버의 버전별 동의 기록을 연결한다. Q&A 원본 음성 보존 정책도 승인 문구에 반영한다.

Apple의 설정 변수는 `APPLE_CLIENT_ID`, `APPLE_TEAM_ID`, `APPLE_KEY_ID`, `APPLE_PRIVATE_KEY`, `APPLE_REDIRECT_URI`이며 콜백 경로는 `/auth/apple/callback`이다. 약관은 지원 언어별 승인 원문 및 버전, 시행일, 필수·선택 구분, 개정 재동의 및 기존 가입자 적용 정책을 확정한다. Re:hear AI 대화의 목적, 보고서 컨텍스트, 비용, 기록 저장·삭제 정책은 제품 기획 보류 상태다.

## 5. hyejung과 공동 검증

테스트 배포가 준비되면 서버 도메인과 배포 SHA를 hyejung에게 전달한다. 운영 Firebase와 Quest를 포함한 전체 제품 흐름을 동일 환경에서 확인한다.

| 테스트 WAV | 청중 | 질문 수 |
| --- | ---: | ---: |
| A00 | 4 | 1 |
| A01 | 5 | 2 |
| A02 | 6 | 3 |
| A03 | 7 | 4 |
| A04 | 8 | 5 |
| A05 | 10 | 2 |

- [ ] 여섯 사례에서 웹 로그인·PIN 발급부터 Quest 발표·Q&A, 보고서 생성까지 실행한다. 제공된 원본 WAV와 승인된 합성 답변을 사용한다.
- [ ] 서버에서 질문 수·평가 상태, 사용자별 음성 조회, 보고서 중복 여부, XP 적립을 확인한다. 보고서 5개 탭과 공급자 호출 시간·사용량 및 오류를 기록한다. hyejung의 기기 영상과 같은 세션을 대조한다.
- [ ] 이 인수인계의 체크리스트에 완료 상태, 리비전, 증거를 기록한다. 기존 검증 PC에 보관된 `docs/rehear-web-unity-integration-plan.md` 및 `docs/rehear-remaining-issues-checklist.md`와도 대조한다.

## 참고 자료

- [운영 절차](ops/README.md)
- [최종 검증 요약](VALIDATION.md)
- Unity 저장소 루트 `HANDOFF-HYEJUNG.md`

상세 통합·운영 설정·반응형 검증 기록은 기존 검증 PC의 `verification/web-unity-integration/WU8/result.md`, `verification/secret-settings/s5-validation.md`, `verification/responsive/report.md`에 보관되어 있다. 개발 계획, 캡처, 로그, 재현 자료와 테스트 데이터는 해당 PC에서 공유받는다.
