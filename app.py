"""EcoRide — Bike Rental & Transportation Management System.

Main Streamlit application entry point.
Brand: EcoRide | Tagline: Smart Rentals. Greener Journeys.
"""

from __future__ import annotations

import streamlit as st

from modules.auth import (
    AuthorizationError,
    bootstrap_admin_from_env,
    is_session_valid,
    require_role,
)
from modules.storage import StorageError, load_all_data, save_users
from views.admin_settings import render_admin_settings
from views.auth_page import render_auth_page
from views.bike_inventory import render_bike_inventory
from views.customer_portal import render_customer_portal
from views.dashboard import render_dashboard
from views.help_about import render_help_about
from views.rental_analytics import render_rental_analytics
from views.rental_processing import render_rental_processing
from views.reports_data import render_reports_data
from views.rewards_membership import render_rewards_membership
from views.routes_parking_map import render_routes_parking_map
from views.styles import inject_custom_css, render_brand_sidebar

NAV_ITEMS = [
    "🏠 Dashboard",
    "🚲 A. Bike Inventory",
    "📝 B. Rental Processing",
    "🏆 Rewards & Membership",
    "🗺️ Two-Wheeler Routes & Parking Map",
    "📊 C. Rental Analytics",
    "💾 D. Reports & Data",
    "⚙️ Admin Settings",
    "ℹ️ Help / About",
]

NAV_KEY_TO_LABEL = {
    "Dashboard": NAV_ITEMS[0],
    "A. Bike Inventory": NAV_ITEMS[1],
    "B. Rental Processing": NAV_ITEMS[2],
    "Rewards & Membership": NAV_ITEMS[3],
    "Two-Wheeler Routes & Parking Map": NAV_ITEMS[4],
    "C. Rental Analytics": NAV_ITEMS[5],
    "D. Reports & Data": NAV_ITEMS[6],
    "Admin Settings": NAV_ITEMS[7],
    "Help / About": NAV_ITEMS[8],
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
            "rewards": [],
            "stations": [],
            "users": [],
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

    state = st.session_state["ecoride_data"]

    # Safely bootstrap initial admin ONLY from environment variables if none exists yet.
    if bootstrap_admin_from_env(state.setdefault("users", [])):
        try:
            save_users(state["users"])
        except StorageError:
            pass

    # Gate the entire app behind authenticated, role-verified sessions.
    auth_user = st.session_state.get("auth_user")
    if not is_session_valid(auth_user):
        if auth_user is not None:
            st.session_state.pop("auth_user", None)
            st.warning("Your session has expired. Please sign in again.")
        render_auth_page(state)
        return

    # Strictly route customers to the isolated Customer Portal.
    if auth_user["role"] == "customer":
        render_customer_portal(state, auth_user)
        st.markdown(
            '<div class="eco-footer-note">EcoRide — Smart Rentals. Greener Journeys. '
            '| Customer Portal</div>',
            unsafe_allow_html=True,
        )
        return

    # Backend guard before any Admin Dashboard UI renders.
    try:
        require_role(auth_user, "admin")
    except AuthorizationError as exc:
        st.error(str(exc))
        st.session_state.pop("auth_user", None)
        return

    # Apply quick-action navigation cleanly.
    if "pending_nav" in st.session_state:
        st.session_state["sidebar_nav"] = st.session_state.pop("pending_nav")
    if "sidebar_nav" not in st.session_state or st.session_state["sidebar_nav"] not in NAV_ITEMS:
        st.session_state["sidebar_nav"] = NAV_ITEMS[0]

    selected_label = st.session_state["sidebar_nav"]

    # Dot-free sidebar navigation buttons (Admin Dashboard)
    for item in NAV_ITEMS:
        is_active = item == selected_label
        if st.sidebar.button(
            item,
            key=f"nav_btn_{item}",
            type="primary" if is_active else "secondary",
            width="stretch",
        ):
            st.session_state["sidebar_nav"] = item
            st.rerun()

    st.sidebar.markdown("---")
    st.sidebar.caption(f"Admin: **{auth_user['full_name']}**  \nRole: `admin`")
    if st.sidebar.button("🚪 Log Out", key="admin_logout", width="stretch"):
        st.session_state.pop("auth_user", None)
        st.rerun()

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
    st.sidebar.caption("EcoRide Mobility Platform  \nSmart Rentals. Greener Journeys.")

    # Surface any non-fatal CSV/JSON warnings cleanly.
    if state.get("warnings"):
        with st.expander(f"⚠️ Data Load Warnings ({len(state['warnings'])})", expanded=False):
            for warning in state["warnings"]:
                st.warning(warning)

    # Route to the active Admin page.
    if selected_label == NAV_ITEMS[0]:
        render_dashboard(state, _navigate_to)
    elif selected_label == NAV_ITEMS[1]:
        render_bike_inventory(state)
    elif selected_label == NAV_ITEMS[2]:
        render_rental_processing(state)
    elif selected_label == NAV_ITEMS[3]:
        render_rewards_membership(state)
    elif selected_label == NAV_ITEMS[4]:
        render_routes_parking_map(state)
    elif selected_label == NAV_ITEMS[5]:
        render_rental_analytics(state)
    elif selected_label == NAV_ITEMS[6]:
        render_reports_data(state, _reload_into_session)
    elif selected_label == NAV_ITEMS[7]:
        render_admin_settings(state, auth_user)
    elif selected_label == NAV_ITEMS[8]:
        render_help_about()

    st.markdown(
        '<div class="eco-footer-note">EcoRide — Smart Rentals. Greener Journeys. '
        '| Local CSV & JSON Persistence</div>',
        unsafe_allow_html=True,
    )


if __name__ == "__main__":
    main()
