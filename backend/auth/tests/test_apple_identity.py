import time

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from jose import jwk, jwt
from jose.exceptions import JWTError

from auth import apple


def test_apple_identity_signature_issuer_audience_and_nonce():
    signing_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_key = signing_key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    keys = [{**jwk.construct(public_key, "RS256").to_dict(), "kid": "test-apple"}]
    config = apple.AppleConfig("web.service", "team", "key", "unused", "https://example.invalid/auth/apple/callback")
    claims = {"iss": apple.ISSUER, "aud": config.client_id, "sub": "verified-user",
              "exp": int(time.time()) + 60, "nonce": "expected", "email_verified": True}

    def sign(payload):
        return jwt.encode(payload, signing_key, algorithm="RS256", headers={"kid": "test-apple"})

    assert apple.verify_identity(config, sign(claims), keys, "expected")["sub"] == "verified-user"
    with pytest.raises(ValueError, match="nonce"):
        apple.verify_identity(config, sign(claims), keys, "wrong")
    for invalid in ({"aud": "other"}, {"iss": "https://other.invalid"}, {"exp": 1}):
        with pytest.raises(JWTError):
            apple.verify_identity(config, sign({**claims, **invalid}), keys, "expected")


def test_client_secret_is_signed_for_services_id():
    key = ec.generate_private_key(ec.SECP256R1())
    pem = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                            serialization.NoEncryption()).decode()
    config = apple.AppleConfig("web.service", "team", "key", pem, "https://example.invalid/auth/apple/callback")
    token = config.client_secret()
    claims = jwt.decode(token, key.public_key(), algorithms=["ES256"], audience=apple.ISSUER, issuer="team")
    assert claims["sub"] == config.client_id
    assert jwt.get_unverified_header(token)["kid"] == "key"
