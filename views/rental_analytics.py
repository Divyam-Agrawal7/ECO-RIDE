"""Module C UI: Rental Analytics Dashboard."""

from __future__ import annotations

from datetime import date
from typing import Any

import plotly.express as px
import streamlit as st

from modules.analytics import compute_analytics
from modules.constants import format_inr, parse_datetime
from views.styles import (
    BRAND_ACCENT,
    BRAND_PRIMARY,
    BRAND_TEAL,
    apply_plotly_theme,
    render_empty_state,
    render_kpi_card,
    render_page_header,
)


def _get_booking_date_bounds(bookings: list[dict[str, Any]]) -> tuple[date, date]:
    dates: list[date] = []
    for b in bookings:
        try:
            dates.append(parse_datetime(b["start_time"]).date())
        except (KeyError, ValueError):
            continue
    if not dates:
        today = date.today()
        return today, today
    return min(dates), max(dates)


def render_rental_analytics(state: dict[str, Any]) -> None:
    """Render Module C analytics dashboard with live charts and date filters."""
    bikes = state["bikes"]
    customers = state["customers"]
    bookings = state["bookings"]
    transactions = state["transactions"]

    render_page_header(
        "Module C — Rental Analytics",
        "Interactive insights computed dynamically from persisted records. Cancelled, Pending, and Failed transactions are excluded from realised revenue.",
        icon="📊",
    )

    if not bookings:
        render_empty_state(
            "No Rental Data Available",
            "Create bookings or load the demo dataset in Reports & Data to populate analytics charts.",
            "📉",
        )
        return

    min_d, max_d = _get_booking_date_bounds(bookings)

    # Date filter toolbar
    with st.container():
        fc1, fc2, fc3 = st.columns([1.2, 1.2, 1.6])
        with fc1:
            start_filter = st.date_input("Start Date Filter", value=min_d, key="an_start_date")
        with fc2:
            end_filter = st.date_input("End Date Filter", value=max_d, key="an_end_date")
        with fc3:
            st.markdown(
                "<div style='padding-top:1.6rem;font-size:0.84rem;color:#475569;'>"
                "<strong>Metric rule:</strong> Realised Revenue counts only <code>Completed</code> bookings with <code>Paid</code> transactions.</div>",
                unsafe_allow_html=True,
            )

    if start_filter > end_filter:
        st.error("Start Date cannot be after End Date. Please adjust the date range.")
        return

    analytics = compute_analytics(
        bikes, customers, bookings, transactions, start_date=start_filter, end_date=end_filter
    )

    if analytics["total_completed_rentals"] == 0:
        render_empty_state(
            "No Completed Rentals in This Date Range",
            f"Found {analytics['scoped_bookings_count']} booking(s) between {start_filter} and {end_filter}, "
            "but none are marked Completed yet. Expand the date filter or complete a rental in Module B.",
            "📅",
        )

    popular_cats = analytics["popular_categories"]
    popular_cat_label = ", ".join(popular_cats) if popular_cats else "N/A"
    popular_cat_sub = (
        f"Tied top ({len(popular_cats)} categories)"
        if len(popular_cats) > 1
        else "By completed rental count"
    )

    # KPI Row
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card(
            "Realised Revenue",
            format_inr(analytics["total_realised_revenue"]),
            f"Pending (excluded): {format_inr(analytics['pending_revenue'])}",
            "💰",
            BRAND_PRIMARY,
        )
    with k2:
        render_kpi_card(
            "Completed Rentals",
            str(analytics["total_completed_rentals"]),
            f"{analytics['cancelled_bookings_count']} cancelled excluded",
            "🏁",
            BRAND_ACCENT,
        )
    with k3:
        render_kpi_card(
            "Avg Rental Duration",
            f"{analytics['avg_rental_duration']:.2f} hrs",
            "Across completed rentals",
            "⏱️",
            BRAND_TEAL,
        )
    with k4:
        render_kpi_card(
            "Most Popular Category",
            popular_cat_label,
            popular_cat_sub,
            "🏆",
            BRAND_PRIMARY,
        )

    st.markdown("<div style='height:0.65rem'></div>", unsafe_allow_html=True)

    # Row 1: Top 3 Bikes & Category Popularity
    ch1, ch2 = st.columns(2)
    with ch1:
        top_df = analytics["top_bikes"]
        if top_df.empty:
            render_empty_state("No Top Bikes Yet", "Complete rentals to rank top-performing bikes.", "🥇")
        else:
            plot_top = top_df.copy()
            plot_top["label"] = plot_top["bike_id"] + " • " + plot_top["model"]
            fig_top = px.bar(
                plot_top,
                x="label",
                y="completed_rentals",
                text="completed_rentals",
                hover_data=["category", "total_hours", "realised_revenue"],
                labels={"label": "Bike", "completed_rentals": "Completed Rentals"},
                color_discrete_sequence=[BRAND_PRIMARY],
            )
            fig_top.update_traces(textposition="outside", cliponaxis=False)
            apply_plotly_theme(fig_top, height=340, title="Top 3 Most-Rented Bikes", show_legend=False)
            st.plotly_chart(fig_top, width="stretch")
            if analytics["top_bikes_has_ties"]:
                st.caption("ℹ️ Tie detected: tied bikes are ordered by realised revenue descending, then Bike ID.")

    with ch2:
        cat_df = analytics["category_stats"]
        if cat_df.empty:
            render_empty_state("No Category Data", "Complete rentals to compare bike categories.", "🏷️")
        else:
            fig_cat = px.bar(
                cat_df,
                x="category",
                y="completed_rentals",
                text="completed_rentals",
                hover_data=["total_hours", "realised_revenue"],
                labels={"category": "Bike Category", "completed_rentals": "Completed Rentals"},
                color="category",
            )
            fig_cat.update_traces(textposition="outside", cliponaxis=False)
            apply_plotly_theme(fig_cat, height=340, title="Bike Category Popularity", show_legend=False)
            st.plotly_chart(fig_cat, width="stretch")

    # Row 2: Monthly Trends
    m_df = analytics["monthly_stats"]
    if not m_df.empty:
        mc1, mc2 = st.columns(2)
        with mc1:
            fig_m_cnt = px.line(
                m_df,
                x="month",
                y="completed_rentals",
                markers=True,
                text="completed_rentals",
                labels={"month": "Month", "completed_rentals": "Completed Rentals"},
                color_discrete_sequence=[BRAND_TEAL],
            )
            fig_m_cnt.update_traces(textposition="top center", line=dict(width=3))
            apply_plotly_theme(fig_m_cnt, height=330, title="Monthly Completed Rentals", show_legend=False)
            fig_m_cnt.update_xaxes(type="category")
            fig_m_cnt.update_yaxes(dtick=1, rangemode="tozero")
            st.plotly_chart(fig_m_cnt, width="stretch")

        with mc2:
            fig_m_rev = px.bar(
                m_df,
                x="month",
                y="total_revenue",
                text=m_df["total_revenue"].map(format_inr),
                labels={"month": "Month", "total_revenue": "Revenue (INR)"},
                color_discrete_sequence=[BRAND_ACCENT],
            )
            fig_m_rev.update_traces(textposition="outside", cliponaxis=False)
            apply_plotly_theme(fig_m_rev, height=330, title="Monthly Revenue (INR)", show_legend=False)
            fig_m_rev.update_xaxes(type="category")
            fig_m_rev.update_yaxes(tickprefix="₹")
            st.plotly_chart(fig_m_rev, width="stretch")

    # Frequent customers table & full bike ranking
    tc1, tc2 = st.columns([1.2, 1.0])
    with tc1:
        st.markdown("#### Frequent Customers (By Completed Rentals)")
        cust_df = analytics["frequent_customers"]
        if cust_df.empty:
            render_empty_state("No Customer Activity", "Complete rentals to populate the leaderboard.", "👥")
        else:
            disp_c = cust_df.copy()
            disp_c["total_spend"] = disp_c["total_spend"].map(format_inr)
            disp_c.columns = ["Rank", "Customer ID", "Full Name", "Completed Rentals", "Total Hours", "Realised Spend"]
            st.dataframe(disp_c, width="stretch", hide_index=True)

    with tc2:
        st.markdown("#### Top 3 Bikes Summary")
        if top_df.empty:
            render_empty_state("No Bike Rankings", "Complete rentals to view the top 3 bikes.", "🚲")
        else:
            disp_b = top_df[["rank", "bike_id", "model", "completed_rentals", "realised_revenue"]].copy()
            disp_b["realised_revenue"] = disp_b["realised_revenue"].map(format_inr)
            disp_b.columns = ["Rank", "Bike ID", "Model", "Rentals", "Revenue"]
            st.dataframe(disp_b, width="stretch", hide_index=True)

    with st.expander("📘 Metric Definitions & Formulas"):
        st.markdown(
            """
            - **Realised Revenue:** Sum of `transaction.amount` where `booking.status == "Completed"` **and** `transaction.payment_status == "Paid"`.
            - **Pending Revenue:** Uncollected amount on non-cancelled bookings (shown for reference, **not** included in Realised Revenue).
            - **Cancelled Bookings:** Never contribute to completed counts or realised revenue.
            - **Top 3 Most-Rented Bikes:** Ranked by completed rental count descending, tie-broken by realised revenue descending, then Bike ID.
            - **Most Popular Category:** Category with the highest completed rental count (lists all tied categories).
            - **Average Rental Duration:** Mean of `duration_hours` across completed rentals in the selected date window.
            """
        )
