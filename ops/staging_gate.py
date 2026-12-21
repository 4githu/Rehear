"""Lightweight approval gate server for rehear.chobab.app (127.0.0.1:5189).

Serves:
- /approve: operator approval UI to promote staging -> rehear.kr, stop staging, or rollback.
- / (when staging is idle): lightweight status notice so the staging slot stays off.
Uses the existing operator password hash in <home>/data/operator-secrets/access.json.
"""
from __future__ import annotations
import base64, hashlib, hmac, html, json, os, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs

PORT = int(os.environ.get('REHEAR_GATE_PORT', '5189'))
HOME = Path(os.environ.get('REHEAR_HOME', '/Users/sagi/Library/Application Support/Rehear'))
CONFIG = HOME / 'config.json'

_LOCK = threading.Lock()
_JOB: dict = {'running': False, 'action': None, 'status': 'idle', 'message': '', 'updated_at': None}
_AUTH_FAILS: dict[str, list[float]] = {}
MAX_FAILS = 5
WINDOW_SEC = 300


def verify_operator_password(password: str, client_ip: str) -> tuple[bool, str]:
    now = time.time()
    with _LOCK:
        fails = [t for t in _AUTH_FAILS.get(client_ip, []) if now - t < WINDOW_SEC]
        _AUTH_FAILS[client_ip] = fails
        if len(fails) >= MAX_FAILS:
            return False, '비밀번호 오류가 반복되어 5분간 잠겼습니다.'
    access_file = HOME / 'data/operator-secrets/access.json'
    if not access_file.is_file():
        return False, '운영 비밀번호(access.json)가 설정되어 있지 않습니다.'
    try:
        rec = json.loads(access_file.read_text())
        salt = base64.urlsafe_b64decode(rec['salt'])
        digest = base64.urlsafe_b64decode(rec['digest'])
        candidate = hashlib.scrypt(password.encode('utf-8'), salt=salt, n=16384, r=8, p=1, dklen=32)
        if hmac.compare_digest(candidate, digest):
            with _LOCK:
                _AUTH_FAILS.pop(client_ip, None)
            return True, ''
    except Exception:
        return False, '운영 인증 파일 확인에 실패했습니다.'
    with _LOCK:
        _AUTH_FAILS.setdefault(client_ip, []).append(now)
    return False, '운영 비밀번호가 일치하지 않습니다.'


def read_state() -> dict:
    p = HOME / 'state.json'
    if not p.is_file():
        return {'active': None, 'previous': None, 'staging': None, 'rejected': []}
    try:
        return json.loads(p.read_text())
    except Exception:
        return {'active': None, 'previous': None, 'staging': None, 'rejected': []}


def read_last_result() -> dict:
    p = HOME / 'last-result.json'
    if not p.is_file():
        return {}
    try:
        return json.loads(p.read_text())
    except Exception:
        return {}


def fmt_time(ts) -> str:
    if not ts:
        return '-'
    return time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(float(ts)))


def start_action(action: str, extra_args: list[str] | None = None) -> tuple[bool, str]:
    with _LOCK:
        if _JOB['running']:
            return False, f"이미 '{_JOB['action']}' 작업이 진행 중입니다."
        _JOB.update(running=True, action=action, status='running', message='작업 실행 중...', updated_at=time.time())

    def worker():
        cfg = json.loads(CONFIG.read_text())
        cmd = [cfg['base_python'], str(HOME / 'bin/deploy.py'), '--config', str(CONFIG), action] + (extra_args or [])
        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            out = (res.stdout + '\n' + res.stderr).strip()
            last_line = out.splitlines()[-1] if out else ''
            with _LOCK:
                _JOB.update(
                    running=False,
                    status='ok' if res.returncode == 0 else 'error',
                    message=last_line or ('완료되었습니다.' if res.returncode == 0 else f'실패 (code {res.returncode})'),
                    updated_at=time.time(),
                )
        except Exception as exc:
            with _LOCK:
                _JOB.update(running=False, status='error', message=str(exc), updated_at=time.time())

    threading.Thread(target=worker, daemon=True).start()
    return True, '작업을 시작했습니다.'


def render_idle_page(state: dict) -> str:
    active = state.get('active') or {}
    sha = html.escape((active.get('sha') or '-')[:10])
    return f'''<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Re:hear 스테이징 대기 중</title>
<style>
  body{{font-family:-apple-system,BlinkMacSystemFont,"Pretendard","Noto Sans KR",sans-serif;background:#0f172a;color:#e2e8f0;display:flex;align-items:center;justify-content:center;min-height:100vh;margin:0;padding:20px;}}
  .card{{max-width:480px;width:100%;background:#1e293b;border:1px solid #334155;border-radius:16px;padding:28px;box-shadow:0 20px 40px rgba(0,0,0,.35);}}
  h1{{margin:0 0 10px;font-size:20px;color:#f8fafc;}}
  p{{margin:0 0 16px;line-height:1.6;color:#94a3b8;font-size:14px;}}
  code{{background:#0f172a;padding:2px 6px;border-radius:6px;color:#38bdf8;}}
  .actions{{display:flex;gap:10px;flex-wrap:wrap;margin-top:18px;}}
  a.btn{{display:inline-block;padding:10px 16px;border-radius:10px;text-decoration:none;font-weight:600;font-size:14px;}}
  .primary{{background:#2563eb;color:#fff;}}
  .ghost{{background:#334155;color:#e2e8f0;}}
</style>
</head>
<body>
  <div class="card">
    <h1>스테이징 서버가 꺼져 있습니다</h1>
    <p>현재 테스트 대기 중인 신규 배포가 없어 리소스 절약을 위해 스테이징 슬롯을 종료해 둔 상태입니다.<br>
    <code>main</code> 브랜치에 새 커밋이 머지되고 CI가 통과하면 자동으로 스테이징이 열립니다.</p>
    <p>현재 본섭(<code>rehear.kr</code>) 리비전: <code>{sha}</code></p>
    <div class="actions">
      <a class="btn primary" href="/approve">배포 승인·관리 페이지</a>
      <a class="btn ghost" href="https://rehear.kr">본섭(rehear.kr) 이동</a>
    </div>
  </div>
</body>
</html>'''


def render_approve_page(state: dict, last: dict, flash: str = '') -> str:
    active = state.get('active') or {}
    staging = state.get('staging')
    previous = state.get('previous') or {}
    job = dict(_JOB)

    def rev_row(title, item, badge_cls, badge_txt):
        if not item:
            return f'<div class="box"><div class="row"><strong>{title}</strong><span class="badge {badge_cls}">{badge_txt}</span></div><p class="muted">없음</p></div>'
        sha = html.escape((item.get('sha') or '')[:10])
        msg = html.escape((item.get('commit') or {}).get('message') or '-')
        slot = html.escape(str(item.get('slot') or '-'))
        ts = fmt_time(item.get('staged_at') or item.get('deployed_at'))
        return f'''<div class="box">
          <div class="row"><strong>{title}</strong><span class="badge {badge_cls}">{badge_txt}</span></div>
          <div class="meta"><code>{sha}</code> · slot <code>{slot}</code> · {html.escape(ts)}</div>
          <div class="msg">{msg}</div>
        </div>'''

    staging_card = rev_row(
        '스테이징 (rehear.chobab.app)',
        staging,
        'warn' if staging else 'muted-b',
        '테스트 대기 중' if staging else '꺼짐 (절전)',
    )
    active_card = rev_row('본섭 (rehear.kr)', active, 'ok', '운영 중')
    prev_card = rev_row('직전 본섭 (롤백 후보)', previous, 'muted-b', '대기') if previous else ''

    flash_html = f'<div class="flash">{html.escape(flash)}</div>' if flash else ''
    job_html = ''
    if job.get('status') and job['status'] != 'idle':
        jcls = 'ok' if job['status'] == 'ok' else ('warn' if job['status'] == 'running' else 'err')
        job_html = f'<div class="job {jcls}"><strong>[{html.escape(str(job["action"]))}]</strong> {html.escape(str(job["message"]))} <span class="muted">({fmt_time(job["updated_at"])})</span></div>'

    test_link = '<a class="btn ghost" href="/" target="_blank">스테이징 테스트 열기 (/)</a>' if staging else ''
    promote_btn = '<button class="btn primary" type="submit" name="action" value="promote">본섭(rehear.kr) 배포 승인</button>' if staging else ''
    stop_btn = '<button class="btn danger" type="submit" name="action" value="stop-staging">스테이징 종료 (보류)</button>' if staging else ''
    rollback_btn = '<button class="btn ghost" type="submit" name="action" value="rollback">직전 버전으로 롤백</button>' if previous else ''
    refresh_meta = '<meta http-equiv="refresh" content="3">' if job.get('running') else ''

    return f'''<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{refresh_meta}
<title>Re:hear 배포 승인</title>
<style>
  body{{font-family:-apple-system,BlinkMacSystemFont,"Pretendard","Noto Sans KR",sans-serif;background:#0f172a;color:#e2e8f0;margin:0;padding:24px;}}
  .wrap{{max-width:680px;margin:0 auto;}}
  h1{{margin:0 0 6px;font-size:22px;color:#f8fafc;}}
  .sub{{margin:0 0 20px;color:#94a3b8;font-size:14px;}}
  .box{{background:#1e293b;border:1px solid #334155;border-radius:14px;padding:18px;margin-bottom:14px;}}
  .row{{display:flex;justify-content:space-between;align-items:center;gap:8px;margin-bottom:8px;}}
  .meta{{font-size:13px;color:#94a3b8;margin-bottom:6px;}}
  .msg{{font-size:14px;color:#f1f5f9;}}
  .muted{{color:#94a3b8;font-size:13px;margin:0;}}
  code{{background:#0f172a;padding:2px 6px;border-radius:6px;color:#38bdf8;}}
  .badge{{font-size:12px;font-weight:700;padding:3px 8px;border-radius:999px;}}
  .ok{{background:#064e3b;color:#6ee7b7;}}
  .warn{{background:#78350f;color:#fcd34d;}}
  .err{{background:#7f1d1d;color:#fca5a5;}}
  .muted-b{{background:#334155;color:#cbd5e1;}}
  .flash{{background:#1d4ed8;color:#fff;padding:12px 14px;border-radius:10px;margin-bottom:14px;font-size:14px;}}
  .job{{padding:12px 14px;border-radius:10px;margin-bottom:14px;font-size:14px;}}
  form{{background:#1e293b;border:1px solid #334155;border-radius:14px;padding:18px;margin-top:16px;}}
  label{{display:block;font-size:13px;color:#cbd5e1;margin-bottom:6px;}}
  input[type=password]{{width:100%;box-sizing:border-box;padding:10px 12px;border-radius:10px;border:1px solid #475569;background:#0f172a;color:#f8fafc;font-size:14px;margin-bottom:14px;}}
  .btns{{display:flex;gap:10px;flex-wrap:wrap;}}
  .btn{{padding:10px 16px;border-radius:10px;border:0;font-weight:600;font-size:14px;cursor:pointer;text-decoration:none;display:inline-block;}}
  .primary{{background:#2563eb;color:#fff;}}
  .danger{{background:#dc2626;color:#fff;}}
  .ghost{{background:#334155;color:#e2e8f0;}}
</style>
</head>
<body>
  <div class="wrap">
    <h1>Re:hear 배포 승인 게이트</h1>
    <p class="sub"><code>main</code> 머지 → <code>rehear.chobab.app</code> 스테이징 검증 → 승인 시 <code>rehear.kr</code> 본섭 반영 및 스테이징 자동 종료</p>
    {flash_html}
    {job_html}
    {staging_card}
    {active_card}
    {prev_card}
    <form method="post" action="/approve">
      <label for="pw">운영진 비밀번호 (<code>/secret-settings</code>와 동일)</label>
      <input id="pw" name="password" type="password" autocomplete="current-password" required placeholder="운영진 비밀번호 입력">
      <div class="btns">
        {promote_btn}
        {stop_btn}
        {test_link}
        {rollback_btn}
        <a class="btn ghost" href="/approve">새로고침</a>
      </div>
    </form>
  </div>
</body>
</html>'''


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _send_html(self, body: str, status: int = 200):
        data = body.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, obj: dict, status: int = 200):
        data = json.dumps(obj, ensure_ascii=False).encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = self.path.split('?', 1)[0]
        state = read_state()
        if path == '/approve/status':
            self._send_json({'state': state, 'job': _JOB, 'last': read_last_result()})
            return
        if path == '/approve' or path == '/approve/':
            self._send_html(render_approve_page(state, read_last_result()))
            return
        self._send_html(render_idle_page(state))

    def do_POST(self):
        path = self.path.split('?', 1)[0]
        if path not in ('/approve', '/approve/'):
            self._send_html('Not Found', 404)
            return
        length = int(self.headers.get('Content-Length', '0') or '0')
        raw = self.rfile.read(min(length, 8192)).decode('utf-8', errors='replace')
        form = parse_qs(raw)
        password = (form.get('password') or [''])[0]
        action = (form.get('action') or [''])[0]
        client_ip = self.headers.get('CF-Connecting-IP') or self.headers.get('X-Forwarded-For') or self.client_address[0]
        ok, err = verify_operator_password(password, client_ip)
        if not ok:
            self._send_html(render_approve_page(read_state(), read_last_result(), flash=err), 403)
            return
        if action == 'promote':
            _, msg = start_action('promote')
        elif action == 'stop-staging':
            _, msg = start_action('stop-staging', ['--reject'])
        elif action == 'rollback':
            _, msg = start_action('rollback')
        else:
            msg = '알 수 없는 작업입니다.'
        self._send_html(render_approve_page(read_state(), read_last_result(), flash=msg))


def main():
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    server.serve_forever()


if __name__ == '__main__':
    main()
