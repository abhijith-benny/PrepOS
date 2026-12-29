from __future__ import annotations

import base64
from datetime import datetime, timedelta, timezone
import hashlib
import hmac
import os
from typing import Any

import jwt
from jwt import PyJWKClient

from app.core.config import settings


def hash_password(password: str) -> str:
    salt = os.urandom(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1, dklen=32)
    return (
        "scrypt$16384$8$1$"
        f"{base64.b64encode(salt).decode('ascii')}$"
        f"{base64.b64encode(derived).decode('ascii')}"
    )


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algo, n_s, r_s, p_s, salt_b64, hash_b64 = stored_hash.split("$", 5)
        if algo != "scrypt":
            return False
        salt = base64.b64decode(salt_b64.encode("ascii"))
        expected = base64.b64decode(hash_b64.encode("ascii"))
        derived = hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=int(n_s),
            r=int(r_s),
            p=int(p_s),
            dklen=len(expected),
        )
        return hmac.compare_digest(derived, expected)
    except Exception:
        return False


def create_access_token(
    user_id: str,
    email: str,
    full_name: str | None = None,
    is_admin: bool = False,
) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "full_name": full_name or email,
        "role": "admin" if is_admin else "authenticated",
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=settings.jwt_expire_minutes)).timestamp()),
    }
    if settings.jwt_issuer:
        payload["iss"] = settings.jwt_issuer
    return jwt.encode(payload, settings.active_jwt_secret(), algorithm="HS256")


def create_reset_token(user_id: str, email: str) -> str:
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "email": email,
        "purpose": "password_reset",
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=15)).timestamp()),
    }
    return jwt.encode(payload, settings.active_jwt_secret(), algorithm="HS256")


def verify_reset_token(token: str) -> dict[str, Any] | None:
    try:
        payload = jwt.decode(
            token,
            settings.active_jwt_secret(),
            algorithms=["HS256"],
            audience=settings.jwt_audience,
            options={"require": ["sub", "exp", "purpose"]},
        )
        if payload.get("purpose") != "password_reset":
            return None
        return payload
    except Exception:
        return None


def verify_access_token(token: str) -> dict[str, Any] | None:
    try:
        if settings.db_backend == "supabase" and settings.jwt_jwks_url:
            signing_key = PyJWKClient(settings.jwt_jwks_url).get_signing_key_from_jwt(token).key
            payload = jwt.decode(
                token,
                signing_key,
                algorithms=["RS256", "ES256"],
                audience=settings.jwt_audience,
                issuer=settings.jwt_issuer or None,
                options={"require": ["sub", "exp"]},
            )
        else:
            payload = jwt.decode(
                token,
                settings.active_jwt_secret(),
                algorithms=["HS256"],
                audience=settings.jwt_audience,
                issuer=settings.jwt_issuer or None,
                options={"require": ["sub", "exp"]},
            )
    except Exception:
        return None
    if not payload.get("email"):
        return None
    return payload


# Backward-compatible alias
verify_supabase_jwt = verify_access_token
