"""Dedicated Customer Portal for EcoRide (strictly isolated from Admin tools)."""

from __future__ import annotations

from datetime import datetime, time, timedelta
from typing import Any

import pandas as pd
import streamlit as st

from modules.auth import (
    AuthError,
    change_user_password,
    require_owner_or_admin,
)
from modules.constants import (
    BIKE_CATEGORIES,
    DATETIME_FORMAT,
    MAX_REDEMPTION_POINTS,
    MEMBERSHIP_TIERS,
    MIN_REDEMPTION_POINTS,
    PAYMENT_METHODS,
    format_inr,
)
from modules.config_manager import load_config
from modules.customers import find_customer_by_id, update_customer
from modules.extensions_fees import check_extension_availability, extend_active_rental
from modules.green_impact import get_customer_green_impact, get_green_rider_leaderboard
from modules.rentals import (
    calculate_dynamic_rate,
    calculate_end_time,
    cancel_booking,
    check_bike_availability,
    create_booking,
    generate_next_id,
    get_enriched_bookings,
)
from modules.reviews import (
    get_all_bike_rating_summaries,
    render_stars,
    submit_or_update_review,
)
from modules.rewards import (
    calculate_booking_pricing,
    ensure_customer_rewards_fields,
    get_customer_rewards_history,
    get_next_tier_info,
    get_tier_discount_rate,
)
from modules.storage import (
    StorageError,
    save_bikes,
    save_bookings,
    save_customers,
    save_extensions,
    save_reviews,
    save_transactions,
    save_users,
)
from views.routes_parking_map import render_routes_parking_map
from views.styles import render_empty_state, render_kpi_card, render_page_header, status_badge_html


def _render_customer_home(state: dict[str, Any], customer: dict[str, Any]) -> None:
    bikes = state["bikes"]
    stations = state.get("stations", [])
    avail_count = sum(1 for b in bikes if b.get("status") == "Available")
    dyn = calculate_dynamic_rate(100.0, bikes)

    st.markdown(
        f"""
        <div class="eco-hero-grid">
            <div class="eco-hero-left">
                <div class="eco-hero-eyebrow">⚡ Welcome, {customer['full_name']}</div>
                <div class="eco-hero-title">Your Ride. Your Route. Your Freedom.</div>
                <p class="eco-hero-sub">
                    Discover your next ride and explore the city with EcoRide.
                    {avail_count} motorbikes &amp; scooters available right now.
                </p>
            </div>
            <div class="eco-hero-right">
                <div>
                    <div class="eco-hero-stat-label">Your Rewards Balance</div>
                    <div class="eco-hero-stat-big">{customer['reward_points']} pts</div>
                    <div style="font-size:0.84rem;color:#334155;">
                        Tier: <strong>{customer['membership_tier']}</strong> ({int(get_tier_discount_rate(customer['membership_tier']) * 100)}% off)
                    </div>
                </div>
                <span class="eco-hero-stat-pill {'eco-pill-surge' if dyn['mode']=='surge' else 'eco-pill-offpeak' if dyn['mode']=='offpeak' else 'eco-pill-std'}">
                    {dyn['label']}
                </span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    c1, c2 = st.columns(2)
    with c1:
        if st.button("🏍️ Book Your Ride", type="primary", width="stretch", key="ch_book"):
            st.session_state["cust_nav"] = "Book Your Ride"
            st.rerun()
    with c2:
        if st.button("🔎 Explore Bikes & Scooters", width="stretch", key="ch_explore"):
            st.session_state["cust_nav"] = "Explore Bikes"
            st.rerun()

    # Quick Availability Search
    with st.container(border=True):
        st.markdown("#### Quick Availability Search")
        q1, q2, q3, q4 = st.columns(4)
        with q1:
            st_opts = ["Any Location"] + [s["name"] for s in stations]
            st.selectbox("Rental Location", st_opts, key="qs_loc")
        with q2:
            q_date = st.date_input("Date", value=(datetime.now() + timedelta(hours=1)).date(), key="qs_date")
        with q3:
            q_time = st.time_input("Start Time", value=time((datetime.now() + timedelta(hours=1)).hour, 0), key="qs_time")
        with q4:
            q_cat = st.selectbox("Category", ["All"] + BIKE_CATEGORIES, key="qs_cat")
        q_dur = st.slider("Duration (hours)", 1.0, 12.0, 3.0, step=0.5, key="qs_dur")

        if st.button("Search Availability", type="primary", key="qs_go"):
            st.session_state["explore_filter_cat"] = q_cat
            st.session_state["book_date"] = q_date
            st.session_state["book_time"] = q_time
            st.session_state["book_duration"] = q_dur
            st.session_state["cust_nav"] = "Explore Bikes"
            st.rerun()


def _render_explore_bikes(state: dict[str, Any], customer: dict[str, Any]) -> None:
    bikes = state["bikes"]
    render_page_header(
        "Explore Bikes & Scooters",
        "Compare real-time hourly rates, membership eligibility, and select your ride.",
        icon="🔎",
    )

    f1, f2, f3, f4 = st.columns([1.4, 1.0, 1.0, 1.0])
    with f1:
        q = st.text_input("Search model or ID", key="ex_q", placeholder="e.g. Ather or Activa")
    with f2:
        default_cat = st.session_state.pop("explore_filter_cat", "All")
        cat_opts = ["All"] + sorted(set(BIKE_CATEGORIES) | {b.get("category", "") for b in bikes if b.get("category")})
        cat = st.selectbox("Category", cat_opts, index=cat_opts.index(default_cat) if default_cat in cat_opts else 0, key="ex_cat")
    with f3:
        avail_only = st.checkbox("Available Only", value=True, key="ex_avail")
    with f4:
        sort_by = st.selectbox("Sort By", ["Price: Low–High", "Price: High–Low", "Name: A–Z"], key="ex_sort")

    items = list(bikes)
    if q.strip():
        ql = q.strip().lower()
        items = [b for b in items if ql in str(b.get("model", "")).lower() or ql == str(b.get("bike_id", "")).lower()]
    if cat != "All":
        items = [b for b in items if b.get("category") == cat]
    if avail_only:
        items = [b for b in items if b.get("status") == "Available"]

    if sort_by == "Price: Low–High":
        items.sort(key=lambda x: float(x.get("price_per_hour", 0)))
    elif sort_by == "Price: High–Low":
        items.sort(key=lambda x: float(x.get("price_per_hour", 0)), reverse=True)
    else:
        items.sort(key=lambda x: str(x.get("model", "")).lower())

    if not items:
        render_empty_state("No Matching Vehicles", "Try clearing your filters or unchecking 'Available Only'.", "🏍️")
        return

    tier_rate = get_tier_discount_rate(customer["membership_tier"])
    rating_map = get_all_bike_rating_summaries(state.get("reviews", []))
    cols = st.columns(3)
    for idx, bike in enumerate(items):
        with cols[idx % 3]:
            dyn = calculate_dynamic_rate(float(bike["price_per_hour"]), bikes)
            r_info = rating_map.get(str(bike["bike_id"]).strip().lower())
            with st.container(border=True):
                st.markdown(f"**{bike['model']}** `{bike['bike_id']}`")
                st.markdown(f"{bike['category']} &nbsp; {status_badge_html(bike['status'])}", unsafe_allow_html=True)
                if r_info:
                    st.caption(f"{render_stars(r_info['average_rating'])} **{r_info['average_rating']:.1f}** ({r_info['count']} review{'s' if r_info['count'] != 1 else ''})")
                else:
                    st.caption("No reviews yet")
                st.markdown(f"### {format_inr(dyn['adjusted_rate'])}/hr")
                if tier_rate > 0:
                    st.caption(f"🎁 Eligible for **{int(tier_rate * 100)}% {customer['membership_tier']}** discount")
                else:
                    st.caption(f"Dynamic: {dyn['label']}")
                if st.button("Book Now", key=f"book_card_{bike['bike_id']}", type="primary", width="stretch"):
                    st.session_state["selected_bike_id"] = bike["bike_id"]
                    st.session_state["cust_nav"] = "Book Your Ride"
                    st.rerun()


def _render_book_your_ride(state: dict[str, Any], customer: dict[str, Any]) -> None:
    bikes = state["bikes"]
    bookings = state["bookings"]
    transactions = state["transactions"]
    customers = state["customers"]

    render_page_header(
        "Book Your Ride",
        "Interactive vehicle, date, time, and duration selector with live pricing & rewards preview.",
        icon="🏍️",
    )

    selectable = [b for b in bikes if b.get("status") != "Maintenance"]
    if not selectable:
        render_empty_state("No Vehicles Available", "All vehicles are currently under maintenance.", "🔧")
        return

    # Step 1: Vehicle
    st.markdown("#### 1. Choose Your Vehicle")
    opts = [f"{b['bike_id']} — {b['model']} ({b['category']} • {format_inr(b['price_per_hour'])}/hr • {b['status']})" for b in selectable]
    pre_id = st.session_state.get("selected_bike_id")
    default_idx = next((i for i, b in enumerate(selectable) if b["bike_id"] == pre_id), 0)
    chosen = st.selectbox("Selected Vehicle", opts, index=default_idx, key="cb_bike")
    sel_bike_id = chosen.split(" — ")[0]
    bike_obj = next(b for b in selectable if b["bike_id"] == sel_bike_id)

    # Step 2: Date & Time
    st.markdown("#### 2. Select Date & Start Time")
    d_default = st.session_state.get("book_date", (datetime.now() + timedelta(hours=1)).date())
    t_default = st.session_state.get("book_time", time((datetime.now() + timedelta(hours=1)).hour, 0))
    c1, c2 = st.columns(2)
    with c1:
        b_date = st.date_input("Rental Date", value=d_default, key="cb_date")
    with c2:
        b_time = st.time_input("Start Time", value=t_default, key="cb_time")

    start_dt = datetime.combine(b_date, b_time)
    is_past = start_dt < datetime.now() - timedelta(minutes=5)

    # Step 3: Interactive Duration Selector + Quick Buttons
    st.markdown("#### 3. Select Rental Duration")
    qc = st.columns(5)
    for col, hrs in zip(qc, [1.0, 2.0, 4.0, 6.0, 12.0]):
        if col.button(f"{int(hrs)} hr{'s' if hrs > 1 else ''}", key=f"dur_q_{int(hrs)}", width="stretch"):
            st.session_state["cb_dur_val"] = hrs
            st.rerun()

    dur_default = float(st.session_state.get("cb_dur_val", st.session_state.get("book_duration", 3.0)))
    duration = st.slider("Rental Duration (hours)", 0.5, 24.0, min(24.0, max(0.5, dur_default)), step=0.5, key="cb_dur_slider")
    st.session_state["cb_dur_val"] = duration
    end_str = calculate_end_time(start_dt, duration)

    # Step 4: Live Price Calculator + Rewards Redemption
    st.markdown("#### 4. Live Price Breakdown & Rewards")
    ensure_customer_rewards_fields(customer)
    dyn = calculate_dynamic_rate(float(bike_obj["price_per_hour"]), bikes)
    avail_pts = int(customer["reward_points"])
    redeem_pts = 0
    if avail_pts >= MIN_REDEMPTION_POINTS:
        redeem_pts = st.number_input(
            f"Redeem Reward Points (Available: {avail_pts} pts | 0 or {MIN_REDEMPTION_POINTS}–{min(avail_pts, MAX_REDEMPTION_POINTS)})",
            min_value=0,
            max_value=min(avail_pts, MAX_REDEMPTION_POINTS),
            value=0,
            step=10,
            key="cb_redeem",
        )

    pricing_err = None
    try:
        pricing = calculate_booking_pricing(dyn["adjusted_rate"], duration, customer=customer, redeem_points=int(redeem_pts))
    except ValueError as exc:
        pricing_err = str(exc)
        pricing = calculate_booking_pricing(dyn["adjusted_rate"], duration, customer=customer, redeem_points=0)

    st.markdown(
        f"""
        <div class="eco-charge-box">
            <div class="eco-charge-label">Estimated Total ({pricing['membership_tier']} Tier • {dyn['label']})</div>
            <div class="eco-charge-amount">{format_inr(pricing['final_price'])}</div>
            <div class="eco-charge-formula">
                Base: <strong>{format_inr(pricing['base_charge'])}</strong> ({format_inr(dyn['adjusted_rate'])}/hr × {duration:.1f} hrs)
                &nbsp;|&nbsp; Membership ({int(pricing['membership_discount_rate'] * 100)}%): <strong>-{format_inr(pricing['membership_discount'])}</strong>
                &nbsp;|&nbsp; Redemption: <strong>-{format_inr(pricing['redemption_discount'])}</strong>
                <br/>Return by: <strong>{end_str}</strong> &nbsp;|&nbsp; Expected points earned: <strong>+{pricing['expected_points_earned']} pts</strong>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if is_past:
        st.error("⛔ Start date & time cannot be in the past.")
    if pricing_err:
        st.error(f"⛔ {pricing_err}")

    is_avail, avail_msg, _ = check_bike_availability(bikes, bookings, sel_bike_id, start_dt, duration)
    if is_avail and not is_past:
        st.success(f"✅ {avail_msg}")
    elif not is_avail:
        st.error(f"⛔ {avail_msg}")

    # Step 5: Confirm Booking
    pay_method = st.selectbox("Preferred Payment Method (simulated upon completion)", PAYMENT_METHODS, key="cb_pay_method")
    notes = st.text_input("Ride Notes (optional)", placeholder="e.g. Need an extra helmet", key="cb_notes")

    if st.button("✅ Confirm Booking", type="primary", width="stretch", disabled=(is_past or not is_avail or pricing_err is not None)):
        new_bid = generate_next_id(bookings, "booking_id", "BKG-", start=1001)
        try:
            bkg, tx = create_booking(
                bikes=bikes,
                customers=customers,
                bookings=bookings,
                transactions=transactions,
                booking_id=new_bid,
                customer_id=customer["customer_id"],
                bike_id=sel_bike_id,
                start_time=start_dt,
                duration_hours=duration,
                initial_status="Confirmed",
                payment_status="Pending",
                payment_method=pay_method,
                notes=notes,
                redeem_points=int(redeem_pts),
            )
            save_bikes(bikes)
            save_bookings(bookings)
            save_transactions(transactions)
            st.balloons()
            st.success(
                f"Booking **{bkg['booking_id']}** confirmed! Vehicle: **{bike_obj['model']}** | "
                f"Period: `{bkg['start_time']}` → `{bkg['end_time']}` | "
                f"Estimated Total: **{format_inr(bkg['final_price'])}** (Payment status: Pending)."
            )
        except (ValueError, StorageError) as exc:
            st.error(str(exc))


def _render_my_bookings(state: dict[str, Any], session_user: dict[str, Any], customer: dict[str, Any]) -> None:
    require_owner_or_admin(session_user, customer["customer_id"])
    render_page_header("My Bookings", "View and manage your own reservations and ride history.", icon="📅")

    enriched = get_enriched_bookings(state["bookings"], state["customers"], state["bikes"], state["transactions"])
    mine = [r for r in enriched if str(r.get("customer_id", "")).lower() == customer["customer_id"].lower()]
    if not mine:
        render_empty_state("No Bookings Yet", "Book your first ride from 'Explore Bikes' or 'Book Your Ride'!", "🏍️")
        return

    df = pd.DataFrame(mine)[
        ["booking_id", "bike_model", "start_time", "end_time", "duration_hours", "estimated_charge", "booking_status", "payment_status"]
    ].copy()
    df["estimated_charge"] = df["estimated_charge"].map(format_inr)
    df.columns = ["Booking ID", "Vehicle", "Start", "Return", "Hours", "Total", "Status", "Payment"]
    st.dataframe(df, width="stretch", hide_index=True)

    cancellable = [r for r in mine if r["booking_status"] in ("Confirmed", "Active")]
    if cancellable:
        cfg = load_config()
        with st.container(border=True):
            st.markdown("#### ⏱️ Extend an Active / Upcoming Rental")
            ext_sel = st.selectbox(
                "Select Rental to Extend",
                [f"{r['booking_id']} — {r['bike_model']} (returns {r['end_time']})" for r in cancellable],
                key="cust_ext_sel",
            )
            ext_bid = ext_sel.split(" — ")[0]
            ext_row = next(r for r in cancellable if r["booking_id"] == ext_bid)
            ext_opts = {"15 minutes": 15, "30 minutes": 30, "1 hour": 60, "2 hours": 120}
            ext_choice = st.selectbox("Extension Duration", list(ext_opts.keys()), key="cust_ext_dur")
            ext_mins = ext_opts[ext_choice]
            bkg_obj = next(b for b in state["bookings"] if b["booking_id"] == ext_bid)
            chk = check_extension_availability(bkg_obj, state["bookings"], ext_mins, int(cfg["turnaround_buffer_minutes"]))
            add_cost = round(float(ext_row["hourly_rate"]) * (ext_mins / 60.0), 2)
            if chk["available"]:
                st.success(f"Available! New return: **{chk['new_end_time']}** | Additional cost: **{format_inr(add_cost)}** | Revised total: **{format_inr(float(ext_row['estimated_charge']) + add_cost)}**")
                if st.button("Confirm Extension", type="primary", key="cust_ext_go"):
                    try:
                        entry = extend_active_rental(
                            state["bookings"], state["transactions"], state.setdefault("extensions", []),
                            ext_bid, ext_mins, cfg, requested_by=customer["customer_id"],
                        )
                        save_bookings(state["bookings"])
                        save_transactions(state["transactions"])
                        save_extensions(state["extensions"])
                        st.success(f"Extended **{ext_bid}** to **{entry['new_end_time']}** ({entry['extension_id']})!")
                        st.rerun()
                    except (ValueError, StorageError) as exc:
                        st.error(str(exc))
            else:
                st.error(f"⛔ {chk['reason']} Max available extension: **{chk['max_available_minutes']} mins**.")

        with st.container(border=True):
            st.markdown("#### Cancel an Eligible Booking")
            sel = st.selectbox("Select Booking", [f"{r['booking_id']} — {r['bike_model']} ({r['start_time']})" for r in cancellable])
            bid = sel.split(" — ")[0]
            confirm = st.checkbox(f"I confirm I want to cancel {bid}")
            if st.button("Cancel Selected Booking", disabled=not confirm):
                try:
                    cancel_booking(state["bikes"], state["bookings"], state["transactions"], bid, reason="Customer cancelled")
                    save_bikes(state["bikes"])
                    save_bookings(state["bookings"])
                    save_transactions(state["transactions"])
                    st.warning(f"Booking **{bid}** cancelled. No reward points earned.")
                    st.rerun()
                except (ValueError, StorageError) as exc:
                    st.error(str(exc))

    completed_mine = [r for r in mine if r["booking_status"] == "Completed"]
    if completed_mine:
        with st.container(border=True):
            st.markdown("#### ⭐ Rate This Bike (Completed Rentals)")
            r_sel = st.selectbox(
                "Select Completed Rental",
                [f"{r['booking_id']} — {r['bike_model']} ({r['start_time']})" for r in completed_mine],
                key="cust_rev_sel",
            )
            r_bid = r_sel.split(" — ")[0]
            with st.form("cust_review_form"):
                stars = st.slider("Star Rating (1 = Poor, 5 = Excellent)", 1, 5, 5)
                comment = st.text_area("Short Review (max 500 chars)", max_chars=500, placeholder="Share your ride experience...")
                if st.form_submit_button("Submit Review", type="primary"):
                    try:
                        submit_or_update_review(state.setdefault("reviews", []), state["bookings"], customer["customer_id"], r_bid, stars, comment)
                        save_reviews(state["reviews"])
                        st.success("Thank you! Your verified review has been saved.")
                        st.rerun()
                    except (ValueError, StorageError) as exc:
                        st.error(str(exc))


def _render_customer_rewards(state: dict[str, Any], session_user: dict[str, Any], customer: dict[str, Any]) -> None:
    require_owner_or_admin(session_user, customer["customer_id"])
    ensure_customer_rewards_fields(customer)
    render_page_header("My Rewards & Membership", "Track your points balance, tier progress, and rewards ledger.", icon="🏆")

    tier_info = get_next_tier_info(customer["lifetime_rentals"])
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Points Balance", f"{customer['reward_points']} pts", "1 pt per ₹10 paid", "⭐")
    with k2:
        render_kpi_card("Membership Tier", customer["membership_tier"], f"{int(get_tier_discount_rate(customer['membership_tier']) * 100)}% off", "🏅")
    with k3:
        render_kpi_card("Completed Rides", str(customer["lifetime_rentals"]), f"Spend: {format_inr(customer['lifetime_spending'])}", "🏁")
    with k4:
        render_kpi_card("Discounts Saved", format_inr(customer["total_discounts_received"]), "Lifetime savings", "🎁")

    with st.container(border=True):
        st.markdown("#### Membership Tier Progress")
        st.progress(float(tier_info["progress_ratio"]))
        if tier_info["next_tier"]:
            st.write(f"**{tier_info['rentals_remaining']}** more completed paid ride(s) to unlock **{tier_info['next_tier']}**!")
        else:
            st.success("🎉 You've reached **Platinum** — maximum discount unlocked!")
        st.dataframe(
            pd.DataFrame([{"Tier": t["tier"], "Min Rides": f"{t['min_rentals']}+", "Discount": f"{int(float(t['discount_rate']) * 100)}%"} for t in MEMBERSHIP_TIERS]),
            width="stretch",
            hide_index=True,
        )

    history = get_customer_rewards_history(state.get("rewards", []), customer["customer_id"])
    if not history:
        render_empty_state("No Rewards Activity Yet", "Complete a paid ride to start earning points!", "🧾")
    else:
        st.dataframe(
            pd.DataFrame(history)[["entry_id", "booking_id", "transaction_type", "points_earned", "points_redeemed", "updated_balance", "timestamp", "description"]],
            width="stretch",
            hide_index=True,
        )


def _render_customer_profile(state: dict[str, Any], session_user: dict[str, Any], customer: dict[str, Any]) -> None:
    require_owner_or_admin(session_user, customer["customer_id"])
    render_page_header("My Profile & Support", "Update your contact details or password.", icon="👤")

    c1, c2 = st.columns(2)
    with c1:
        with st.form("cust_profile_form"):
            st.markdown("#### Contact Details")
            name = st.text_input("Full Name", value=customer["full_name"])
            phone = st.text_input("Phone Number", value=customer["phone"])
            email = st.text_input("Email", value=customer.get("email", ""))
            if st.form_submit_button("Save Profile", type="primary"):
                try:
                    update_customer(state["customers"], customer["customer_id"], name, phone, email)
                    save_customers(state["customers"])
                    st.success("Profile updated!")
                except (ValueError, StorageError) as exc:
                    st.error(str(exc))
    with c2:
        with st.form("cust_pass_form"):
            st.markdown("#### Change Password")
            old_p = st.text_input("Current Password", type="password")
            new_p = st.text_input("New Password", type="password")
            if st.form_submit_button("Update Password"):
                try:
                    change_user_password(state["users"], session_user["user_id"], old_p, new_p)
                    save_users(state["users"])
                    st.success("Password updated successfully!")
                except (AuthError, StorageError) as exc:
                    st.error(str(exc))


def _render_green_impact(state: dict[str, Any], customer: dict[str, Any]) -> None:
    render_page_header(
        "Green Impact & Eco Leaderboard",
        "Track estimated CO₂ savings from your completed electric-bike trips and top eco riders.",
        icon="🌱",
    )
    green_log = state.get("green_impact", [])
    imp = get_customer_green_impact(green_log, customer["customer_id"])
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Lifetime CO₂ Saved", f"{imp['total_co2_saved_kg']:.2f} kg", "Estimated vs petrol car", "🌍")
    with k2:
        render_kpi_card("This Month", f"{imp['monthly_co2_saved_kg']:.2f} kg", "Net operational CO₂", "📅")
    with k3:
        render_kpi_card("Eco Distance", f"{imp['total_distance_km']:.1f} km", f"{imp['completed_eco_trips']} completed trips", "⚡")
    with k4:
        render_kpi_card("Milestone Badge", imp["badge"], "Keep riding electric!", "🏅")

    st.markdown("#### 🏆 Green Rider Leaderboard (Privacy-Safe)")
    period = st.selectbox("Filter Period", ["all_time", "monthly", "weekly"], format_func=lambda x: x.replace("_", " ").title())
    lb = get_green_rider_leaderboard(green_log, state["customers"], period=period)
    if lb.empty:
        render_empty_state("No Green Impact Records Yet", "Completed electric-bike trips will populate this leaderboard.", "🌱")
    else:
        st.dataframe(lb, width="stretch", hide_index=True)


def render_customer_portal(state: dict[str, Any], session_user: dict[str, Any]) -> None:
    """Main router for the authenticated Customer Portal."""
    nav_items = ["Home", "Explore Bikes", "Book Your Ride", "My Bookings", "Rewards", "Green Impact", "Routes & Parking", "Profile"]
    if "cust_nav" not in st.session_state or st.session_state["cust_nav"] not in nav_items:
        st.session_state["cust_nav"] = "Home"

    selected = st.session_state["cust_nav"]
    for item in nav_items:
        if st.sidebar.button(item, key=f"cnav_{item}", type="primary" if item == selected else "secondary", width="stretch"):
            st.session_state["cust_nav"] = item
            st.rerun()

    st.sidebar.markdown("---")
    st.sidebar.caption(f"Signed in as **{session_user['full_name']}**  \nRole: `customer`")
    if st.sidebar.button("🚪 Log Out", key="cust_logout", width="stretch"):
        st.session_state.pop("auth_user", None)
        st.rerun()

    customer = find_customer_by_id(state["customers"], session_user.get("customer_id", ""))
    if customer is None:
        st.error("Your linked customer profile could not be found. Please contact support.")
        return

    if selected == "Home":
        _render_customer_home(state, customer)
    elif selected == "Explore Bikes":
        _render_explore_bikes(state, customer)
    elif selected == "Book Your Ride":
        _render_book_your_ride(state, customer)
    elif selected == "My Bookings":
        _render_my_bookings(state, session_user, customer)
    elif selected == "Rewards":
        _render_customer_rewards(state, session_user, customer)
    elif selected == "Green Impact":
        _render_green_impact(state, customer)
    elif selected == "Routes & Parking":
        render_routes_parking_map(state)
    elif selected == "Profile":
        _render_customer_profile(state, session_user, customer)
