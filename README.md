# EcoRide — Bike Rental & Transportation Management System

**Tagline:** *Smart Rentals. Greener Journeys.*  
**Event:** UE26CS151A – Python for Computational Problem Solving Hackathon Level 3  
**Institution:** PES University, Department of CSE (AIML)

EcoRide is a polished, local-first Python web application built with **Streamlit**, **Pandas**, **Plotly**, **ReportLab**, and **Pytest**. It separates business logic cleanly from the UI and persists all data across **four separated local files** inside `data/` (`bikes.csv`, `customers.json`, `bookings.json`, and `transactions.json`).

---

## Features & Modules

- **Home Dashboard:** 8 live KPI cards (Total, Available, Rented, Maintenance bikes, Registered Customers, Active/Upcoming bookings, Completed rentals, Realised Revenue), monthly revenue chart, fleet availability donut chart, recent bookings table, and quick-action navigation buttons.
- **Module A — Bike Inventory (`modules/inventory.py`):** Add bikes, view/filter/sort inventory, exact Bike ID or partial model name search (case-insensitive), edit bikes with booking-safety locks, distinguish Booked/Rented/Maintenance bikes, and inspect category-wise availability statistics.
- **Module B — Rental Processing (`modules/customers.py` & `modules/rentals.py`):** Customer registration, search, and rental history; conflict-checked bookings using half-open interval overlap (`start1 < end2 and start2 < end1`); live INR rental charge preview (`hourly_rate × duration_hours`); booking lifecycle actions (Start, Complete with separate payment status, Cancel); automatic bike status synchronization.
- **Module C — Rental Analytics (`modules/analytics.py`):** Dynamic KPIs, Top 3 most-rented bikes (with tie handling), total realised revenue (strictly Completed + Paid), most popular category, average rental duration, frequent customers leaderboard, monthly rental & revenue trend charts, and date-range filters.
- **Module D — Reports & Data Management (`modules/storage.py` & `modules/reports.py`):** Auto-creation of missing files without overwriting existing data, atomic saves, malformed JSON/CSV error recovery, manual Save/Reload, raw file previews, direct downloads of all 4 separated data files, monthly reports with optional category breakdown, CSV/JSON exports, and a confirmation-gated demo reset.
- **Documentation (`docs/EcoRide_App_Working_Guide.pdf`):** ReportLab-generated working guide documenting the actual implementation, formulas, schemas, live demo metrics, testing results, and limitations.

---

## Project Structure

```text
EcoRide/
├── app.py                        # Streamlit entry point & sidebar navigation
├── requirements.txt              # Python dependencies
├── README.md                     # Setup, launch, and usage instructions
├── .streamlit/
│   └── config.toml               # Clean green-and-white theme configuration
├── modules/
│   ├── constants.py              # Shared enums, paths, date/INR helpers
│   ├── inventory.py              # Module A: Bike inventory logic
│   ├── customers.py              # Module B: Customer management logic
│   ├── rentals.py                # Module B: Bookings, overlap check & payments
│   ├── analytics.py              # Module C: KPIs, rankings & monthly trends
│   ├── storage.py                # Module D: Atomic CSV/JSON persistence
│   ├── reports.py                # Module D: Monthly report & export helpers
│   └── demo_data.py              # Labelled demo dataset & reset helper
├── views/
│   ├── styles.py                 # Custom CSS theme, KPI cards, badges, Plotly theme
│   ├── dashboard.py              # Home dashboard view
│   ├── bike_inventory.py         # Module A Streamlit UI
│   ├── rental_processing.py      # Module B Streamlit UI
│   ├── rental_analytics.py       # Module C Streamlit UI
│   ├── reports_data.py           # Module D Streamlit UI
│   └── help_about.py             # Help / About view
├── data/                         # 4 separated persistent data files
│   ├── bikes.csv                 # Bike inventory (CSV)
│   ├── customers.json            # Customer records (JSON)
│   ├── bookings.json             # Bookings & lifecycle (JSON)
│   └── transactions.json         # Charges & payment records (JSON)
├── tests/
│   ├── test_inventory.py         # Module A tests
│   ├── test_rentals.py           # Module B tests
│   ├── test_analytics.py         # Module C tests
│   └── test_storage_reports.py   # Module D tests
├── scripts/
│   └── generate_pdf.py           # Generates docs/EcoRide_App_Working_Guide.pdf
└── docs/
    └── EcoRide_App_Working_Guide.pdf
```

---

## Setup & Launch Instructions

Requires **Python 3.10 or later** (verified on Python 3.14.5).

```bash
cd EcoRide

# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate        # On Windows: .venv\Scripts\activate

# 2. Install required packages
pip install -r requirements.txt

# 3. Launch the EcoRide web application
streamlit run app.py
```

The application opens locally in your browser at `http://localhost:8501`.

---

## Running Automated Tests

```bash
cd EcoRide
source .venv/bin/activate
pytest -v
```

All **16 unit tests** cover duplicate/validation checks, case-insensitive search, booking-safety locks, rental charge math, overlapping vs adjacent interval detection, cancellation/completion bike release, realised revenue integrity, top 3 bike & category tie handling, monthly reports, and malformed JSON/CSV recovery.

---

## Regenerating the PDF Guide

```bash
cd EcoRide
source .venv/bin/activate
python scripts/generate_pdf.py
```

This writes `docs/EcoRide_App_Working_Guide.pdf` using the current live data inside `data/` (and automatically embeds any PNG screenshots placed in `docs/screenshots/`).

---

## Important Data Persistence Notes

- The pre-seeded records inside `data/` are clearly labelled `[DEMO]` for hackathon evaluation.
- **Restarting the app never overwrites existing records** with demo data.
- To restore the demo dataset or clear all records for empty-state testing, use **D. Reports & Data → Demo Environment** (confirmation checkbox required).
