"""Shared constants, formatting helpers, and date/time utilities for EcoRide."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

# Standard date-time format used consistently across CSV, JSON, UI, and tests.
DATETIME_FORMAT = "%Y-%m-%d %H:%M"
DATE_FORMAT = "%Y-%m-%d"
MONTH_FORMAT = "%Y-%m"

# Project paths (resolved relative to EcoRide/ directory).
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
BIKES_FILE = DATA_DIR / "bikes.csv"
CUSTOMERS_FILE = DATA_DIR / "customers.json"
BOOKINGS_FILE = DATA_DIR / "bookings.json"
TRANSACTIONS_FILE = DATA_DIR / "transactions.json"
REWARDS_FILE = DATA_DIR / "rewards.json"
STATIONS_FILE = DATA_DIR / "stations.json"
USERS_FILE = DATA_DIR / "users.json"
CONFIG_FILE = DATA_DIR / "config.json"
REVIEWS_FILE = DATA_DIR / "reviews.json"
EXTENSIONS_FILE = DATA_DIR / "extensions.json"
GREEN_IMPACT_FILE = DATA_DIR / "green_impact.json"
DOCS_DIR = PROJECT_ROOT / "docs"
SCREENSHOTS_DIR = DOCS_DIR / "screenshots"

# Central configurable Rewards & Membership Policy
POINTS_RUPEE_DIVISOR = 10            # 1 reward point per complete ₹10 paid (after discounts)
REWARD_REDEEM_POINTS_UNIT = 100      # 100 reward points...
REWARD_REDEEM_RUPEES_UNIT = 10.0     # ...= ₹10.00 discount
MIN_REDEMPTION_POINTS = 100          # Minimum points redeemable per booking
MAX_REDEMPTION_POINTS = 500          # Maximum points redeemable per booking
MAX_COMBINED_DISCOUNT_RATE = 0.25    # Combined membership + redemption cap: 25% of base charge

# Membership tiers ordered from lowest to highest qualifying rental threshold.
# Each tuple/dict specifies (tier_name, min_completed_paid_rentals, discount_rate).
MEMBERSHIP_TIERS: list[dict[str, float | int | str]] = [
    {"tier": "Bronze", "min_rentals": 0, "discount_rate": 0.00},
    {"tier": "Silver", "min_rentals": 5, "discount_rate": 0.05},
    {"tier": "Gold", "min_rentals": 10, "discount_rate": 0.10},
    {"tier": "Platinum", "min_rentals": 20, "discount_rate": 0.15},
]

# Dynamic "Surge & Happy Hour" Pricing rules (supply & demand)
DYNAMIC_SURGE_AVAILABLE_THRESHOLD = 2   # Fewer than 2 bikes available -> Peak Demand
DYNAMIC_SURGE_MULTIPLIER = 1.20         # 1.2x hourly rate during Peak Demand
DYNAMIC_OFFPEAK_IDLE_RATIO = 0.70       # More than 70% bikes available -> Happy Hour / Off-Peak
DYNAMIC_OFFPEAK_MULTIPLIER = 0.85       # 15% discount (0.85x hourly rate) during Off-Peak

# Reward ledger transaction types
REWARD_TX_EARN = "EARN"
REWARD_TX_REDEEM = "REDEEM"
REWARD_TX_RESTORE = "RESTORE"

# Default demonstration center for Two-Wheeler Routes & Parking Map (Bengaluru, India)
DEFAULT_MAP_CENTER = (12.9716, 77.5946)
DEFAULT_MAP_CITY = "Bengaluru, Karnataka, India"

# CSV schema for bike inventory.
BIKE_CSV_COLUMNS = ["bike_id", "model", "category", "price_per_hour", "status"]

# Domain enumerations.
BIKE_CATEGORIES = [
    "City Commuter",
    "Electric Bike",
    "Mountain Bike",
    "Gearless Scooter",
    "Hybrid",
    "Road Bike",
]

BIKE_STATUSES = ["Available", "Booked", "Rented", "Maintenance"]
UNAVAILABLE_BIKE_STATUSES = ["Booked", "Rented", "Maintenance"]

BOOKING_STATUSES = ["Confirmed", "Active", "Completed", "Cancelled"]
ACTIVE_BOOKING_STATUSES = {"Confirmed", "Active"}

PAYMENT_STATUSES = ["Pending", "Paid", "Failed"]
PAYMENT_METHODS = ["UPI", "Card", "Cash", "Net Banking"]


def format_inr(amount: float) -> str:
    """Format a numeric amount as Indian Rupees with two decimal places."""
    try:
        value = float(amount)
    except (TypeError, ValueError):
        value = 0.0
    sign = "-" if value < 0 else ""
    return f"{sign}\u20b9{abs(value):,.2f}"


def now_str() -> str:
    """Return the current local date-time formatted with DATETIME_FORMAT."""
    return datetime.now().strftime(DATETIME_FORMAT)


def parse_datetime(value: str | datetime) -> datetime:
    """Parse a date-time string into a naive datetime object.

    Accepts standard ``YYYY-MM-DD HH:MM`` as well as ISO variants with ``T``
    or seconds so manually edited files remain readable.
    """
    if isinstance(value, datetime):
        return value.replace(second=0, microsecond=0, tzinfo=None)
    if not isinstance(value, str) or not value.strip():
        raise ValueError("Date and time value is required.")

    raw = value.strip()
    accepted_formats = (
        DATETIME_FORMAT,
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d",
    )
    for fmt in accepted_formats:
        try:
            parsed = datetime.strptime(raw, fmt)
            return parsed.replace(second=0, microsecond=0)
        except ValueError:
            continue

    try:
        parsed = datetime.fromisoformat(raw.replace("Z", ""))
        return parsed.replace(second=0, microsecond=0, tzinfo=None)
    except ValueError as exc:
        raise ValueError(
            f"Invalid date/time format '{raw}'. Expected YYYY-MM-DD HH:MM."
        ) from exc


def format_datetime(value: str | datetime) -> str:
    """Format a datetime (or parseable string) using DATETIME_FORMAT."""
    return parse_datetime(value).strftime(DATETIME_FORMAT)


def safe_float(value: object, default: float = 0.0) -> float:
    """Convert a value safely to float, returning default on failure."""
    try:
        return float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return default


def normalize_id(raw_id: Optional[str]) -> str:
    """Trim whitespace from an identifier string."""
    return (raw_id or "").strip()
