"""Module A: Bike Inventory Management for EcoRide.

Provides business logic for adding, searching, filtering, updating, and
summarizing bikes while enforcing unique IDs, non-negative pricing, and safe
availability status transitions against active/confirmed bookings.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

import pandas as pd

from modules.constants import (
    ACTIVE_BOOKING_STATUSES,
    BIKE_STATUSES,
    UNAVAILABLE_BIKE_STATUSES,
    normalize_id,
    parse_datetime,
)


def validate_bike_fields(
    bike_id: str,
    model: str,
    category: str,
    price_per_hour: float,
    status: str = "Available",
) -> dict[str, Any]:
    """Validate and normalize bike input fields.

    Raises ``ValueError`` with a clear user-facing message when validation fails.
    """
    clean_id = normalize_id(bike_id)
    clean_model = (model or "").strip()
    clean_category = (category or "").strip()
    clean_status = (status or "Available").strip()

    if not clean_id:
        raise ValueError("Bike ID is required.")
    if not clean_model:
        raise ValueError("Bike model name is required.")
    if not clean_category:
        raise ValueError("Bike category/type is required.")

    try:
        price = float(price_per_hour)
    except (TypeError, ValueError) as exc:
        raise ValueError("Rental price per hour must be a valid number.") from exc

    if price < 0:
        raise ValueError("Rental price per hour cannot be negative.")
    if clean_status not in BIKE_STATUSES:
        raise ValueError(
            f"Invalid bike status '{clean_status}'. Choose from: {', '.join(BIKE_STATUSES)}."
        )

    return {
        "bike_id": clean_id,
        "model": clean_model,
        "category": clean_category,
        "price_per_hour": round(price, 2),
        "status": clean_status,
    }


def find_bike_by_id(bikes: list[dict[str, Any]], bike_id: str) -> dict[str, Any] | None:
    """Return the bike dict matching ``bike_id`` (case-insensitive), or ``None``."""
    target = normalize_id(bike_id).lower()
    if not target:
        return None
    for bike in bikes:
        if str(bike.get("bike_id", "")).strip().lower() == target:
            return bike
    return None


def add_bike(
    bikes: list[dict[str, Any]],
    bike_id: str,
    model: str,
    category: str,
    price_per_hour: float,
    status: str = "Available",
) -> dict[str, Any]:
    """Validate and append a new bike record to ``bikes``.

    Returns the newly created bike dictionary. Raises ``ValueError`` for
    invalid fields or duplicate Bike IDs (case-insensitive).
    """
    record = validate_bike_fields(bike_id, model, category, price_per_hour, status)
    if find_bike_by_id(bikes, record["bike_id"]) is not None:
        raise ValueError(f"Bike ID '{record['bike_id']}' already exists. Please use a unique ID.")
    bikes.append(record)
    return record


def search_bikes(bikes: list[dict[str, Any]], query: str) -> list[dict[str, Any]]:
    """Search bikes by exact Bike ID OR partial model name, ignoring case."""
    clean_query = (query or "").strip().lower()
    if not clean_query:
        return list(bikes)

    results: list[dict[str, Any]] = []
    for bike in bikes:
        bike_id = str(bike.get("bike_id", "")).strip().lower()
        model = str(bike.get("model", "")).strip().lower()
        if bike_id == clean_query or clean_query in model:
            results.append(bike)
    return results


def filter_bikes(
    bikes: list[dict[str, Any]],
    category: str | None = None,
    status: str | None = None,
    max_price: float | None = None,
    search_query: str = "",
) -> list[dict[str, Any]]:
    """Return bikes matching optional search, category, status, and price filters."""
    results = search_bikes(bikes, search_query) if search_query.strip() else list(bikes)
    if category and category != "All":
        cat_lower = category.strip().lower()
        results = [b for b in results if str(b.get("category", "")).strip().lower() == cat_lower]
    if status and status != "All":
        st_lower = status.strip().lower()
        results = [b for b in results if str(b.get("status", "")).strip().lower() == st_lower]
    if max_price is not None:
        results = [b for b in results if float(b.get("price_per_hour", 0.0)) <= float(max_price)]
    return results


def get_unavailable_bikes(bikes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Return all bikes currently Booked, Rented, or under Maintenance."""
    return [b for b in bikes if b.get("status") in UNAVAILABLE_BIKE_STATUSES]


def get_blocking_bookings_for_bike(
    bike_id: str,
    bookings: list[dict[str, Any]] | None,
    reference_time: str | datetime | None = None,
) -> dict[str, list[dict[str, Any]]]:
    """Identify active and confirmed bookings that prevent marking a bike Available.

    Returns a dictionary with keys:
    - ``active``: bookings currently in ``Active`` status.
    - ``confirmed_overlapping``: ``Confirmed`` bookings overlapping ``reference_time``.
    - ``confirmed_upcoming``: ``Confirmed`` bookings ending after ``reference_time``.
    """
    result: dict[str, list[dict[str, Any]]] = {
        "active": [],
        "confirmed_overlapping": [],
        "confirmed_upcoming": [],
    }
    if not bookings:
        return result

    target_id = normalize_id(bike_id).lower()
    ref_dt = parse_datetime(reference_time) if reference_time is not None else datetime.now()
    ref_dt = ref_dt.replace(second=0, microsecond=0)

    for booking in bookings:
        if str(booking.get("bike_id", "")).strip().lower() != target_id:
            continue
        status = str(booking.get("status", "")).strip()
        if status not in ACTIVE_BOOKING_STATUSES:
            continue

        if status == "Active":
            result["active"].append(booking)
            continue

        try:
            b_start = parse_datetime(booking["start_time"])
            b_end = parse_datetime(booking["end_time"])
        except (KeyError, ValueError):
            result["confirmed_upcoming"].append(booking)
            continue

        if b_start <= ref_dt < b_end:
            result["confirmed_overlapping"].append(booking)
        elif b_end > ref_dt:
            result["confirmed_upcoming"].append(booking)

    return result


def update_bike(
    bikes: list[dict[str, Any]],
    bike_id: str,
    model: str,
    category: str,
    price_per_hour: float,
    status: str,
    bookings: list[dict[str, Any]] | None = None,
    reference_time: str | datetime | None = None,
) -> dict[str, Any]:
    """Update an existing bike's details while enforcing booking integrity.

    Blocks setting status to ``Available`` if the bike has an active rental or
    an overlapping/upcoming confirmed booking, and blocks setting status to
    ``Maintenance`` while an ``Active`` rental is in progress.
    """
    existing = find_bike_by_id(bikes, bike_id)
    if existing is None:
        raise ValueError(f"Bike ID '{bike_id}' was not found.")

    validated = validate_bike_fields(
        existing["bike_id"], model, category, price_per_hour, status
    )

    if bookings is not None:
        blockers = get_blocking_bookings_for_bike(
            existing["bike_id"], bookings, reference_time=reference_time
        )
        if validated["status"] == "Available":
            if blockers["active"]:
                ids = ", ".join(b["booking_id"] for b in blockers["active"])
                raise ValueError(
                    f"Cannot mark '{existing['bike_id']}' as Available while it has "
                    f"active rental(s): {ids}. Complete or cancel the rental first."
                )
            if blockers["confirmed_overlapping"]:
                ids = ", ".join(b["booking_id"] for b in blockers["confirmed_overlapping"])
                raise ValueError(
                    f"Cannot mark '{existing['bike_id']}' as Available while it has "
                    f"overlapping confirmed booking(s): {ids}."
                )
            if blockers["confirmed_upcoming"]:
                ids = ", ".join(b["booking_id"] for b in blockers["confirmed_upcoming"])
                raise ValueError(
                    f"Cannot mark '{existing['bike_id']}' as Available while it has "
                    f"upcoming confirmed booking(s): {ids}. Cancel those booking(s) first."
                )
        elif validated["status"] == "Maintenance":
            if blockers["active"]:
                ids = ", ".join(b["booking_id"] for b in blockers["active"])
                raise ValueError(
                    f"Cannot put '{existing['bike_id']}' under Maintenance during "
                    f"active rental(s): {ids}."
                )
            if blockers["confirmed_overlapping"]:
                ids = ", ".join(b["booking_id"] for b in blockers["confirmed_overlapping"])
                raise ValueError(
                    f"Cannot put '{existing['bike_id']}' under Maintenance while "
                    f"confirmed booking(s) overlap now: {ids}."
                )

    existing["model"] = validated["model"]
    existing["category"] = validated["category"]
    existing["price_per_hour"] = validated["price_per_hour"]
    existing["status"] = validated["status"]
    return existing


def sync_bike_status(
    bikes: list[dict[str, Any]],
    bike_id: str,
    bookings: list[dict[str, Any]],
) -> str | None:
    """Recompute and apply a bike's availability status from its bookings.

    Maintenance bikes remain in ``Maintenance`` until explicitly released.
    Returns the updated status string, or ``None`` if the bike does not exist.
    """
    bike = find_bike_by_id(bikes, bike_id)
    if bike is None:
        return None
    if bike.get("status") == "Maintenance":
        return "Maintenance"

    target = normalize_id(bike_id).lower()
    has_active = False
    has_confirmed = False
    for booking in bookings:
        if str(booking.get("bike_id", "")).strip().lower() != target:
            continue
        status = booking.get("status")
        if status == "Active":
            has_active = True
            break
        if status == "Confirmed":
            has_confirmed = True

    if has_active:
        bike["status"] = "Rented"
    elif has_confirmed:
        bike["status"] = "Booked"
    else:
        bike["status"] = "Available"
    return bike["status"]


def get_fleet_summary(bikes: list[dict[str, Any]]) -> dict[str, int]:
    """Return aggregate fleet counts by availability status."""
    counts = {
        "total": len(bikes),
        "available": 0,
        "booked": 0,
        "rented": 0,
        "maintenance": 0,
        "unavailable": 0,
    }
    for bike in bikes:
        status = bike.get("status", "Available")
        if status == "Available":
            counts["available"] += 1
        elif status == "Booked":
            counts["booked"] += 1
            counts["unavailable"] += 1
        elif status == "Rented":
            counts["rented"] += 1
            counts["unavailable"] += 1
        elif status == "Maintenance":
            counts["maintenance"] += 1
            counts["unavailable"] += 1
    return counts


def get_category_availability_stats(bikes: list[dict[str, Any]]) -> pd.DataFrame:
    """Compute type-wise total, available, and unavailable bike statistics."""
    columns = [
        "category",
        "total",
        "available",
        "booked",
        "rented",
        "maintenance",
        "unavailable",
    ]
    if not bikes:
        return pd.DataFrame(columns=columns)

    summary: dict[str, dict[str, int]] = {}
    for bike in bikes:
        cat = str(bike.get("category", "Uncategorized")).strip() or "Uncategorized"
        if cat not in summary:
            summary[cat] = {
                "total": 0,
                "available": 0,
                "booked": 0,
                "rented": 0,
                "maintenance": 0,
                "unavailable": 0,
            }
        entry = summary[cat]
        entry["total"] += 1
        status = bike.get("status", "Available")
        if status == "Available":
            entry["available"] += 1
        elif status == "Booked":
            entry["booked"] += 1
            entry["unavailable"] += 1
        elif status == "Rented":
            entry["rented"] += 1
            entry["unavailable"] += 1
        elif status == "Maintenance":
            entry["maintenance"] += 1
            entry["unavailable"] += 1

    rows = [{"category": cat, **vals} for cat, vals in sorted(summary.items())]
    return pd.DataFrame(rows, columns=columns)
