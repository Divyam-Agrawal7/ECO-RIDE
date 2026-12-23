"""Help / About page for EcoRide."""

from __future__ import annotations

import streamlit as st

from views.styles import render_page_header


def render_help_about() -> None:
    """Render documentation, formulas, architecture summary, and hackathon info."""
    render_page_header(
        "Help & About EcoRide",
        "UE26CS151A — Python for Computational Problem Solving Hackathon Level 3 | PES University, Dept. of CSE (AIML)",
        icon="ℹ️",
    )

    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            st.markdown(
                """
                #### 🌿 About EcoRide
                **EcoRide** (*Smart Rentals. Greener Journeys.*) is a local-first Python bike rental
                and transportation management platform built with **Streamlit**, **Pandas**, **Plotly**,
                and **ReportLab**.

                No cloud database, paid API, or external authentication is required — every record
                is stored transparently in four separated files inside `data/`.
                """
            )

        with st.container(border=True):
            st.markdown(
                """
                #### 🧮 Core Formulas & Rules
                - **Rental Charge:** `hourly_rate × duration_hours` (formatted in INR to 2 decimal places).
                - **Conflict Detection (Half-Open Intervals):** Two bookings overlap iff `start1 < end2 and start2 < end1`
                  while both are in `Confirmed` or `Active` status. Back-to-back slots do not conflict.
                - **Realised Revenue:** Sum of `transaction.amount` where `booking.status == "Completed"` **and**
                  `transaction.payment_status == "Paid"`.
                - **Inventory Safety:** A bike cannot be manually marked `Available` while it has an `Active` rental
                  or an overlapping/upcoming `Confirmed` booking.
                """
            )

    with c2:
        with st.container(border=True):
            st.markdown(
                """
                #### 🏗️ Separated Architecture
                **Business Modules (`modules/`):**
                - `inventory.py` — Module A: Bike Inventory Management
                - `customers.py` & `rentals.py` — Module B: Customers, Bookings, Payments
                - `analytics.py` — Module C: KPIs, Rankings, Monthly Trends
                - `storage.py` & `reports.py` — Module D: CSV/JSON Persistence & Reports

                **Four Separated Data Files (`data/`):**
                - `data/bikes.csv` — Fleet inventory
                - `data/customers.json` — Customer records
                - `data/bookings.json` — Reservation lifecycle
                - `data/transactions.json` — Charges & payment status
                """
            )

        with st.container(border=True):
            st.markdown(
                """
                #### 🚀 Quick Walkthrough
                1. Add or inspect bikes in **A. Bike Inventory**.
                2. Register a customer and create a conflict-checked booking in **B. Rental Processing**.
                3. Start, complete (record payment), or cancel bookings — bike availability updates automatically.
                4. Explore live KPIs, top 3 bikes, and monthly trends in **C. Rental Analytics**.
                5. Export filtered CSV/JSON reports or reset demo data in **D. Reports & Data**.
                """
            )
