"""Unit tests for Module B: Customers, Bookings, Overlap Logic, Lifecycle & Payments."""

from __future__ import annotations

import pytest

from modules.customers import add_customer, get_customer_rental_history, search_customers
from modules.inventory import add_bike
from modules.rentals import (
    calculate_end_time,
    calculate_rental_charge,
    cancel_booking,
    complete_rental,
    create_booking,
    intervals_overlap,
    start_rental,
)


def _setup_world():
    bikes: list[dict] = []
    customers: list[dict] = []
    bookings: list[dict] = []
    transactions: list[dict] = []
    add_bike(bikes, "BK-101", "TVS Ntorq", "Gearless Scooter", 120.0, "Available")
    add_bike(bikes, "BK-102", "Scott Road", "Road Bike", 150.0, "Maintenance")
    add_customer(customers, "CUS-101", "Aarav Sharma", "9845011223", "aarav@example.com")
    return bikes, customers, bookings, transactions


def test_rental_charge_and_end_time() -> None:
    assert calculate_rental_charge(120.0, 3.0) == 360.00
    assert calculate_rental_charge(99.5, 1.5) == 149.25
    assert calculate_end_time("2026-12-23 10:00", 3.0) == "2026-12-23 13:00"

    with pytest.raises(ValueError):
        calculate_rental_charge(120.0, 0.0)
    with pytest.raises(ValueError):
        calculate_rental_charge(-10.0, 2.0)


def test_interval_overlap_logic() -> None:
    # Overlapping slots
    assert intervals_overlap("2026-12-23 10:00", "2026-12-23 13:00", "2026-12-23 12:00", "2026-12-23 15:00")
    # Adjacent (back-to-back) slots must NOT overlap
    assert not intervals_overlap("2026-12-23 10:00", "2026-12-23 12:00", "2026-12-23 12:00", "2026-12-23 14:00")


def test_booking_validation_and_overlap_prevention() -> None:
    bikes, customers, bookings, transactions = _setup_world()

    # Valid booking
    bkg, tx = create_booking(
        bikes, customers, bookings, transactions,
        booking_id="BKG-1",
        customer_id="CUS-101",
        bike_id="BK-101",
        start_time="2026-12-24 10:00",
        duration_hours=3.0,
    )
    assert bkg["estimated_charge"] == 360.00
    assert bkg["end_time"] == "2026-12-24 13:00"
    assert tx["payment_status"] == "Pending"
    assert bikes[0]["status"] == "Booked"

    # Duplicate booking ID rejected
    with pytest.raises(ValueError, match="already exists"):
        create_booking(
            bikes, customers, bookings, transactions,
            "bkg-1", "CUS-101", "BK-101", "2026-12-25 10:00", 2.0
        )

    # Missing customer / bike rejected
    with pytest.raises(ValueError, match="Customer ID"):
        create_booking(bikes, customers, bookings, transactions, "BKG-2", "CUS-999", "BK-101", "2026-12-25 10:00", 2.0)
    with pytest.raises(ValueError, match="Bike ID"):
        create_booking(bikes, customers, bookings, transactions, "BKG-2", "CUS-101", "BK-999", "2026-12-25 10:00", 2.0)

    # Maintenance bike rejected
    with pytest.raises(ValueError, match="Maintenance"):
        create_booking(bikes, customers, bookings, transactions, "BKG-2", "CUS-101", "BK-102", "2026-12-25 10:00", 2.0)

    # Overlapping reservation rejected
    with pytest.raises(ValueError, match="already reserved"):
        create_booking(bikes, customers, bookings, transactions, "BKG-3", "CUS-101", "BK-101", "2026-12-24 12:00", 2.0)

    # Adjacent non-overlapping reservation succeeds
    bkg2, _ = create_booking(
        bikes, customers, bookings, transactions,
        "BKG-4", "CUS-101", "BK-101", "2026-12-24 13:00", 2.0
    )
    assert bkg2["start_time"] == "2026-12-24 13:00"


def test_cancel_keeps_bike_booked_if_other_booking_exists_else_releases() -> None:
    bikes, customers, bookings, transactions = _setup_world()
    create_booking(bikes, customers, bookings, transactions, "BKG-1", "CUS-101", "BK-101", "2026-12-24 10:00", 2.0)
    create_booking(bikes, customers, bookings, transactions, "BKG-2", "CUS-101", "BK-101", "2026-12-24 14:00", 2.0)

    # Cancelling BKG-1 keeps bike Booked because BKG-2 still requires it.
    bkg1, tx1 = cancel_booking(bikes, bookings, transactions, "BKG-1", reason="Schedule shift")
    assert bkg1["status"] == "Cancelled"
    assert tx1["payment_status"] == "Failed"
    assert bikes[0]["status"] == "Booked"

    # Cancelling BKG-2 now releases the bike to Available.
    cancel_booking(bikes, bookings, transactions, "BKG-2")
    assert bikes[0]["status"] == "Available"


def test_start_complete_and_customer_history() -> None:
    bikes, customers, bookings, transactions = _setup_world()
    create_booking(bikes, customers, bookings, transactions, "BKG-10", "CUS-101", "BK-101", "2026-12-24 10:00", 3.0)
    start_rental(bikes, bookings, "BKG-10")
    assert bikes[0]["status"] == "Rented"

    bkg, tx = complete_rental(bikes, bookings, transactions, "BKG-10", payment_status="Paid", payment_method="UPI")
    assert bkg["status"] == "Completed"
    assert tx["payment_status"] == "Paid"
    assert tx["payment_method"] == "UPI"
    assert bikes[0]["status"] == "Available"

    # Maintenance bikes are NOT released on completion
    bikes[0]["status"] = "Maintenance"
    assert bikes[0]["status"] == "Maintenance"
    from modules.inventory import sync_bike_status
    assert sync_bike_status(bikes, "BK-101", bookings) == "Maintenance"

    assert len(search_customers(customers, "aarav")) == 1
    hist = get_customer_rental_history("CUS-101", bookings, transactions, bikes)
    assert len(hist) == 1
    assert hist[0]["booking_status"] == "Completed"
    assert hist[0]["payment_status"] == "Paid"
