"""Unit tests for Module C: Analytics & Revenue Integrity."""

from __future__ import annotations

from modules.analytics import compute_analytics


def test_empty_analytics_handled_gracefully() -> None:
    result = compute_analytics([], [], [], [])
    assert result["total_completed_rentals"] == 0
    assert result["total_realised_revenue"] == 0.0
    assert result["avg_rental_duration"] == 0.0
    assert result["popular_categories"] == []
    assert result["top_bikes"].empty
    assert result["frequent_customers"].empty
    assert result["monthly_stats"].empty


def test_revenue_excludes_pending_failed_and_cancelled() -> None:
    bikes = [
        {"bike_id": "BK-1", "model": "Ather", "category": "Electric Bike", "price_per_hour": 100.0, "status": "Available"},
        {"bike_id": "BK-2", "model": "Trek", "category": "Mountain Bike", "price_per_hour": 120.0, "status": "Available"},
        {"bike_id": "BK-3", "model": "Activa", "category": "Gearless Scooter", "price_per_hour": 80.0, "status": "Available"},
        {"bike_id": "BK-4", "model": "Btwin", "category": "Hybrid", "price_per_hour": 60.0, "status": "Available"},
    ]
    customers = [
        {"customer_id": "C1", "full_name": "Aarav", "phone": "9999999991"},
        {"customer_id": "C2", "full_name": "Diya", "phone": "9999999992"},
    ]
    bookings = [
        # Realised: Completed + Paid = 300
        {"booking_id": "B1", "customer_id": "C1", "bike_id": "BK-1", "start_time": "2026-10-05 10:00", "end_time": "2026-10-05 13:00", "duration_hours": 3.0, "hourly_rate": 100.0, "estimated_charge": 300.0, "status": "Completed"},
        # Realised: Completed + Paid = 200
        {"booking_id": "B2", "customer_id": "C1", "bike_id": "BK-1", "start_time": "2026-11-05 10:00", "end_time": "2026-11-05 12:00", "duration_hours": 2.0, "hourly_rate": 100.0, "estimated_charge": 200.0, "status": "Completed"},
        # Completed + Pending -> excluded from realised revenue!
        {"booking_id": "B3", "customer_id": "C2", "bike_id": "BK-2", "start_time": "2026-11-08 10:00", "end_time": "2026-11-08 11:00", "duration_hours": 1.0, "hourly_rate": 120.0, "estimated_charge": 120.0, "status": "Completed"},
        # Completed + Failed -> excluded from realised revenue!
        {"booking_id": "B4", "customer_id": "C2", "bike_id": "BK-3", "start_time": "2026-11-10 10:00", "end_time": "2026-11-10 12:00", "duration_hours": 2.0, "hourly_rate": 80.0, "estimated_charge": 160.0, "status": "Completed"},
        # Cancelled even though marked Paid -> NEVER counted!
        {"booking_id": "B5", "customer_id": "C2", "bike_id": "BK-4", "start_time": "2026-11-12 10:00", "end_time": "2026-11-12 14:00", "duration_hours": 4.0, "hourly_rate": 60.0, "estimated_charge": 240.0, "status": "Cancelled"},
    ]
    transactions = [
        {"transaction_id": "T1", "booking_id": "B1", "amount": 300.0, "payment_status": "Paid"},
        {"transaction_id": "T2", "booking_id": "B2", "amount": 200.0, "payment_status": "Paid"},
        {"transaction_id": "T3", "booking_id": "B3", "amount": 120.0, "payment_status": "Pending"},
        {"transaction_id": "T4", "booking_id": "B4", "amount": 160.0, "payment_status": "Failed"},
        {"transaction_id": "T5", "booking_id": "B5", "amount": 240.0, "payment_status": "Paid"},
    ]

    result = compute_analytics(bikes, customers, bookings, transactions)
    assert result["total_realised_revenue"] == 500.00
    assert result["pending_revenue"] == 120.00
    assert result["total_completed_rentals"] == 4
    assert result["cancelled_bookings_count"] == 1
    assert result["avg_rental_duration"] == 2.0

    # Top 3 bikes ranked by completed rentals
    assert len(result["top_bikes"]) == 3
    assert result["top_bikes"].iloc[0]["bike_id"] == "BK-1"
    assert result["top_bikes_has_ties"] is True

    # Most popular category
    assert result["popular_categories"] == ["Electric Bike"]

    # Frequent customer ranking (tie at 2 completed each; C1 wins tie-break on spend)
    assert result["frequent_customers"].iloc[0]["customer_id"] == "C1"
    assert result["frequent_customers"].iloc[0]["total_spend"] == 500.00


def test_date_range_filter_and_category_tie() -> None:
    bikes = [
        {"bike_id": "BK-1", "model": "E1", "category": "Electric Bike", "price_per_hour": 100.0, "status": "Available"},
        {"bike_id": "BK-2", "model": "M1", "category": "Mountain Bike", "price_per_hour": 100.0, "status": "Available"},
    ]
    customers = [{"customer_id": "C1", "full_name": "Test", "phone": "9999999999"}]
    bookings = [
        {"booking_id": "B1", "customer_id": "C1", "bike_id": "BK-1", "start_time": "2026-09-10 09:00", "end_time": "2026-09-10 11:00", "duration_hours": 2.0, "hourly_rate": 100.0, "estimated_charge": 200.0, "status": "Completed"},
        {"booking_id": "B2", "customer_id": "C1", "bike_id": "BK-2", "start_time": "2026-10-10 09:00", "end_time": "2026-10-10 11:00", "duration_hours": 2.0, "hourly_rate": 100.0, "estimated_charge": 200.0, "status": "Completed"},
    ]
    transactions = [
        {"transaction_id": "T1", "booking_id": "B1", "amount": 200.0, "payment_status": "Paid"},
        {"transaction_id": "T2", "booking_id": "B2", "amount": 200.0, "payment_status": "Paid"},
    ]

    tied = compute_analytics(bikes, customers, bookings, transactions)
    assert tied["popular_categories"] == ["Electric Bike", "Mountain Bike"]

    oct_only = compute_analytics(bikes, customers, bookings, transactions, start_date="2026-10-01", end_date="2026-10-31")
    assert oct_only["total_completed_rentals"] == 1
    assert oct_only["total_realised_revenue"] == 200.0
