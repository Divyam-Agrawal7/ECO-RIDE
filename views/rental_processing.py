"""Module B UI: Rental Processing (Customers, Bookings, Lifecycle, Payments)."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from modules.constants import (
    DATETIME_FORMAT,
    MAX_REDEMPTION_POINTS,
    MIN_REDEMPTION_POINTS,
    PAYMENT_METHODS,
    PAYMENT_STATUSES,
    format_inr,
)
from modules.customers import (
    add_customer,
    get_customer_rental_history,
    search_customers,
)
from modules.rewards import calculate_booking_pricing, ensure_customer_rewards_fields
from modules.rentals import (
    calculate_dynamic_rate,
    calculate_end_time,
    calculate_rental_charge,
    cancel_booking,
    check_bike_availability,
    complete_rental,
    create_booking,
    generate_next_id,
    get_booking_details,
    get_enriched_bookings,
    start_rental,
    update_payment_status,
)
from modules.storage import (
    StorageError,
    save_bikes,
    save_bookings,
    save_customers,
    save_rewards,
    save_transactions,
)
from views.styles import render_empty_state, render_page_header, status_badge_html


def _persist_rental_bundle(state: dict[str, Any]) -> None:
    save_bikes(state["bikes"])
    save_customers(state["customers"])
    save_bookings(state["bookings"])
    save_transactions(state["transactions"])
    save_rewards(state.get("rewards", []))


def _bookings_to_df(rows: list[dict[str, Any]]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows)[
        [
            "booking_id",
            "customer_name",
            "bike_id",
            "bike_model",
            "start_time",
            "end_time",
            "duration_hours",
            "hourly_rate",
            "estimated_charge",
            "booking_status",
            "payment_status",
        ]
    ].copy()
    df["hourly_rate"] = df["hourly_rate"].map(format_inr)
    df["estimated_charge"] = df["estimated_charge"].map(format_inr)
    df.columns = [
        "Booking ID",
        "Customer",
        "Bike ID",
        "Model",
        "Start",
        "End",
        "Hours",
        "Rate/Hr",
        "Total Charge",
        "Booking Status",
        "Payment",
    ]
    return df


def render_rental_processing(state: dict[str, Any]) -> None:
    """Render Module B: Customers, New Booking, Manage Lifecycle, All Bookings, Details."""
    bikes = state["bikes"]
    customers = state["customers"]
    bookings = state["bookings"]
    transactions = state["transactions"]

    render_page_header(
        "Module B — Rental Processing",
        "Register customers, create conflict-checked bookings, manage the rental lifecycle, and record payments in JSON.",
        icon="📝",
    )

    tab_labels = [
        "👥 Customers",
        "➕ New Booking",
        "⚡ Active & Upcoming",
        "📚 All Bookings",
        "🔎 Booking Details & History",
    ]
    preferred = st.session_state.pop("rental_tab", None)
    if preferred == "Customers":
        st.info("Quick Action: use the **Customers** tab to register a new customer.")
    elif preferred == "New Booking":
        st.info("Quick Action: switch to the **New Booking** tab to create a reservation.")

    tabs = st.tabs(tab_labels)

    # 1. CUSTOMERS
    with tabs[0]:
        c_left, c_right = st.columns([1.0, 1.35])
        with c_left:
            st.markdown("#### Register Customer")
            suggested_cid = generate_next_id(customers, "customer_id", "CUS-", start=101)
            with st.form("add_customer_form", clear_on_submit=True):
                cust_id = st.text_input("Customer ID *", value=suggested_cid)
                full_name = st.text_input("Full Name *", placeholder="e.g. Priya Deshmukh")
                phone = st.text_input("Phone Number *", placeholder="e.g. 9845012345")
                email = st.text_input("Email Address (optional)", placeholder="e.g. priya@example.com")
                if st.form_submit_button("👤 Register Customer", type="primary"):
                    try:
                        record = add_customer(customers, cust_id, full_name, phone, email)
                        save_customers(customers)
                        st.success(
                            f"Registered **{record['customer_id']} — {record['full_name']}** in `data/customers.json`."
                        )
                        st.rerun()
                    except (ValueError, StorageError) as exc:
                        st.error(str(exc))

        with c_right:
            st.markdown("#### Search & View Customers")
            cust_q = st.text_input(
                "Search by ID, name, phone, or email",
                placeholder="e.g. Aarav or CUS-101",
                key="cust_search_box",
            )
            cust_hits = search_customers(customers, cust_q)
            if not customers:
                render_empty_state("No Customers Registered", "Use the form on the left to add your first customer.", "👥")
            elif not cust_hits:
                render_empty_state("No Matching Customers", f"No customer matched '{cust_q}'.", "🔎")
            else:
                cust_df = pd.DataFrame(cust_hits)
                for col_name in ("email", "created_at"):
                    if col_name not in cust_df.columns:
                        cust_df[col_name] = ""
                disp = cust_df[["customer_id", "full_name", "phone", "email", "created_at"]].copy()
                disp.columns = ["Customer ID", "Full Name", "Phone", "Email", "Registered"]
                st.dataframe(disp, width="stretch", hide_index=True)

                st.markdown("#### Customer Rental History")
                hist_opts = [f"{c['customer_id']} — {c['full_name']}" for c in cust_hits]
                chosen_cust = st.selectbox("Select customer", hist_opts, key="cust_history_select")
                chosen_cid = chosen_cust.split(" — ")[0]
                history = get_customer_rental_history(chosen_cid, bookings, transactions, bikes)
                if not history:
                    st.caption("This customer has no rentals yet.")
                else:
                    h_df = pd.DataFrame(history)[
                        [
                            "booking_id",
                            "bike_id",
                            "bike_model",
                            "start_time",
                            "duration_hours",
                            "estimated_charge",
                            "booking_status",
                            "payment_status",
                        ]
                    ].copy()
                    h_df["estimated_charge"] = h_df["estimated_charge"].map(format_inr)
                    h_df.columns = ["Booking ID", "Bike ID", "Model", "Start", "Hours", "Charge", "Status", "Payment"]
                    st.dataframe(h_df, width="stretch", hide_index=True)

    # 2. NEW BOOKING
    with tabs[1]:
        st.markdown("#### Create New Booking")
        if not customers or not bikes:
            render_empty_state(
                "Prerequisites Missing",
                "You need at least one registered customer and one bike before creating a booking.",
                "⚠️",
            )
        else:
            suggested_bid = generate_next_id(bookings, "booking_id", "BKG-", start=1001)
            default_start = datetime.now() + timedelta(hours=1)
            default_time = time(default_start.hour, 0)

            b1, b2 = st.columns(2)
            with b1:
                new_booking_id = st.text_input("Booking ID *", value=suggested_bid, key="nb_id")
                cust_options = [f"{c['customer_id']} — {c['full_name']}" for c in customers]
                sel_cust = st.selectbox("Customer *", cust_options, key="nb_cust")
                sel_cust_id = sel_cust.split(" — ")[0]

                bike_options = [
                    f"{b['bike_id']} — {b['model']} ({b['category']} • {format_inr(b['price_per_hour'])}/hr • {b['status']})"
                    for b in bikes
                ]
                sel_bike = st.selectbox("Bike *", bike_options, key="nb_bike")
                sel_bike_id = sel_bike.split(" — ")[0]
                bike_obj = next(b for b in bikes if b["bike_id"] == sel_bike_id)

            with b2:
                start_date = st.date_input("Start Date *", value=default_start.date(), key="nb_date")
                start_time_val = st.time_input("Start Time *", value=default_time, key="nb_time")
                duration_hours = st.number_input(
                    "Rental Duration (hours) *",
                    min_value=0.5,
                    max_value=720.0,
                    value=3.0,
                    step=0.5,
                    format="%.1f",
                    key="nb_duration",
                )
                ic1, ic2 = st.columns(2)
                with ic1:
                    init_status = st.selectbox("Initial Booking Status", ["Confirmed", "Active"], key="nb_status")
                with ic2:
                    init_payment = st.selectbox("Payment Status", ["Pending", "Paid"], key="nb_pay_status")

            pay_method = st.selectbox("Payment Method", PAYMENT_METHODS, key="nb_pay_method")
            notes = st.text_input("Booking Notes (optional)", placeholder="e.g. Helmet requested", key="nb_notes")

            start_dt = datetime.combine(start_date, start_time_val)
            start_str = start_dt.strftime(DATETIME_FORMAT)
            end_str = calculate_end_time(start_dt, duration_hours)
            base_hourly_rate = float(bike_obj["price_per_hour"])
            dyn = calculate_dynamic_rate(base_hourly_rate, bikes)
            hourly_rate = dyn["adjusted_rate"]
            rate_diff = round(hourly_rate - base_hourly_rate, 2)
            total_diff = round(rate_diff * duration_hours, 2)
            pct_change = round((dyn["multiplier"] - 1.0) * 100)
            if dyn["mode"] == "surge":
                st.warning(
                    f"🔥 **PEAK DEMAND** | Cost **increased by +{pct_change}%** "
                    f"(**+{format_inr(rate_diff)}/hr**, **+{format_inr(total_diff)}** total for {duration_hours:.1f} hrs) — "
                    f"{format_inr(base_hourly_rate)} → **{format_inr(hourly_rate)}/hr**. ({dyn['reason']})"
                )
            elif dyn["mode"] == "offpeak":
                st.success(
                    f"🌅 **LOW DEMAND (Happy Hour)** | Cost **decreased by {pct_change}%** "
                    f"(**{format_inr(rate_diff)}/hr**, **{format_inr(total_diff)}** total for {duration_hours:.1f} hrs) — "
                    f"{format_inr(base_hourly_rate)} → **{format_inr(hourly_rate)}/hr**. ({dyn['reason']})"
                )
            else:
                st.info(
                    f"💡 **NORMAL DEMAND** | Standard rate (**0% change**, {format_inr(0)}/hr difference) — "
                    f"**{format_inr(hourly_rate)}/hr**. ({dyn['reason']})"
                )
            cust_obj = next(c for c in customers if c["customer_id"] == sel_cust_id)
            ensure_customer_rewards_fields(cust_obj)
            avail_pts = int(cust_obj["reward_points"])

            # Optional reward points redemption control
            max_slider = min(avail_pts, MAX_REDEMPTION_POINTS)
            redeem_pts = 0
            if max_slider >= MIN_REDEMPTION_POINTS:
                redeem_pts = st.number_input(
                    f"Redeem Reward Points (Available: {avail_pts} pts | 0 or {MIN_REDEMPTION_POINTS}–{max_slider})",
                    min_value=0,
                    max_value=max_slider,
                    value=0,
                    step=10,
                    key="nb_redeem_pts",
                )
            else:
                st.caption(
                    f"⭐ Reward Balance: **{avail_pts} pts** "
                    f"(minimum **{MIN_REDEMPTION_POINTS} pts** required to redeem)."
                )

            pricing_error = None
            try:
                pricing = calculate_booking_pricing(
                    hourly_rate=hourly_rate,
                    duration_hours=duration_hours,
                    customer=cust_obj,
                    redeem_points=int(redeem_pts),
                )
            except ValueError as exc:
                pricing_error = str(exc)
                pricing = calculate_booking_pricing(
                    hourly_rate=hourly_rate,
                    duration_hours=duration_hours,
                    customer=cust_obj,
                    redeem_points=0,
                )

            # Live 11-item charge & rewards preview
            st.markdown(
                f"""
                <div class="eco-charge-box">
                    <div class="eco-charge-label">Final Payable Price Preview ({pricing['membership_tier']} Tier)</div>
                    <div class="eco-charge-amount">{format_inr(pricing['final_price'])}</div>
                    <div class="eco-charge-formula">
                        Base: <strong>{format_inr(pricing['base_charge'])}</strong> ({format_inr(hourly_rate)}/hr × {duration_hours:.1f} hrs)
                        &nbsp;|&nbsp; Membership ({int(pricing['membership_discount_rate'] * 100)}%): <strong>-{format_inr(pricing['membership_discount'])}</strong>
                        &nbsp;|&nbsp; Redemption ({pricing['redeem_points']} pts): <strong>-{format_inr(pricing['redemption_discount'])}</strong>
                        <br/>Period: <strong>{start_str}</strong> → <strong>{end_str}</strong>
                        &nbsp;|&nbsp; Expected Points Earned: <strong>+{pricing['expected_points_earned']} pts</strong>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )
            if pricing_error:
                st.error(f"⛔ {pricing_error}")

            # Live interval conflict check
            is_avail, avail_msg, _ = check_bike_availability(
                bikes, bookings, sel_bike_id, start_dt, duration_hours
            )
            if is_avail:
                st.success(f"✅ {avail_msg}")
            else:
                st.error(f"⛔ {avail_msg}")

            if st.button(
                "✅ Confirm & Create Booking",
                type="primary",
                disabled=(not is_avail or pricing_error is not None),
                key="nb_confirm",
            ):
                try:
                    bkg, tx = create_booking(
                        bikes=bikes,
                        customers=customers,
                        bookings=bookings,
                        transactions=transactions,
                        booking_id=new_booking_id,
                        customer_id=sel_cust_id,
                        bike_id=sel_bike_id,
                        start_time=start_dt,
                        duration_hours=duration_hours,
                        initial_status=init_status,
                        payment_status=init_payment,
                        payment_method=pay_method,
                        notes=notes,
                        redeem_points=int(redeem_pts),
                    )
                    _persist_rental_bundle(state)
                    st.success(
                        f"Booking **{bkg['booking_id']}** created ({bkg['status']})! "
                        f"Final Price: **{format_inr(bkg['final_price'])}** | Transaction: **{tx['transaction_id']}** ({tx['payment_status']})."
                    )
                    st.rerun()
                except (ValueError, StorageError) as exc:
                    st.error(str(exc))

    # 3. ACTIVE & UPCOMING (Lifecycle Management)
    with tabs[2]:
        st.markdown("#### Manage Active & Upcoming Bookings")
        enriched = get_enriched_bookings(bookings, customers, bikes, transactions)
        active_rows = [r for r in enriched if r["booking_status"] in ("Confirmed", "Active")]

        if not active_rows:
            render_empty_state(
                "No Active or Upcoming Bookings",
                "All reservations are either completed or cancelled.",
                "✨",
            )
        else:
            st.dataframe(_bookings_to_df(active_rows), width="stretch", hide_index=True)
            st.divider()
            st.markdown("##### Perform Lifecycle Action")
            action_opts = [
                f"{r['booking_id']} — {r['customer_name']} | {r['bike_id']} ({r['booking_status']})"
                for r in active_rows
            ]
            chosen_lbl = st.selectbox("Select booking", action_opts, key="act_select")
            chosen_bid = chosen_lbl.split(" — ")[0]
            chosen_row = next(r for r in active_rows if r["booking_id"] == chosen_bid)

            ac1, ac2, ac3 = st.columns(3)

            # Start Rental
            with ac1:
                st.markdown("**1. Start Rental**")
                if chosen_row["booking_status"] == "Confirmed":
                    if st.button("🚀 Mark Active (Hand Over Bike)", width="stretch", key="act_start"):
                        try:
                            start_rental(bikes, bookings, chosen_bid)
                            _persist_rental_bundle(state)
                            st.success(f"Booking **{chosen_bid}** is now **Active**. Bike **{chosen_row['bike_id']}** marked **Rented**.")
                            st.rerun()
                        except (ValueError, StorageError) as exc:
                            st.error(str(exc))
                else:
                    st.info("Already Active (bike is out).")

            # Complete Rental
            with ac2:
                st.markdown("**2. Complete Rental & Payment**")
                comp_pay_status = st.selectbox(
                    "Payment Status",
                    PAYMENT_STATUSES,
                    index=PAYMENT_STATUSES.index("Paid"),
                    key="comp_pay_status",
                )
                comp_pay_method = st.selectbox("Payment Method", PAYMENT_METHODS, key="comp_pay_method")
                comp_notes = st.text_input("Payment Note", placeholder="e.g. UPI Ref #1234", key="comp_pay_notes")
                if st.button("🏁 Complete Rental", type="primary", width="stretch", key="act_complete"):
                    try:
                        bkg, tx = complete_rental(
                            bikes,
                            bookings,
                            transactions,
                            chosen_bid,
                            payment_status=comp_pay_status,
                            payment_method=comp_pay_method,
                            payment_notes=comp_notes,
                            customers=customers,
                            rewards_ledger=state.setdefault("rewards", []),
                        )
                        _persist_rental_bundle(state)
                        rw = bkg.get("rewards_summary") or {}
                        rw_msg = ""
                        if rw.get("points_earned"):
                            rw_msg = f" Earned **+{rw['points_earned']} pts**."
                        if rw.get("tier_upgraded"):
                            rw_msg += f" 🎉 Upgraded from **{rw['previous_tier']}** to **{rw['new_tier']}**!"
                        st.success(
                            f"Completed **{bkg['booking_id']}**. Payment: **{tx['payment_status']}** "
                            f"({format_inr(tx['amount'])}).{rw_msg}"
                        )
                        st.rerun()
                    except (ValueError, StorageError) as exc:
                        st.error(str(exc))

            # Cancel Booking (with confirmation checkbox)
            with ac3:
                st.markdown("**3. Cancel Booking**")
                cancel_reason = st.text_input("Cancellation Reason", placeholder="e.g. Customer changed plans", key="cancel_reason")
                confirm_cancel = st.checkbox(
                    f"Confirm cancelling {chosen_bid}",
                    key="cancel_confirm_chk",
                )
                if st.button("❌ Cancel Booking", width="stretch", disabled=not confirm_cancel, key="act_cancel"):
                    try:
                        bkg, tx = cancel_booking(bikes, bookings, transactions, chosen_bid, reason=cancel_reason)
                        _persist_rental_bundle(state)
                        st.warning(
                            f"Cancelled **{bkg['booking_id']}**. Excluded from realised revenue. "
                            f"Bike **{bkg['bike_id']}** released if no other booking blocks it."
                        )
                        st.rerun()
                    except (ValueError, StorageError) as exc:
                        st.error(str(exc))

    # 4. ALL BOOKINGS
    with tabs[3]:
        st.markdown("#### All Bookings & Payment Ledger")
        enriched = get_enriched_bookings(bookings, customers, bikes, transactions)
        if not enriched:
            render_empty_state("No Booking Records", "Bookings you create will appear here.", "📚")
        else:
            f1, f2, f3 = st.columns([1.5, 1.0, 1.0])
            with f1:
                bq = st.text_input("Search ID, customer, or bike", key="all_bkg_q")
            with f2:
                bs_filter = st.selectbox(
                    "Booking Status",
                    ["All", "Confirmed", "Active", "Completed", "Cancelled"],
                    key="all_bkg_status",
                )
            with f3:
                ps_filter = st.selectbox(
                    "Payment Status",
                    ["All"] + PAYMENT_STATUSES,
                    key="all_bkg_pay",
                )

            rows = enriched
            if bq.strip():
                ql = bq.strip().lower()
                rows = [
                    r for r in rows
                    if ql in f"{r['booking_id']} {r['customer_id']} {r['customer_name']} {r['bike_id']} {r['bike_model']}".lower()
                ]
            if bs_filter != "All":
                rows = [r for r in rows if r["booking_status"] == bs_filter]
            if ps_filter != "All":
                rows = [r for r in rows if r["payment_status"] == ps_filter]

            st.caption(f"Showing **{len(rows)}** of **{len(enriched)}** bookings.")
            if not rows:
                render_empty_state("No Matches", "No bookings match your current filters.", "🔎")
            else:
                st.dataframe(_bookings_to_df(rows), width="stretch", hide_index=True)

    # 5. BOOKING DETAILS & PAYMENT UPDATE
    with tabs[4]:
        st.markdown("#### Inspect Booking Details & Update Payment Record")
        enriched = get_enriched_bookings(bookings, customers, bikes, transactions)
        if not enriched:
            render_empty_state("No Bookings Available", "Create a booking to view full details here.", "🔎")
        else:
            sel_det = st.selectbox(
                "Choose booking ID",
                [f"{r['booking_id']} — {r['customer_name']} ({r['booking_status']})" for r in enriched],
                key="det_select",
            )
            det_id = sel_det.split(" — ")[0]
            detail = get_booking_details(det_id, bookings, customers, bikes, transactions)

            if detail:
                d1, d2 = st.columns(2)
                with d1:
                    with st.container(border=True):
                        st.markdown(f"**Booking:** `{detail['booking_id']}` &nbsp; {status_badge_html(detail['booking_status'])}", unsafe_allow_html=True)
                        st.markdown(f"**Customer:** {detail['customer_name']} (`{detail['customer_id']}`)")
                        st.markdown(f"**Phone:** {detail['customer_phone'] or '—'}")
                        st.markdown(f"**Bike:** {detail['bike_model']} (`{detail['bike_id']}`) — {detail['category']}")
                        st.markdown(f"**Period:** `{detail['start_time']}` → `{detail['end_time']}` ({detail['duration_hours']:.1f} hrs)")
                        st.markdown(f"**Notes:** {detail['notes'] or '—'}")
                with d2:
                    with st.container(border=True):
                        st.markdown(f"**Transaction:** `{detail['transaction_id'] or '—'}` &nbsp; {status_badge_html(detail['payment_status'])}", unsafe_allow_html=True)
                        st.markdown(f"**Hourly Rate:** {format_inr(detail['hourly_rate'])}")
                        st.markdown(f"**Total Charge:** **{format_inr(detail['estimated_charge'])}**")
                        st.markdown(f"**Payment Method:** {detail['payment_method'] or '—'}")
                        st.markdown(f"**Transaction Date:** `{detail['transaction_date'] or '—'}`")
                        st.markdown(f"**Payment Notes:** {detail['payment_notes'] or '—'}")

                st.markdown("##### Update Payment Status")
                with st.form("update_payment_form"):
                    pc1, pc2, pc3 = st.columns(3)
                    with pc1:
                        cur_ps = detail["payment_status"] if detail["payment_status"] in PAYMENT_STATUSES else "Pending"
                        new_ps = st.selectbox("Payment Status", PAYMENT_STATUSES, index=PAYMENT_STATUSES.index(cur_ps))
                    with pc2:
                        cur_pm = detail["payment_method"] if detail["payment_method"] in PAYMENT_METHODS else "UPI"
                        new_pm = st.selectbox("Payment Method", PAYMENT_METHODS, index=PAYMENT_METHODS.index(cur_pm))
                    with pc3:
                        new_pn = st.text_input("Payment Notes", value=detail["payment_notes"])
                    if st.form_submit_button("💳 Save Payment Update", type="primary"):
                        try:
                            tx = update_payment_status(bookings, transactions, det_id, new_ps, new_pm, new_pn)
                            save_transactions(transactions)
                            st.success(f"Updated transaction **{tx['transaction_id']}** to **{tx['payment_status']}** in `data/transactions.json`.")
                            st.rerun()
                        except (ValueError, StorageError) as exc:
                            st.error(str(exc))
