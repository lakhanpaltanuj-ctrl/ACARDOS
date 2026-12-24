"""
Secure authentication, password hashing (bcrypt), HTTP-only session cookies,
RBAC dependencies, class-section authorization, and audit logging.
"""
from __future__ import annotations

import hashlib
import os
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import bcrypt
from fastapi import Depends, HTTPException, Request, Response

from .database import db_session

SESSION_COOKIE_NAME = os.getenv("ACADOS_COOKIE_NAME", "acados_session")
SESSION_TTL_HOURS = int(os.getenv("SESSION_TTL_HOURS", "8"))
COOKIE_SECURE = True


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("utf-8"))
    except Exception:
        return False


def _hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def log_audit(
    action: str,
    user: Optional[Dict[str, Any]] = None,
    target_type: Optional[str] = None,
    target_id: Optional[str] = None,
    details: str = "",
) -> None:
    now_iso = datetime.now(timezone.utc).isoformat()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO audit_logs (timestamp, actor_user_id, actor_email, actor_role, action, target_type, target_id, details)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                now_iso,
                user.get("id") if user else None,
                user.get("email") if user else None,
                user.get("role") if user else None,
                action,
                target_type,
                target_id,
                details,
            ),
        )


def get_assigned_sections(user_id: str) -> List[str]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT section FROM faculty_assignments WHERE faculty_user_id = ? ORDER BY section",
            (user_id,),
        ).fetchall()
    return [r["section"] for r in rows]


def _public_user_dict(row: Any) -> Dict[str, Any]:
    d = dict(row)
    d.pop("password_hash", None)
    if d.get("role") == "faculty":
        d["assigned_sections"] = get_assigned_sections(d["id"])
    elif d.get("role") == "admin":
        d["assigned_sections"] = ["A", "B"]
    else:
        d["assigned_sections"] = []
    return d


def authenticate_user(email: str, password: str) -> Optional[Dict[str, Any]]:
    norm_email = email.strip().lower()
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE lower(email) = ? AND is_active = 1",
            (norm_email,),
        ).fetchone()
    if not row:
        return None
    if not verify_password(password, row["password_hash"]):
        return None
    return _public_user_dict(row)


def create_session(user_id: str, response: Response) -> str:
    raw_token = secrets.token_urlsafe(32)
    token_hash = _hash_token(raw_token)
    now = datetime.now(timezone.utc)
    expires = now + timedelta(hours=SESSION_TTL_HOURS)

    with db_session() as conn:
        conn.execute(
            "INSERT INTO sessions (token_hash, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
            (token_hash, user_id, now.isoformat(), expires.isoformat()),
        )

    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=raw_token,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        max_age=SESSION_TTL_HOURS * 3600,
        path="/",
    )
    return raw_token


def revoke_session(request: Request, response: Response) -> None:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if raw_token:
        with db_session() as conn:
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_hash_token(raw_token),))
    response.delete_cookie(key=SESSION_COOKIE_NAME, path="/")


def get_current_user(request: Request) -> Dict[str, Any]:
    raw_token = request.cookies.get(SESSION_COOKIE_NAME)
    if not raw_token:
        raise HTTPException(status_code=401, detail="Authentication required.")

    token_hash = _hash_token(raw_token)
    with db_session() as conn:
        sess = conn.execute(
            "SELECT * FROM sessions WHERE token_hash = ?",
            (token_hash,),
        ).fetchone()
        if not sess:
            raise HTTPException(status_code=401, detail="Invalid or expired session.")

        expires_at = datetime.fromisoformat(sess["expires_at"])
        if expires_at <= datetime.now(timezone.utc):
            conn.execute("DELETE FROM sessions WHERE token_hash = ?", (token_hash,))
            raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")

        user_row = conn.execute(
            "SELECT * FROM users WHERE id = ? AND is_active = 1",
            (sess["user_id"],),
        ).fetchone()
        if not user_row:
            raise HTTPException(status_code=401, detail="Account is inactive or unavailable.")

    return _public_user_dict(user_row)


def require_roles(*allowed_roles: str):
    def dependency(current_user: Dict[str, Any] = Depends(get_current_user)) -> Dict[str, Any]:
        if current_user["role"] not in allowed_roles:
            log_audit(
                "access_denied",
                user=current_user,
                details=f"Role '{current_user['role']}' denied; required one of {allowed_roles}",
            )
            raise HTTPException(
                status_code=403,
                detail="You do not have permission to perform this action.",
            )
        return current_user

    return dependency


def get_student_section(student_id: str) -> Optional[str]:
    with db_session() as conn:
        row = conn.execute("SELECT section FROM students WHERE id = ?", (student_id,)).fetchone()
    return row["section"] if row else None


def assert_can_access_student(user: Dict[str, Any], student_id: str) -> str:
    """
    Enforce object-level authorization for any student record:
      - student: only their own linked student_id
      - faculty: only students in their assigned section(s)
      - admin: all students
    Returns the authorized student_id or raises 403/404.
    """
    role = user["role"]
    if role == "student":
        own_id = user.get("student_id")
        if not own_id or student_id != own_id:
            log_audit(
                "access_denied",
                user=user,
                target_type="student",
                target_id=student_id,
                details="Student attempted to access another student's record.",
            )
            raise HTTPException(
                status_code=403,
                detail="Students can only access their own academic records.",
            )
        return own_id

    section = get_student_section(student_id)
    if section is None:
        raise HTTPException(status_code=404, detail=f"Student '{student_id}' not found.")

    if role == "faculty":
        allowed_sections = user.get("assigned_sections", [])
        if section not in allowed_sections:
            log_audit(
                "access_denied",
                user=user,
                target_type="student",
                target_id=student_id,
                details=f"Faculty not assigned to Section {section}.",
            )
            raise HTTPException(
                status_code=403,
                detail=f"You are not assigned to Section {section}.",
            )
        return student_id

    if role == "admin":
        return student_id

    raise HTTPException(status_code=403, detail="Unauthorized role.")
