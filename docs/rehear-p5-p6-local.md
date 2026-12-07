# 전체 발표 코칭과 출처 확인

## P5 코칭 실험

EVC 세션이 끝날 때 기존 `POST /sessions/{session_id}/finish` 요청에 `"coaching_rubric": true`를 추가한다. 처음 완료한 응답과 `GET /sessions/{session_id}/report`에 `report.coaching`이 포함된다. 기존 리포트 내용을 그대로 유지하며 추가 코칭에 새 루브릭의 1~5점 평가, 근거 인용, 다음 연습 행동이 들어간다. 기본 요청은 기존 응답 형식을 사용한다.

서버는 루브릭에 발표 구조, 주장과 근거, 전달 방식, 질의응답을 넣는다. 마감 스냅샷의 전사와 답변 기록을 기존 근거 어댑터에 전달한다. 자료가 부족한 항목은 점수가 비어 있다. 인용문과 ID를 원문에 대조하고, 확보된 전사 구간의 서버 기록 시각을 붙인다. Q&A 녹음 시각이 없다면 시각은 비어 있다. 스트리밍 세션에 누락이 기록되면 발표 구조 점수를 보류한다. 전체 입력이 설정한 최대 길이를 넘으면 추가 코칭에 `input_too_large` 상태를 붙인다. 코칭 제공자가 실패하거나 인용이 유효하지 않으면 `unavailable` 상태와 함께 기본 리포트가 제공된다.

모델이 텍스트 인용 대상의 근거 ID만 반환하면 서버가 저장한 발언 또는 답변을 인용한다. 모델이 더 짧은 인용 구절을 보내면 서버가 원문에 포함되는지 확인한다. 기본 서술과 코칭은 같은 마감 자료에서 병렬로 생성된다. [추가 검증 결과](rehear-p1-p6-acceptance.md)

## P6 출처 확인 실험

발표 세션 토큰으로 `GET /sessions/{session_id}/report/fact-check`를 호출한다. 완성된 리포트의 전사에서 수치, 날짜, 인과 표현이 있는 구간을 최대 12개 반환한다. 표시 시각은 해당 발언이 들어간 녹음 구간 범위다. 확인할 문구가 공개 가능한지 검토한 후 같은 주소로 아래 POST 본문을 보낸다.

```json
{
  "evidence_id": "segment-1",
  "quote": "Apollo 11 landed on the Moon in 1969.",
  "public_claim_consent": true
}
```

검색 제공자에게 전달하는 발표 자료는 승인한 인용문 하나다. 프롬프트에 발표 제목, 세션 토큰, 나머지 전사, 점수, 오디오를 넣지 않는다. 검색이 조회한 공식 도메인의 HTTPS 주소와, 직접 읽은 웹페이지 본문에서 찾은 짧은 인용문을 결과에 포함한다. 공개 날짜를 HTML 메타데이터에서 얻을 수 있으면 기록한다. 출처가 둘로 나뉘면 상충으로 분류한다. 확인되는 문장이 없으면 근거 부족을, 제공자 장애 시에는 확인 불가를 반환한다. 출처 확인은 완성된 리포트를 읽으므로 코칭 완료와 전달 점수에 영향을 주지 않는다. [OpenAI Responses 웹 검색](https://developers.openai.com/api/docs/guides/tools-web-search)

로컬 실험용 Unity Feedback 화면에 코칭과 공개 발언 확인 제어를 연결했다. 검색 대상은 공식 도메인의 공개 HTML 문서다. 외부 출처 판정은 근거 문장의 의미를 모델이 해석한다. Unity에서 승인부터 출처 링크를 여는 전체 사용자 시험, 제품 보고서 화면 연동, 만료 세션 복원 및 사람 평가 자료 검증은 남아 있다. [Editor 재실행](rehear-p2-p6-local-results.md#unity-재실행)

## 오프라인 재실행

```sh
cd backend
python -m pytest -q odi/EVC/tests/test_whole_presentation_coaching.py odi/EVC/tests/test_fact_check.py
```

실제 HTTP 라우트로 테스트하며 제공자 응답과 공식 페이지는 합성 자료를 사용한다. 기존 응답 복원, 인용 검증, 수신 누락 시 구조 보류, 실제 HTTP 본문 인용 확인, 승인 없이 검색하지 않음, 장애 시 점수와 리포트가 유지됨을 검증한다.

## 실제 API 재실행

저장소 루트에서 백엔드 개발 의존성이 설치된 Python으로 실행한다. P5는 합성 WAV와 전사를, P6는 스크립트에 적힌 합성 주장 3개를 각 제공자에 전송한다. API 사용량이 발생한다.

```sh
PYTHONPATH=backend python experiments/p1-live/measure.py --coaching \
  --env-file ~/.secrets/rehear.env --fixtures experiments/p2-vad/dist/fixtures.zip \
  --question-model gpt-6-luna --output /tmp/rehear-p5-live.json
PYTHONPATH=backend python experiments/p5-p6/measure_facts.py \
  --env-file ~/.secrets/rehear.env --output /tmp/rehear-p6-live.json
```
