"""Authentication & Portal Entry screen for EcoRide (Customer + Separate Admin Sign-In)."""

from __future__ import annotations

from typing import Any

import streamlit as st

from modules.auth import (
    AuthError,
    authenticate_user,
    register_customer_account,
    sanitize_user_for_session,
)
from modules.storage import StorageError, save_customers, save_users


def render_auth_page(state: dict[str, Any]) -> None:
    """Render sleek separated Customer Portal and Admin Dashboard login screen."""
    users: list[dict[str, Any]] = state.setdefault("users", [])
    customers: list[dict[str, Any]] = state.setdefault("customers", [])

    st.markdown(
        """
        <div class="eco-hero-grid" style="margin-bottom:1.2rem;">
            <div class="eco-hero-left">
                <div class="eco-hero-eyebrow">⚡ EcoRide Mobility Platform</div>
                <div class="eco-hero-title">Your Ride. Your Route. Your Freedom.</div>
                <p class="eco-hero-sub">
                    Sign in to browse motorbikes &amp; scooters, unlock loyalty discounts, redeem reward points,
                    and explore live two-wheeler routes &amp; EV charging stations.
                </p>
            </div>
            <div class="eco-hero-right">
                <div>
                    <div class="eco-hero-stat-label">Fleet Ready Right Now</div>
                    <div class="eco-hero-stat-big">""" + str(sum(1 for b in state.get("bikes", []) if b.get("status") == "Available")) + """ Rides</div>
                    <div style="font-size:0.84rem;color:#334155;">
                        Instant booking • Dynamic pricing • Secure PBKDF2 login
                    </div>
                </div>
                <span class="eco-hero-stat-pill eco-pill-offpeak">Role-Based Access Enabled</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tabs = st.tabs(["🏍️ Customer Login", "✨ Create Customer Account", "🔐 Admin Sign-In"])

    # 1. CUSTOMER LOGIN
    with tabs[0]:
        with st.container(border=True):
            st.markdown("#### Welcome Back, Rider")
            st.info(
                "🏍️ **Demo Customer Credentials (local evaluation only):**  \n"
                "Username: `demo_rider` &nbsp;|&nbsp; Password: `Rider@123`  \n"
                "*(Linked to a real demo customer profile with completed rides, rewards points & membership tier.)*"
            )
            with st.form("cust_login_form"):
                u = st.text_input("Username", placeholder="Enter your username", key="cl_user")
                p = st.text_input("Password", type="password", placeholder="Enter your password", key="cl_pass")
                if st.form_submit_button("Sign In to Customer Portal", type="primary", width="stretch"):
                    try:
                        session_user = authenticate_user(users, u, p, required_role="customer")
                        st.session_state["auth_user"] = session_user
                        st.session_state["cust_nav"] = "Home"
                        st.success(f"Welcome back, **{session_user['full_name']}**!")
                        st.rerun()
                    except AuthError as exc:
                        st.error(str(exc))

    # 2. PUBLIC CUSTOMER REGISTRATION (NEVER creates admin)
    with tabs[1]:
        with st.container(border=True):
            st.markdown("#### Register Your Customer Account")
            st.caption("Public registration always creates a standard **Customer** account.")
            with st.form("cust_reg_form"):
                c1, c2 = st.columns(2)
                with c1:
                    r_name = st.text_input("Full Name *", placeholder="e.g. Rohan Mehta")
                    r_phone = st.text_input("Phone Number *", placeholder="e.g. 9845012345")
                    r_email = st.text_input("Email (optional)", placeholder="e.g. rohan@example.com")
                with c2:
                    r_user = st.text_input("Username *", placeholder="e.g. rohan_rides")
                    r_pass = st.text_input("Password * (min 6 chars)", type="password")
                    r_pass2 = st.text_input("Confirm Password *", type="password")
                if st.form_submit_button("Create Account & Sign In", type="primary", width="stretch"):
                    if r_pass != r_pass2:
                        st.error("Passwords do not match.")
                    else:
                        try:
                            new_user, _ = register_customer_account(
                                users=users,
                                customers=customers,
                                username=r_user,
                                password=r_pass,
                                full_name=r_name,
                                phone=r_phone,
                                email=r_email,
                            )
                            save_customers(customers)
                            save_users(users)
                            st.session_state["auth_user"] = sanitize_user_for_session(new_user)
                            st.session_state["cust_nav"] = "Home"
                            st.success(f"Account created! Welcome to EcoRide, **{new_user['full_name']}**.")
                            st.rerun()
                        except (AuthError, StorageError) as exc:
                            st.error(str(exc))

    # 3. SEPARATE ADMIN LOGIN
    with tabs[2]:
        has_admin = any(u.get("role") == "admin" for u in users)
        with st.container(border=True):
            st.markdown("#### Administrator Sign-In")
            st.caption("Restricted area for EcoRide fleet, booking, pricing, and rewards administrators.")
            if not has_admin:
                st.warning(
                    "No administrator account exists yet. Create one securely using:\n\n"
                    "```bash\n"
                    "cd EcoRide\n"
                    ".venv/bin/python scripts/create_admin.py --username admin --password \"YourStrongPassword\"\n"
                    "```\n\n"
                    "Or set `ECORIDE_ADMIN_USERNAME` and `ECORIDE_ADMIN_PASSWORD` environment variables before starting the app."
                )
            else:
                st.info(
                    "🔑 **Demo Admin Credentials (local evaluation only):**  \n"
                    "Username: `admin` &nbsp;|&nbsp; Password: `EcoRide@123`  \n"
                    "*(Stored hashed with salted PBKDF2-SHA256 in `data/users.json`. Replace before any public deployment.)*"
                )
            with st.form("admin_login_form"):
                au = st.text_input("Admin Username", key="adm_user")
                ap = st.text_input("Admin Password", type="password", key="adm_pass")
                if st.form_submit_button("Sign In to Admin Dashboard", type="primary", width="stretch"):
                    try:
                        session_user = authenticate_user(users, au, ap, required_role="admin")
                        st.session_state["auth_user"] = session_user
                        st.session_state["sidebar_nav"] = "🏠 Dashboard"
                        st.success("Authenticated as **Administrator**.")
                        st.rerun()
                    except AuthError as exc:
                        st.error(str(exc))
