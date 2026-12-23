"""Unit tests for Module A: Bike Inventory Management."""

from __future__ import annotations

import pytest

from modules.inventory import (
    add_bike,
    filter_bikes,
    get_category_availability_stats,
    get_fleet_summary,
    get_unavailable_bikes,
    search_bikes,
    update_bike,
)


def test_add_bike_and_reject_duplicate_id() -> None:
    bikes: list[dict] = []
    added = add_bike(bikes, "BK-201", "Ather 450X", "Electric Bike", 140.0, "Available")
    assert added["bike_id"] == "BK-201"
    assert len(bikes) == 1

    # Duplicate check is case-insensitive.
    with pytest.raises(ValueError, match="already exists"):
        add_bike(bikes, "bk-201", "Another Bike", "Hybrid", 90.0, "Available")


def test_add_bike_validation_errors() -> None:
    bikes: list[dict] = []
    with pytest.raises(ValueError, match="Bike ID is required"):
        add_bike(bikes, "  ", "Trek", "Mountain Bike", 100.0)
    with pytest.raises(ValueError, match="model name is required"):
        add_bike(bikes, "BK-1", "", "Mountain Bike", 100.0)
    with pytest.raises(ValueError, match="negative"):
        add_bike(bikes, "BK-1", "Trek", "Mountain Bike", -10.0)
    with pytest.raises(ValueError, match="Invalid bike status"):
        add_bike(bikes, "BK-1", "Trek", "Mountain Bike", 100.0, "Scrapped")


def test_search_and_filter_bikes_case_insensitive() -> None:
    bikes: list[dict] = []
    add_bike(bikes, "BK-101", "Ather 450X Gen 3", "Electric Bike", 140.0, "Available")
    add_bike(bikes, "BK-102", "Honda Activa 6G", "Gearless Scooter", 110.0, "Booked")
    add_bike(bikes, "BK-103", "Trek Marlin 6", "Mountain Bike", 100.0, "Maintenance")

    # Exact Bike ID ignores case.
    assert [b["bike_id"] for b in search_bikes(bikes, "bk-102")] == ["BK-102"]
    # Partial model name ignores case.
    assert [b["bike_id"] for b in search_bikes(bikes, "ather")] == ["BK-101"]
    # Partial ID must NOT match (spec requires exact ID or partial model).
    assert search_bikes(bikes, "BK-10") == []

    unavail = get_unavailable_bikes(bikes)
    assert {b["status"] for b in unavail} == {"Booked", "Maintenance"}
    assert len(filter_bikes(bikes, category="Electric Bike", status="Available")) == 1


def test_update_bike_and_booking_safety_lock() -> None:
    bikes: list[dict] = []
    add_bike(bikes, "BK-101", "Ather 450X", "Electric Bike", 140.0, "Rented")
    add_bike(bikes, "BK-102", "TVS Ntorq", "Gearless Scooter", 120.0, "Booked")

    bookings = [
        {
            "booking_id": "BKG-1",
            "bike_id": "BK-101",
            "start_time": "2026-12-23 10:00",
            "end_time": "2026-12-23 15:00",
            "status": "Active",
        },
        {
            "booking_id": "BKG-2",
            "bike_id": "BK-102",
            "start_time": "2026-12-23 12:00",
            "end_time": "2026-12-23 16:00",
            "status": "Confirmed",
        },
    ]

    # Cannot mark Active rental bike as Available.
    with pytest.raises(ValueError, match="active rental"):
        update_bike(bikes, "BK-101", "Ather 450X", "Electric Bike", 140.0, "Available", bookings=bookings, reference_time="2026-12-23 13:00")

    # Cannot mark Bike with overlapping Confirmed booking as Available.
    with pytest.raises(ValueError, match="overlapping confirmed booking"):
        update_bike(bikes, "BK-102", "TVS Ntorq", "Gearless Scooter", 120.0, "Available", bookings=bookings, reference_time="2026-12-23 13:00")

    # Updating price while preserving Rented status succeeds.
    updated = update_bike(bikes, "BK-101", "Ather 450X Pro", "Electric Bike", 155.0, "Rented", bookings=bookings, reference_time="2026-12-23 13:00")
    assert updated["price_per_hour"] == 155.0
    assert updated["model"] == "Ather 450X Pro"


def test_category_availability_and_fleet_summary() -> None:
    bikes: list[dict] = []
    add_bike(bikes, "BK-1", "A1", "Electric Bike", 100.0, "Available")
    add_bike(bikes, "BK-2", "A2", "Electric Bike", 100.0, "Rented")
    add_bike(bikes, "BK-3", "A3", "Electric Bike", 100.0, "Maintenance")
    add_bike(bikes, "BK-4", "M1", "Mountain Bike", 80.0, "Booked")

    summary = get_fleet_summary(bikes)
    assert summary == {
        "total": 4,
        "available": 1,
        "booked": 1,
        "rented": 1,
        "maintenance": 1,
        "unavailable": 3,
    }

    df = get_category_availability_stats(bikes)
    eb = df[df["category"] == "Electric Bike"].iloc[0]
    assert int(eb["total"]) == 3
    assert int(eb["available"]) == 1
    assert int(eb["unavailable"]) == 2
