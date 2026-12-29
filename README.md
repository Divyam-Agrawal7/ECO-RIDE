# 🏍️ EcoRide — Smart Rentals. Greener Journeys.

[![Live Demo](https://img.shields.io/badge/Live%20Demo-Streamlit%20Cloud-18181B?style=for-the-badge&logo=streamlit)](https://eco-ride-8urw3zjeypdg8azqgc3eapp.streamlit.app/)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/Pytest-44%20Passed-10B981?style=for-the-badge&logo=pytest&logoColor=white)](#testing)

**EcoRide** is a full-featured **motorbike & scooter rental and transportation management platform** built with **Python**, **Streamlit**, **Pandas**, **Plotly**, and **OpenStreetMap / Overpass / OSRM**. It features **completely separated Customer and Admin portals**, **salted PBKDF2 authentication & RBAC**, **dynamic Surge & Happy Hour pricing**, **loyalty rewards & membership tiers**, and a **real-time interactive map** with **EV charging stations**, **nearby parking**, and **emergency drop-off showrooms**.

> 🌐 **Live App:** https://eco-ride-8urw3zjeypdg8azqgc3eapp.streamlit.app/

---

## 🔑 Demo Login Credentials *(Local / Evaluation Only)*

| Portal | Username | Password | Linked Profile |
|---|---|---|---|
| **Customer Portal** | `demo_rider` | `Rider@123` | `ERC00160` — **Rohan Bhat** (*Gold* tier, real ride history) |
| **Admin Dashboard** | `admin` | `EcoRide@123` | Full fleet, customer, booking, pricing & analytics access |

> *Passwords are stored securely using salted **PBKDF2-HMAC-SHA256** (120,000 iterations, constant-time verification) in `data/users.json` — never in plaintext. Replace demo credentials before any public production use.*

---

## ✨ Key Features

### 1. Separated Customer Portal & Admin Dashboard (RBAC)
- **Customer Portal** (`views/customer_portal.py`):
  - **Home:** Modern hero banner, live rewards balance & demand status pill, quick availability search.
  - **Explore Bikes:** Real-time searchable/filterable/sortable vehicle cards with dynamic hourly rates and membership discount eligibility.
  - **Book Your Ride:** 5-step interactive flow — vehicle selection → date/time (blocks past bookings) → **duration slider + quick-select (`1 hr / 2 hrs / 4 hrs / 6 hrs / 12 hrs`)** → **live price calculator** → confirm with backend recalculation.
  - **My Bookings:** Strictly scoped to the logged-in customer (`require_owner_or_admin()`), with cancellation support.
  - **Rewards & Membership:** Points balance, tier progress bar, tier cards, and personal rewards ledger.
  - **Routes & Parking:** Live interactive map with rental hubs, EV chargers, parking, and emergency showrooms.
  - **Profile:** Update own contact details and change password.
- **Protected Admin Dashboard** (`app.py`, `views/admin_settings.py`):
  - Guarded by backend `require_role(session_user, "admin")`.
  - Full control over **Fleet Inventory**, **Customers & User Accounts** (enable/disable without exposing hashes), **Bookings & Payments**, **Rewards & Discount Config** (`data/config.json`), **Analytics**, and **CSV/JSON Reports & Exports**.

### 2. Dynamic "Surge & Happy Hour" Pricing
Automatically adjusts hourly rates using real-time fleet availability (`modules/rentals.py`):
- **Peak Demand (`1.20×` / `+20%`):** Triggered when fewer than **2 bikes** are `Available`.
- **Low Demand / Happy Hour (`0.85×` / `-15%`):** Triggered when more than **70%** of the fleet is sitting `Available`.
- **Standard Rate (`1.00×`):** Applied otherwise.
- Clearly displays demand status, percentage change, and exact **INR difference** (per hour & total) on both the **Dashboard** and **New Booking**.

### 3. Rewards Points, Membership Tiers & Redemption
- **Earn Rate:** `1 point` per complete **₹10 paid** after discounts (awarded **once** per completed, paid booking).
- **Automatic Tiers** *(driven by lifetime completed paid rentals)*:
  | Tier | Completed Paid Rentals | Automatic Discount |
  |---|---:|---:|
  | **Bronze** | 0–4 | `0%` |
  | **Silver** | 5–9 | `5%` |
  | **Gold** | 10–19 | `10%` |
  | **Platinum** | 20+ | `15%` |
- **Point Redemption:** `100 pts = ₹10.00` (min `100 pts`, max `500 pts`/booking), **25% combined discount cap**.
- Points are deducted **only after payment confirmation**, never on cancellation, and restored once if a paid booking is refunded.
- Full auditable ledger stored in `data/rewards.json` (`EARN`, `REDEEM`, `RESTORE`).

### 4. Google Maps Platform + Route-Wide EV Charging, Fuel & Parking Finder (`modules/maps_service.py`)
Powered by **Google Maps Platform** when `GOOGLE_MAPS_API_KEY` is configured, with **automatic, zero-crash fallback** to **free OpenStreetMap APIs** (no API key or billing required):
- **Two-Wheeler Routing:** Uses **Google Routes API** (`travelMode: "TWO_WHEELER"`, turn-by-turn steps & waypoint `intermediates`) when configured, falling back seamlessly to **OSRM** road routing on missing/invalid keys, quota errors, or unsupported regions.
- **Closest-First Location Autocomplete:** Google **Places API (New) Autocomplete** (or **Nominatim** fallback) displays matching addresses/landmarks sorted **closest → farthest** from your selected starting hub, with Haversine distance (`km`) shown directly in each option.
- **Multi-Route Selector:** Automatically sorts OSRM/Google routes by shortest distance and **auto-selects Route 1 (`⭐ Shortest / Recommended`)**. Alternative routes appear as selectable choices above the map; switching routes refreshes all station markers along the newly selected corridor. *(Note: live crowd/traffic usage telemetry is not exposed by OSRM, so the shortest route is honestly labelled Shortest / Recommended.)*
- **Full-Route EV Charging + Petrol/Diesel Discovery:** Samples the **entire** route geometry (beginning, middle, and destination) using balanced per-sample queries (`around` corridor default `5 km` each side, adjustable `1–10 km`). Computes true **perpendicular point-to-segment distance** from the route, distance travelled from origin, and remaining distance to destination — deduplicating by OSM/Places ID and ~30m proximity, and sorting strictly **origin → destination**.
  - **Honest Fuel & EV Classification:** Labels **Diesel Fuel Stations** *only* when explicitly tagged `fuel:diesel=yes`; never fabricates live fuel prices, charger working status, or parking spot counts.
  - **Route Coverage Summary:** Shows exact station counts across **Start / Middle / Near Destination** thirds of the route.
  - **Interactive Actions:** Multi-category filter bar (**EV Charging**, **Petrol Pumps**, **Diesel Fuel Stations**), distinct color-coded map markers & legend, **Smart EV Battery Reachability Check** (applied *only* to EV chargers, never petrol/diesel pumps), one-click **🧭 Navigate (Google Maps)** links, and **➕ Add Stop to Route** (real waypoint rerouting).
- **Nearby Parking & EV Radius Mode:** Preserves radius-based search (`amenity=parking` distinguishing `Two-Wheeler Parking` vs `General Parking`, plus nearby EV stations).
- **🆘 Emergency / Unserviceable Bike Drop-Off Finder:** Ranks authorized emergency showrooms by real Haversine distance (km) from the rider's coordinates (works 100% offline/free).
- **Active Provider Banner:** Always displays honestly whether **Google Maps Platform** or **OpenStreetMap / OSRM Fallback** is active.

### 5. Analytics, Reports & 5,000-Record Demo Dataset
Pre-loaded with a consistent synthetic **5,000-record** dataset (Bengaluru hubs):
- **`data/bikes.csv`** — 100 motorbikes & scooters
- **`data/customers.json`** — 300 customer profiles with loyalty fields
- **`data/bookings.json`** — 1,800 bookings (1,300 completed, 170 cancelled, active/upcoming)
- **`data/transactions.json`** — 1,300 simulated paid transactions
- **`data/rewards.json`** — 1,500 rewards ledger events
- **`data/stations.json`** — 10 Bengaluru rental hubs & emergency showrooms
- **`data/users.json`** — Salted PBKDF2 login accounts

*(Metrics: Gross Charges `₹9,06,010.00` • Discounts Granted `₹29,817.78` • Net Realised Revenue `₹8,76,192.22` • `88,802` pts earned • `36,700` pts redeemed.)*

### 6. Active Rental Extensions & Late-Return Fee Calculator (`modules/extensions_fees.py`)
- **Extend Rental:** Customers can extend active/upcoming bookings (`15m`, `30m`, `1h`, `2h`) with real-time conflict checking, turnaround buffer enforcement (`15 min`), max-available-extension suggestions, and thread-safe atomic commits (`_EXTENSION_LOCK`) logged to `data/extensions.json`.
- **Late-Return Fee Engine:** Configurable grace period (`10 min`), billing interval (`15 min`), fee per interval (`₹20`), optional flat initial fee, and max cap (`₹500`), rounding partial intervals upward (`17:00` scheduled, `10m` grace, `17:36` actual → `26m` → `2 × ₹20 = ₹40`). Idempotent processing prevents duplicate charges.

### 7. Bike Ratings, Customer Reviews & Moderation (`modules/reviews.py`)
- **Verified Reviews:** Only authenticated customers with a genuinely **Completed** booking for that bike can submit a 1–5 star rating and HTML-sanitized review (`≤ 500` chars). Duplicate submissions update the customer's own review cleanly.
- **Explore Bikes Integration:** Displays real aggregated average ratings (rounded to 1 decimal) and review counts (or `"No reviews yet"`), excluding hidden reviews.
- **Admin Moderation:** Approve or hide reviews in **Admin Settings → Review Moderation** without deleting original rating history.

### 8. Trip Cost, Battery Range & Savings Estimator (`modules/weather_estimator.py`)
- Integrated into **Routes & Parking → ⚡ Trip Cost & Battery Estimator**, automatically pulling live road distances from the selected route (supports **1,000+ km** journeys with dynamic `max_value` scaling and preserves user selections in session state).
- Compares EV rental cost against a disclosed petrol cab fare estimate, calculates available battery range (`kWh`), round-trip energy requirement, recommended starting charge with `15%` safety reserve, and estimated CO₂ saved.

### 9. Carbon Footprint Tracker & Privacy-Safe Leaderboard (`modules/green_impact.py`)
- Tracks lifetime & monthly net operational CO₂ saved, eco kilometres, completed trips, and milestone badges (`Eco Starter` → `Eco Champion`) stored auditable per booking in `data/green_impact.json`.
- **Green Rider Leaderboard:** Weekly / Monthly / All-Time filters using privacy-safe aliases (`Aarav S.`) — never exposes emails or phone numbers.
- **Admin Fleet View:** Total fleet km, completed eco-trips, net CO₂ saved, avg CO₂/trip, and monthly trend table.

### 10. Live Open-Meteo Weather Badge on the Map (`modules/weather_estimator.py`)
- Free, **no-API-key** **Open-Meteo API** integration showing live temperature (`°C`), condition icon/label (WMO codes), wind speed (`km/h`), precipitation (`mm`), update timestamp, TTL caching (`600s`), stale-cache indicator, and contextual rider safety advisories for rain/thunderstorms/strong wind.

### 11. Custom Branding & UI
- Custom transparent **ECO RIDE** sprocket emblem (`assets/brand_logo_blended.png`) + gritty **greasy garage wall** texture (`assets/garage_bg.png`).
- **Cloud Gray & Charcoal Black** monochrome UI paired with **vibrant, colorful Plotly charts** (Electric Blue, Emerald, Amber, Coral Red, Violet, Cyan).

---

## 📁 Project Structure

```text
EcoRide/
├── app.py                        # Main Streamlit entry point & RBAC router
├── requirements.txt              # Python dependencies
├── README.md                     # Project documentation
├── .streamlit/
│   └── config.toml               # Charcoal & cloud-gray Streamlit theme
├── assets/
│   ├── brand_logo_blended.png    # Transparent ECO RIDE sprocket emblem
│   └── garage_bg.png             # Textured greasy garage wall background
├── modules/
│   ├── auth.py                   # PBKDF2 hashing, auth, sessions & RBAC guards
│   ├── config_manager.py         # Dynamic rewards/discount config (data/config.json)
│   ├── constants.py              # Shared paths, enums, policy defaults, INR helpers
│   ├── inventory.py              # Bike CRUD, search, booking-safety locks, stats
│   ├── customers.py              # Customer validation, search & rental history
│   ├── rentals.py                # Dynamic pricing, overlap checks, lifecycle & payments
│   ├── rewards.py                # Points engine, tiers, redemption & ledger
│   ├── extensions_fees.py        # Active rental extensions & late-return fees
│   ├── reviews.py                # Bike ratings, sanitized reviews & moderation
│   ├── weather_estimator.py      # Open-Meteo weather & trip/battery estimator
│   ├── green_impact.py           # Carbon footprint tracker & eco leaderboard
│   ├── maps_service.py           # OpenStreetMap / Overpass / OSRM + Google Maps APIs
│   ├── analytics.py              # KPIs, rankings, discounts, rewards & monthly trends
│   ├── storage.py                # Atomic CSV/JSON persistence & error recovery
│   ├── reports.py                # Monthly report builder & CSV/JSON exports
│   └── demo_data.py              # Resettable demo dataset helper
├── views/
│   ├── auth_page.py              # Customer Login, Registration & Admin Sign-In
│   ├── customer_portal.py        # Complete isolated Customer Portal
│   ├── admin_settings.py         # Admin Rewards Config & Account Management
│   ├── dashboard.py              # Admin Operations Dashboard
│   ├── bike_inventory.py         # Admin Inventory Management UI
│   ├── rental_processing.py      # Admin Customers, Bookings & Lifecycle UI
│   ├── rewards_membership.py     # Admin Rewards & Membership Lookup UI
│   ├── routes_parking_map.py     # Live Map, EV Charging, Parking & SOS Showrooms
│   ├── rental_analytics.py       # Interactive Plotly Analytics Dashboard
│   ├── reports_data.py           # Reports, Exports & Data Persistence UI
│   ├── help_about.py             # Help / About view
│   └── styles.py                 # Custom CSS theme, logo watermark & Plotly colors
├── data/                         # Separated persistent CSV/JSON files
├── scripts/
│   ├── create_admin.py           # CLI helper to create initial admin account
│   ├── generate_pdf.py           # Generates docs/EcoRide_App_Working_Guide.pdf
│   └── generate_code_walkthrough_pdf.py
├── tests/                        # 44 automated pytest unit tests
│   ├── test_inventory.py
│   ├── test_rentals.py
│   ├── test_analytics.py
│   ├── test_storage_reports.py
│   ├── test_auth_rbac.py
│   ├── test_rewards_membership.py
│   ├── test_five_upgrades.py
│   ├── test_maps_service.py
│   ├── test_route_stations.py
│   └── test_google_maps_upgrade.py
└── docs/
    ├── EcoRide_App_Working_Guide.pdf
    ├── EcoRide_Code_Explanation_Guide.pdf
    └── screenshots/dashboard.png
```

---

## 🚀 Local Setup & Launch

Requires **Python 3.10+**.

```bash
git clone https://github.com/Divyam-Agrawal7/ECO-RIDE.git
cd ECO-RIDE

# Create and activate virtual environment
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# (Optional) Create a new admin account
python scripts/create_admin.py --username myadmin --password "StrongPassword123"

# Launch the app
streamlit run app.py
```

The app opens at `http://localhost:8501`.

### Optional Environment Variables / Secrets

Store API keys securely in environment variables or `EcoRide/.streamlit/secrets.toml` *(automatically ignored by `.gitignore`)*:

```toml
# .streamlit/secrets.toml
GOOGLE_MAPS_API_KEY = "YOUR_GOOGLE_MAPS_API_KEY"
```

| Variable | Purpose |
|---|---|
| `GOOGLE_MAPS_API_KEY` | Enables Google Cloud **Routes API (`TWO_WHEELER`)**, **Places API (New)** (Autocomplete + Nearby Search), and **Geocoding API** with automatic OSRM/OSM fallback on error |
| `ECORIDE_ADMIN_USERNAME` | Auto-bootstraps initial admin username if no admin exists |
| `ECORIDE_ADMIN_PASSWORD` | Auto-bootstraps initial admin password if no admin exists |

---

## Testing

Run the complete automated test suite (**44 tests**, offline-safe with mocked external APIs):

```bash
pytest -v
```

Covers:
- Authentication, PBKDF2 hashing, portal isolation, RBAC guards & session expiration
- Bike CRUD, duplicate rejection, case-insensitive search, booking-safety locks
- Dynamic Surge & Happy Hour pricing (`1.2×`, `0.85×`, `1.0×`)
- Half-open interval overlap detection (`start1 < end2 and start2 < end1`)
- Active rental extensions, turnaround buffer, late-return fees & idempotency
- Bike ratings, completed-only ownership guard, HTML sanitization & moderation
- Trip cost, battery range & round-trip safety reserve estimator (incl. `>300 km` & `>1,000 km` routes)
- Carbon footprint tracking, auditability & privacy-safe leaderboard
- Live Open-Meteo weather badge, WMO mapping, TTL cache & error fallback
- Rewards points math, membership upgrades, 25% combined discount cap, idempotency & refunds
- Google Maps `TWO_WHEELER` routing (waypoints + turn-by-turn steps), Places Autocomplete, route-wide EV/fuel discovery & error fallback
- Full-route perpendicular corridor projection, deduplication, honest diesel classification, origin→destination sorting & OSRM waypoint rerouting
- CSV/JSON initialization without overwriting, malformed JSON recovery & monthly exports

---

## ⚠️ Known Limitations

- **Local file persistence:** On Streamlit Community Cloud, edits to CSV/JSON files persist within the active container but may reset after redeploys or inactivity restarts.
- **Simulated payments:** Payment statuses (`Pending`, `Paid`, `Failed`) are recorded for demonstration rather than connected to a real payment gateway.
- **Live parking availability:** OpenStreetMap / Google Places return parking locations and metadata, not live spot counts.
- **Single-user file locking:** Atomic temp-file writes prevent corruption locally, though a cloud database (e.g., PostgreSQL / Supabase) is recommended for high-concurrency production traffic.

---

## 📄 Documentation PDFs

- [EcoRide App Working Guide](docs/EcoRide_App_Working_Guide.pdf)
- [EcoRide Code Explanation Guide](docs/EcoRide_Code_Explanation_Guide.pdf)

---

*Built with Python & Streamlit • EcoRide — Smart Rentals. Greener Journeys.*
