# Unity Editor P1–P3 재현

Unity 6000.3.9f1 macOS ARM64, Unity 기준 리비전 `54d253677e68`, 서버 기준 리비전 `34aef7d55737`의 로컬 스냅샷을 사용했다. Unity 복사본에는 P2와 P3 실험을 먼저 설치했다. 이 검증기는 오디오 캡처 입구와 계측 로그를 임시 복사본에만 추가한다. macOS ARM64의 OVRLipSync 부재는 예상 로그로 처리하며, 배치 모드에서는 장면 종료 중 생성되던 블러 텍스처 정리 오브젝트를 건너뛴다.

## P1·P2 첫 반응

- 한 번의 실행에서 동일한 합성 한국어 음원을 로컬 VAD 끔과 켬으로 각각 5회 교대 재생한다. 동일한 방과 서버 시드를 사용하고, 청중이 미리 발표자를 바라보는 상태에서 생기는 무동작을 피하기 위해 양쪽 청중의 시선을 시작 전에 돌려둔다. AudioClip에 공급한 오디오는 Unity의 RMS 분할, 서버 송수신, 청중 스케줄러 및 VAD 재생기를 거친다.
- 첫 발화는 WAV의 10,256번째 샘플이다. 최초로 수락된 청중 명령을 기록하고 직전 프레임을 기준으로 화면 범위에 들어온 머리의 회전이 1° 또는 화면상 이동이 가로·세로 정규화 좌표 0.002에 도달한 프레임을 기록한다. 해당 지표는 사람이 움직임을 알아차린 시각과 별개다. 녹화는 별도로 실행했다. [P1 녹화](results/motion-recording-0.mp4) · [P2 녹화](results/motion-recording-1.mp4)
- P1은 캡처·전송·서버 업데이트·명령 수신·실행 시각부터 머리 동작까지 연결한다. 요청 ID, 동기화 그룹 ID, 청중 ID는 [Editor 계측 결과](results/editor-motion.json)에 있다. 프레임 간격과 입력 WAV 해시도 기록한다. 공급자 전사·평가 응답은 고정한 로컬 모사치다.
- 같은 WAV 20개의 고정 RMS·Silero 검출을 별도로 재실행했다. 두 구현 모두 기존 결과와 감지 이벤트가 전부 일치했다. 평가 발화·쉼 64건 중 RMS는 32건을 놓치고 오탐 15건, Silero는 누락 0건과 오탐 10건을 보였다. 작은 목소리, 무음, 팬, 키보드, 음악 각 조건의 결과는 [잡음 비교 재실행](results/noise-replay.json)에 있다.

| 처음 도달한 시점 | P1 P50 / P95 | P2 P50 / P95 |
|---|---:|---:|
| 명령 실행 | 7,226 / 7,773ms | 109 / 114ms |
| 카메라 범위 안 머리 움직임 | 7,600 / 9,354ms | 277 / 285ms |

각 설정에서 5회 측정했다. 가장 긴 프레임 간격은 P1 35.7ms, P2 16.9ms였다. 같은 컴퓨터에서 Android 빌드가 실행 중이었다. 이 합성 시험의 결과는 Quest 첫 시선 목표, 일반 발표의 자연스러움 또는 사람의 인지 지연을 대신할 수 없다.

## P3 마지막 조각과 재전송

- 두 경우 모두 실제 Unity WebSocket 송신기가 첫 오디오 ACK와 첫 커밋 응답을 받기 전에 연결을 끊었다. 서버는 이미 그 요청을 처리한 상태였다. Unity는 열린 세션에 두 번 다시 연결해 오디오 0번과 커밋 11번을 각각 한 차례 재전송했다. 전체 153,435개 샘플과 마지막 1,883개 샘플의 PCM 일치, 누락 0건과 최종 전사 단계 4를 확인했다.
- Q&A 0개에서는 질문 경로를 호출하지 않고 실제 종료 버튼에서 Feedback까지 갔다. Q&A 1개에서는 질문이 생성된 뒤 합성 음성 서버가 HTTP 503을 두 번 반환했다. 화면은 재시도 버튼을 다시 활성화했다. [송신기 검증 결과](results/editor-transport.json)
- 별도 실행에서 실제 마이크를 사용하는 발표 시작 버튼을 눌렀다. macOS가 Unity에 마이크를 허용하지 않아 오디오 송신 세션이 열리지 않았다. [마이크 실행 기록](results/editor-native-mic.json)

## 재실행

P2와 P3 소스, 네이티브 라이브러리 및 Silero 모델이 설치된 `/tmp` 아래의 별도 Unity 복사본이 필요하다. Python 환경에는 Re:hear 백엔드 의존성이 있어야 하며 키는 필요 없다. P2 비교의 `dist/fixtures.zip`은 [P2 데이터 준비 방법](../../../p2-vad/README.md)에 따라 로컬에 둔다. 결과는 새 디렉터리에 저장한다.

```sh
runner=experiments/p3-stream/unity/acceptance
REHEAR_P1_PYTHON=/tmp/rehear-p1-backend/venv/bin/python \
  REHEAR_ACCEPTANCE_FILTER=RehearAcceptanceTests.CompareFirstAudienceMotionOnIdenticalPacedPcm \
  "$runner/run.sh" /tmp/rehear-editor-copy /tmp/rehear-motion
python3 "$runner/verify.py" /tmp/rehear-motion --motion-pairs 5

REHEAR_P1_PYTHON=/tmp/rehear-p1-backend/venv/bin/python \
  REHEAR_ACCEPTANCE_PAIRS=1 REHEAR_ACCEPTANCE_RECORD=1 \
  "$runner/run.sh" /tmp/rehear-editor-copy /tmp/rehear-transport
python3 "$runner/verify.py" /tmp/rehear-transport --faults
python3 "$runner/render_video.py" /tmp/rehear-transport 0
python3 "$runner/render_video.py" /tmp/rehear-transport 1
```

실제 마이크가 허용된 Editor에서는 별도 디렉터리에 `REHEAR_ACCEPTANCE_NATIVE=1`, `REHEAR_ACCEPTANCE_FILTER=RehearAcceptanceTests.NativeMicrophoneEndSealsTheLastCapturedSamples`로 실행한다. 로컬 Wav를 스피커로 재생하며 입력 PCM은 파일로 저장하지 않는다.
