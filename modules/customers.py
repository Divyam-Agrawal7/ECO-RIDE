"""Module B (Customers): Customer registration, lookup, and rental history."""

from __future__ import annotations

import re
from typing import Any

from modules.constants import normalize_id, now_str
from modules.rewards import default_rewards_fields

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def validate_customer_fields(
    customer_id: str,
    full_name: str,
    phone: str,
    email: str = "",
) -> dict[str, str]:
    """Validate and normalize customer fields."""
    clean_id = normalize_id(customer_id)
    clean_name = (full_name or "").strip()
    clean_phone = (phone or "").strip()
    clean_email = (email or "").strip()

    if not clean_id:
        raise ValueError("Customer ID is required.")
    if not clean_name:
        raise ValueError("Full name is required.")
    if not clean_phone:
        raise ValueError("Phone number is required.")

    digits = "".join(ch for ch in clean_phone if ch.isdigit())
    if len(digits) < 7 or len(digits) > 15:
        raise ValueError("Phone number must contain between 7 and 15 digits.")

    if clean_email and not EMAIL_PATTERN.match(clean_email):
        raise ValueError(f"Email address '{clean_email}' does not look valid.")

    return {
        "customer_id": clean_id,
        "full_name": clean_name,
        "phone": clean_phone,
        "email": clean_email,
    }


def find_customer_by_id(
    customers: list[dict[str, Any]], customer_id: str
) -> dict[str, Any] | None:
    """Return the customer dict matching ``customer_id`` (case-insensitive), or ``None``."""
    target = normalize_id(customer_id).lower()
    if not target:
        return None
    for customer in customers:
        if str(customer.get("customer_id", "")).strip().lower() == target:
            return customer
    return None


def add_customer(
    customers: list[dict[str, Any]],
    customer_id: str,
    full_name: str,
    phone: str,
    email: str = "",
) -> dict[str, Any]:
    """Register a new unique customer record."""
    data = validate_customer_fields(customer_id, full_name, phone, email)
    if find_customer_by_id(customers, data["customer_id"]) is not None:
        raise ValueError(
            f"Customer ID '{data['customer_id']}' already exists. Please use a unique ID."
        )
    record = {**data, **default_rewards_fields(), "created_at": now_str()}
    customers.append(record)
    return record


def update_customer(
    customers: list[dict[str, Any]],
    customer_id: str,
    full_name: str,
    phone: str,
    email: str = "",
) -> dict[str, Any]:
    """Update an existing customer's profile details."""
    existing = find_customer_by_id(customers, customer_id)
    if existing is None:
        raise ValueError(f"Customer ID '{customer_id}' was not found.")
    data = validate_customer_fields(existing["customer_id"], full_name, phone, email)
    existing["full_name"] = data["full_name"]
    existing["phone"] = data["phone"]
    existing["email"] = data["email"]
    return existing


def search_customers(
    customers: list[dict[str, Any]], query: str
) -> list[dict[str, Any]]:
    """Search customers by ID, name, phone, or email (case-insensitive)."""
    clean_query = (query or "").strip().lower()
    if not clean_query:
        return list(customers)

    matches: list[dict[str, Any]] = []
    for customer in customers:
        haystack = " ".join(
            [
                str(customer.get("customer_id", "")),
                str(customer.get("full_name", "")),
                str(customer.get("phone", "")),
                str(customer.get("email", "")),
            ]
        ).lower()
        if clean_query in haystack:
            matches.append(customer)
    return matches


def get_customer_rental_history(
    customer_id: str,
    bookings: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    bikes: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """Return enriched booking and payment history for one customer."""
    target = normalize_id(customer_id).lower()
    tx_by_booking = {
        str(t.get("booking_id", "")).strip().lower(): t for t in transactions
    }
    bike_by_id = {str(b.get("bike_id", "")).strip().lower(): b for b in bikes}

    history: list[dict[str, Any]] = []
    for booking in bookings:
        if str(booking.get("customer_id", "")).strip().lower() != target:
            continue
        b_id_key = str(booking.get("booking_id", "")).strip().lower()
        tx = tx_by_booking.get(b_id_key, {})
        bike = bike_by_id.get(str(booking.get("bike_id", "")).strip().lower(), {})
        history.append(
            {
                "booking_id": booking.get("booking_id"),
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
            }
        )

    history.sort(key=lambda item: str(item.get("start_time", "")), reverse=True)
    return history
