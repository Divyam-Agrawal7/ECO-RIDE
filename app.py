"""EcoRide — Bike Rental & Transportation Management System.

Main Streamlit application entry point.
Brand: EcoRide | Tagline: Smart Rentals. Greener Journeys.
"""

from __future__ import annotations

import streamlit as st

from modules.storage import StorageError, load_all_data
from views.bike_inventory import render_bike_inventory
from views.dashboard import render_dashboard
from views.help_about import render_help_about
from views.rental_analytics import render_rental_analytics
from views.rental_processing import render_rental_processing
from views.reports_data import render_reports_data
from views.styles import inject_custom_css, render_brand_sidebar

NAV_ITEMS = [
    "🏠 Dashboard",
    "🚲 A. Bike Inventory",
    "📝 B. Rental Processing",
    "📊 C. Rental Analytics",
    "💾 D. Reports & Data",
    "ℹ️ Help / About",
]

NAV_KEY_TO_LABEL = {
    "Dashboard": NAV_ITEMS[0],
    "A. Bike Inventory": NAV_ITEMS[1],
    "B. Rental Processing": NAV_ITEMS[2],
    "C. Rental Analytics": NAV_ITEMS[3],
    "D. Reports & Data": NAV_ITEMS[4],
    "Help / About": NAV_ITEMS[5],
}


def _load_state() -> dict:
    """Load all four data files from disk into a fresh dictionary."""
    try:
        return load_all_data()
    except StorageError as exc:
        st.error(f"Storage Error: {exc}")
        return {
            "bikes": [],
            "customers": [],
            "bookings": [],
            "transactions": [],
            "warnings": [str(exc)],
        }


def _reload_into_session() -> dict:
    """Reload data from disk and store it in Streamlit session state."""
    loaded = _load_state()
    st.session_state["ecoride_data"] = loaded
    return loaded


def _navigate_to(section_name: str, extra_state: dict | None = None) -> None:
    """Programmatically switch sidebar navigation and optionally pre-set tab hints."""
    target_label = NAV_KEY_TO_LABEL.get(section_name, section_name)
    st.session_state["pending_nav"] = target_label
    if extra_state:
        for k, v in extra_state.items():
            st.session_state[k] = v
    st.rerun()


def main() -> None:
    st.set_page_config(
        page_title="EcoRide — Smart Rentals. Greener Journeys.",
        page_icon="🚲",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    inject_custom_css()
    render_brand_sidebar()

    # Initialize session data strictly from existing disk files (never overwrites with demo data).
    if "ecoride_data" not in st.session_state:
        st.session_state["ecoride_data"] = _load_state()

    # Apply quick-action navigation BEFORE instantiating the sidebar radio widget.
    if "pending_nav" in st.session_state:
        st.session_state["sidebar_nav"] = st.session_state.pop("pending_nav")
    if "sidebar_nav" not in st.session_state:
        st.session_state["sidebar_nav"] = NAV_ITEMS[0]

    selected_label = st.sidebar.radio(
        "Navigation",
        NAV_ITEMS,
        key="sidebar_nav",
        label_visibility="collapsed",
    )

    state = st.session_state["ecoride_data"]

    # Sidebar quick summary
    st.sidebar.markdown("---")
    st.sidebar.caption(
        f"**Live Data Snapshot**  \n"
        f"🚲 Bikes: **{len(state['bikes'])}**  \n"
        f"👥 Customers: **{len(state['customers'])}**  \n"
        f"📅 Bookings: **{len(state['bookings'])}**  \n"
        f"💳 Transactions: **{len(state['transactions'])}**"
    )
    st.sidebar.markdown("---")
    st.sidebar.caption("PES University • CSE (AIML)  \nUE26CS151A Hackathon Level 3")

    # Surface any non-fatal CSV/JSON warnings cleanly.
    if state.get("warnings"):
        with st.expander(f"⚠️ Data Load Warnings ({len(state['warnings'])})", expanded=False):
            for warning in state["warnings"]:
                st.warning(warning)

    # Route to the active page.
    if selected_label == NAV_ITEMS[0]:
        render_dashboard(state, _navigate_to)
    elif selected_label == NAV_ITEMS[1]:
        render_bike_inventory(state)
    elif selected_label == NAV_ITEMS[2]:
        render_rental_processing(state)
    elif selected_label == NAV_ITEMS[3]:
        render_rental_analytics(state)
    elif selected_label == NAV_ITEMS[4]:
        render_reports_data(state, _reload_into_session)
    elif selected_label == NAV_ITEMS[5]:
        render_help_about()

    st.markdown(
        '<div class="eco-footer-note">EcoRide — Smart Rentals. Greener Journeys. '
        '| Local CSV & JSON Persistence | UE26CS151A Hackathon Level 3</div>',
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
