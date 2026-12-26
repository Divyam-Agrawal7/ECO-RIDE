"""Authentication, password hashing, and Role-Based Access Control (RBAC) for EcoRide.

Security guarantees:
- Uses PBKDF2-HMAC-SHA256 with a unique 16-byte random salt per user (never plaintext).
- Constant-time hash comparison via ``hmac.compare_digest``.
- Public registration ALWAYS assigns role ``"customer"`` (never ``"admin"``).
- Initial admin account is created only via ``scripts/create_admin.py`` or
  environment variables ``ECORIDE_ADMIN_USERNAME`` / ``ECORIDE_ADMIN_PASSWORD``.
- Backend guard functions raise ``AuthorizationError`` so protected actions
  cannot be bypassed by manipulating UI state or URL parameters.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta
from typing import Any

from modules.constants import now_str, parse_datetime
from modules.customers import add_customer, find_customer_by_id
from modules.rentals import generate_next_id

HASH_ITERATIONS = 120_000
SESSION_TTL_HOURS = 8
VALID_ROLES = {"customer", "admin"}


class AuthError(Exception):
    """Raised on authentication or registration failure."""


class AuthorizationError(Exception):
    """Raised when a user lacks permission for a protected action."""


def hash_password(password: str, salt_hex: str | None = None) -> tuple[str, str]:
    """Return ``(salt_hex, password_hash_hex)`` using PBKDF2-HMAC-SHA256."""
    if not password or len(password) < 6:
        raise AuthError("Password must be at least 6 characters long.")
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, HASH_ITERATIONS)
    return salt.hex(), digest.hex()


def verify_password(password: str, salt_hex: str, expected_hash_hex: str) -> bool:
    """Verify ``password`` against stored salt and hash in constant time."""
    if not password or not salt_hex or not expected_hash_hex:
        return False
    try:
        salt = bytes.fromhex(salt_hex)
    except ValueError:
        return False
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, HASH_ITERATIONS)
    return hmac.compare_digest(digest.hex(), expected_hash_hex)


def sanitize_user_for_session(user: dict[str, Any]) -> dict[str, Any]:
    """Return a safe public view of a user without password hash or salt."""
    return {
        "user_id": user["user_id"],
        "username": user["username"],
        "role": user["role"],
        "customer_id": user.get("customer_id", ""),
        "full_name": user.get("full_name", user["username"]),
        "email": user.get("email", ""),
        "is_active": bool(user.get("is_active", True)),
        "login_at": now_str(),
    }


def is_session_valid(session_user: dict[str, Any] | None, ttl_hours: int = SESSION_TTL_HOURS) -> bool:
    """Check whether a session user object is well-formed, active, and not expired."""
    if not isinstance(session_user, dict):
        return False
    if session_user.get("role") not in VALID_ROLES:
        return False
    if not session_user.get("user_id") or not session_user.get("is_active", True):
        return False
    login_at = session_user.get("login_at")
    if not login_at:
        return False
    try:
        login_dt = parse_datetime(str(login_at))
    except ValueError:
        return False
    return datetime.now() - login_dt <= timedelta(hours=ttl_hours)


def find_user_by_username(users: list[dict[str, Any]], username: str) -> dict[str, Any] | None:
    target = (username or "").strip().lower()
    if not target:
        return None
    for user in users:
        if str(user.get("username", "")).strip().lower() == target:
            return user
    return None


def register_customer_account(
    users: list[dict[str, Any]],
    customers: list[dict[str, Any]],
    username: str,
    password: str,
    full_name: str,
    phone: str,
    email: str = "",
    existing_customer_id: str | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Register a new public customer account (strictly role ``customer``)."""
    clean_user = (username or "").strip().lower()
    if len(clean_user) < 3 or " " in clean_user:
        raise AuthError("Username must be at least 3 characters with no spaces.")
    if find_user_by_username(users, clean_user) is not None:
        raise AuthError(f"Username '{clean_user}' is already registered.")

    salt_hex, hash_hex = hash_password(password)

    if existing_customer_id:
        cust = find_customer_by_id(customers, existing_customer_id)
        if cust is None:
            raise AuthError(f"Customer ID '{existing_customer_id}' was not found.")
    else:
        cid = generate_next_id(customers, "customer_id", "CUS-", start=101)
        try:
            cust = add_customer(customers, cid, full_name, phone, email)
        except ValueError as exc:
            raise AuthError(str(exc)) from exc

    user_id = generate_next_id(users, "user_id", "USR-", start=1001)
    user_record = {
        "user_id": user_id,
        "username": clean_user,
        "role": "customer",  # Public registration can NEVER create admin accounts.
        "customer_id": cust["customer_id"],
        "full_name": cust["full_name"],
        "email": cust.get("email", ""),
        "password_salt": salt_hex,
        "password_hash": hash_hex,
        "is_active": True,
        "created_at": now_str(),
    }
    users.append(user_record)
    return user_record, cust


def create_admin_account(
    users: list[dict[str, Any]],
    username: str,
    password: str,
    full_name: str = "EcoRide Administrator",
    email: str = "",
) -> dict[str, Any]:
    """Create an administrator account (intended for CLI setup or env bootstrap only)."""
    clean_user = (username or "").strip().lower()
    if len(clean_user) < 3 or " " in clean_user:
        raise AuthError("Admin username must be at least 3 characters with no spaces.")
    existing = find_user_by_username(users, clean_user)
    if existing is not None:
        raise AuthError(f"Username '{clean_user}' already exists.")

    salt_hex, hash_hex = hash_password(password)
    user_id = generate_next_id(users, "user_id", "ADM-", start=101)
    record = {
        "user_id": user_id,
        "username": clean_user,
        "role": "admin",
        "customer_id": "",
        "full_name": (full_name or "EcoRide Administrator").strip(),
        "email": (email or "").strip(),
        "password_salt": salt_hex,
        "password_hash": hash_hex,
        "is_active": True,
        "created_at": now_str(),
    }
    users.append(record)
    return record


def authenticate_user(
    users: list[dict[str, Any]],
    username: str,
    password: str,
    required_role: str | None = None,
) -> dict[str, Any]:
    """Authenticate username/password and optionally enforce a login portal role."""
    user = find_user_by_username(users, username)
    if user is None or not verify_password(
        password, str(user.get("password_salt", "")), str(user.get("password_hash", ""))
    ):
        raise AuthError("Invalid username or password.")
    if not user.get("is_active", True):
        raise AuthError("This account has been disabled by an administrator.")
    if required_role and user.get("role") != required_role:
        raise AuthError(
            f"Please sign in using the {user.get('role', 'appropriate').title()} login portal."
        )
    return sanitize_user_for_session(user)


def change_user_password(
    users: list[dict[str, Any]],
    user_id: str,
    current_password: str,
    new_password: str,
) -> None:
    """Update a user's password after verifying their current password."""
    target = next((u for u in users if u.get("user_id") == user_id), None)
    if target is None:
        raise AuthError("Account not found.")
    if not verify_password(
        current_password,
        str(target.get("password_salt", "")),
        str(target.get("password_hash", "")),
    ):
        raise AuthError("Current password is incorrect.")
    salt_hex, hash_hex = hash_password(new_password)
    target["password_salt"] = salt_hex
    target["password_hash"] = hash_hex


def set_user_active_status(
    users: list[dict[str, Any]],
    admin_session: dict[str, Any] | None,
    target_user_id: str,
    is_active: bool,
) -> dict[str, Any]:
    """Enable or disable a customer account (admin-only backend guard)."""
    require_role(admin_session, "admin")
    target = next((u for u in users if u.get("user_id") == target_user_id), None)
    if target is None:
        raise AuthError(f"User '{target_user_id}' was not found.")
    if target.get("role") == "admin" and not is_active:
        raise AuthorizationError("Administrator accounts cannot be disabled from the UI.")
    target["is_active"] = bool(is_active)
    return target


def require_role(session_user: dict[str, Any] | None, expected_role: str) -> None:
    """Backend authorization guard enforcing an exact role."""
    if not is_session_valid(session_user):
        raise AuthorizationError("Authentication required. Please log in again.")
    if session_user["role"] != expected_role:  # type: ignore[index]
        raise AuthorizationError(
            f"Access denied: '{expected_role}' role is required for this action."
        )


def require_owner_or_admin(session_user: dict[str, Any] | None, customer_id: str) -> None:
    """Allow access only to an admin or the authenticated customer owning ``customer_id``."""
    if not is_session_valid(session_user):
        raise AuthorizationError("Authentication required. Please log in again.")
    if session_user["role"] == "admin":  # type: ignore[index]
        return
    if str(session_user.get("customer_id", "")).strip().lower() != str(customer_id or "").strip().lower():  # type: ignore[union-attr]
        raise AuthorizationError("Access denied: you can only access your own records.")


def bootstrap_admin_from_env(users: list[dict[str, Any]]) -> bool:
    """Create initial admin from environment variables if no admin exists yet."""
    if any(u.get("role") == "admin" for u in users):
        return False
    env_user = os.environ.get("ECORIDE_ADMIN_USERNAME", "").strip()
    env_pass = os.environ.get("ECORIDE_ADMIN_PASSWORD", "").strip()
    if env_user and env_pass:
        create_admin_account(users, env_user, env_pass)
        return True
    return False
