# Re:hear P1–P6 추가 검증

2026-12-04 KST · 백엔드 `34aef7d`의 로컬 변경 · Unity `54d2536`의 로컬 변경 · Unity Editor `6000.3.9f1`

| 단계 | 실행 결과 | 검증이 더 필요한 범위 |
| --- | --- | --- |
| P1·P2 | 같은 합성 WAV로 Editor에서 다섯 쌍을 실행했다. 기준선과 Silero의 발화 시작부터 재생 명령까지 P50/P95는 각각 7,226/7,773ms와 109/114ms였다. 카메라 프레임 안에서 청중 머리 움직임이 측정 기준에 도달하기까지는 7,600/9,354ms와 277/285ms였다. | 사람의 반응 체감과 실제 Quest에서의 지연·자원 사용량 |
| P3 | Unity에서 서버가 첫 오디오 확인 응답과 첫 확정 응답을 잃어버리는 상황을 재현했다. 두 번 재접속해 오디오 153,435샘플과 마지막 1,883샘플 조각을 보존했다. 질문 생략 후 리포트, 음성 합성 503 후 재시도 경로를 확인했다. 최종 통합 시험은 새 평가 분리 모드에서 마지막 조각을 보내고 리포트를 읽었다. | 실제 마이크와 장시간 네트워크 변동 |
| P4 | 기존 EVC 평가 주기에 기다리던 의미 후보를 기한 안에 따로 처리했다. 저장한 전사를 재생한 시험은 목표 4개 중 4개가 제때 서버 명령을 냈다. 실제 전사와 평가를 사용한 세션에서는 4개 중 3개가 제때 도착했다. 한 번 누락된 지연 결론은 조건을 유지한 재실행에서 775ms에 도착했다. Unity는 서버 명령을 전신 클립으로 재생하고 만료된 명령을 버렸다. | 새 발표에서 후보 판단의 일반화, 실제 화면의 의미 반응 지연, 서비스 과부하와 활성화 검증 |
| P5 | 서버가 저장된 발언과 답변에서 코칭 인용을 가져온다. 기본 리포트와 코칭을 함께 생성하고, 생성 또는 최종 저장 대기 중 취소된 요청을 재시도할 수 있게 했다. Editor에서 일부 자료가 빠진 리포트를 기다리고 복원하는 흐름을 확인했다. | 코칭의 실제 품질, 사람 채점과의 일치도 |
| P6 | Unity 실제 HTTP 클라이언트에서 승인 전 검색 0회와 승인 후 검색 1회를 확인했다. 유엔과 NASA의 실제 원문을 검증기에 주었을 때 상충을 반환했다. 자동 검색은 한쪽만 찾아 반박을 반환했다. 지지와 반박을 따로 검색한 시도에서도 지지 출처를 찾지 못해 두 번 검색하는 변경을 되돌렸다. | 검색의 반대 근거 발견률, 출처 링크와 인용에 대한 사람 확인 |

P1·P2의 두 경로는 같은 카메라와 음원을 사용했고 청중은 다른 곳을 보도록 시작 상태를 맞췄다. 머리 움직임 기준은 1도 또는 화면 크기의 0.2%다. 각 경로의 최대 프레임 간격은 35.7ms와 16.9ms였다. Android 빌드가 같은 머신에서 실행됐다. 영상은 같은 카메라의 별도 검증 실행에서 저장했다. 이 결과는 실제 API를 쓰는 발표 전체의 지연이나 Quest에서의 지연을 나타내지 않는다. [계측값](../experiments/p3-stream/unity/acceptance/results/editor-motion.json) · [P1 영상](../experiments/p3-stream/unity/acceptance/results/motion-recording-0.mp4) · [P2 영상](../experiments/p3-stream/unity/acceptance/results/motion-recording-1.mp4) · [실험 재실행](../experiments/p3-stream/unity/acceptance/README.md)

P4는 8초가량의 오디오 창을 받은 뒤 먼저 수신 완료를 알리고 전사 확정과 EVC 평가를 이어간다. 다음 창의 오디오는 이전 평가 동안에도 들어갈 수 있다. 이전 평가가 다음 창 길이보다 오래 걸리면 다음 확정 요청에서 대기한다. 새 경로는 실험 환경에서만 켠다. [재생 비교](../experiments/p4-slu/deadline-replay.json) · [실제 API 검증](../experiments/p4-slu/p4-integrated-staged.json) · [Editor 검증](../experiments/p4-slu/p3-p4-final-playmode.xml)

P5는 이전과 같은 합성 발표에서 추가 코칭을 5회 모두 생성했다. 이전 순차 실행은 5회 중 3회였다. 최종 실행의 리포트 응답 P50/P95는 11.14/19.83초였다. 최솟값은 8.69초였다. 외부 API를 별도로 실행한 5회 결과의 범위다. 인용 필드를 안내하는 문구만 바꾼 실험은 5회 중 4회였고, 병렬 실행만 적용한 실험은 3회였다. 최종 실행에서 문구 수정과 함께 서버가 근거 ID로 원문을 읽도록 바꿨다. [최종 실측](../experiments/p5-p6/p5-server-citations.json) · [중간 비교](../experiments/p5-p6/p5-parallel.json) · [Editor 리포트 복원](../experiments/p5-p6/p56-editor-playmode.json)

P6의 원문 지정 실험은 실제 웹페이지를 읽어 인용과 서로 다른 수치를 확인했다. 자동 검색은 두 측면을 따로 물어본 실험에서도 반박 출처만 가져왔다. 출처가 한쪽뿐인 경우의 판정은 확보한 근거의 범위 안에서 해석해야 한다. [원문 검증](../experiments/p5-p6/p6-source-conflict-curated.json) · [두 방향 검색 실험](../experiments/p5-p6/p6-source-conflict-dual-search-trial.json)

## Android 개발용 APK

Unity의 ARM64 IL2CPP 개발용 APK 빌드가 성공했다. APK 서명, ONNX Runtime, VAD 브리지, 고정 Silero 모델과 시선 재생 설정을 APK 안에서 확인했다. 백엔드와 연동한 실제 Quest 실행은 남아 있다. [APK 검증 기록](../experiments/p2-vad/unity/android/arm64-apk.json) · [로컬 설치 파일](../experiments/p2-vad/dist/Rehear-ARM64-acceptance.apk)

## 최종 자동 검증

백엔드 EVC, 서버 시작과 로컬 라우팅, P4 재생 테스트는 348개 통과와 12개 건너뜀이다. Unity Editor에서 P3·P4 통합 PlayMode 2개, P5·P6 HTTP PlayMode 1개를 통과했다. 사용자용 실행 명령의 고정 음원 모드도 발표, 두 질문과 피드백 화면까지 통과했다. [통합 PlayMode](../experiments/p4-slu/p3-p4-final-playmode.xml) · [리포트 PlayMode](../experiments/p5-p6/p56-editor-playmode.json)

## AI와 Unity 코드 대조

- Unity의 `Assets/02_Scripts/AI` 아래 구형 통합·녹음·응답 모델은 사용 중인 `Evc` 경로와 중복됐다. 빌드 씬과 프리팹에서 참조를 확인해 꺼져 있던 씬 객체와 그 코드, 설정, Editor 연결을 함께 제거했다. 현재 발표 씬과 전사·리포트 테스트는 이 제거가 적용된 프로젝트 복사본에서 통과했다. [Unity 제거 패치](../experiments/p2-p6/unity-legacy-cleanup.patch)
- 서버의 표정·시선 명령과 Unity의 전신 동작 카탈로그가 달라 재생이 빠졌다. 원래 레이어를 지원하는 배우는 해당 레이어를 사용한다. 전신 클립만 지원하는 배우는 같은 동작을 한 번 재생한다. Unity는 수신 시점과 예약 재생 시점에 모두 기한을 검사한다. [재생과 만료 패치](../experiments/p2-p6/unity-avatar-playback.patch)
- P3는 슬라이드를 바꾸기 전에 이전 오디오 창을 그 슬라이드 번호로 확정한다. 백엔드의 기존 연구·코칭 근거 변환에서는 슬라이드와 답변을 한 번씩만 직렬화한다. 현재 호출하는 Qwen 연구 엔진, PC 녹화 공급자, 보고서 호환 경로는 유지된다. [오디오 설치 코드](../experiments/p3-stream/unity/install.py) · [근거 변환](../backend/odi/EVC/assessment_adapter.py)
- EVC 스케줄러는 상태가 바뀔 수 있는 조회에서만 복구용 복사를 만든다. 같은 가상 조회 480회에서 복사가 570회에서 279회로 줄었고, 모든 5쌍에서 같은 동작 명령 48개가 나왔다. 프로세스 CPU 중앙값은 668ms에서 332ms로 줄었다. 측정 범위는 이전 662~754ms, 변경 뒤 330~370ms였다. [스케줄러 CPU 검증](../experiments/p4-slu/scheduler-cpu.json)

[직접 테스트 목록](rehear-p1-p6-manual-checklist.md) · [결정 기록](../.audit/rehear-acceptance.tsv)
