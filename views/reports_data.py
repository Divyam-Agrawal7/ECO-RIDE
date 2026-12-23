"""Module D UI: Reports & Data Management (CSV/JSON persistence, exports, demo reset)."""

from __future__ import annotations

from typing import Any

import pandas as pd
import streamlit as st

from modules.constants import format_inr
from modules.demo_data import reset_to_demo_data
from modules.reports import (
    build_monthly_report_json_payload,
    dataframe_to_csv_bytes,
    generate_monthly_report,
    records_to_json_bytes,
)
from modules.storage import (
    StorageError,
    get_data_paths,
    load_all_data,
    save_all_data,
)
from views.styles import render_empty_state, render_page_header


def render_reports_data(state: dict[str, Any], reload_callback) -> None:
    """Render Module D: Storage status, manual save/reload, monthly reports, exports, demo reset."""
    bikes = state["bikes"]
    customers = state["customers"]
    bookings = state["bookings"]
    transactions = state["transactions"]

    render_page_header(
        "Module D — Reports & Data Management",
        "Manage the four separated local storage files (CSV & JSON), generate monthly reports, and export filtered CSV/JSON files.",
        icon="💾",
    )

    tabs = st.tabs(
        [
            "📈 Monthly Reports & Export",
            "🗄️ Data Files & Persistence",
            "🔄 Demo Environment",
        ]
    )

    # 1. MONTHLY REPORTS & EXPORT
    with tabs[0]:
        st.markdown("#### Generate Monthly Rental & Revenue Report")
        all_months = sorted({str(b.get("start_time", ""))[:7] for b in bookings if len(str(b.get("start_time", ""))) >= 7})
        rc1, rc2 = st.columns([1.2, 1.0])
        with rc1:
            selected_month = st.selectbox("Filter by Month", ["All"] + all_months, key="rep_month")
        with rc2:
            include_cats = st.checkbox("Include category-wise summary breakdown", value=True, key="rep_cats")

        report = generate_monthly_report(
            bikes=bikes,
            customers=customers,
            bookings=bookings,
            transactions=transactions,
            selected_month=selected_month,
            include_categories=include_cats,
        )

        totals = report["totals"]
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Months Covered", totals["months_covered"])
        m2.metric("Completed Rentals", totals["completed_rentals"])
        m3.metric("Total Realised Revenue", format_inr(totals["total_revenue"]))
        m4.metric("Avg Duration (hrs)", f"{totals['avg_duration_hours']:.2f}")

        summary_df = report["summary_df"]
        if summary_df.empty:
            render_empty_state(
                "No Monthly Data Found",
                "Complete rentals (or switch the month filter to 'All') to generate a monthly report.",
                "📄",
            )
        else:
            disp_sum = summary_df.copy()
            disp_sum["total_revenue"] = disp_sum["total_revenue"].map(format_inr)
            disp_sum.columns = [
                "Month",
                "Completed Rentals",
                "Total Realised Revenue",
                "Avg Duration (hrs)",
                "Cancelled Rentals",
            ]
            st.markdown("##### Monthly Summary")
            st.dataframe(disp_sum, width="stretch", hide_index=True)

            if include_cats and not report["category_df"].empty:
                st.markdown("##### Category-Wise Monthly Breakdown")
                disp_cat = report["category_df"].copy()
                disp_cat["revenue"] = disp_cat["revenue"].map(format_inr)
                disp_cat.columns = ["Month", "Category", "Completed Rentals", "Realised Revenue"]
                st.dataframe(disp_cat, width="stretch", hide_index=True)

            # Export buttons
            st.markdown("##### Export Filtered Report")
            suffix = selected_month if selected_month != "All" else "all_months"
            json_payload = build_monthly_report_json_payload(report, include_categories=include_cats)

            e1, e2, e3 = st.columns(3)
            with e1:
                if st.download_button(
                    "⬇️ Summary CSV",
                    data=dataframe_to_csv_bytes(summary_df),
                    file_name=f"ecoride_monthly_report_{suffix}.csv",
                    mime="text/csv",
                    width="stretch",
                ):
                    st.success(f"Exported `ecoride_monthly_report_{suffix}.csv`.")
            with e2:
                if st.download_button(
                    "⬇️ Report JSON",
                    data=records_to_json_bytes(json_payload),
                    file_name=f"ecoride_monthly_report_{suffix}.json",
                    mime="application/json",
                    width="stretch",
                ):
                    st.success(f"Exported `ecoride_monthly_report_{suffix}.json`.")
            with e3:
                if include_cats and not report["category_df"].empty:
                    if st.download_button(
                        "⬇️ Category CSV",
                        data=dataframe_to_csv_bytes(report["category_df"]),
                        file_name=f"ecoride_category_report_{suffix}.csv",
                        mime="text/csv",
                        width="stretch",
                    ):
                        st.success(f"Exported `ecoride_category_report_{suffix}.csv`.")

    # 2. DATA FILES & PERSISTENCE
    with tabs[1]:
        st.markdown("#### Separated Local Data Files")
        paths = get_data_paths()
        file_rows = []
        specs = [
            ("bikes", "CSV", len(bikes), "Bike inventory"),
            ("customers", "JSON", len(customers), "Customer directory"),
            ("bookings", "JSON", len(bookings), "Reservations & lifecycle"),
            ("transactions", "JSON", len(transactions), "Charges & payment status"),
        ]
        for key, fmt, count, desc in specs:
            p = paths[key]
            size_kb = f"{p.stat().st_size / 1024:.2f} KB" if p.exists() else "Missing"
            file_rows.append(
                {
                    "File": f"data/{p.name}",
                    "Format": fmt,
                    "Records": count,
                    "Size": size_kb,
                    "Purpose": desc,
                }
            )
        st.dataframe(pd.DataFrame(file_rows), width="stretch", hide_index=True)

        a1, a2 = st.columns(2)
        with a1:
            if st.button("💾 Save All Data to Disk", type="primary", width="stretch"):
                try:
                    saved = save_all_data(bikes, customers, bookings, transactions)
                    names = ", ".join(p.name for p in saved.values())
                    st.success(f"Successfully persisted all 4 files: {names}.")
                except StorageError as exc:
                    st.error(str(exc))
        with a2:
            if st.button("🔁 Reload Data from Disk", width="stretch"):
                try:
                    loaded = reload_callback()
                    if loaded["warnings"]:
                        for w in loaded["warnings"]:
                            st.warning(w)
                    st.success(
                        f"Reloaded {len(loaded['bikes'])} bikes, {len(loaded['customers'])} customers, "
                        f"{len(loaded['bookings'])} bookings, and {len(loaded['transactions'])} transactions."
                    )
                    st.rerun()
                except StorageError as exc:
                    st.error(str(exc))

        st.markdown("##### Direct File Downloads (All 4 Separated Data Files)")
        d1, d2, d3, d4 = st.columns(4)
        with d1:
            st.download_button(
                "📄 bikes.csv",
                data=dataframe_to_csv_bytes(pd.DataFrame(bikes)),
                file_name="bikes.csv",
                mime="text/csv",
                width="stretch",
            )
        with d2:
            st.download_button(
                "📄 customers.json",
                data=records_to_json_bytes(customers),
                file_name="customers.json",
                mime="application/json",
                width="stretch",
            )
        with d3:
            st.download_button(
                "📄 bookings.json",
                data=records_to_json_bytes(bookings),
                file_name="bookings.json",
                mime="application/json",
                width="stretch",
            )
        with d4:
            st.download_button(
                "📄 transactions.json",
                data=records_to_json_bytes(transactions),
                file_name="transactions.json",
                mime="application/json",
                width="stretch",
            )

        with st.expander("Preview Raw File Contents"):
            preview_choice = st.selectbox(
                "Select file to preview",
                ["bikes.csv", "customers.json", "bookings.json", "transactions.json"],
            )
            key_map = {
                "bikes.csv": "bikes",
                "customers.json": "customers",
                "bookings.json": "bookings",
                "transactions.json": "transactions",
            }
            target_path = paths[key_map[preview_choice]]
            if target_path.exists():
                content = target_path.read_text(encoding="utf-8")
                lang = "csv" if preview_choice.endswith(".csv") else "json"
                st.code(content, language=lang)
            else:
                st.warning(f"{preview_choice} does not exist yet.")

    # 3. DEMO ENVIRONMENT
    with tabs[2]:
        st.markdown("#### Resettable Demo Environment")
        st.info(
            "Normal application restarts **never** overwrite your saved data. "
            "Use the control below only when you want to explicitly reset all four data files "
            "to the labelled PES University Hackathon demo dataset."
        )
        confirm_reset = st.checkbox(
            "I understand this will replace all current records in bikes.csv, customers.json, bookings.json, and transactions.json with demo data."
        )
        c_rst, c_clr = st.columns(2)
        with c_rst:
            if st.button("🔄 Load / Reset Demo Data", type="primary", disabled=not confirm_reset, width="stretch"):
                try:
                    demo = reset_to_demo_data()
                    st.session_state["ecoride_data"] = {**demo, "warnings": []}
                    st.success(
                        f"Demo environment restored: {len(demo['bikes'])} bikes, {len(demo['customers'])} customers, "
                        f"{len(demo['bookings'])} bookings, {len(demo['transactions'])} transactions."
                    )
                    st.rerun()
                except StorageError as exc:
                    st.error(str(exc))
        with c_clr:
            if st.button("🧹 Clear All Records (Empty Start)", disabled=not confirm_reset, width="stretch"):
                try:
                    save_all_data([], [], [], [])
                    st.session_state["ecoride_data"] = {
                        "bikes": [],
                        "customers": [],
                        "bookings": [],
                        "transactions": [],
                        "warnings": [],
                    }
                    st.success("All four data files cleared to empty valid states to test empty-state UI.")
                    st.rerun()
                except StorageError as exc:
                    st.error(str(exc))
