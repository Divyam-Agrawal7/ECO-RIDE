"""Admin-only Rewards & Discount Policy Configuration and Account Management."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from modules.auth import (
    AuthError,
    AuthorizationError,
    require_role,
    set_user_active_status,
)
from modules.config_manager import load_config, save_config
from modules.green_impact import get_fleet_green_impact
from modules.reviews import moderate_review
from modules.storage import StorageError, save_reviews, save_users
from views.styles import render_page_header


def render_admin_settings(state: dict[str, Any], session_user: dict[str, Any]) -> None:
    """Admin-only configuration page (backend RBAC enforced)."""
    require_role(session_user, "admin")

    render_page_header(
        "Admin Settings — Rewards Policy & Accounts",
        "Configure membership tiers, discount caps, redemption rules, and customer account status.",
        icon="⚙️",
    )

    tabs = st.tabs(
        [
            "🎁 Rewards & Discount Rules",
            "⏱️ Late-Fee & Extension Policy",
            "⭐ Review Moderation",
            "🌱 Fleet Green Impact",
            "🔐 User Accounts",
        ]
    )

    with tabs[0]:
        cfg = load_config()
        st.info("Changes saved to `data/config.json` apply to **future bookings only** and never alter historical transactions.")
        with st.form("admin_rewards_cfg_form"):
            c1, c2 = st.columns(2)
            with c1:
                divisor = st.number_input("INR per 1 Reward Point Earned", min_value=1, value=int(cfg["points_rupee_divisor"]))
                r_pts = st.number_input("Redemption Points Unit", min_value=1, value=int(cfg["redeem_points_unit"]))
                r_rs = st.number_input("Discount (INR) per Unit", min_value=1.0, value=float(cfg["redeem_rupees_unit"]))
            with c2:
                min_pts = st.number_input("Min Redemption Points", min_value=0, value=int(cfg["min_redemption_points"]))
                max_pts = st.number_input("Max Redemption Points / Booking", min_value=0, value=int(cfg["max_redemption_points"]))
                cap_pct = st.number_input("Max Combined Discount (%)", min_value=0, max_value=75, value=int(round(cfg["max_combined_discount_rate"] * 100)))

            if st.form_submit_button("💾 Save Policy Configuration", type="primary"):
                try:
                    updated = {
                        "points_rupee_divisor": int(divisor),
                        "redeem_points_unit": int(r_pts),
                        "redeem_rupees_unit": float(r_rs),
                        "min_redemption_points": int(min_pts),
                        "max_redemption_points": int(max_pts),
                        "max_combined_discount_rate": float(cap_pct) / 100.0,
                        "membership_tiers": cfg["membership_tiers"],
                    }
                    save_config(updated)
                    st.success("Saved updated rewards & discount policy to `data/config.json`.")
                except ValueError as exc:
                    st.error(str(exc))

    with tabs[1]:
        cfg = load_config()
        st.markdown("#### Rental Extension & Late-Return Fee Policy")
        with st.form("admin_late_fee_form"):
            lc1, lc2 = st.columns(2)
            with lc1:
                ext_en = st.checkbox("Enable Active Rental Extensions", value=bool(cfg["extensions_enabled"]))
                buf = st.number_input("Turnaround Buffer (minutes)", min_value=0, max_value=120, value=int(cfg["turnaround_buffer_minutes"]))
                grace = st.number_input("Grace Period (minutes)", min_value=0, max_value=60, value=int(cfg["late_grace_period_minutes"]))
            with lc2:
                interval = st.number_input("Billing Interval (minutes)", min_value=1, max_value=60, value=int(cfg["late_billing_interval_minutes"]))
                fee_int = st.number_input("Late Fee per Interval (INR)", min_value=0.0, value=float(cfg["late_fee_per_interval"]))
                max_fee = st.number_input("Maximum Late Fee (INR)", min_value=0.0, value=float(cfg["late_max_fee"]))
            if st.form_submit_button("💾 Save Late-Fee Policy", type="primary"):
                try:
                    updated = {
                        **cfg,
                        "extensions_enabled": bool(ext_en),
                        "turnaround_buffer_minutes": int(buf),
                        "late_grace_period_minutes": int(grace),
                        "late_billing_interval_minutes": int(interval),
                        "late_fee_per_interval": float(fee_int),
                        "late_max_fee": float(max_fee),
                    }
                    save_config(updated)
                    st.success("Saved extension & late-return fee policy.")
                except ValueError as exc:
                    st.error(str(exc))

    with tabs[2]:
        reviews = state.get("reviews", [])
        st.markdown("#### Bike Review Moderation")
        if not reviews:
            st.info("No customer reviews submitted yet.")
        else:
            st.dataframe(pd.DataFrame(reviews), width="stretch", hide_index=True)
            rsel = st.selectbox("Select Review", [f"{r['review_id']} — {r['bike_id']} ({r['rating']}★, {r['status']})" for r in reviews])
            rid = rsel.split(" — ")[0]
            mc1, mc2 = st.columns(2)
            if mc1.button("✅ Approve Review", width="stretch"):
                moderate_review(reviews, rid, "approved")
                save_reviews(reviews)
                st.success(f"Approved {rid}.")
                st.rerun()
            if mc2.button("🙈 Hide Review", width="stretch"):
                moderate_review(reviews, rid, "hidden")
                save_reviews(reviews)
                st.warning(f"Hidden {rid}.")
                st.rerun()

    with tabs[3]:
        st.markdown("#### Fleet Green Impact Summary")
        fg = get_fleet_green_impact(state.get("green_impact", []))
        g1, g2, g3, g4 = st.columns(4)
        g1.metric("Total Fleet km", f"{fg['total_km']:.1f} km")
        g2.metric("Completed Eco-Trips", fg["total_eco_trips"])
        g3.metric("Net CO₂ Saved", f"{fg['total_net_co2_saved_kg']:.2f} kg")
        g4.metric("Avg CO₂ / Trip", f"{fg['avg_co2_per_trip_kg']:.2f} kg")
        if not fg["monthly_df"].empty:
            st.dataframe(fg["monthly_df"], width="stretch", hide_index=True)
        else:
            st.info("No completed eco-impact records recorded yet.")

    with tabs[4]:
        users = state.get("users", [])
        if not users:
            st.info("No registered login accounts yet.")
        else:
            # Never expose password_hash or password_salt!
            safe_rows = [
                {
                    "User ID": u["user_id"],
                    "Username": u["username"],
                    "Role": u["role"],
                    "Full Name": u.get("full_name", ""),
                    "Customer ID": u.get("customer_id", "—"),
                    "Active": "✅ Active" if u.get("is_active", True) else "⛔ Disabled",
                }
                for u in users
            ]
            st.dataframe(pd.DataFrame(safe_rows), width="stretch", hide_index=True)

            cust_users = [u for u in users if u.get("role") == "customer"]
            if cust_users:
                sel = st.selectbox("Select Customer Account", [f"{u['user_id']} — {u['username']}" for u in cust_users])
                uid = sel.split(" — ")[0]
                b1, b2 = st.columns(2)
                if b1.button("✅ Activate Account", width="stretch"):
                    try:
                        set_user_active_status(users, session_user, uid, True)
                        save_users(users)
                        st.success(f"Activated {uid}.")
                        st.rerun()
                    except (AuthError, AuthorizationError, StorageError) as exc:
                        st.error(str(exc))
                if b2.button("⛔ Disable Account", width="stretch"):
                    try:
                        set_user_active_status(users, session_user, uid, False)
                        save_users(users)
                        st.warning(f"Disabled {uid}.")
                        st.rerun()
                    except (AuthError, AuthorizationError, StorageError) as exc:
                        st.error(str(exc))
