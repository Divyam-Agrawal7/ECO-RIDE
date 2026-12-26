"""Feature 1: Active Rental Extension & Late-Return Fee Calculator for EcoRide.

Guarantees:
- Thread-safe atomic locking (``_EXTENSION_LOCK``) prevents race conditions
  between simultaneous extension requests for the same bike.
- Accounts for overlapping confirmed/active bookings and turnaround buffer.
- When blocked, suggests the maximum available extension in minutes.
- Late-return fee respects configurable grace period, partial-interval upward
  rounding, optional flat initial fee, maximum fee cap, and confirmed extensions.
- Idempotent late-fee application prevents duplicate charges on reprocessed returns.
"""

from __future__ import annotations

import math
import threading
from datetime import datetime, timedelta
from typing import Any

from modules.constants import (
    ACTIVE_BOOKING_STATUSES,
    DATETIME_FORMAT,
    normalize_id,
    now_str,
    parse_datetime,
)
from modules.rentals import find_booking_by_id, generate_next_id

_EXTENSION_LOCK = threading.Lock()


def check_extension_availability(
    booking: dict[str, Any],
    all_bookings: list[dict[str, Any]],
    extension_minutes: int,
    turnaround_buffer_minutes: int = 15,
    bike_status: str = "Rented",
) -> dict[str, Any]:
    """Check if ``booking`` can be extended by ``extension_minutes`` safely."""
    mins = int(extension_minutes)
    if mins <= 0:
        raise ValueError("Extension duration must be greater than 0 minutes.")
    if bike_status == "Maintenance":
        return {
            "available": False,
            "reason": "This bike is flagged for Maintenance and cannot be extended.",
            "max_available_minutes": 0,
            "new_end_time": None,
        }

    cur_end = parse_datetime(booking["end_time"])
    desired_end = cur_end + timedelta(minutes=mins)
    buffer_td = timedelta(minutes=max(0, int(turnaround_buffer_minutes)))
    target_bike = normalize_id(booking["bike_id"]).lower()
    self_id = normalize_id(booking["booking_id"]).lower()

    earliest_next_start: datetime | None = None
    conflict_booking: dict[str, Any] | None = None

    for other in all_bookings:
        if normalize_id(other.get("booking_id", "")).lower() == self_id:
            continue
        if normalize_id(other.get("bike_id", "")).lower() != target_bike:
            continue
        if str(other.get("status", "")).strip() not in ACTIVE_BOOKING_STATUSES:
            continue
        try:
            o_start = parse_datetime(other["start_time"])
        except (KeyError, ValueError):
            continue
        if o_start >= cur_end:
            if earliest_next_start is None or o_start < earliest_next_start:
                earliest_next_start = o_start
            if desired_end + buffer_td > o_start:
                if conflict_booking is None:
                    conflict_booking = other

    if earliest_next_start is not None:
        max_allowed_end = earliest_next_start - buffer_td
        max_mins = max(0, int((max_allowed_end - cur_end).total_seconds() // 60))
    else:
        max_mins = mins

    if conflict_booking is not None:
        return {
            "available": False,
            "reason": (
                f"Conflicts with upcoming booking {conflict_booking['booking_id']} "
                f"(starts {conflict_booking['start_time']}, incl. {turnaround_buffer_minutes}m buffer)."
            ),
            "max_available_minutes": max_mins,
            "next_available_return_time": (cur_end + timedelta(minutes=max_mins)).strftime(DATETIME_FORMAT),
            "new_end_time": None,
        }

    return {
        "available": True,
        "reason": f"Slot available until {desired_end.strftime(DATETIME_FORMAT)}.",
        "max_available_minutes": max_mins,
        "new_end_time": desired_end.strftime(DATETIME_FORMAT),
    }


def extend_active_rental(
    bookings: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    extensions_log: list[dict[str, Any]],
    booking_id: str,
    extension_minutes: int,
    config: dict[str, Any],
    bike_status: str = "Rented",
    requested_by: str = "",
) -> dict[str, Any]:
    """Atomically validate and commit an active rental extension."""
    if not config.get("extensions_enabled", True):
        raise ValueError("Rental extensions are currently disabled by the administrator.")

    mins = int(extension_minutes)
    if mins <= 0:
        raise ValueError("Extension duration must be greater than 0 minutes.")

    with _EXTENSION_LOCK:
        booking = find_booking_by_id(bookings, booking_id)
        if booking is None:
            raise ValueError(f"Booking '{booking_id}' was not found.")
        if booking.get("status") not in ("Active", "Confirmed"):
            raise ValueError(
                f"Only Active or Confirmed bookings can be extended (current status: {booking.get('status')})."
            )

        buffer_mins = int(config.get("turnaround_buffer_minutes", 15))
        check = check_extension_availability(
            booking=booking,
            all_bookings=bookings,
            extension_minutes=mins,
            turnaround_buffer_minutes=buffer_mins,
            bike_status=bike_status,
        )
        if not check["available"]:
            suggestion = (
                f" Maximum available extension: {check['max_available_minutes']} minutes."
                if check["max_available_minutes"] > 0
                else " No additional extension time is currently available."
            )
            raise ValueError(check["reason"] + suggestion)

        old_end = booking["end_time"]
        new_end = check["new_end_time"]
        ext_hours = round(mins / 60.0, 4)
        hourly_rate = float(booking.get("hourly_rate", 0.0))
        additional_cost = round(hourly_rate * ext_hours, 2)

        old_total = round(float(booking.get("final_price", booking.get("estimated_charge", 0.0))), 2)
        new_total = round(old_total + additional_cost, 2)

        booking["end_time"] = new_end
        booking["duration_hours"] = round(float(booking.get("duration_hours", 0.0)) + ext_hours, 2)
        booking["final_price"] = new_total
        booking["estimated_charge"] = new_total
        booking["base_charge"] = round(float(booking.get("base_charge", old_total)) + additional_cost, 2)
        booking["updated_at"] = now_str()

        # Sync matching transaction amount if not yet settled as Paid
        target_bid = normalize_id(booking["booking_id"]).lower()
        for tx in transactions:
            if normalize_id(tx.get("booking_id", "")).lower() == target_bid:
                if tx.get("payment_status") != "Paid":
                    tx["amount"] = new_total
                    tx["base_charge"] = booking["base_charge"]
                    tx["notes"] = f"Updated after +{mins}m extension."
                break

        ext_id = generate_next_id(extensions_log, "extension_id", "EXT-", start=1001)
        audit_entry = {
            "extension_id": ext_id,
            "booking_id": booking["booking_id"],
            "bike_id": booking["bike_id"],
            "customer_id": booking["customer_id"],
            "original_end_time": old_end,
            "new_end_time": new_end,
            "extension_minutes": mins,
            "additional_cost": additional_cost,
            "previous_total": old_total,
            "revised_total": new_total,
            "requested_by": requested_by or booking["customer_id"],
            "timestamp": now_str(),
        }
        extensions_log.append(audit_entry)
        return audit_entry


def calculate_late_return_fee(
    scheduled_return_time: str | datetime,
    actual_return_time: str | datetime,
    grace_period_minutes: int = 10,
    billing_interval_minutes: int = 15,
    fee_per_interval: float = 20.0,
    initial_flat_fee: float = 0.0,
    max_fee: float | None = 500.0,
) -> dict[str, Any]:
    """Calculate late-return fee with grace period and upward partial-interval rounding.

    Example:
        Scheduled 17:00, grace 10m, actual 17:36, ₹20 / 15m
        -> chargeable 26m -> ceil(26 / 15) = 2 intervals -> ₹40.00
    """
    sched_dt = parse_datetime(scheduled_return_time)
    actual_dt = parse_datetime(actual_return_time)
    grace = max(0, int(grace_period_minutes))
    interval = max(1, int(billing_interval_minutes))
    rate = max(0.0, float(fee_per_interval))
    flat = max(0.0, float(initial_flat_fee))

    late_minutes_raw = max(0, int((actual_dt - sched_dt).total_seconds() // 60))
    chargeable_minutes = max(0, late_minutes_raw - grace)

    if chargeable_minutes <= 0:
        return {
            "scheduled_return_time": sched_dt.strftime(DATETIME_FORMAT),
            "actual_return_time": actual_dt.strftime(DATETIME_FORMAT),
            "grace_period_minutes": grace,
            "raw_late_minutes": late_minutes_raw,
            "chargeable_minutes": 0,
            "billing_intervals": 0,
            "final_fee": 0.0,
            "breakdown": "Returned on time or within grace period — ₹0.00 late fee.",
        }

    intervals = int(math.ceil(chargeable_minutes / interval))
    fee = round(flat + (intervals * rate), 2)
    if max_fee is not None and float(max_fee) > 0:
        fee = min(fee, round(float(max_fee), 2))

    return {
        "scheduled_return_time": sched_dt.strftime(DATETIME_FORMAT),
        "actual_return_time": actual_dt.strftime(DATETIME_FORMAT),
        "grace_period_minutes": grace,
        "raw_late_minutes": late_minutes_raw,
        "chargeable_minutes": chargeable_minutes,
        "billing_intervals": intervals,
        "final_fee": fee,
        "breakdown": (
            f"{chargeable_minutes}m beyond {grace}m grace → {intervals} interval(s) "
            f"× ₹{rate:.2f}" + (f" + ₹{flat:.2f} flat" if flat > 0 else "") + f" = ₹{fee:.2f}"
        ),
    }


def apply_late_return_fee_once(
    booking: dict[str, Any],
    transaction: dict[str, Any] | None,
    actual_return_time: str | datetime,
    config: dict[str, Any],
) -> dict[str, Any]:
    """Idempotently compute and attach late-return fee details to ``booking`` & ``transaction``."""
    if booking.get("late_fee_processed"):
        return {
            "skipped_duplicate": True,
            "final_fee": float(booking.get("late_fee_amount", 0.0)),
            "breakdown": booking.get("late_fee_breakdown", "Already processed."),
        }

    calc = calculate_late_return_fee(
        scheduled_return_time=booking["end_time"],
        actual_return_time=actual_return_time,
        grace_period_minutes=int(config.get("late_grace_period_minutes", 10)),
        billing_interval_minutes=int(config.get("late_billing_interval_minutes", 15)),
        fee_per_interval=float(config.get("late_fee_per_interval", 20.0)),
        initial_flat_fee=float(config.get("late_initial_flat_fee", 0.0)),
        max_fee=float(config.get("late_max_fee", 500.0)),
    )

    booking["actual_return_time"] = calc["actual_return_time"]
    booking["late_fee_amount"] = calc["final_fee"]
    booking["late_fee_breakdown"] = calc["breakdown"]
    booking["late_fee_processed"] = True

    if transaction is not None and calc["final_fee"] > 0:
        transaction["late_fee_amount"] = calc["final_fee"]
        transaction["amount"] = round(float(transaction.get("amount", 0.0)) + calc["final_fee"], 2)
        booking["final_price"] = transaction["amount"]
        booking["estimated_charge"] = transaction["amount"]

    return {**calc, "skipped_duplicate": False}
