from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.core.config import settings
from app.core.deps import get_current_user
from app.core.security import (
    create_access_token,
    create_reset_token,
    hash_password,
    verify_password,
    verify_reset_token,
)
from app.shared.db import get_sqlite_client

router = APIRouter(prefix="/auth", tags=["auth"])


class SignupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=6, max_length=128)
    full_name: str | None = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class ForgotPasswordRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10)
    new_password: str = Field(min_length=6, max_length=128)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=6, max_length=128)


def _db():
    return get_sqlite_client(settings.resolved_sqlite_path())


def _normalize_email(email: str) -> str:
    cleaned = email.strip().lower()
    if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
        raise HTTPException(status_code=422, detail="Please enter a valid email address")
    return cleaned


def _public_user(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "email": row["email"],
        "full_name": row.get("full_name") or row["email"],
    }


@router.post("/signup", status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest) -> dict[str, Any]:
    email = _normalize_email(payload.email)
    db = _db()

    existing = db.table("users").select("id").eq("email", email).limit(1).execute().data
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists")

    user_id = str(uuid4())
    now = datetime.now(timezone.utc).isoformat()
    full_name = (payload.full_name or "").strip() or email.split("@", 1)[0]
    user_row = {
        "id": user_id,
        "email": email,
        "password_hash": hash_password(payload.password),
        "full_name": full_name,
        "is_admin": 0,
        "created_at": now,
    }
    db.table("users").insert(user_row).execute()
    db.table("profiles").upsert(
        {
            "id": user_id,
            "full_name": full_name,
            "weekly_hours": 0,
            "created_at": now,
        },
        on_conflict="id",
    ).execute()

    token = create_access_token(user_id=user_id, email=email, full_name=full_name, is_admin=False)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _public_user(user_row),
    }


@router.post("/login")
def login(payload: LoginRequest) -> dict[str, Any]:
    email = _normalize_email(payload.email)
    db = _db()

    rows = db.table("users").select("*").eq("email", email).limit(1).execute().data
    if not rows:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    user = rows[0]
    if not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    token = create_access_token(
        user_id=user["id"],
        email=user["email"],
        full_name=user.get("full_name"),
        is_admin=bool(user.get("is_admin")),
    )
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _public_user(user),
    }


@router.get("/me")
def auth_me(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return {
        "id": current_user.get("id") or current_user.get("sub"),
        "email": current_user.get("email"),
        "full_name": current_user.get("full_name") or current_user.get("email"),
    }


@router.post("/refresh")
def refresh_token(current_user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    user_id = str(current_user.get("id") or current_user.get("sub"))
    email = str(current_user.get("email") or "")
    full_name = current_user.get("full_name") or email
    is_admin = current_user.get("role") == "admin"
    token = create_access_token(user_id=user_id, email=email, full_name=full_name, is_admin=is_admin)
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {"id": user_id, "email": email, "full_name": full_name},
    }


@router.post("/forgot-password")
def forgot_password(payload: ForgotPasswordRequest) -> dict[str, Any]:
    email = _normalize_email(payload.email)
    db = _db()
    rows = db.table("users").select("id,email").eq("email", email).limit(1).execute().data
    response: dict[str, Any] = {
        "message": "If an account exists for that email, a password reset token has been generated."
    }
    if rows and settings.app_env == "development":
        user = rows[0]
        response["reset_token"] = create_reset_token(user["id"], user["email"])
    return response


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest) -> dict[str, Any]:
    decoded = verify_reset_token(payload.token)
    if decoded is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired reset token")

    user_id = str(decoded["sub"])
    db = _db()
    updated = (
        db.table("users")
        .update({"password_hash": hash_password(payload.new_password)})
        .eq("id", user_id)
        .execute()
        .data
    )
    if not updated:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    user = updated[0]
    token = create_access_token(
        user_id=user["id"],
        email=user["email"],
        full_name=user.get("full_name"),
        is_admin=bool(user.get("is_admin")),
    )
    return {
        "message": "Password updated successfully.",
        "access_token": token,
        "token_type": "bearer",
        "user": _public_user(user),
    }


@router.post("/change-password")
def change_password(
    payload: ChangePasswordRequest,
    current_user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    user_id = str(current_user.get("id") or current_user.get("sub"))
    db = _db()
    rows = db.table("users").select("*").eq("id", user_id).limit(1).execute().data
    if not rows:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")

    user = rows[0]
    if not verify_password(payload.current_password, user["password_hash"]):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Current password is incorrect")

    db.table("users").update({"password_hash": hash_password(payload.new_password)}).eq("id", user_id).execute()
    return {"message": "Password changed successfully."}

