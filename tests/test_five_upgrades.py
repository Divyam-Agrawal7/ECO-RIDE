"""Automated tests for all 5 EcoRide upgrades (offline safe, mocked external APIs)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
import requests

from modules.config_manager import get_default_config
from modules.extensions_fees import (
    apply_late_return_fee_once,
    calculate_late_return_fee,
    check_extension_availability,
    extend_active_rental,
)
from modules.green_impact import (
    calculate_carbon_savings,
    get_customer_green_impact,
    get_fleet_green_impact,
    get_green_rider_leaderboard,
    record_trip_green_impact_once,
)
from modules.reviews import (
    get_bike_rating_summary,
    moderate_review,
    submit_or_update_review,
)
from modules.weather_estimator import (
    _WEATHER_CACHE,
    estimate_trip_cost_and_battery,
    fetch_live_weather,
    map_wmo_code,
)


def test_rental_extension_and_late_return_fee_rules() -> None:
    cfg = get_default_config()
    bookings = [
        {
            "booking_id": "B1",
            "bike_id": "BK1",
            "customer_id": "C1",
            "start_time": "2026-12-26 10:00",
            "end_time": "2026-12-26 12:00",
            "duration_hours": 2.0,
            "hourly_rate": 120.0,
            "base_charge": 240.0,
            "final_price": 240.0,
            "estimated_charge": 240.0,
            "status": "Active",
        },
        {
            "booking_id": "B2",
            "bike_id": "BK1",
            "customer_id": "C2",
            "start_time": "2026-12-26 13:00",
            "end_time": "2026-12-26 15:00",
            "duration_hours": 2.0,
            "hourly_rate": 120.0,
            "final_price": 240.0,
            "status": "Confirmed",
        },
    ]
    txs = [{"transaction_id": "T1", "booking_id": "B1", "amount": 240.0, "payment_status": "Pending"}]
    ext_log: list[dict] = []

    # 60m extension would end at 13:00, violating 15m buffer before B2 at 13:00!
    chk = check_extension_availability(bookings[0], bookings, 60, turnaround_buffer_minutes=15)
    assert chk["available"] is False
    assert chk["max_available_minutes"] == 45

    with pytest.raises(ValueError, match="Conflicts with upcoming booking"):
        extend_active_rental(bookings, txs, ext_log, "B1", 60, cfg)

    # 30m extension succeeds cleanly!
    entry = extend_active_rental(bookings, txs, ext_log, "B1", 30, cfg)
    assert entry["new_end_time"] == "2026-12-26 12:30"
    assert entry["additional_cost"] == 60.0
    assert bookings[0]["final_price"] == 300.0
    assert len(ext_log) == 1

    # Late return within 10m grace -> ₹0
    assert calculate_late_return_fee("2026-12-26 17:00", "2026-12-26 17:10")["final_fee"] == 0.0
    # Spec example: 17:00 scheduled, 10m grace, 17:36 actual -> 26m -> 2 intervals * ₹20 = ₹40
    late = calculate_late_return_fee("2026-12-26 17:00", "2026-12-26 17:36", 10, 15, 20.0)
    assert late["chargeable_minutes"] == 26
    assert late["billing_intervals"] == 2
    assert late["final_fee"] == 40.0

    # Idempotent fee application (never charges twice!)
    res1 = apply_late_return_fee_once(bookings[0], txs[0], "2026-12-26 13:06", cfg)
    assert res1["skipped_duplicate"] is False
    assert res1["final_fee"] == 40.0
    res2 = apply_late_return_fee_once(bookings[0], txs[0], "2026-12-26 13:06", cfg)
    assert res2["skipped_duplicate"] is True


def test_bike_reviews_validation_aggregation_and_moderation() -> None:
    bookings = [
        {"booking_id": "B1", "bike_id": "BK1", "customer_id": "C1", "status": "Completed"},
        {"booking_id": "B2", "bike_id": "BK1", "customer_id": "C1", "status": "Active"},
        {"booking_id": "B3", "bike_id": "BK1", "customer_id": "C2", "status": "Completed"},
    ]
    reviews: list[dict] = []

    # Active booking cannot be reviewed
    with pytest.raises(ValueError, match="Only Completed"):
        submit_or_update_review(reviews, bookings, "C1", "B2", 5, "Great")
    # Invalid star rating rejected
    with pytest.raises(ValueError, match="between 1 and 5"):
        submit_or_update_review(reviews, bookings, "C1", "B1", 6, "Too high")
    # Cannot review another customer's booking
    with pytest.raises(ValueError, match="own bookings"):
        submit_or_update_review(reviews, bookings, "C2", "B1", 4, "Nope")

    r1 = submit_or_update_review(reviews, bookings, "C1", "B1", 5, "<b>Smooth!</b>")
    assert "<b>" not in r1["comment"]
    # Duplicate submission updates existing review rather than duplicating
    submit_or_update_review(reviews, bookings, "C1", "B1", 4, "Updated review")
    assert len(reviews) == 1

    submit_or_update_review(reviews, bookings, "C2", "B3", 5, "Loved it")
    summary = get_bike_rating_summary(reviews, "BK1")
    assert summary["average_rating"] == 4.5
    assert summary["count"] == 2

    # Hidden review excluded from average
    moderate_review(reviews, r1["review_id"], "hidden")
    summary_after = get_bike_rating_summary(reviews, "BK1")
    assert summary_after["count"] == 1
    assert summary_after["average_rating"] == 5.0

    # Bike with no reviews
    assert get_bike_rating_summary(reviews, "BK-NONE")["average_rating"] is None


def test_trip_cost_and_battery_range_estimator() -> None:
    cfg = get_default_config()
    est = estimate_trip_cost_and_battery(
        route_distance_km=10.0,
        rental_duration_hours=2.0,
        hourly_rate=90.0,
        battery_capacity_kwh=2.9,
        current_battery_pct=80.0,
        energy_kwh_per_km=0.032,
        config=cfg,
        round_trip=False,
    )
    assert est["ev_rental_cost"] == 180.0
    assert est["estimated_petrol_cab_cost"] == 230.0  # 50 + 10*18
    assert est["estimated_savings"] == 50.0
    assert est["trip_feasible"] is True

    # Insufficient battery warning
    low = estimate_trip_cost_and_battery(100.0, 4.0, 100.0, 2.0, 20.0, 0.04, cfg)
    assert low["trip_feasible"] is False


def test_carbon_footprint_tracker_and_privacy_safe_leaderboard() -> None:
    cfg = get_default_config()
    green_log: list[dict] = []
    customers = [{"customer_id": "C1", "full_name": "Aarav Sharma", "phone": "9845011223", "email": "secret@example.com"}]
    completed = {"booking_id": "B1", "customer_id": "C1", "bike_id": "BK1", "status": "Completed", "start_time": "2026-12-26 10:00"}
    cancelled = {"booking_id": "B2", "customer_id": "C1", "bike_id": "BK1", "status": "Cancelled", "start_time": "2026-12-26 12:00"}

    assert record_trip_green_impact_once(green_log, cancelled, 10.0, 0.032, cfg)["skipped"] is True
    assert record_trip_green_impact_once(green_log, completed, 10.0, 0.032, cfg)["skipped"] is False
    # Duplicate ignored
    assert record_trip_green_impact_once(green_log, completed, 10.0, 0.032, cfg)["skipped"] is True

    c_imp = get_customer_green_impact(green_log, "C1")
    f_imp = get_fleet_green_impact(green_log)
    assert c_imp["total_co2_saved_kg"] == f_imp["total_net_co2_saved_kg"]
    assert calculate_carbon_savings(10.0, 0.032, cfg)["net_co2_saved_kg"] > 0

    lb = get_green_rider_leaderboard(green_log, customers)
    assert len(lb) == 1
    assert lb.iloc[0]["rider"] == "Aarav S."
    assert "secret@example.com" not in lb.to_string()
    assert "9845011223" not in lb.to_string()


def test_open_meteo_weather_service_mocked() -> None:
    _WEATHER_CACHE.clear()
    assert map_wmo_code(0) == ("Clear", "☀️")
    assert map_wmo_code(95)[0] == "Thunderstorm"

    mock_resp = MagicMock()
    mock_resp.raise_for_status.return_value = None
    mock_resp.json.return_value = {
        "current": {"temperature_2m": 26.4, "precipitation": 0.0, "weather_code": 2, "wind_speed_10m": 12.3}
    }
    with patch("modules.weather_estimator.requests.get", return_value=mock_resp):
        wx = fetch_live_weather(12.9716, 77.5946, force_refresh=True)
        assert wx["temperature_c"] == 26.4
        assert wx["condition"] == "Partly Cloudy"
        assert wx["from_cache"] is False

    # Second call hits cache
    cached = fetch_live_weather(12.9716, 77.5946, ttl_seconds=600)
    assert cached["from_cache"] is True

    # Failure with empty cache raises clean error
    with patch("modules.weather_estimator.requests.get", side_effect=requests.RequestException("offline")):
        with pytest.raises(RuntimeError, match="Weather service unavailable"):
            fetch_live_weather(10.0, 76.0, force_refresh=True)
