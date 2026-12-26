"""Automated tests for authentication, password hashing, RBAC, and rewards config."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from modules.auth import (
    AuthError,
    AuthorizationError,
    authenticate_user,
    change_user_password,
    create_admin_account,
    is_session_valid,
    register_customer_account,
    require_owner_or_admin,
    require_role,
    set_user_active_status,
)
from modules.config_manager import get_default_config, load_config, save_config, validate_config
from modules.constants import DATETIME_FORMAT


def test_password_hashed_and_customer_registration_never_admin() -> None:
    users, customers = [], []
    user, cust = register_customer_account(
        users, customers, "rider_one", "secret123", "Rider One", "9845011223", "r1@example.com"
    )
    assert user["role"] == "customer"
    assert user["customer_id"] == cust["customer_id"]
    # Ensure plaintext password is never stored anywhere.
    assert "secret123" not in str(user)
    assert len(user["password_salt"]) == 32
    assert len(user["password_hash"]) == 64

    # Duplicate username rejected.
    with pytest.raises(AuthError, match="already registered"):
        register_customer_account(users, customers, "RIDER_ONE", "otherpass", "Other", "9845011224")


def test_login_roles_invalid_password_and_portal_isolation() -> None:
    users, customers = [], []
    register_customer_account(users, customers, "cust1", "pass123", "Cust One", "9845011223")
    create_admin_account(users, "admin1", "adminpass123", "Admin One")

    c_sess = authenticate_user(users, "cust1", "pass123", required_role="customer")
    a_sess = authenticate_user(users, "admin1", "adminpass123", required_role="admin")
    assert c_sess["role"] == "customer"
    assert a_sess["role"] == "admin"
    assert "password_hash" not in c_sess

    # Invalid password rejected.
    with pytest.raises(AuthError, match="Invalid username or password"):
        authenticate_user(users, "cust1", "wrongpass")

    # Wrong portal rejected.
    with pytest.raises(AuthError, match="Customer login portal"):
        authenticate_user(users, "cust1", "pass123", required_role="admin")
    with pytest.raises(AuthError, match="Admin login portal"):
        authenticate_user(users, "admin1", "adminpass123", required_role="customer")


def test_rbac_guards_and_cross_customer_isolation() -> None:
    users, customers = [], []
    _, cust1 = register_customer_account(users, customers, "cust1", "pass123", "C One", "9845011221")
    _, cust2 = register_customer_account(users, customers, "cust2", "pass123", "C Two", "9845011222")
    create_admin_account(users, "admin", "admin123")

    c1_sess = authenticate_user(users, "cust1", "pass123")
    admin_sess = authenticate_user(users, "admin", "admin123")

    # Customer cannot pass admin RBAC guard.
    with pytest.raises(AuthorizationError, match="admin"):
        require_role(c1_sess, "admin")

    # Customer can access own record but NOT another customer's record.
    require_owner_or_admin(c1_sess, cust1["customer_id"])
    with pytest.raises(AuthorizationError, match="own records"):
        require_owner_or_admin(c1_sess, cust2["customer_id"])

    # Admin can access any customer record.
    require_role(admin_sess, "admin")
    require_owner_or_admin(admin_sess, cust2["customer_id"])

    # Disabled account cannot log in.
    set_user_active_status(users, admin_sess, users[0]["user_id"], False)
    with pytest.raises(AuthError, match="disabled"):
        authenticate_user(users, "cust1", "pass123")

    # Expired session fails validation.
    expired = {**c1_sess, "login_at": (datetime.now() - timedelta(hours=12)).strftime(DATETIME_FORMAT)}
    assert is_session_valid(expired) is False


def test_password_change() -> None:
    users, customers = [], []
    u, _ = register_customer_account(users, customers, "user1", "oldpass1", "U One", "9845011223")
    with pytest.raises(AuthError, match="incorrect"):
        change_user_password(users, u["user_id"], "badold", "newpass1")
    change_user_password(users, u["user_id"], "oldpass1", "newpass1")
    assert authenticate_user(users, "user1", "newpass1")["user_id"] == u["user_id"]


def test_rewards_config_persistence_and_validation(tmp_path: Path) -> None:
    cfg_file = tmp_path / "config.json"
    cfg = get_default_config()
    save_config(cfg, path=cfg_file)
    loaded = load_config(path=cfg_file)
    assert loaded["max_combined_discount_rate"] == 0.25

    bad = {**cfg, "max_combined_discount_rate": 0.90}
    with pytest.raises(ValueError, match="between 0% and 75%"):
        validate_config(bad)

    bad_min = {**cfg, "min_redemption_points": 600, "max_redemption_points": 500}
    with pytest.raises(ValueError, match="Maximum redemption"):
        validate_config(bad_min)
