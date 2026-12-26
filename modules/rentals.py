"""Module B (Bookings & Transactions): Rental processing and conflict checking.

Handles:
- Rental charge calculation: ``hourly_rate * duration_hours``
- Half-open interval overlap detection: ``start1 < end2 and start2 < end1``
- Booking creation, start, cancellation, completion, and payment recording
- Automatic synchronization between bookings, transactions, and bike inventory
"""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any

from modules.constants import (
    ACTIVE_BOOKING_STATUSES,
    DATETIME_FORMAT,
    DYNAMIC_OFFPEAK_IDLE_RATIO,
    DYNAMIC_OFFPEAK_MULTIPLIER,
    DYNAMIC_SURGE_AVAILABLE_THRESHOLD,
    DYNAMIC_SURGE_MULTIPLIER,
    PAYMENT_METHODS,
    PAYMENT_STATUSES,
    normalize_id,
    now_str,
    parse_datetime,
)
from modules.customers import find_customer_by_id
from modules.inventory import find_bike_by_id, sync_bike_status
from modules.rewards import (
    calculate_booking_pricing,
    process_completed_paid_rewards,
    restore_redeemed_points_on_refund,
)


def calculate_dynamic_rate(
    base_hourly_rate: float,
    bikes: list[dict[str, Any]],
) -> dict[str, Any]:
    """Adjust hourly rate based on real-time fleet availability (supply & demand).

    - Fewer than 2 bikes available -> Peak Demand (1.2x rate, +20%)
    - More than 70% of bikes available -> Early Bird / Happy Hour (0.85x rate, -15%)
    - Otherwise -> Standard Rate (1.0x)
    """
    base_rate = round(float(base_hourly_rate), 2)
    total_bikes = len(bikes)
    available_bikes = sum(1 for b in bikes if str(b.get("status", "")).strip() == "Available")
    idle_ratio = (available_bikes / total_bikes) if total_bikes > 0 else 0.0

    if total_bikes > 0 and available_bikes < DYNAMIC_SURGE_AVAILABLE_THRESHOLD:
        multiplier = DYNAMIC_SURGE_MULTIPLIER
        label = "Peak Demand (1.2x)"
        reason = f"Only {available_bikes} of {total_bikes} bike(s) available (< {DYNAMIC_SURGE_AVAILABLE_THRESHOLD})."
        mode = "surge"
    elif total_bikes > 0 and idle_ratio > DYNAMIC_OFFPEAK_IDLE_RATIO:
        multiplier = DYNAMIC_OFFPEAK_MULTIPLIER
        label = "Happy Hour / Off-Peak (15% Off)"
        reason = f"{available_bikes} of {total_bikes} bikes ({idle_ratio * 100:.0f}%) are sitting idle (> 70%)."
        mode = "offpeak"
    else:
        multiplier = 1.0
        label = "Standard Rate (1.0x)"
        reason = f"{available_bikes} of {total_bikes} bikes ({idle_ratio * 100:.0f}%) available."
        mode = "standard"

    adjusted_rate = round(base_rate * multiplier, 2)
    return {
        "base_hourly_rate": base_rate,
        "adjusted_rate": adjusted_rate,
        "multiplier": multiplier,
        "label": label,
        "reason": reason,
        "mode": mode,
        "available_bikes": available_bikes,
        "total_bikes": total_bikes,
        "idle_ratio": round(idle_ratio, 4),
    }


def calculate_rental_charge(hourly_rate: float, duration_hours: float) -> float:
    """Calculate total rental charge in INR rounded to two decimal places."""
    rate = float(hourly_rate)
    duration = float(duration_hours)
    if rate < 0:
        raise ValueError("Hourly rental rate cannot be negative.")
    if duration <= 0:
        raise ValueError("Rental duration must be greater than 0 hours.")
    return round(rate * duration, 2)


def calculate_end_time(start_time: str | datetime, duration_hours: float) -> str:
    """Compute the booking end date-time formatted as ``YYYY-MM-DD HH:MM``."""
    duration = float(duration_hours)
    if duration <= 0:
        raise ValueError("Rental duration must be greater than 0 hours.")
    start_dt = parse_datetime(start_time)
    end_dt = start_dt + timedelta(hours=duration)
    return end_dt.strftime(DATETIME_FORMAT)


def intervals_overlap(
    start_a: str | datetime,
    end_a: str | datetime,
    start_b: str | datetime,
    end_b: str | datetime,
) -> bool:
    """Return True if half-open intervals ``[start_a, end_a)`` and ``[start_b, end_b)`` overlap.

    Adjacent intervals (e.g., 10:00-12:00 and 12:00-14:00) do NOT conflict.
    """
    a1, a2 = parse_datetime(start_a), parse_datetime(end_a)
    b1, b2 = parse_datetime(start_b), parse_datetime(end_b)
    return a1 < b2 and b1 < a2


def find_booking_by_id(
    bookings: list[dict[str, Any]], booking_id: str
) -> dict[str, Any] | None:
    """Find a booking by ID (case-insensitive)."""
    target = normalize_id(booking_id).lower()
    if not target:
        return None
    for booking in bookings:
        if str(booking.get("booking_id", "")).strip().lower() == target:
            return booking
    return None


def find_transaction_by_booking_id(
    transactions: list[dict[str, Any]], booking_id: str
) -> dict[str, Any] | None:
    """Find the transaction linked to ``booking_id`` (case-insensitive)."""
    target = normalize_id(booking_id).lower()
    if not target:
        return None
    for tx in transactions:
        if str(tx.get("booking_id", "")).strip().lower() == target:
            return tx
    return None


def generate_next_id(
    records: list[dict[str, Any]], id_key: str, prefix: str, start: int = 1001
) -> str:
    """Generate the next sequential readable identifier such as ``BKG-1015``."""
    pattern = re.compile(rf"^{re.escape(prefix)}(\d+)$", re.IGNORECASE)
    highest = start - 1
    for record in records:
        value = str(record.get(id_key, "")).strip()
        match = pattern.match(value)
        if match:
            highest = max(highest, int(match.group(1)))
    return f"{prefix}{highest + 1}"


def find_conflicting_bookings(
    bookings: list[dict[str, Any]],
    bike_id: str,
    start_time: str | datetime,
    end_time: str | datetime,
    exclude_booking_id: str | None = None,
) -> list[dict[str, Any]]:
    """Return active/confirmed bookings for ``bike_id`` that overlap ``[start_time, end_time)``."""
    target_bike = normalize_id(bike_id).lower()
    excluded = normalize_id(exclude_booking_id).lower() if exclude_booking_id else ""
    conflicts: list[dict[str, Any]] = []

    for booking in bookings:
        if str(booking.get("bike_id", "")).strip().lower() != target_bike:
            continue
        if str(booking.get("status", "")).strip() not in ACTIVE_BOOKING_STATUSES:
            continue
        if excluded and str(booking.get("booking_id", "")).strip().lower() == excluded:
            continue
        try:
            if intervals_overlap(start_time, end_time, booking["start_time"], booking["end_time"]):
                conflicts.append(booking)
        except (KeyError, ValueError):
            continue

    return conflicts


def check_bike_availability(
    bikes: list[dict[str, Any]],
    bookings: list[dict[str, Any]],
    bike_id: str,
    start_time: str | datetime,
    duration_hours: float,
    exclude_booking_id: str | None = None,
) -> tuple[bool, str, list[dict[str, Any]]]:
    """Validate whether a bike can accommodate the requested booking interval.

    Returns ``(is_available, message, conflicting_bookings)``.
    """
    bike = find_bike_by_id(bikes, bike_id)
    if bike is None:
        return False, f"Bike ID '{bike_id}' does not exist.", []
    if bike.get("status") == "Maintenance":
        return False, f"Bike '{bike['bike_id']}' ({bike['model']}) is currently under Maintenance.", []

    try:
        start_dt = parse_datetime(start_time)
        end_str = calculate_end_time(start_dt, duration_hours)
    except ValueError as exc:
        return False, str(exc), []

    conflicts = find_conflicting_bookings(
        bookings,
        bike["bike_id"],
        start_dt,
        end_str,
        exclude_booking_id=exclude_booking_id,
    )
    if conflicts:
        desc = ", ".join(
            f"{c['booking_id']} ({c['start_time']} to {c['end_time']}, {c['status']})"
            for c in conflicts
        )
        return (
            False,
            f"Bike '{bike['bike_id']}' is already reserved during that time: {desc}.",
            conflicts,
        )

    return (
        True,
        f"Bike '{bike['bike_id']}' is available from {start_dt.strftime(DATETIME_FORMAT)} to {end_str}.",
        [],
    )


def create_booking(
    bikes: list[dict[str, Any]],
    customers: list[dict[str, Any]],
    bookings: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    booking_id: str,
    customer_id: str,
    bike_id: str,
    start_time: str | datetime,
    duration_hours: float,
    initial_status: str = "Confirmed",
    payment_status: str = "Pending",
    payment_method: str = "UPI",
    notes: str = "",
    redeem_points: int = 0,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Create a validated booking, matching transaction (with discounts), and update bike status."""
    clean_booking_id = normalize_id(booking_id)
    if not clean_booking_id:
        raise ValueError("Booking ID is required.")
    if find_booking_by_id(bookings, clean_booking_id) is not None:
        raise ValueError(
            f"Booking ID '{clean_booking_id}' already exists. Please use a unique ID."
        )

    customer = find_customer_by_id(customers, customer_id)
    if customer is None:
        raise ValueError(f"Customer ID '{customer_id}' does not exist.")

    bike = find_bike_by_id(bikes, bike_id)
    if bike is None:
        raise ValueError(f"Bike ID '{bike_id}' does not exist.")
    if bike.get("status") == "Maintenance":
        raise ValueError(
            f"Bike '{bike['bike_id']}' is under Maintenance and cannot be booked."
        )

    if initial_status not in ("Confirmed", "Active"):
        raise ValueError("New bookings must start with status 'Confirmed' or 'Active'.")
    if payment_status not in PAYMENT_STATUSES:
        raise ValueError(
            f"Invalid payment status '{payment_status}'. Choose from: {', '.join(PAYMENT_STATUSES)}."
        )
    if payment_method and payment_method not in PAYMENT_METHODS:
        raise ValueError(
            f"Invalid payment method '{payment_method}'. Choose from: {', '.join(PAYMENT_METHODS)}."
        )

    start_dt = parse_datetime(start_time)
    duration = round(float(duration_hours), 2)
    if duration <= 0:
        raise ValueError("Rental duration must be greater than 0 hours.")

    end_str = calculate_end_time(start_dt, duration)
    available, reason, _ = check_bike_availability(
        bikes, bookings, bike["bike_id"], start_dt, duration
    )
    if not available:
        raise ValueError(reason)

    base_hourly_rate = round(float(bike["price_per_hour"]), 2)
    dyn = calculate_dynamic_rate(base_hourly_rate, bikes)
    hourly_rate = dyn["adjusted_rate"]
    pricing = calculate_booking_pricing(
        hourly_rate=hourly_rate,
        duration_hours=duration,
        customer=customer,
        redeem_points=redeem_points,
    )
    timestamp = now_str()

    booking_record = {
        "booking_id": clean_booking_id,
        "customer_id": customer["customer_id"],
        "bike_id": bike["bike_id"],
        "start_time": start_dt.strftime(DATETIME_FORMAT),
        "duration_hours": duration,
        "end_time": end_str,
        "base_hourly_rate": base_hourly_rate,
        "dynamic_pricing_label": dyn["label"],
        "dynamic_multiplier": dyn["multiplier"],
        "hourly_rate": hourly_rate,
        "base_charge": pricing["base_charge"],
        "membership_tier": pricing["membership_tier"],
        "membership_discount_rate": pricing["membership_discount_rate"],
        "membership_discount": pricing["membership_discount"],
        "redeem_points": pricing["redeem_points"],
        "redemption_discount": pricing["redemption_discount"],
        "total_discount": pricing["total_discount"],
        "final_price": pricing["final_price"],
        "estimated_charge": pricing["final_price"],
        "expected_points_earned": pricing["expected_points_earned"],
        "status": initial_status,
        "notes": (notes or "").strip(),
        "created_at": timestamp,
        "updated_at": timestamp,
    }
    bookings.append(booking_record)

    tx_id = generate_next_id(transactions, "transaction_id", "TXN-", start=1001)
    transaction_record = {
        "transaction_id": tx_id,
        "booking_id": clean_booking_id,
        "customer_id": customer["customer_id"],
        "bike_id": bike["bike_id"],
        "base_charge": pricing["base_charge"],
        "membership_tier": pricing["membership_tier"],
        "membership_discount_rate": pricing["membership_discount_rate"],
        "membership_discount": pricing["membership_discount"],
        "redeem_points": pricing["redeem_points"],
        "redemption_discount": pricing["redemption_discount"],
        "total_discount": pricing["total_discount"],
        "amount": pricing["final_price"],
        "payment_status": payment_status,
        "payment_method": payment_method if payment_status == "Paid" else (payment_method or ""),
        "transaction_date": timestamp,
        "notes": "Upfront payment recorded (simulated)." if payment_status == "Paid" else "Awaiting completion/payment.",
    }
    transactions.append(transaction_record)

    sync_bike_status(bikes, bike["bike_id"], bookings)
    return booking_record, transaction_record


def start_rental(
    bikes: list[dict[str, Any]],
    bookings: list[dict[str, Any]],
    booking_id: str,
) -> dict[str, Any]:
    """Transition a ``Confirmed`` booking to ``Active`` and mark its bike ``Rented``."""
    booking = find_booking_by_id(bookings, booking_id)
    if booking is None:
        raise ValueError(f"Booking '{booking_id}' was not found.")
    if booking.get("status") != "Confirmed":
        raise ValueError(
            f"Only 'Confirmed' bookings can be started. Current status: '{booking.get('status')}'."
        )

    bike = find_bike_by_id(bikes, booking["bike_id"])
    if bike is not None and bike.get("status") == "Maintenance":
        raise ValueError(
            f"Cannot start rental: bike '{bike['bike_id']}' is currently under Maintenance."
        )

    booking["status"] = "Active"
    booking["updated_at"] = now_str()
    sync_bike_status(bikes, booking["bike_id"], bookings)
    return booking


def cancel_booking(
    bikes: list[dict[str, Any]],
    bookings: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    booking_id: str,
    reason: str = "",
) -> tuple[dict[str, Any], dict[str, Any] | None]:
    """Cancel a booking, void pending payment, and release the bike if unblocked."""
    booking = find_booking_by_id(bookings, booking_id)
    if booking is None:
        raise ValueError(f"Booking '{booking_id}' was not found.")
    if booking.get("status") == "Cancelled":
        raise ValueError(f"Booking '{booking['booking_id']}' is already Cancelled.")
    if booking.get("status") == "Completed":
        raise ValueError(
            f"Booking '{booking['booking_id']}' is already Completed and cannot be cancelled."
        )

    timestamp = now_str()
    booking["status"] = "Cancelled"
    booking["updated_at"] = timestamp
    if reason.strip():
        existing_notes = booking.get("notes", "").strip()
        suffix = f"Cancellation reason: {reason.strip()}"
        booking["notes"] = f"{existing_notes} | {suffix}" if existing_notes else suffix

    tx = find_transaction_by_booking_id(transactions, booking["booking_id"])
    if tx is not None:
        if tx.get("payment_status") == "Paid":
            tx["notes"] = "Booking cancelled after payment — refund review required. Excluded from revenue."
        else:
            tx["payment_status"] = "Failed"
            tx["notes"] = "Booking cancelled — no charge realised."
        tx["transaction_date"] = timestamp

    sync_bike_status(bikes, booking["bike_id"], bookings)
    return booking, tx


def complete_rental(
    bikes: list[dict[str, Any]],
    bookings: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    booking_id: str,
    payment_status: str = "Paid",
    payment_method: str = "UPI",
    payment_notes: str = "",
    customers: list[dict[str, Any]] | None = None,
    rewards_ledger: list[dict[str, Any]] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Complete a rental, update its transaction record, settle rewards if Paid, and release the bike."""
    booking = find_booking_by_id(bookings, booking_id)
    if booking is None:
        raise ValueError(f"Booking '{booking_id}' was not found.")
    if booking.get("status") not in ACTIVE_BOOKING_STATUSES:
        raise ValueError(
            f"Cannot complete booking '{booking['booking_id']}' with status '{booking.get('status')}'."
        )
    if payment_status not in PAYMENT_STATUSES:
        raise ValueError(
            f"Invalid payment status '{payment_status}'. Choose from: {', '.join(PAYMENT_STATUSES)}."
        )
    if payment_method and payment_method not in PAYMENT_METHODS:
        raise ValueError(
            f"Invalid payment method '{payment_method}'. Choose from: {', '.join(PAYMENT_METHODS)}."
        )

    timestamp = now_str()
    booking["status"] = "Completed"
    booking["updated_at"] = timestamp
    final_amount = round(float(booking.get("final_price", booking["estimated_charge"])), 2)

    tx = find_transaction_by_booking_id(transactions, booking["booking_id"])
    if tx is None:
        tx = {
            "transaction_id": generate_next_id(transactions, "transaction_id", "TXN-", start=1001),
            "booking_id": booking["booking_id"],
            "customer_id": booking["customer_id"],
            "bike_id": booking["bike_id"],
            "base_charge": round(float(booking.get("base_charge", final_amount)), 2),
            "membership_tier": booking.get("membership_tier", "Bronze"),
            "membership_discount_rate": float(booking.get("membership_discount_rate", 0.0)),
            "membership_discount": round(float(booking.get("membership_discount", 0.0)), 2),
            "redeem_points": int(booking.get("redeem_points", 0)),
            "redemption_discount": round(float(booking.get("redemption_discount", 0.0)), 2),
            "total_discount": round(float(booking.get("total_discount", 0.0)), 2),
            "amount": final_amount,
            "payment_status": payment_status,
            "payment_method": payment_method,
            "transaction_date": timestamp,
            "notes": payment_notes.strip() or f"Rental completed ({payment_status}).",
        }
        transactions.append(tx)
    else:
        tx["amount"] = final_amount
        tx["payment_status"] = payment_status
        tx["payment_method"] = payment_method
        tx["transaction_date"] = timestamp
        tx["notes"] = payment_notes.strip() or f"Rental completed ({payment_status})."

    # Settle rewards, redemption deduction, and automatic tier upgrade when Paid.
    if payment_status == "Paid" and customers is not None and rewards_ledger is not None:
        cust = find_customer_by_id(customers, booking["customer_id"])
        if cust is not None:
            reward_summary = process_completed_paid_rewards(
                customer=cust,
                booking=booking,
                transaction=tx,
                rewards_ledger=rewards_ledger,
            )
            booking["rewards_summary"] = reward_summary

    sync_bike_status(bikes, booking["bike_id"], bookings)
    return booking, tx


def update_payment_status(
    bookings: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    booking_id: str,
    payment_status: str,
    payment_method: str | None = None,
    notes: str = "",
) -> dict[str, Any]:
    """Update payment status and method for an existing booking's transaction."""
    booking = find_booking_by_id(bookings, booking_id)
    if booking is None:
        raise ValueError(f"Booking '{booking_id}' was not found.")
    if payment_status not in PAYMENT_STATUSES:
        raise ValueError(
            f"Invalid payment status '{payment_status}'. Choose from: {', '.join(PAYMENT_STATUSES)}."
        )
    if payment_method and payment_method not in PAYMENT_METHODS:
        raise ValueError(
            f"Invalid payment method '{payment_method}'. Choose from: {', '.join(PAYMENT_METHODS)}."
        )

    tx = find_transaction_by_booking_id(transactions, booking["booking_id"])
    timestamp = now_str()
    if tx is None:
        tx = {
            "transaction_id": generate_next_id(transactions, "transaction_id", "TXN-", start=1001),
            "booking_id": booking["booking_id"],
            "customer_id": booking["customer_id"],
            "bike_id": booking["bike_id"],
            "amount": round(float(booking["estimated_charge"]), 2),
            "payment_status": payment_status,
            "payment_method": payment_method or "UPI",
            "transaction_date": timestamp,
            "notes": notes.strip(),
        }
        transactions.append(tx)
    else:
        tx["payment_status"] = payment_status
        if payment_method is not None:
            tx["payment_method"] = payment_method
        tx["transaction_date"] = timestamp
        if notes.strip():
            tx["notes"] = notes.strip()
    return tx


def get_enriched_bookings(
    bookings: list[dict[str, Any]],
    customers: list[dict[str, Any]],
    bikes: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Join bookings with customer names, bike details, and transaction info."""
    cust_map = {str(c.get("customer_id", "")).strip().lower(): c for c in customers}
    bike_map = {str(b.get("bike_id", "")).strip().lower(): b for b in bikes}
    tx_map = {str(t.get("booking_id", "")).strip().lower(): t for t in transactions}

    rows: list[dict[str, Any]] = []
    for booking in bookings:
        cust = cust_map.get(str(booking.get("customer_id", "")).strip().lower(), {})
        bike = bike_map.get(str(booking.get("bike_id", "")).strip().lower(), {})
        tx = tx_map.get(str(booking.get("booking_id", "")).strip().lower(), {})
        rows.append(
            {
                "booking_id": booking.get("booking_id"),
                "customer_id": booking.get("customer_id"),
                "customer_name": cust.get("full_name", "Unknown"),
                "customer_phone": cust.get("phone", ""),
                "bike_id": booking.get("bike_id"),
                "bike_model": bike.get("model", "Unknown"),
                "category": bike.get("category", "Unknown"),
                "start_time": booking.get("start_time"),
                "end_time": booking.get("end_time"),
                "duration_hours": float(booking.get("duration_hours", 0.0)),
                "hourly_rate": float(booking.get("hourly_rate", 0.0)),
                "estimated_charge": float(booking.get("estimated_charge", 0.0)),
                "booking_status": booking.get("status"),
                "payment_status": tx.get("payment_status", "Pending"),
                "payment_method": tx.get("payment_method", ""),
                "transaction_id": tx.get("transaction_id", ""),
                "transaction_date": tx.get("transaction_date", ""),
                "payment_notes": tx.get("notes", ""),
                "notes": booking.get("notes", ""),
            }
        )

    rows.sort(key=lambda r: str(r.get("start_time", "")), reverse=True)
    return rows


def get_booking_details(
    booking_id: str,
    bookings: list[dict[str, Any]],
    customers: list[dict[str, Any]],
    bikes: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
) -> dict[str, Any] | None:
    """Return enriched details for a single booking ID, or ``None``."""
    target = normalize_id(booking_id).lower()
    for row in get_enriched_bookings(bookings, customers, bikes, transactions):
        if str(row.get("booking_id", "")).strip().lower() == target:
            return row
    return None
