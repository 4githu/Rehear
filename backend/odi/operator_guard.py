"""Separate short-lived operator unlock, bound to the existing login session."""
from __future__ import annotations
import base64
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from contextlib import closing
from pathlib import Path
from fastapi import HTTPException, Request, Response


def directory():
    root = os.getenv('REHEAR_DATA_ROOT')
    if not root:
        raise RuntimeError('Persistent data directory not configured')
    return Path(root) / 'operator-secrets'


def password_record():
    try:
        record = json.loads((directory() / 'access.json').read_text())
        salt = base64.urlsafe_b64decode(record['salt'])
        digest = base64.urlsafe_b64decode(record['digest'])
        if len(salt) != 16 or len(digest) != 32:
            raise ValueError()
        return salt, digest
    except (FileNotFoundError, ValueError, KeyError, TypeError):
        raise HTTPException(503, '운영 인증이 준비되지 않았습니다.') from None


def derive(password, salt):
    return hashlib.scrypt(password.encode('utf-8'), salt=salt, n=16384, r=8, p=1, dklen=32)


def _cookie_signature(digest, session, expires):
    return hmac.new(digest, (str(expires) + ':' + hashlib.sha256(session.encode()).hexdigest()).encode(), hashlib.sha256).hexdigest()


def require_unlock(request: Request):
    _, digest = password_record()
    try:
        expires_str, signature = request.cookies.get('rehear_operator', '').split('.', 1)
        expires = int(expires_str)
        if not time.time() < expires <= time.time() + 900:
            raise ValueError()
        expected = _cookie_signature(digest, request.cookies.get('mainauth', ''), expires)
        if not hmac.compare_digest(signature, expected):
            raise ValueError()
    except (ValueError, TypeError):
        raise HTTPException(428, '추가 인증이 필요합니다.') from None


def verify_unlock(request: Request, response: Response, password: str):
    salt, digest = password_record()
    path = directory() / 'unlock-attempts.db'
    with closing(sqlite3.connect(path, timeout=5)) as db, db:
        os.chmod(path, 0o600)
        db.execute('CREATE TABLE IF NOT EXISTS guard (id INTEGER PRIMARY KEY, failures INTEGER NOT NULL, blocked_until REAL NOT NULL)')
        db.execute('BEGIN IMMEDIATE')
        row = db.execute('SELECT failures, blocked_until FROM guard WHERE id=1').fetchone() or (0, 0)
        now = time.time()
        if row[1] > now:
            raise HTTPException(429, '잠시 후 다시 시도해 주세요.')
        valid = hmac.compare_digest(derive(password, salt), digest)
        failures = 0 if valid else (1 if row[1] else row[0] + 1)
        blocked = now + 900 if failures >= 5 else 0
        db.execute('INSERT OR REPLACE INTO guard VALUES (1, ?, ?)', (failures, blocked))
        db.commit()
    if not valid:
        raise HTTPException(403, '추가 비밀번호를 확인해 주세요.')
    expires = int(now) + 600
    token = str(expires) + '.' + _cookie_signature(digest, request.cookies['mainauth'], expires)
    response.set_cookie('rehear_operator', token, max_age=600, secure=True, httponly=True, samesite='strict', path='/odi/db/operator')
    response.headers['Cache-Control'] = 'no-store'
