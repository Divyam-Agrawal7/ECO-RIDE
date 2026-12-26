"""Rewards & Membership Dashboard page for EcoRide."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from modules.constants import (
    MAX_COMBINED_DISCOUNT_RATE,
    MAX_REDEMPTION_POINTS,
    MEMBERSHIP_TIERS,
    MIN_REDEMPTION_POINTS,
    POINTS_RUPEE_DIVISOR,
    REWARD_REDEEM_POINTS_UNIT,
    REWARD_REDEEM_RUPEES_UNIT,
    format_inr,
)
from modules.rewards import (
    ensure_customer_rewards_fields,
    get_customer_rewards_history,
    get_next_tier_info,
    get_tier_discount_rate,
    points_to_discount_amount,
)
from views.styles import (
    AMBER,
    BLUE,
    BRAND_ACCENT,
    BRAND_PRIMARY,
    BRAND_TEAL,
    render_empty_state,
    render_kpi_card,
    render_page_header,
)


def render_rewards_membership(state: dict[str, Any]) -> None:
    """Render the Rewards & Membership page."""
    customers = state["customers"]
    rewards_ledger = state.get("rewards", [])

    render_page_header(
        "Rewards & Membership",
        "Track reward points, automatic membership tiers, loyalty discounts, and point redemption history.",
        icon="🏆",
    )

    if not customers:
        render_empty_state(
            "No Customers Registered",
            "Register a customer in Rental Processing to view rewards and membership profiles.",
            "👥",
        )
        return

    # Customer search / selector
    s_col, sel_col = st.columns([1.2, 1.8])
    with s_col:
        query = st.text_input("Filter customer (name or ID)", key="rw_cust_filter", placeholder="e.g. Aarav or CUS-101")
    filtered = customers
    if query.strip():
        q = query.strip().lower()
        filtered = [
            c for c in customers
            if q in str(c.get("customer_id", "")).lower() or q in str(c.get("full_name", "")).lower()
        ]
    if not filtered:
        render_empty_state("No Matching Customer", f"No customer matched '{query}'.", "🔎")
        return

    with sel_col:
        opts = [f"{c['customer_id']} — {c['full_name']}" for c in filtered]
        selected_lbl = st.selectbox("Select Customer Profile", opts, key="rw_cust_select")
        selected_id = selected_lbl.split(" — ")[0]

    customer = next(c for c in customers if c["customer_id"] == selected_id)
    ensure_customer_rewards_fields(customer)
    tier_info = get_next_tier_info(customer["lifetime_rentals"])
    tier_rate = get_tier_discount_rate(customer["membership_tier"])
    redeemable_value = points_to_discount_amount(min(customer["reward_points"], MAX_REDEMPTION_POINTS))

    st.markdown(f"### {customer['full_name']} (`{customer['customer_id']}`)")

    # KPI Row
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card(
            "Reward Points Balance",
            f"{customer['reward_points']} pts",
            f"Redeemable value up to {format_inr(redeemable_value)}",
            "⭐",
            BRAND_ACCENT,
        )
    with k2:
        render_kpi_card(
            "Membership Tier",
            str(customer["membership_tier"]),
            f"{int(tier_rate * 100)}% automatic booking discount",
            "🏅",
            BRAND_PRIMARY,
        )
    with k3:
        render_kpi_card(
            "Completed Paid Rentals",
            str(customer["lifetime_rentals"]),
            f"Lifetime spend: {format_inr(customer['lifetime_spending'])}",
            "🏁",
            BLUE,
        )
    with k4:
        render_kpi_card(
            "Total Discounts Received",
            format_inr(customer["total_discounts_received"]),
            "Membership + reward redemptions",
            "🎁",
            BRAND_TEAL,
        )

    st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)

    # Tier progress bar & Available Rewards
    p_left, p_right = st.columns([1.3, 1.0])
    with p_left:
        with st.container(border=True):
            st.markdown("#### Progress Toward Next Membership Tier")
            if tier_info["next_tier"] is None:
                st.progress(1.0)
                st.success(
                    f"🎉 **Platinum** reached! {customer['full_name']} enjoys the maximum "
                    f"**{int(tier_rate * 100)}%** membership discount on eligible bookings."
                )
            else:
                st.progress(float(tier_info["progress_ratio"]))
                st.write(
                    f"**{tier_info['rentals_remaining']}** more completed paid rental(s) needed to unlock "
                    f"**{tier_info['next_tier']}** ({int(tier_info['next_discount_rate'] * 100)}% automatic discount)."
                )
            tier_rows = [
                {
                    "Tier": t["tier"],
                    "Min Completed Paid Rentals": f"{t['min_rentals']}+",
                    "Auto Discount": f"{int(float(t['discount_rate']) * 100)}%",
                }
                for t in MEMBERSHIP_TIERS
            ]
            st.dataframe(pd.DataFrame(tier_rows), width="stretch", hide_index=True)

    with p_right:
        with st.container(border=True):
            st.markdown("#### Available Rewards & Policy")
            st.markdown(
                f"""
                - **Earn rate:** `1 point` per complete **₹{POINTS_RUPEE_DIVISOR}** paid (after discounts).
                - **Redeem rate:** `{REWARD_REDEEM_POINTS_UNIT} points` = **{format_inr(REWARD_REDEEM_RUPEES_UNIT)}** discount.
                - **Per-booking range:** `{MIN_REDEMPTION_POINTS}` to `{MAX_REDEMPTION_POINTS}` points.
                - **Combined discount cap:** **{int(MAX_COMBINED_DISCOUNT_RATE * 100)}%** of base rental charge.
                """
            )
            if customer["reward_points"] >= MIN_REDEMPTION_POINTS:
                st.success(
                    f"✅ Eligible to redeem up to **{min(customer['reward_points'], MAX_REDEMPTION_POINTS)} points** "
                    f"({format_inr(redeemable_value)} off) on the next booking!"
                )
            else:
                needed = MIN_REDEMPTION_POINTS - customer["reward_points"]
                st.info(
                    f"Earn **{needed}** more point(s) to unlock the minimum redemption ({MIN_REDEMPTION_POINTS} points)."
                )

    # Rewards Ledger History
    with st.container(border=True):
        st.markdown("#### Rewards Ledger History")
        history = get_customer_rewards_history(rewards_ledger, customer["customer_id"])
        if not history:
            render_empty_state(
                "No Rewards Activity Yet",
                "Complete and pay for a rental booking to start earning and redeeming reward points.",
                "🧾",
            )
        else:
            df = pd.DataFrame(history)[
                [
                    "entry_id",
                    "booking_id",
                    "transaction_id",
                    "transaction_type",
                    "points_earned",
                    "points_redeemed",
                    "previous_balance",
                    "updated_balance",
                    "timestamp",
                    "description",
                ]
            ].copy()
            df.columns = [
                "Entry ID",
                "Booking",
                "Transaction",
                "Type",
                "Earned",
                "Redeemed",
                "Prev Bal",
                "New Bal",
                "Date/Time",
                "Description",
            ]
            st.dataframe(df, width="stretch", hide_index=True)
