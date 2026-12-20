"""Sign in with Apple authorization-code exchange and identity validation."""
import os
import ipaddress
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode, urlsplit

import httpx
from jose import jwt

from . import JMT


ISSUER = "https://appleid.apple.com"
STATE_COOKIE = "rehear_apple_oauth"
STATE_LIFETIME = 600


@dataclass(frozen=True)
class AppleConfig:
    client_id: str
    team_id: str
    key_id: str
    private_key: str
    redirect_uri: str

    @classmethod
    def from_env(cls):
        values = [os.getenv(key, "") for key in (
            "APPLE_CLIENT_ID", "APPLE_TEAM_ID", "APPLE_KEY_ID",
            "APPLE_PRIVATE_KEY", "APPLE_REDIRECT_URI",
        )]
        if not all(values) or not JMT.SECRET_KEY:
            return None
        uri = urlsplit(values[-1])
        if (uri.scheme != "https" or not uri.hostname or "." not in uri.hostname or uri.fragment
                or uri.username or uri.password or uri.query or uri.path != "/auth/apple/callback"):
            return None
        try:
            ipaddress.ip_address(uri.hostname)
        except ValueError:
            pass
        else:
            return None
        return cls(*values)

    def client_secret(self):
        now = int(time.time())
        return jwt.encode(
            {"iss": self.team_id, "iat": now, "exp": now + 300, "aud": ISSUER, "sub": self.client_id},
            self.private_key.replace("\\n", "\n"), algorithm="ES256", headers={"kid": self.key_id},
        )


def start(config, account_id=None):
    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    cookie = jwt.encode(
        {"state": state, "nonce": nonce, "account_id": account_id, "aud": "rehear-apple-oauth",
         "exp": int(time.time()) + STATE_LIFETIME},
        JMT.SECRET_KEY, algorithm="HS256",
    )
    url = ISSUER + "/auth/authorize?" + urlencode({
        "client_id": config.client_id, "redirect_uri": config.redirect_uri,
        "response_type": "code", "response_mode": "form_post", "scope": "name email",
        "state": state, "nonce": nonce,
    })
    return url, cookie


def verify_state(cookie, received_state):
    state = jwt.decode(cookie, JMT.SECRET_KEY, algorithms=["HS256"], audience="rehear-apple-oauth",
                       options={"require_exp": True})
    if not received_state or not secrets.compare_digest(state["state"], received_state):
        raise ValueError("Apple authorization state mismatch")
    return state


def exchange(config, code, nonce):
    with httpx.Client(timeout=10) as client:
        response = client.post(ISSUER + "/auth/token", data={
            "client_id": config.client_id, "client_secret": config.client_secret(),
            "code": code, "grant_type": "authorization_code", "redirect_uri": config.redirect_uri,
        })
        response.raise_for_status()
        identity_token = response.json()["id_token"]
        keys = client.get(ISSUER + "/auth/keys")
        keys.raise_for_status()
    return verify_identity(config, identity_token, keys.json()["keys"], nonce)


def verify_identity(config, identity_token, keys, nonce):
    header = jwt.get_unverified_header(identity_token)
    key = next((key for key in keys if key.get("kid") == header.get("kid") and key.get("kty") == "RSA"), None)
    if key is None or header.get("alg") != "RS256":
        raise ValueError("Unexpected Apple signing key")
    claims = jwt.decode(identity_token, key, algorithms=["RS256"], audience=config.client_id,
                        issuer=ISSUER, options={"require_exp": True, "require_sub": True})
    if not isinstance(claims.get("nonce"), str) or not secrets.compare_digest(claims["nonce"], nonce):
        raise ValueError("Apple identity nonce mismatch")
    if not claims["sub"]:
        raise ValueError("Missing Apple subject")
    return claims
