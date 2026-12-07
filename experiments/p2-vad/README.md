# Re:hear P2 발화 시작·쉼 감지 실험

## 기준선 결정

P2 로컬 기준선은 **Silero VAD v6.3 + 시작 64ms·쉼 256ms 유지 규칙**으로 잡는다. 잡음이 섞인 발화에서 Silero는 기준 이벤트 32개를 모두 잡았다. 고정 음량 규칙은 8개 WAV 모두에서 첫 64ms에 잡음을 발화로 감지한 뒤, 그 WAV의 기준 시작과 쉼을 전부 놓쳤다. 잡음을 섞지 않은 WAV에서는 음량 규칙이 더 빨랐다. 실제 발표 녹음에서 쉼 유지 시간과 오탐을 다시 검증한 다음 애니메이션 재생에 연결한다.

## 측정 결과

2026-12-03, macOS arm64, Python 3.13.15, NumPy 2.5.5, ONNX Runtime 1.32.0 CPU 실행. 평가 자료는 WAV 20개이며 정답 시작 32건과 쉼 32건을 포함한다. 지연은 정답에 대응한 이벤트의 오디오 샘플 시각 차이다. 지연 허용 창을 벗어난 감지는 오탐으로 계산하고 대응을 놓친 정답은 누락으로 계산했다. CPU 시간은 오디오 시각과 별도로 쟀다. [원시 측정 결과](results.json)

| 감지기 | 이벤트 | P50 | P95 | 누락 | 오탐 |
|---|---|---:|---:|---:|---:|
| 고정 RMS −56 dBFS | 시작 | 63.0ms | 136.0ms | 16/32 | 13 |
| 고정 RMS −56 dBFS | 쉼 | 248.8ms | 277.3ms | 16/32 | 2 |
| Silero 0.80 | 시작 | 114.0ms | 154.0ms | 0/32 | 5 |
| Silero 0.80 | 쉼 | 279.9ms | 311.9ms | 0/32 | 5 |

두 방식이 공통으로 감지한 각각 16개의 시작과 쉼만 비교하면, Silero의 시작 P50/P95는 114.0/154.0ms이고 쉼은 275.6/309.3ms였다. RMS의 값은 표와 같다. RMS는 나머지 절반을 놓쳤으므로 전체 지연 분포를 직접 비교할 때는 검출 범위가 다르다.

| 평가 조건 | 정답 이벤트 | RMS 누락 / 오탐 | Silero 누락 / 오탐 |
|---|---:|---:|---:|
| 깨끗한 발화 | 16 | 0 / 2 | 0 / 4 |
| 작은 목소리 | 16 | 0 / 2 | 0 / 2 |
| 팬 소음 + 발화 | 16 | 16 / 4 | 0 / 2 |
| 키보드 소음 + 발화 | 16 | 16 / 4 | 0 / 2 |
| 무음 15초 | 0 | 0 / 0 | 0 / 0 |
| 팬 소음 15초 | 0 | 0 / 1 | 0 / 0 |
| 키보드 소음 15초 | 0 | 0 / 1 | 0 / 0 |
| 음악 소음 15초 | 0 | 0 / 1 | 0 / 0 |

Silero 오탐 10건은 한 기준 발화 구간을 둘로 나눈 쉼·시작 5쌍이었다. 예를 들어 `evaluation-clean-0.wav`에서 1.824초에 쉼, 2.208초에 시작을 추가로 냈다. 이 자료는 문장 안의 짧은 쉼까지 별도로 표시하지 않았으므로, 제품에서 어느 구간을 반응 신호로 쓸지는 사람의 표식이 있는 녹음으로 검증해야 한다.

CPU 점수 계산은 모델 초기화와 WAV 읽기 이후 평가 프레임 7,272개를 방식별로 5회씩 교대로 실행했다. 32ms 프레임당 프로세스 CPU 시간 중앙값과 범위는 RMS 0.00044ms(0.00043–0.00047ms), Silero 0.0762ms(0.0759–0.0769ms)였다. RMS는 프레임의 제곱 평균을 계산하며, Silero는 프레임마다 순환 상태를 포함한 ONNX 추론을 실행한다. ZIP에서 자료를 다시 읽어 실행했을 때 감지 이벤트, 누락, 오탐과 지연 집계가 일치했다. 이 시간은 로컬 점수 산출에 해당하며 Quest 기기, 마이크 입력, 스케줄링, 첫 애니메이션 프레임은 별도 계측 대상이다.

## 데이터와 채점

- 16kHz 모노 PCM16 WAV 36개를 사용했다. macOS의 `Yuna` 음성 6구절을 임계값 선택에 썼고, `Flo (한국어(한국))` 음성 8구절을 평가에 썼다. 각 split 안에서 같은 구절을 네 가지 음량·잡음 조건에 반복 사용했다. 작은 목소리는 −37dBFS RMS, 팬과 섞인 발화 구간의 신호 대 잡음비는 약 +8dB다. 팬, 키보드, 음악 신호는 합성했다.
- 구절 양끝을 절대 진폭 −60dBFS로 잘라낸 후 믹스에 삽입했다. `manifest.json`은 삽입·종료 샘플, 파일 해시, 기준 이벤트와 문장을 담는다. 기준 쉼은 구절의 끝이며 삽입한 구절 사이 간격은 660–1,389ms다. 표본 수는 반복 혼합을 포함하고 실제 발표자 수나 독립적인 발표 수를 뜻하지 않는다.
- 두 검출기에 같은 32ms 프레임을 같은 순서로 입력했다. 연속 2프레임에 발화가 있으면 시작, 연속 8프레임에 발화가 없으면 쉼을 프레임 끝에서 발생시켰다. 마지막 32ms 미만의 조각은 제외했다. 고정 RMS 규칙은 프레임 RMS를 한 임계값과 비교한다. Silero는 이전 프레임의 문맥과 순환 상태를 유지한 채 프레임마다 음성 점수를 낸다. [Silero v6.3 스트리밍 구현](https://github.com/snakers4/silero-vad/blob/63d4a2a7bfce8cd9bb39ed8fa0afcb5236d73e01/src/silero_vad/utils_vad.py)
- 임계값은 calibration WAV 16개에서 시작·쉼을 합친 micro F1로 각각 선택했다. 동점이면 오탐 수가 적은 값, 그다음 더 높은 임계값을 택했다. 평가에서 같은 종류의 이벤트를 시작 −32~400ms, 쉼 −32~800ms 안에 1:1로 대응했다. 대응되지 않은 정답은 누락, 대응되지 않은 감지는 오탐이다. P95는 nearest-rank 방식으로 계산했다.
- 이번 비교 범위는 고정 임계값 RMS와 Silero다. 실제 방의 잔향, 호흡, 관객 음성, 발화 겹침, 자동 이득 제어, 움직이는 마이크에서는 결과가 달라질 수 있다.

## 재실행

저장소 루트에서 실행한다. Python 3.13과 `unzip`이 필요하며, 모델·의존성 설치 후에는 로컬에서 실행된다. 아래 ZIP에는 이번 실험의 정확한 WAV와 `manifest.json`이 들어 있다. ZIP은 로컬에 보관하며 Git의 `dist/` 제외 규칙을 따른다. 모델 다운로드 주소와 SHA-256은 `model_pin.json`에 고정했다.

```sh
work=$(mktemp -d /tmp/rehear-p2-vad.XXXXXX)
python3.13 -m venv "$work/venv"
"$work/venv/bin/python" -m pip install -r experiments/p2-vad/requirements.txt
unzip -q experiments/p2-vad/dist/fixtures.zip -d "$work/wavs"
model_url=$("$work/venv/bin/python" -c 'import json; print(json.load(open("experiments/p2-vad/model_pin.json"))["url"])')
curl -fL "$model_url" -o "$work/silero_vad.onnx"
"$work/venv/bin/python" experiments/p2-vad/compare.py "$work/wavs/manifest.json" \
  --model "$work/silero_vad.onnx" > "$work/results.json"
printf '%s\n' "$work/results.json"
```

정확한 WAV 묶음이 없으면 위의 `unzip` 대신 `"$work/venv/bin/python" experiments/p2-vad/make_wavs.py "$work/wavs"`로 생성한다. 생성에는 macOS와 해당 한국어 음성이 필요하다. 설치된 음성 버전에 따라 새로 만든 WAV에서 결과가 달라질 수 있다. OpenAI 키와 Unity는 어느 방식에도 필요하지 않다. 프로토타입은 `experiments/p2-vad/`에서 단독으로 실행된다.
