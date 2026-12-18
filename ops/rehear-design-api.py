"""Launch the real Re:hear API against disposable design review data."""

import argparse
import base64
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import secrets
from shutil import copyfile
import sys
from tempfile import gettempdir
from uuid import NAMESPACE_URL, uuid5
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError


BACKEND = Path(__file__).resolve().parents[1] / "backend"
REVIEW_DATA = BACKEND.parent / "frontend" / ".svelte-kit" / "rehear-design-review"
EMAIL = "review@rehear.test"
NEW_EMAIL = "review-new@rehear.test"
TITLE = "도서관 야간 운영 개선 제안"
PRESENTATION = "review-presentation"
INTERVIEW = "review-interview"
DEMO = "template_demo_algorithm_choice"
REPORT = "review-report"
PREVIOUS_REPORT = "review-report-previous"
FINAL_WORDS = "시험 기간에는 야간 좌석 예약제부터 도입해 빈 좌석을 줄이는 것이 가장 현실적입니다."
QUESTION = "야간 좌석 예약제를 먼저 도입하면 어떤 데이터를 보고 효과를 판단할 수 있나요?"
ANSWER = "예약 후 실제 이용률과 자정 이후 좌석 점유율을 이전 시험 기간과 비교하겠습니다."


def fixture_uuid(name):
    return str(uuid5(NAMESPACE_URL, f"rehear.test/design-review/{name}"))


def json_text(value):
    return json.dumps(value, ensure_ascii=False)


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json_text(value), encoding="utf-8")
    temporary.replace(path)


def initialize_runtime(data_dir):
    root = Path(gettempdir()).resolve()
    data_dir = data_dir.resolve()
    if data_dir != REVIEW_DATA and root not in data_dir.parents:
        raise ValueError("Use the worktree's review data directory or a system temporary directory.")
    data_dir.mkdir(parents=True, exist_ok=True)
    marker = data_dir / "rehear-design-review"
    if not marker.is_file():
        if any(data_dir.iterdir()):
            raise ValueError("Choose an empty temporary directory for design review data.")
        marker.touch()
    for name in ("auth.db", "odi.db", "credentials.json", "operator-secrets", "storage", "jwt-key"):
        if (data_dir / name).is_symlink():
            raise ValueError(f"Review data entry cannot point outside the preview: {name}")
    credentials_file = data_dir / "credentials.json"
    if not credentials_file.exists():
        save_json(credentials_file, {"email": EMAIL, "new_email": NEW_EMAIL,
                                     "password": secrets.token_urlsafe(15), "mail_code": "123456",
                                     "operator_password": secrets.token_urlsafe(15)})
    signing_key = data_dir / "jwt-key"
    if not signing_key.exists():
        signing_key.write_text(secrets.token_urlsafe(48), encoding="ascii")
    os.environ.update(REHEAR_DATA_ROOT=str(data_dir), REHEAR_ODI_DB_PATH=str(data_dir / "odi.db"),
                      JWT_SECRET_KEY=signing_key.read_text(encoding="ascii"), ALGORITHM="HS256",
                      EVC_UPLOAD_DIR=str(data_dir / "evc_uploads"), EVC_DEBUG_LOG_DIR=str(data_dir / "evc_logs"),
                      EVC_DEBUG_LOG="0", Pepper="")
    for key in ("OPENAI_API_KEY", "DEEPGRAM_API_KEY", "AZURE_SPEECH_KEY", "AZURE_SPEECH_REGION",
                "TYPESAFE_API_KEY", "TYPECAST_API_KEY", "GOOGLEPASSWORD", "MAIN_MAIL"):
        os.environ.pop(key, None)
    sys.path.insert(0, str(BACKEND))
    return data_dir, json.loads(credentials_file.read_text(encoding="utf-8"))


def seed_auth(data_dir, credentials):
    from auth import email_verified, sushihash, userdb

    userdb.DB_PATH = data_dir / "auth.db"
    code = credentials["mail_code"]
    email_verified.send_verification_email = lambda _email, _name: int(code)
    email_verified.send_account_verification_email = lambda _email, _name, _code: None
    with userdb.get_connection() as db:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT NOT NULL,
                name TEXT NOT NULL, created_at INTEGER NOT NULL, email_verified INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS imsi_users (
                id INTEGER PRIMARY KEY, email TEXT NOT NULL UNIQUE, password_hash TEXT,
                name TEXT, created_at INTEGER NOT NULL, email_code INTEGER
            );
        """)
        for email, name in ((EMAIL, "디자인 리뷰"), (NEW_EMAIL, "디자인 리뷰 신규 사용자")):
            if not db.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
                db.execute("INSERT INTO users(email,password_hash,name,created_at,email_verified) VALUES (?,?,?,?,1)",
                           (email, sushihash.make_hash(credentials["password"]), name,
                            int(datetime.now(timezone.utc).timestamp())))
        db.commit()
        return str(db.execute("SELECT id FROM users WHERE email=?", (EMAIL,)).fetchone()[0])


def configure_operator(data_dir, credentials, web_port):
    from fastapi import HTTPException
    from auth import JMT
    from odi import operator_guard, operator_secrets

    def authorize_review_operator(request):
        identity = JMT.check_jwt(request, "mainauth")
        if (identity.get("data") or {}).get("email") != EMAIL:
            raise HTTPException(403, "디자인 검토 계정으로 로그인해 주세요.")

    operator_secrets._authorize = authorize_review_operator
    operator_secrets.ORIGINS = frozenset({f"http://{host}:{web_port}" for host in ("127.0.0.2", "127.0.0.1", "localhost")})
    operator_secrets._stored = lambda: {}
    access_file = data_dir / "operator-secrets" / "access.json"
    if not access_file.exists():
        salt = secrets.token_bytes(16)
        digest = operator_guard.derive(credentials["operator_password"], salt)
        save_json(access_file, {name: base64.urlsafe_b64encode(value).decode("ascii")
                                for name, value in (("salt", salt), ("digest", digest))})


def seed_files(user_id):
    from odi.files.service import STORAGE_ROOT, as_storage_path, load_pdf_backend, render_pdf_to_images

    folder = STORAGE_ROOT / "users" / user_id / "review"
    folder.mkdir(parents=True, exist_ok=True)
    fitz = load_pdf_backend()
    files = {}
    for role, name, pages in (
        ("slide", "도서관 야간 운영 제안.pdf", (("Night Library", "01 / Survey and current conditions"),
                                             ("Seat Reservations", "02 / A two-week pilot"))),
        ("paper", "도서관 좌석 이용 사례 조사.pdf", (("Library Usage Survey", "96 responses / 3 campuses"),)),
    ):
        path = folder / f"{role}.pdf"
        if not path.is_file():
            with fitz.open() as doc:
                for heading, subtitle in pages:
                    page = doc.new_page(width=640, height=360)
                    page.draw_rect(page.rect, color=None, fill=(0.08, 0.12, 0.27))
                    page.insert_text((50, 141), heading, fontsize=36, color=(1, 1, 1))
                    page.insert_text((52, 185), subtitle, fontsize=17, color=(0.6, 0.74, 1))
                doc.save(path)
        files[role] = {"storage_path": as_storage_path(path), "original_name": name,
                       "status": "committed", "mime_type": "application/pdf", "size_bytes": path.stat().st_size,
                       "page_count": len(pages), "image_manifest_path": None}
        if role == "slide":
            images = render_pdf_to_images(path, folder / "slides", name, dpi=90)
            files[role]["image_manifest_path"] = images["image_manifest_path"]
    text = "안녕하세요. 도서관 야간 운영에서 좌석 부족이 가장 큰 문제였습니다.\n"
    script = folder / "script.txt"
    script.write_text(text + FINAL_WORDS, encoding="utf-8")
    files["script"] = {"storage_path": as_storage_path(script), "original_name": "야간 운영 발표 원고.txt",
                       "status": "committed", "mime_type": "text/plain", "size_bytes": script.stat().st_size}
    files["script_content"] = text + FINAL_WORDS
    files["script_sections"] = [{"slide": 1, "text": text}, {"slide": 2, "text": FINAL_WORDS}]
    return files


def template_fixtures(user_id, files):
    presentation = {"id": PRESENTATION, "owner_id": user_id, "type": "presentation", "version": 1,
                    "description": "야간 좌석 이용 조사와 예약제 시범 운영을 설명하는 검토용 발표입니다.",
                    "environment": {"title": TITLE, "purpose": "프로젝트 발표", "language": "한국어",
                                    "place": "세미나실", "duration_minutes": 2, "question_count": 2},
                    "audience": {"audience_type": "심사위원 중심", "audience_count": 6,
                                 "expertise_level": "높음", "interest_level": "중간"}, "files": files}
    interview = {"id": INTERVIEW, "owner_id": user_id, "type": "interview", "version": 1,
                 "description": "제품 개선 사례를 중심으로 진행하는 검토용 면접입니다.",
                 "environment": {"company_name": "라이트하우스", "department": "제품팀", "position": "제품 디자이너",
                                 "job_detail": "사용자 조사와 서비스 설계를 담당합니다.", "language": "한국어",
                                 "duration_minutes": 15, "interview_context": "직무 면접", "interviewer_count": 2,
                                 "answer_order": "순서대로"},
                 "audience": {"interviewer_persona": "실무 면접관", "interview_style": "경험 중심"}, "files": files}
    return presentation, interview, {**presentation, "id": DEMO}


def report_fixtures(generated_at, score_adjustment=0):
    from odi.EVC.report_aggregation import aggregate_report
    from odi.EVC.report_schema import AIInsight, ReportReactionRecord, ReportSegmentRecord

    samples = [(24, 0, 0.70, "설문 응답자 96명 중 63명이 시험 기간에 좌석을 찾기 어려웠다고 답했습니다."),
               (56, 0, 0.42, "세 도서관의 운영 시간을 비교해 자정 이후 이용 수요를 확인했습니다."),
               (84, 1, 0.61, "예약 시간은 30분으로 제한하고 사용하지 않은 좌석을 다시 공개합니다."),
               (112, 1, 0.47, FINAL_WORDS)]
    segments = []
    for step, (seconds, slide, level, words) in enumerate(samples, start=1):
        level += score_adjustment
        segments.append(ReportSegmentRecord(
            step=step, client_time_s=seconds, slide_index=slide, transcript=words,
            evaluation=dict(move="Implication" if step == len(samples) else "Rationale",
                            content=dict(organization=level, supporting_material=level - .1,
                                         central_message=level + .1, cer_validity=level),
                            delivery=dict(language_clarity=level, vocal_delivery=level - .15,
                                          gaze_delivery=level, slide_speech_alignment=level + .12),
                            segment_note="사례와 해석을 연결했습니다.", short_reason="제안을 실행 가능한 단위로 좁혔습니다.",
                            confidence=.92),
            speech_metrics=dict(duration_s=7, word_count=len(words.split()), speech_rate_wps=1.7,
                                pause_count=2, pause_total_s=.8, filler_count=int(step == 2), repeated_word_count=0,
                                avg_confidence=.95, vocal_delivery_score=level),
            evc_state=dict(E=level, V=level - .07, C=level + .1),
        ))
    reactions = [ReportReactionRecord(sequence=i, client_time_s=segment.client_time_s, source_steps=[i])
                 for i, segment in enumerate(segments, start=1)]
    insight = AIInsight(
        title="핵심 제안이 분명해요",
        description="설문 결과를 근거로 실행안을 제시했어요. 마지막 결론에 검증 기준을 한 문장 더 붙여 보세요.",
        strengths=[dict(title="비교의 출발점이 명확해요", description="설문 응답 수를 구체적으로 제시했어요.",
                        action="다음 발표에서도 첫 슬라이드에서 조사 범위를 알려 주세요.", evidence_ids=["segment-1"])],
        improvements=[dict(title="마지막 주장을 수치 기준과 연결해 보세요",
                           description="예약제의 효과를 판단할 기준을 결론에 명시하면 설득력이 높아져요.",
                           action="예약 후 실제 이용률과 자정 이후 점유율을 발표 마지막에 한 문장으로 정리해 보세요.",
                           metric="credibility", evidence_ids=["segment-4", "qa-0"])],
    )
    report = aggregate_report(segments=segments, reactions=reactions, planned_seconds=120, qa_seconds=42,
                              insight=insight, generator="design-review-fixture").model_dump(mode="json")
    report["generation"]["generated_at"] = generated_at
    report["score"]["percentile"] = 74
    report["qa_feedback"] = {"score": 84, "summary": "비교 기준을 제시했고, 다음에는 목표 수치를 덧붙여 보세요.",
                             "average_answer_seconds": 21, "questions": [
        {"question_index": 0, "question": QUESTION, "answer": ANSWER, "intent": "결론의 검증 방법 확인",
         "time_sec": 113, "answer_end_sec": 136, "answer_duration_sec": 23,
         "scores": {"understanding": 94, "clarity": 84, "evidence": 76},
         "strength": "측정 기준을 두 가지로 구분했어요.", "improvement": "목표 개선 폭을 구체적으로 말해 보세요.",
         "suggested_answer": "이용률을 지난 시험 기간 대비 15% 높이는 것이 목표입니다.",
         "evidence_id": "qa-0", "evidence_ids": ["segment-4"]},
        {"question_index": 1, "question": "시범 운영에는 어느 지점이 적합한가요?",
         "answer": "본관 2층을 먼저 운영하고 2주 동안 수요와 좌석 회전을 확인하겠습니다.",
         "intent": "실행 범위 구체화", "time_sec": 137, "answer_end_sec": 156,
         "answer_duration_sec": 19, "scores": {"understanding": 85, "clarity": 81, "evidence": None},
         "improvement": "대상 지점을 고른 근거도 설명해 보세요.", "evidence_id": "qa-1",
         "evidence_ids": ["segment-3"]},
    ]}
    return report, segments, reactions


def add_media(data_dir, user_id, report, video_file):
    from odi.files.service import STORAGE_ROOT, as_storage_path

    source = video_file or data_dir / "review-video.webm"
    if not source.is_file():
        return
    media = STORAGE_ROOT / "users" / user_id / "sessions" / REPORT / "media" / "review.webm"
    media.parent.mkdir(parents=True, exist_ok=True)
    if source.resolve() != media.resolve():
        copyfile(source, media)
    report["media"] = {"video_url": f"/odi/db/sessions/{REPORT}/media/file", "source": "recording",
                       "title": "로컬 디자인 검토 샘플 영상", "storage_path": as_storage_path(media),
                       "mime_type": "video/webm", "size_bytes": media.stat().st_size}


def seed_practice(db, user_id, when):
    from odi.coaching.router import STAGES
    from odi.coaching import service

    try:
        ZoneInfo("Asia/Seoul")
    except ZoneInfoNotFoundError:
        service.ZoneInfo = lambda _key: timezone(timedelta(hours=9), "KST")

    run_id = fixture_uuid("practice-run")
    metric = "message_clarity"
    db.execute("INSERT OR IGNORE INTO practice_runs(run_id,user_id,metric_id,source_session_id,origin,created_at) VALUES(?,?,?,?,?,?)",
               (run_id, user_id, metric, PREVIOUS_REPORT, "manual", when(-190)))
    feedback = json_text({"feedback": "핵심 문장을 먼저 말한 덕분에 내용을 예상하기 쉬웠어요.",
                          "evidence": "첫 문장에서 좌석 예약제 도입이라는 제안을 분명하게 전달했습니다."})
    for index, stage in enumerate(STAGES):
        attempt = fixture_uuid(stage)
        db.execute("""INSERT OR IGNORE INTO practice_attempts
                   (attempt_id,user_id,metric_id,state,duration_seconds,transcript,score,feedback,created_at,completed_at)
                   VALUES (?,?,?,'completed',?,?,?,?,?,?)""",
                   (attempt, user_id, metric, 52 + index, FINAL_WORDS, 73 + index * 6, feedback,
                    when(-185 + index * 5), when(-184 + index * 5)))
        db.execute("INSERT OR IGNORE INTO practice_run_stages VALUES(?,?,?)", (run_id, stage, attempt))
    for index, other in enumerate(sorted(service.AVAILABLE - {metric})):
        db.execute("""INSERT OR IGNORE INTO practice_attempts
                   (attempt_id,user_id,metric_id,state,duration_seconds,transcript,score,feedback,created_at,completed_at)
                   VALUES (?,?,?,'completed',?,?,?,?,?,?)""",
                   (fixture_uuid(other), user_id, other, 56, ANSWER, 72 + index * 3, feedback,
                    when(-110 + index * 2), when(-109 + index * 2)))
    failed = fixture_uuid("practice-failed")
    db.execute("""INSERT OR IGNORE INTO practice_attempts
               (attempt_id,user_id,metric_id,state,duration_seconds,error,created_at) VALUES (?,?,?,'failed',?,?,?)""",
               (failed, user_id, metric, 21, "배경 소음으로 음성을 분석하지 못했어요.", when(-182)))
    db.execute("INSERT OR IGNORE INTO practice_run_failed_attempts VALUES(?,?,?)", (run_id, STAGES[1], failed))
    db.execute("INSERT OR IGNORE INTO practice_run_followups VALUES(?,?)", (run_id, REPORT))
    fixture_ids = [fixture_uuid(name) for name in (*STAGES, *service.AVAILABLE, "practice-failed")]
    db.executemany("""UPDATE practice_attempts SET
                   created_at=strftime('%Y-%m-%dT%H:%M:%SZ', created_at),
                   completed_at=strftime('%Y-%m-%dT%H:%M:%SZ', completed_at)
                   WHERE attempt_id=? AND user_id=? AND instr(created_at, 'T')=0""",
                   [(attempt_id, user_id) for attempt_id in fixture_ids])


def seed_odi(data_dir, user_id, video_file):
    from odi.db import odidb

    odidb.ensure_report_schema()
    presentation, interview, demo = template_fixtures(user_id, seed_files(user_id))
    now = datetime.now(timezone.utc).replace(microsecond=0)

    def when(minutes):
        return (now + timedelta(minutes=minutes)).strftime("%Y-%m-%d %H:%M:%S")

    current, segments, reactions = report_fixtures(when(-25))
    add_media(data_dir, user_id, current, video_file)
    earlier, _, _ = report_fixtures(when(-199), score_adjustment=-.28)
    interview_report, _, _ = report_fixtures(when(-95), score_adjustment=-.08)
    config = {"favorite_template_ids": [PRESENTATION, INTERVIEW], "preferences": {"report_view_version": "v3",
              "show_timeline_video": True, "stt_provider": "deepgram"}, "dashboard": {"average_score": 78},
              "statistics": {"session_count": 3}}
    reference_board = os.environ.get("REHEAR_REVIEW_BOARD")
    vr_fixture = reference_board in ("waitvr", "decdcd58-579e-58f7-851f-51a48fdebd47")
    template_rows = [(presentation, 2, when(-25)), (interview, 1, when(-95)), (demo, 1, when(-250))]
    session_rows = [(key, draft, data, when(minutes - 3), when(minutes)) for key, draft, data, minutes in (
        (REPORT, presentation, current, -25),
        (PREVIOUS_REPORT, presentation, earlier, -199),
        ("review-interview-report", interview, interview_report, -95),
        ("review-demo-report", demo, earlier, -250),
    )]
    if vr_fixture:
        config["profile"] = {"nickname": "김서현", "level": "새싹 보이스"}
    report_fixture = os.environ.get("REHEAR_REVIEW_REPORT_DATA")
    if report_fixture in ("penpot", "penpot-favorites"):
        from rehear_report_review import review_content

        template_rows, session_rows, presentation, current = review_content(
            presentation, interview, current, earlier, REPORT, PREVIOUS_REPORT,
        )
        favorites = {template["id"]: template for template, _, _ in template_rows}
        config["favorite_template_ids"] = list(favorites)
        if report_fixture == "penpot-favorites":
            session_rows = [row for row in session_rows if row[1]["id"] in favorites]
            seminar = favorites["review-seminar"]
            used_seminar = {**seminar, "audience": {**seminar["audience"], "audience_count": 50}}
            session_rows.append(("review-seminar-last-used", used_seminar, earlier,
                                 "2026-06-24T09:00:00+09:00", "2026-06-24T09:30:00+09:00"))
        else:
            history_templates = {draft["id"]: draft for _, draft, _, _, _ in session_rows if draft["id"] not in favorites}
            template_rows.extend((draft, 0, None) for draft in history_templates.values())
    with odidb.get_conn() as db:
        db.execute("INSERT OR IGNORE INTO users(user_id,auth_id,config,recent_template) VALUES(?,?,?,?)",
                   (user_id, user_id, json_text(config), json_text(presentation)))
        for draft, uses, last in template_rows:
            db.execute("""INSERT OR IGNORE INTO templates(template_id,owner_id,template,use_count,last_used_at)
                       VALUES(?,?,?,?,?)""", (draft["id"], user_id, json_text(draft), uses, last))
        for session_id, draft, data, started, ended in session_rows:
            db.execute("""INSERT OR IGNORE INTO sessions
                       (session_id,user_id,template_id,template,feedback,state,started_at,ended_at,created_at)
                       VALUES (?,?,?,?,?,'completed',?,?,?)""",
                       (session_id, user_id, draft["id"], json_text(draft), json_text(data), started, ended, ended))
        if current.get("media"):
            db.execute("UPDATE sessions SET feedback=json_set(feedback, '$.media',json(?)) WHERE session_id=?",
                       (json_text(current["media"]), REPORT))
        pins = [
            ("7810", "waiting", None), ("7811", "running", None), ("7812", "running", "queued"),
            ("7813", "running", "generating"), ("7814", "finished", "ready"), ("7815", "running", "failed"),
            ("7816", "expired", None), ("7817", "cancelled", None),
        ]
        if vr_fixture:
            pins.append(("1580", "waiting", None))
        for pin, state, report_status in pins:
            evc_session_id = fixture_uuid(pin)
            ready_session = REPORT if report_status == "ready" else None
            expiry = when(-10 if state == "expired" else 30 * 24 * 60)
            snapshot = presentation
            if vr_fixture and pin in ("7811", "7813", "7814", "7815"):
                snapshot = {**presentation, "environment": {**presentation["environment"],
                            "title": "시대의 커뮤니케이션 전략 발표", "purpose": "연구 및 공유", "duration_minutes": 15}}
            db.execute("""INSERT OR IGNORE INTO pre_sessions
                       (pin_code,template_id,session_id,state,expires_at,template_snapshot,evc_session_id)
                       VALUES(?,?,?,?,?,?,?)""",
                       (pin, PRESENTATION, ready_session, state, expiry, json_text(snapshot), evc_session_id))
            if not report_status:
                continue
            db.execute("""INSERT OR IGNORE INTO presentation_report_jobs
                       (job_id,evc_session_id,request_id,odi_session_id,status,error_code,started_at)
                       VALUES(?,?,?,?,?,?,?)""",
                       (fixture_uuid(f"job-{pin}"), evc_session_id, fixture_uuid(f"request-{pin}"), ready_session,
                        report_status, "analysis_failed" if report_status == "failed" else None, when(0)))
            if report_status == "generating":
                db.execute("UPDATE presentation_report_jobs SET started_at=? WHERE job_id=?",
                           (when(0), fixture_uuid(f"job-{pin}")))
            for segment in segments:
                db.execute("""INSERT OR IGNORE INTO presentation_segments
                           (evc_session_id,step,owner_user_id,pre_session_pin,segment_json,expires_at,analysis_origin)
                           VALUES(?,?,?,?,?,?,'evc_live')""",
                           (evc_session_id, segment.step, user_id, pin, segment.model_dump_json(), expiry))
            for reaction in reactions:
                db.execute("""INSERT OR IGNORE INTO presentation_reactions
                           (evc_session_id,sequence,owner_user_id,pre_session_pin,reaction_json,expires_at)
                           VALUES(?,?,?,?,?,?)""",
                           (evc_session_id, reaction.sequence, user_id, pin, reaction.model_dump_json(), expiry))
            answers = {"0": {"question": QUESTION, "intent": "결론의 검증 방법 확인", "transcript": ANSWER,
                             "answer_duration_s": 23, "response": {"answer": ANSWER}}}
            db.execute("""INSERT OR IGNORE INTO presentation_qa
                       (evc_session_id,owner_user_id,pre_session_pin,state_json,expires_at,updated_at)
                       VALUES(?,?,?,?,?,?)""", (evc_session_id, user_id, pin, json_text({"answers": answers}), expiry, when(0)))
            if report_status == "ready":
                db.execute("""INSERT OR IGNORE INTO presentation_reports
                           (report_id,evc_session_id,odi_session_id,version,feedback_json,generator,generated_at,expires_at)
                           VALUES(?,?,?,?,?,?,?,?)""", (fixture_uuid("current-report"), evc_session_id, ready_session,
                           current["version"], json_text(current), "design-review-fixture", when(-25), expiry))
        seed_practice(db, user_id, lambda minutes: (now + timedelta(minutes=minutes)).isoformat())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=REVIEW_DATA)
    parser.add_argument("--port", type=int, default=8195)
    parser.add_argument("--web-port", type=int, default=5195)
    parser.add_argument("--video-file", type=Path, help="Optional local WebM clip for the report timeline")
    parser.add_argument("--seed-only", action="store_true")
    options = parser.parse_args()
    data_dir, credentials = initialize_runtime(options.data_dir)
    user_id = seed_auth(data_dir, credentials)
    configure_operator(data_dir, credentials, options.web_port)
    seed_odi(data_dir, user_id, options.video_file)
    print(f"Review account: {EMAIL}. Local credentials: {data_dir / 'credentials.json'}", flush=True)
    if not options.seed_only:
        import uvicorn
        from main import app

        uvicorn.run(app, host="127.0.0.1", port=options.port, access_log=False)


if __name__ == "__main__":
    main()
