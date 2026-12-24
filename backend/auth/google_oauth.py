"""Server-side Google OAuth login for Re:hear, bound to a browser nonce and one-use PKCE state."""
from __future__ import annotations

import base64
import hashlib
import os
import secrets
import time
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from auth import JMT, userdb
from auth.router import _is_secure_request, public_user
from odi.db import odidb

router = APIRouter(prefix="/auth/google", tags=["google"])

ALLOWED_HOSTS = {"rehear.kr", "rehear.chobab.app", "localhost", "127.0.0.1"}


def _credentials() -> tuple[str, str]:
    client = os.getenv("REHEAR_OATHID") or os.getenv("GOOGLE_CLIENT_ID")
    secret = os.getenv("REHEAR_OATHKEY") or os.getenv("GOOGLE_CLIENT_SECRET")
    if not client or not secret:
        raise HTTPException(503, "구글 OAuth Client ID와 Secret 설정이 필요합니다.")
    return client.strip(), secret.strip()


def _origin(request: Request) -> str:
    host = request.url.hostname
    if host not in ALLOWED_HOSTS:
        raise HTTPException(400, "등록되지 않은 서비스 주소입니다.")
    if host in ("localhost", "127.0.0.1"):
        return f"http://{request.headers.get('host')}"
    return f"https://{host}"


def _safe_return(path: str) -> str:
    if not path.startswith("/") or path.startswith("//") or "\\" in path or any(ord(c) < 32 for c in path):
        raise HTTPException(400, "잘못된 복귀 주소입니다.")
    return path


def _redirect_result(base: str, return_to: str, params: dict[str, str]) -> RedirectResponse:
    target = base + return_to
    sep = "&" if "?" in target else "?"
    response = RedirectResponse(target + sep + urlencode(params), status_code=303)
    response.delete_cookie(
        "google_oauth_nonce",
        path="/auth/google",
        httponly=True,
        secure=base.startswith("https:"),
        samesite="lax",
    )
    return response


@router.get("/start")
def start(request: Request, purpose: str = "login", return_to: str = "/"):
    if purpose != "login":
        raise HTTPException(400, "잘못된 연결 방식입니다.")
    base = _origin(request)
    safe_target = _safe_return(return_to)
    client, _ = _credentials()

    nonce = secrets.token_urlsafe(32)
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    callback = base + "/auth/google/callback"
    now = int(time.time())
    userdb.save_google_oauth_state(
        state=state,
        verifier=verifier,
        browser_hash=hashlib.sha256(nonce.encode()).hexdigest(),
        redirect_uri=callback,
        return_to=safe_target,
        expires=now + 600,
        now=now,
    )

    code_challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .rstrip(b"=")
        .decode()
    )
    query = {
        "client_id": client,
        "redirect_uri": callback,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    response = RedirectResponse("https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(query))
    response.set_cookie(
        "google_oauth_nonce",
        nonce,
        max_age=600,
        httponly=True,
        secure=base.startswith("https:"),
        samesite="lax",
        path="/auth/google",
    )
    return response


@router.get("/callback")
def callback(request: Request, state: str = "", code: str = "", error: str = ""):
    base = _origin(request)
    nonce = request.cookies.get("google_oauth_nonce", "")
    expected_callback = base + "/auth/google/callback"
    row = userdb.consume_google_oauth_state(
        state=state,
        browser_hash=hashlib.sha256(nonce.encode()).hexdigest(),
        redirect_uri=expected_callback,
        now=int(time.time()),
    )
    if not row:
        raise HTTPException(400, "구글 연결 요청이 만료되었습니다. 다시 시작해주세요.")

    return_to = row["return_to"]
    if error or not code:
        return _redirect_result(base, return_to, {"google_error": error or "cancelled"})

    client, secret = _credentials()
    try:
        with httpx.Client(timeout=15.0) as http:
            tok_res = http.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": client,
                    "client_secret": secret,
                    "code": code,
                    "code_verifier": row["verifier"],
                    "grant_type": "authorization_code",
                    "redirect_uri": row["redirect_uri"],
                },
            )
            tok_res.raise_for_status()
            tokens = tok_res.json()
            profile = http.get(
                "https://openidconnect.googleapis.com/v1/userinfo",
                headers={"Authorization": "Bearer " + tokens["access_token"]},
            )
            profile.raise_for_status()
            info = profile.json()
    except (httpx.HTTPError, KeyError, ValueError):
        return _redirect_result(base, return_to, {"google_error": "exchange_failed"})

    if not info.get("email_verified") or not info.get("sub") or not info.get("email"):
        return _redirect_result(base, return_to, {"google_error": "unverified_email"})

    status, user = userdb.resolve_google_identity(info)
    if status != "ok" or user is None:
        return _redirect_result(base, return_to, {"google_error": "account_link_required"})

    secure = _is_secure_request(request) or base.startswith("https:")
    main_token = JMT.make_jwt(
        user["id"],
        public_user(user),
        ["name", "email", "id", "email_verified"],
        lifetime_seconds=JMT.MAIN_SESSION_SECONDS,
    )
    response = _redirect_result(base, return_to, {"google": "signed_in"})
    response.set_cookie(
        "mainauth",
        main_token,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
        max_age=JMT.MAIN_SESSION_SECONDS,
    )

    auth_id = str(user["id"])
    odi = odidb.get_or_create_user_by_auth_id(
        auth_id=auth_id,
        config={
            "owner_id": auth_id,
            "profile": {
                "nickname": user["name"],
                "level": "새싹 보이스",
                "current_exp": 0,
                "next_level_exp": 300,
            },
            "statistics": {
                "session_count": 0,
                "practice_minutes": 0,
                "current_streak": 0,
                "best_streak": 0,
            },
            "preferences": {
                "report_view_version": "v3",
                "show_timeline_video": True,
            },
            "favorite_templates": [],
            "recent_sessions": [],
            "evc_trend": [],
        },
        db_path=odidb.DB_PATH,
    )
    if odi is not None:
        odi_token = JMT.make_jwt(
            odi["user_id"],
            odi,
            ["user_id", "auth_id"],
            lifetime_seconds=JMT.MAIN_SESSION_SECONDS,
        )
        response.set_cookie(
            "odi_token",
            odi_token,
            httponly=True,
            secure=secure,
            samesite="lax",
            path="/",
            max_age=JMT.MAIN_SESSION_SECONDS,
        )
    return response
