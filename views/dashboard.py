"""Home Dashboard page for EcoRide."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from modules.analytics import compute_analytics
from modules.constants import format_inr
from modules.inventory import get_fleet_summary
from modules.rentals import calculate_dynamic_rate, get_enriched_bookings
from views.styles import (
    AMBER,
    BLUE,
    BRAND_ACCENT,
    BRAND_PRIMARY,
    BRAND_TEAL,
    RED,
    apply_plotly_theme,
    render_empty_state,
    render_kpi_card,
    render_page_header,
)


def render_dashboard(state: dict[str, Any], navigate_to) -> None:
    """Render the EcoRide home dashboard with live KPIs, charts, and quick actions."""
    bikes = state["bikes"]
    customers = state["customers"]
    bookings = state["bookings"]
    transactions = state["transactions"]

    fleet = get_fleet_summary(bikes)
    analytics = compute_analytics(bikes, customers, bookings, transactions)
    dyn_status = calculate_dynamic_rate(100.0, bikes)
    pct_change = round((dyn_status["multiplier"] - 1.0) * 100)
    if dyn_status["mode"] == "surge":
        pill_cls = "eco-pill-surge"
        pill_txt = f"🔥 PEAK DEMAND (+{pct_change}% / {dyn_status['multiplier']:.2f}×)"
    elif dyn_status["mode"] == "offpeak":
        pill_cls = "eco-pill-offpeak"
        pill_txt = f"🌅 LOW DEMAND / HAPPY HOUR ({pct_change}% / {dyn_status['multiplier']:.2f}×)"
    else:
        pill_cls = "eco-pill-std"
        pill_txt = "💡 NORMAL DEMAND (Standard 1.00×)"

    # Uber-inspired split 3D hero banner
    st.markdown(
        f"""
        <div class="eco-hero-grid">
            <div class="eco-hero-left">
                <div class="eco-hero-eyebrow">⚡ EcoRide Live Command Center</div>
                <div class="eco-hero-title">Go anywhere with EcoRide.</div>
                <p class="eco-hero-sub">
                    Smart Rentals. Greener Journeys. Real-time fleet availability, dynamic surge &amp; happy-hour pricing,
                    loyalty rewards, and interactive two-wheeler routes.
                </p>
            </div>
            <div class="eco-hero-right">
                <div>
                    <div class="eco-hero-stat-label">Live Realised Revenue</div>
                    <div class="eco-hero-stat-big">{format_inr(analytics['total_realised_revenue'])}</div>
                    <div style="font-size:0.82rem;color:#52525B;">
                        <strong>{fleet['available']}</strong> of <strong>{fleet['total']}</strong> bikes ready right now
                    </div>
                </div>
                <span class="eco-hero-stat-pill {pill_cls}">{pill_txt}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Quick action strip
    qa_col1, qa_col2, qa_col3 = st.columns([1, 1, 1])
    with qa_col1:
        if st.button("➕ Add Bike", type="primary", width="stretch", key="dash_add_bike"):
            navigate_to("A. Bike Inventory", {"inventory_tab": "Add Bike"})
    with qa_col2:
        if st.button("👤 Register Customer", width="stretch", key="dash_add_customer"):
            navigate_to("B. Rental Processing", {"rental_tab": "Customers"})
    with qa_col3:
        if st.button("📝 New Booking", width="stretch", key="dash_new_booking"):
            navigate_to("B. Rental Processing", {"rental_tab": "New Booking"})

    st.markdown("<div style='height: 0.4rem'></div>", unsafe_allow_html=True)

    # Row 1: Fleet KPIs (cloud gray & charcoal-tinted neutral palette)
    r1 = st.columns(4)
    with r1[0]:
        render_kpi_card("Total Bikes", str(fleet["total"]), f"{fleet['booked']} currently booked", "🚲", "#18181B", "rgba(228, 228, 231, 0.90)")
    with r1[1]:
        render_kpi_card("Available Bikes", str(fleet["available"]), "Ready for immediate rental", "✅", "#27272A", "rgba(212, 212, 216, 0.90)")
    with r1[2]:
        render_kpi_card("Currently Rented", str(fleet["rented"]), "Active rides on the road", "🛣️", "#3F3F46", "rgba(228, 228, 231, 0.90)")
    with r1[3]:
        render_kpi_card("Under Maintenance", str(fleet["maintenance"]), "Excluded from bookings", "🔧", "#52525B", "rgba(212, 212, 216, 0.90)")

    st.markdown("<div style='height: 0.5rem'></div>", unsafe_allow_html=True)

    # Row 2: Business KPIs (cloud gray & charcoal-tinted neutral palette)
    r2 = st.columns(4)
    with r2[0]:
        render_kpi_card("Registered Customers", str(len(customers)), "Stored in customers.json", "👥", "#27272A", "rgba(212, 212, 216, 0.90)")
    with r2[1]:
        render_kpi_card("Active / Upcoming", str(analytics["active_upcoming_count"]), "Confirmed & Active bookings", "📅", "#3F3F46", "rgba(228, 228, 231, 0.90)")
    with r2[2]:
        render_kpi_card("Completed Rentals", str(analytics["total_completed_rentals"]), f"{analytics['cancelled_bookings_count']} cancelled excluded", "🏁", "#18181B", "rgba(212, 212, 216, 0.90)")
    with r2[3]:
        render_kpi_card(
            "Realised Revenue",
            format_inr(analytics["total_realised_revenue"]),
            f"Pending: {format_inr(analytics['pending_revenue'])}",
            "💰",
            "#18181B",
            "rgba(228, 228, 231, 0.92)",
        )

    st.markdown("<div style='height: 0.8rem'></div>", unsafe_allow_html=True)

    # Charts row
    c_left, c_right = st.columns([1.45, 1.0])
    with c_left:
        with st.container(border=True):
            monthly_df = analytics["monthly_stats"]
            if monthly_df.empty or (monthly_df["total_revenue"].sum() == 0 and monthly_df["completed_rentals"].sum() == 0):
                render_empty_state(
                    "No Monthly Revenue Yet",
                    "Complete and mark rentals as Paid to see monthly revenue trends here.",
                    "📈",
                )
            else:
                fig_rev = px.bar(
                    monthly_df,
                    x="month",
                    y="total_revenue",
                    text=monthly_df["total_revenue"].map(lambda v: format_inr(v)),
                    labels={"month": "Month", "total_revenue": "Revenue (INR)"},
                    color_discrete_sequence=[BRAND_PRIMARY],
                )
                fig_rev.update_traces(textposition="outside", cliponaxis=False)
                apply_plotly_theme(fig_rev, height=340, title="Monthly Realised Revenue (INR)", show_legend=False)
                fig_rev.update_xaxes(type="category")
                fig_rev.update_yaxes(tickprefix="₹")
                st.plotly_chart(fig_rev, width="stretch")

    with c_right:
        with st.container(border=True):
            if not bikes:
                render_empty_state(
                    "No Bikes in Inventory",
                    "Add bikes in Module A or load the demo dataset from Module D.",
                    "🚲",
                )
            else:
                status_df = pd.DataFrame(
                    [
                        {"Status": "Available", "Count": fleet["available"]},
                        {"Status": "Booked", "Count": fleet["booked"]},
                        {"Status": "Rented", "Count": fleet["rented"]},
                        {"Status": "Maintenance", "Count": fleet["maintenance"]},
                    ]
                )
                status_df = status_df[status_df["Count"] > 0]
                fig_fleet = px.pie(
                    status_df,
                    names="Status",
                    values="Count",
                    hole=0.52,
                    color="Status",
                    color_discrete_map={
                        "Available": BRAND_ACCENT,
                        "Booked": AMBER,
                        "Rented": BLUE,
                        "Maintenance": RED,
                    },
                )
                fig_fleet.update_traces(textinfo="value+percent", textposition="inside")
                apply_plotly_theme(fig_fleet, height=340, title="Fleet Availability Breakdown", show_legend=True)
                fig_fleet.update_layout(margin=dict(l=16, r=16, t=54, b=66))
                st.plotly_chart(fig_fleet, width="stretch")

    # Recent Bookings Table
    with st.container(border=True):
        st.markdown(
            '<p class="eco-card-title">Recent Bookings</p>'
            '<p class="eco-card-desc">Latest 8 reservations and rental lifecycle records across bookings.json and transactions.json.</p>',
            unsafe_allow_html=True,
        )
        enriched = get_enriched_bookings(bookings, customers, bikes, transactions)
        if not enriched:
            render_empty_state(
                "No Bookings Found",
                "Create your first booking using the 'New Booking' quick action above.",
                "🗓️",
            )
        else:
            recent_df = pd.DataFrame(enriched[:8])
            display_df = recent_df[
                [
                    "booking_id",
                    "customer_name",
                    "bike_id",
                    "bike_model",
                    "start_time",
                    "duration_hours",
                    "estimated_charge",
                    "booking_status",
                    "payment_status",
                ]
            ].copy()
            display_df["estimated_charge"] = display_df["estimated_charge"].map(format_inr)
            display_df.columns = [
                "Booking ID",
                "Customer",
                "Bike ID",
                "Model",
                "Start Time",
                "Hours",
                "Charge",
                "Booking Status",
                "Payment",
            ]
            st.dataframe(display_df, width="stretch", hide_index=True)
