"""Module A UI: Bike Inventory Management."""

from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import streamlit as st

from modules.constants import (
    BIKE_CATEGORIES,
    BIKE_STATUSES,
    format_inr,
)
from modules.inventory import (
    add_bike,
    filter_bikes,
    find_bike_by_id,
    get_blocking_bookings_for_bike,
    get_category_availability_stats,
    get_fleet_summary,
    get_unavailable_bikes,
    search_bikes,
    update_bike,
)
from modules.rentals import generate_next_id
from modules.storage import StorageError, save_bikes
from views.styles import (
    AMBER,
    BLUE,
    BRAND_ACCENT,
    RED,
    apply_plotly_theme,
    render_empty_state,
    render_kpi_card,
    render_page_header,
)


def _format_bike_df(records: list[dict[str, Any]]) -> pd.DataFrame:
    df = pd.DataFrame(records)
    if df.empty:
        return df
    out = df[["bike_id", "model", "category", "price_per_hour", "status"]].copy()
    out["price_per_hour"] = out["price_per_hour"].map(format_inr)
    out.columns = ["Bike ID", "Model", "Category", "Rate / Hour", "Status"]
    return out


def render_bike_inventory(state: dict[str, Any]) -> None:
    """Render all five required sections of Module A: Bike Inventory."""
    bikes = state["bikes"]
    bookings = state["bookings"]

    render_page_header(
        "Module A — Bike Inventory Management",
        "Manage EcoRide bikes stored in data/bikes.csv. Enforces unique IDs, non-negative prices, and booking-safe status rules.",
        icon="🚲",
    )

    tab_labels = [
        "📋 View Inventory",
        "➕ Add Bike",
        "🔍 Search Bikes",
        "✏️ Update Bike",
        "📊 Availability Overview",
    ]
    preferred = st.session_state.pop("inventory_tab", None)
    default_tab_map = {
        "Add Bike": 1,
        "Search Bikes": 2,
        "Update Bike": 3,
        "Availability Overview": 4,
    }
    if preferred in default_tab_map:
        st.info(f"Quick Action: open the **{tab_labels[default_tab_map[preferred]]}** tab below.")

    tabs = st.tabs(tab_labels)

    # 1. VIEW INVENTORY
    with tabs[0]:
        st.markdown("#### All Bikes in Fleet")
        f1, f2, f3, f4 = st.columns([1.4, 1.0, 1.0, 1.0])
        with f1:
            q = st.text_input("Quick filter (ID or model)", key="inv_view_q", placeholder="e.g. BK-101 or Ather")
        all_categories = sorted(set(BIKE_CATEGORIES) | {b.get("category", "") for b in bikes if b.get("category")})
        with f2:
            cat_filter = st.selectbox("Category", ["All"] + all_categories, key="inv_view_cat")
        with f3:
            status_filter = st.selectbox("Status", ["All"] + BIKE_STATUSES, key="inv_view_status")
        with f4:
            sort_opt = st.selectbox(
                "Sort by",
                ["Bike ID (A–Z)", "Price (Low–High)", "Price (High–Low)", "Model (A–Z)", "Status"],
                key="inv_view_sort",
            )

        filtered = filter_bikes(bikes, category=cat_filter, status=status_filter, search_query=q)
        if sort_opt == "Bike ID (A–Z)":
            filtered.sort(key=lambda x: str(x["bike_id"]).lower())
        elif sort_opt == "Price (Low–High)":
            filtered.sort(key=lambda x: float(x["price_per_hour"]))
        elif sort_opt == "Price (High–Low)":
            filtered.sort(key=lambda x: float(x["price_per_hour"]), reverse=True)
        elif sort_opt == "Model (A–Z)":
            filtered.sort(key=lambda x: str(x["model"]).lower())
        elif sort_opt == "Status":
            filtered.sort(key=lambda x: (str(x["status"]), str(x["bike_id"])))

        st.caption(f"Showing **{len(filtered)}** of **{len(bikes)}** bikes from `data/bikes.csv`.")
        if not bikes:
            render_empty_state(
                "Inventory Is Empty",
                "Add a bike using the 'Add Bike' tab or load demo data in Reports & Data.",
                "🚲",
            )
        elif not filtered:
            render_empty_state(
                "No Matching Bikes",
                "Adjust your search query or category/status filters.",
                "🔎",
            )
        else:
            st.dataframe(_format_bike_df(filtered), width="stretch", hide_index=True)

    # 2. ADD BIKE
    with tabs[1]:
        st.markdown("#### Register a New Bike")
        suggested_id = generate_next_id(bikes, "bike_id", "BK-", start=101)
        with st.form("add_bike_form", clear_on_submit=True):
            c1, c2 = st.columns(2)
            with c1:
                bike_id = st.text_input("Bike ID *", value=suggested_id, help="Must be unique (case-insensitive).")
                category = st.selectbox("Type / Category *", BIKE_CATEGORIES)
                status = st.selectbox(
                    "Initial Availability Status",
                    ["Available", "Maintenance"],
                    help="New bikes typically start as Available or Maintenance. Booked/Rented are managed by bookings.",
                )
            with c2:
                model = st.text_input("Bike Model *", placeholder="e.g. Ather 450S or Trek Dual Sport")
                price = st.number_input(
                    "Rental Price per Hour (INR) *",
                    min_value=0.0,
                    value=100.0,
                    step=5.0,
                    format="%.2f",
                )
            submitted = st.form_submit_button("➕ Add Bike to Inventory", type="primary")
            if submitted:
                try:
                    new_bike = add_bike(bikes, bike_id, model, category, price, status)
                    save_bikes(bikes)
                    st.success(
                        f"Added **{new_bike['bike_id']} — {new_bike['model']}** "
                        f"({new_bike['category']}, {format_inr(new_bike['price_per_hour'])}/hr, {new_bike['status']}) "
                        "and saved to `data/bikes.csv`."
                    )
                    st.rerun()
                except (ValueError, StorageError) as exc:
                    st.error(str(exc))

    # 3. SEARCH BIKES
    with tabs[2]:
        st.markdown("#### Search Bikes by Exact ID or Partial Model Name")
        st.caption("Matching ignores letter case. Example: `bk-101` matches exact Bike ID `BK-101`; `ather` matches all models containing `Ather`.")
        s_col1, s_col2 = st.columns([3, 1])
        with s_col1:
            search_query = st.text_input(
                "Enter exact Bike ID or partial model name",
                placeholder="e.g. BK-104 or Lectro",
                key="inv_dedicated_search",
            )
        with s_col2:
            st.write("")
            st.write("")
            st.button("🔍 Search", width="stretch", key="inv_search_btn")

        if not search_query.strip():
            render_empty_state(
                "Ready to Search",
                "Type an exact Bike ID (e.g., BK-101) or part of a model name (e.g., Honda) above.",
                "🔍",
            )
        else:
            hits = search_bikes(bikes, search_query)
            if not hits:
                render_empty_state(
                    "No Bikes Found",
                    f"No bike matched exact ID or partial model name '{search_query.strip()}'.",
                    "🚫",
                )
            else:
                st.success(f"Found **{len(hits)}** matching bike(s).")
                st.dataframe(_format_bike_df(hits), width="stretch", hide_index=True)

    # 4. UPDATE BIKE
    with tabs[3]:
        st.markdown("#### Update Existing Bike Details")
        if not bikes:
            render_empty_state("No Bikes to Edit", "Add a bike first before updating inventory details.", "✏️")
        else:
            options = [f"{b['bike_id']} — {b['model']} ({b['status']})" for b in bikes]
            selected_label = st.selectbox("Select bike to edit", options, key="edit_bike_select")
            selected_id = selected_label.split(" — ")[0]
            bike = find_bike_by_id(bikes, selected_id)

            if bike:
                blockers = get_blocking_bookings_for_bike(bike["bike_id"], bookings)
                if blockers["active"] or blockers["confirmed_overlapping"] or blockers["confirmed_upcoming"]:
                    blocker_lines = []
                    for grp_label, grp in [
                        ("Active rental", blockers["active"]),
                        ("Overlapping confirmed booking", blockers["confirmed_overlapping"]),
                        ("Upcoming confirmed booking", blockers["confirmed_upcoming"]),
                    ]:
                        for b in grp:
                            blocker_lines.append(f"{grp_label}: **{b['booking_id']}** ({b['start_time']} → {b['end_time']})")
                    st.warning(
                        "🔒 Booking lock active for this bike — marking it **Available** is blocked until these bookings are completed or cancelled:\n\n- "
                        + "\n- ".join(blocker_lines)
                    )

                cat_list = list(dict.fromkeys(BIKE_CATEGORIES + [bike["category"]]))
                with st.form("edit_bike_form"):
                    ec1, ec2 = st.columns(2)
                    with ec1:
                        st.text_input("Bike ID (immutable)", value=bike["bike_id"], disabled=True)
                        new_category = st.selectbox(
                            "Type / Category *",
                            cat_list,
                            index=cat_list.index(bike["category"]),
                        )
                        new_status = st.selectbox(
                            "Availability Status *",
                            BIKE_STATUSES,
                            index=BIKE_STATUSES.index(bike["status"]) if bike["status"] in BIKE_STATUSES else 0,
                        )
                    with ec2:
                        new_model = st.text_input("Bike Model *", value=bike["model"])
                        new_price = st.number_input(
                            "Rental Price per Hour (INR) *",
                            min_value=0.0,
                            value=float(bike["price_per_hour"]),
                            step=5.0,
                            format="%.2f",
                        )

                    save_clicked = st.form_submit_button("💾 Save Bike Updates", type="primary")
                    if save_clicked:
                        try:
                            updated = update_bike(
                                bikes,
                                bike_id=bike["bike_id"],
                                model=new_model,
                                category=new_category,
                                price_per_hour=new_price,
                                status=new_status,
                                bookings=bookings,
                            )
                            save_bikes(bikes)
                            st.success(
                                f"Updated **{updated['bike_id']} — {updated['model']}** "
                                f"({format_inr(updated['price_per_hour'])}/hr, {updated['status']}) in `data/bikes.csv`."
                            )
                            st.rerun()
                        except (ValueError, StorageError) as exc:
                            st.error(str(exc))

    # 5. AVAILABILITY OVERVIEW
    with tabs[4]:
        st.markdown("#### Fleet & Category Availability Overview")
        fleet = get_fleet_summary(bikes)
        k1, k2, k3, k4 = st.columns(4)
        with k1:
            render_kpi_card("Available", str(fleet["available"]), "Ready to book", "✅", BRAND_ACCENT)
        with k2:
            render_kpi_card("Booked", str(fleet["booked"]), "Reserved for upcoming slots", "📅", AMBER)
        with k3:
            render_kpi_card("Rented", str(fleet["rented"]), "Out on active trips", "🛣️", BLUE)
        with k4:
            render_kpi_card("Maintenance", str(fleet["maintenance"]), "Unavailable for service", "🔧", RED)

        st.markdown("<div style='height:0.6rem'></div>", unsafe_allow_html=True)

        cat_df = get_category_availability_stats(bikes)
        if cat_df.empty:
            render_empty_state(
                "No Category Data Yet",
                "Add bikes to inspect type-wise availability statistics.",
                "📊",
            )
        else:
            c_left, c_right = st.columns([1.15, 1.0])
            with c_left:
                st.markdown("**Type-Wise Availability Statistics**")
                display_cat = cat_df.copy()
                display_cat.columns = [
                    "Category",
                    "Total Bikes",
                    "Available",
                    "Booked",
                    "Rented",
                    "Maintenance",
                    "Total Unavailable",
                ]
                st.dataframe(display_cat, width="stretch", hide_index=True)

            with c_right:
                melted = cat_df.melt(
                    id_vars="category",
                    value_vars=["available", "booked", "rented", "maintenance"],
                    var_name="Status",
                    value_name="Count",
                )
                melted["Status"] = melted["Status"].str.title()
                fig = px.bar(
                    melted,
                    x="category",
                    y="Count",
                    color="Status",
                    barmode="stack",
                    color_discrete_map={
                        "Available": BRAND_ACCENT,
                        "Booked": AMBER,
                        "Rented": BLUE,
                        "Maintenance": RED,
                    },
                    labels={"category": "Bike Category", "Count": "Number of Bikes"},
                )
                apply_plotly_theme(fig, height=370, title="Availability by Category", show_legend=True)
                fig.update_layout(
                    margin=dict(l=36, r=20, t=54, b=105),
                    legend=dict(orientation="h", yanchor="top", y=-0.36, xanchor="center", x=0.5, title_text=""),
                )
                fig.update_xaxes(tickangle=-25)
                st.plotly_chart(fig, width="stretch")

        # Unavailable bikes split clearly by status
        st.markdown("#### Unavailable Bikes (Booked vs Rented vs Maintenance)")
        unavail = get_unavailable_bikes(bikes)
        if not unavail:
            st.success("All bikes in the fleet are currently **Available**!")
        else:
            uc1, uc2, uc3 = st.columns(3)
            for col, status_name, icon in [
                (uc1, "Booked", "📅"),
                (uc2, "Rented", "🛣️"),
                (uc3, "Maintenance", "🔧"),
            ]:
                subset = [b for b in unavail if b["status"] == status_name]
                with col:
                    st.markdown(f"**{icon} {status_name} ({len(subset)})**")
                    if not subset:
                        st.caption(f"No bikes currently {status_name.lower()}.")
                    else:
                        sub_df = _format_bike_df(subset)[["Bike ID", "Model", "Rate / Hour"]]
                        st.dataframe(sub_df, width="stretch", hide_index=True)
