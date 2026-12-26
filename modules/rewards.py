"""Rewards Points, Membership Tiers, Automatic Discounts & Redemption for EcoRide.

All policy constants are imported from ``modules.constants`` so thresholds,
conversion rates, and discount caps can be changed in one central place.

Key guarantees:
- Existing customers are safely initialized with default rewards fields (never
  assigned fictional historical points).
- Reward points are awarded ONLY once per completed, paid booking.
- Redeemed points are deducted ONLY after successful payment confirmation.
- Refunding a paid booking restores redeemed points ONLY once.
- Customer points balance can never become negative.
- Membership tier is driven by ``lifetime_rentals`` (completed paid rentals)
  and never drops because of point redemption or cancelling future bookings.
"""

from __future__ import annotations

import math
from typing import Any

from modules.constants import (
    MAX_COMBINED_DISCOUNT_RATE,
    MAX_REDEMPTION_POINTS,
    MEMBERSHIP_TIERS,
    MIN_REDEMPTION_POINTS,
    POINTS_RUPEE_DIVISOR,
    REWARD_REDEEM_POINTS_UNIT,
    REWARD_REDEEM_RUPEES_UNIT,
    REWARD_TX_EARN,
    REWARD_TX_REDEEM,
    REWARD_TX_RESTORE,
    normalize_id,
    now_str,
)


def default_rewards_fields() -> dict[str, Any]:
    """Return safe default rewards and membership fields for a customer."""
    return {
        "reward_points": 0,
        "lifetime_rentals": 0,
        "lifetime_spending": 0.0,
        "membership_tier": "Bronze",
        "total_discounts_received": 0.0,
    }


def ensure_customer_rewards_fields(customer: dict[str, Any]) -> dict[str, Any]:
    """Ensure an existing customer dict has all rewards/membership fields.

    Preserves any existing values and never invents historical points.
    """
    defaults = default_rewards_fields()
    for key, default_val in defaults.items():
        if key not in customer or customer[key] is None:
            customer[key] = default_val
    customer["reward_points"] = max(0, int(customer["reward_points"]))
    customer["lifetime_rentals"] = max(0, int(customer["lifetime_rentals"]))
    customer["lifetime_spending"] = round(max(0.0, float(customer["lifetime_spending"])), 2)
    customer["total_discounts_received"] = round(
        max(0.0, float(customer["total_discounts_received"])), 2
    )
    customer["membership_tier"] = determine_membership_tier(customer["lifetime_rentals"])
    return customer


def determine_membership_tier(lifetime_paid_rentals: int) -> str:
    """Return the membership tier name for a given count of completed paid rentals."""
    count = max(0, int(lifetime_paid_rentals))
    tier_name = str(MEMBERSHIP_TIERS[0]["tier"])
    for tier in MEMBERSHIP_TIERS:
        if count >= int(tier["min_rentals"]):
            tier_name = str(tier["tier"])
    return tier_name


def get_tier_discount_rate(tier_name: str) -> float:
    """Return the configured discount rate (e.g. 0.10 for 10%) for ``tier_name``."""
    target = (tier_name or "Bronze").strip().lower()
    for tier in MEMBERSHIP_TIERS:
        if str(tier["tier"]).lower() == target:
            return float(tier["discount_rate"])
    return 0.0


def get_next_tier_info(lifetime_paid_rentals: int) -> dict[str, Any]:
    """Return progress information toward the customer's next membership tier."""
    count = max(0, int(lifetime_paid_rentals))
    current_tier = determine_membership_tier(count)
    next_tier = None
    for tier in MEMBERSHIP_TIERS:
        if int(tier["min_rentals"]) > count:
            next_tier = tier
            break

    if next_tier is None:
        return {
            "current_tier": current_tier,
            "next_tier": None,
            "rentals_remaining": 0,
            "progress_ratio": 1.0,
            "next_discount_rate": get_tier_discount_rate(current_tier),
        }

    target = int(next_tier["min_rentals"])
    return {
        "current_tier": current_tier,
        "next_tier": str(next_tier["tier"]),
        "rentals_remaining": target - count,
        "progress_ratio": min(1.0, count / target) if target > 0 else 1.0,
        "next_discount_rate": float(next_tier["discount_rate"]),
    }


def calculate_points_earned(
    final_paid_amount: float,
    divisor: int = POINTS_RUPEE_DIVISOR,
) -> int:
    """Award 1 reward point per complete ``divisor`` INR paid (default ₹10)."""
    amount = max(0.0, float(final_paid_amount))
    if divisor <= 0:
        raise ValueError("Points conversion divisor must be positive.")
    return int(math.floor(amount / divisor))


def points_to_discount_amount(
    points: int,
    points_unit: int = REWARD_REDEEM_POINTS_UNIT,
    rupees_unit: float = REWARD_REDEEM_RUPEES_UNIT,
) -> float:
    """Convert redeemed points to an INR discount rounded to two decimal places."""
    pts = max(0, int(points))
    if pts == 0:
        return 0.0
    if points_unit <= 0:
        raise ValueError("Points redemption unit must be positive.")
    return round((pts / points_unit) * rupees_unit, 2)


def validate_redemption_points(
    requested_points: int,
    available_points: int,
    base_charge: float,
    membership_discount: float,
) -> int:
    """Validate requested redemption points against balance, min/max, and 25% cap.

    Returns the validated integer number of points (0 if none redeemed).
    """
    pts = int(requested_points or 0)
    if pts == 0:
        return 0
    if pts < 0:
        raise ValueError("Redeemed points cannot be negative.")
    if pts < MIN_REDEMPTION_POINTS:
        raise ValueError(
            f"Minimum redemption is {MIN_REDEMPTION_POINTS} points."
        )
    if pts > MAX_REDEMPTION_POINTS:
        raise ValueError(
            f"Maximum redemption is {MAX_REDEMPTION_POINTS} points per booking."
        )
    if pts > int(available_points):
        raise ValueError(
            f"Insufficient reward points. Available: {available_points}, requested: {pts}."
        )

    raw_redemption = points_to_discount_amount(pts)
    remaining_after_membership = max(0.0, round(base_charge - membership_discount, 2))
    max_total_discount = round(base_charge * MAX_COMBINED_DISCOUNT_RATE, 2)
    max_allowed_redemption = max(0.0, round(max_total_discount - membership_discount, 2))

    if raw_redemption > remaining_after_membership:
        raise ValueError(
            f"Reward redemption discount (₹{raw_redemption:.2f}) exceeds remaining eligible charge (₹{remaining_after_membership:.2f})."
        )
    if raw_redemption > max_allowed_redemption + 1e-9:
        raise ValueError(
            f"Combined discount cannot exceed {int(MAX_COMBINED_DISCOUNT_RATE * 100)}% of base charge "
            f"(max ₹{max_total_discount:.2f}). Maximum additional redemption discount allowed: ₹{max_allowed_redemption:.2f}."
        )
    return pts


def calculate_booking_pricing(
    hourly_rate: float,
    duration_hours: float,
    customer: dict[str, Any] | None = None,
    redeem_points: int = 0,
) -> dict[str, Any]:
    """Compute the full pricing, membership discount, redemption, and expected points breakdown."""
    rate = float(hourly_rate)
    duration = float(duration_hours)
    if rate < 0:
        raise ValueError("Hourly rental rate cannot be negative.")
    if duration <= 0:
        raise ValueError("Rental duration must be greater than 0 hours.")

    base_charge = round(rate * duration, 2)
    if customer is not None:
        ensure_customer_rewards_fields(customer)
        tier = str(customer["membership_tier"])
        available_pts = int(customer["reward_points"])
    else:
        tier = "Bronze"
        available_pts = 0

    membership_rate = get_tier_discount_rate(tier)
    membership_discount = round(base_charge * membership_rate, 2)

    validated_points = validate_redemption_points(
        requested_points=redeem_points,
        available_points=available_pts,
        base_charge=base_charge,
        membership_discount=membership_discount,
    )
    redemption_discount = points_to_discount_amount(validated_points)

    # Enforce combined discount cap safely as well.
    total_discount = round(membership_discount + redemption_discount, 2)
    cap_amount = round(base_charge * MAX_COMBINED_DISCOUNT_RATE, 2)
    if total_discount > cap_amount:
        total_discount = cap_amount
        redemption_discount = max(0.0, round(cap_amount - membership_discount, 2))

    final_price = max(0.0, round(base_charge - total_discount, 2))
    expected_points = calculate_points_earned(final_price)

    return {
        "base_charge": base_charge,
        "membership_tier": tier,
        "membership_discount_rate": membership_rate,
        "membership_discount": membership_discount,
        "redeem_points": validated_points,
        "redemption_discount": redemption_discount,
        "total_discount": total_discount,
        "final_price": final_price,
        "expected_points_earned": expected_points,
        "available_points": available_pts,
    }


def has_reward_ledger_entry(
    rewards_ledger: list[dict[str, Any]],
    booking_id: str,
    tx_type: str,
) -> bool:
    """Return True if a ledger entry of ``tx_type`` already exists for ``booking_id``."""
    target_bkg = normalize_id(booking_id).lower()
    target_type = tx_type.strip().upper()
    for entry in rewards_ledger:
        if (
            str(entry.get("booking_id", "")).strip().lower() == target_bkg
            and str(entry.get("transaction_type", "")).strip().upper() == target_type
        ):
            return True
    return False


def _next_reward_entry_id(rewards_ledger: list[dict[str, Any]]) -> str:
    highest = 1000
    for entry in rewards_ledger:
        raw = str(entry.get("entry_id", ""))
        if raw.upper().startswith("RWD-"):
            try:
                highest = max(highest, int(raw[4:]))
            except ValueError:
                continue
    return f"RWD-{highest + 1}"


def append_reward_entry(
    rewards_ledger: list[dict[str, Any]],
    customer_id: str,
    booking_id: str,
    transaction_id: str,
    points_earned: int,
    points_redeemed: int,
    transaction_type: str,
    description: str,
    previous_balance: int,
    updated_balance: int,
) -> dict[str, Any]:
    """Append a normalized rewards ledger entry."""
    entry = {
        "entry_id": _next_reward_entry_id(rewards_ledger),
        "customer_id": normalize_id(customer_id),
        "booking_id": normalize_id(booking_id),
        "transaction_id": normalize_id(transaction_id),
        "points_earned": max(0, int(points_earned)),
        "points_redeemed": max(0, int(points_redeemed)),
        "transaction_type": transaction_type.strip().upper(),
        "timestamp": now_str(),
        "description": description.strip(),
        "previous_balance": max(0, int(previous_balance)),
        "updated_balance": max(0, int(updated_balance)),
    }
    rewards_ledger.append(entry)
    return entry


def process_completed_paid_rewards(
    customer: dict[str, Any],
    booking: dict[str, Any],
    transaction: dict[str, Any],
    rewards_ledger: list[dict[str, Any]],
) -> dict[str, Any]:
    """Settle point redemption, award earned points, and upgrade tier once per paid booking.

    Safe to call repeatedly: if ``EARN`` / ``REDEEM`` already exist for this
    ``booking_id``, duplicate ledger entries are prevented.
    """
    ensure_customer_rewards_fields(customer)
    booking_id = str(booking.get("booking_id", ""))
    tx_id = str(transaction.get("transaction_id", ""))
    result: dict[str, Any] = {
        "points_redeemed": 0,
        "points_earned": 0,
        "previous_tier": customer["membership_tier"],
        "new_tier": customer["membership_tier"],
        "tier_upgraded": False,
        "skipped_duplicate": False,
    }

    if booking.get("status") != "Completed" or transaction.get("payment_status") != "Paid":
        return result

    if has_reward_ledger_entry(rewards_ledger, booking_id, REWARD_TX_EARN):
        result["skipped_duplicate"] = True
        return result

    # 1. Deduct redeemed points ONLY now that payment is confirmed.
    redeemed_pts = int(booking.get("redeem_points", transaction.get("redeem_points", 0)) or 0)
    if redeemed_pts > 0 and not has_reward_ledger_entry(rewards_ledger, booking_id, REWARD_TX_REDEEM):
        if customer["reward_points"] < redeemed_pts:
            raise ValueError(
                f"Cannot settle redemption: customer '{customer['customer_id']}' has only "
                f"{customer['reward_points']} points (needs {redeemed_pts})."
            )
        prev_bal = int(customer["reward_points"])
        new_bal = max(0, prev_bal - redeemed_pts)
        customer["reward_points"] = new_bal
        append_reward_entry(
            rewards_ledger=rewards_ledger,
            customer_id=customer["customer_id"],
            booking_id=booking_id,
            transaction_id=tx_id,
            points_earned=0,
            points_redeemed=redeemed_pts,
            transaction_type=REWARD_TX_REDEEM,
            description=f"Redeemed {redeemed_pts} points on booking {booking_id} (discount ₹{float(transaction.get('redemption_discount', 0.0)):.2f}).",
            previous_balance=prev_bal,
            updated_balance=new_bal,
        )
        result["points_redeemed"] = redeemed_pts

    # 2. Award points on the final paid amount after discounts.
    final_paid = round(float(transaction.get("amount", booking.get("final_price", booking.get("estimated_charge", 0.0)))), 2)
    earned_pts = calculate_points_earned(final_paid)
    prev_bal = int(customer["reward_points"])
    new_bal = prev_bal + earned_pts
    customer["reward_points"] = new_bal
    append_reward_entry(
        rewards_ledger=rewards_ledger,
        customer_id=customer["customer_id"],
        booking_id=booking_id,
        transaction_id=tx_id,
        points_earned=earned_pts,
        points_redeemed=0,
        transaction_type=REWARD_TX_EARN,
        description=f"Earned {earned_pts} points for completed paid rental {booking_id} (₹{final_paid:.2f}).",
        previous_balance=prev_bal,
        updated_balance=new_bal,
    )
    result["points_earned"] = earned_pts

    # 3. Update lifetime qualifying stats & membership tier.
    discount_total = round(
        float(transaction.get("membership_discount", booking.get("membership_discount", 0.0)))
        + float(transaction.get("redemption_discount", booking.get("redemption_discount", 0.0))),
        2,
    )
    customer["lifetime_rentals"] = int(customer["lifetime_rentals"]) + 1
    customer["lifetime_spending"] = round(float(customer["lifetime_spending"]) + final_paid, 2)
    customer["total_discounts_received"] = round(
        float(customer["total_discounts_received"]) + discount_total, 2
    )

    old_tier = str(customer["membership_tier"])
    new_tier = determine_membership_tier(customer["lifetime_rentals"])
    customer["membership_tier"] = new_tier
    result["previous_tier"] = old_tier
    result["new_tier"] = new_tier
    result["tier_upgraded"] = new_tier != old_tier

    # Save awarded points onto transaction for historical transparency.
    transaction["points_earned"] = earned_pts
    return result


def restore_redeemed_points_on_refund(
    customer: dict[str, Any],
    booking: dict[str, Any],
    transaction: dict[str, Any],
    rewards_ledger: list[dict[str, Any]],
) -> dict[str, Any]:
    """Restore previously redeemed points when a paid booking is refunded (once only)."""
    ensure_customer_rewards_fields(customer)
    booking_id = str(booking.get("booking_id", ""))
    tx_id = str(transaction.get("transaction_id", ""))

    if not has_reward_ledger_entry(rewards_ledger, booking_id, REWARD_TX_REDEEM):
        return {"restored_points": 0, "skipped": True}
    if has_reward_ledger_entry(rewards_ledger, booking_id, REWARD_TX_RESTORE):
        return {"restored_points": 0, "skipped": True}

    redeemed_pts = 0
    for entry in rewards_ledger:
        if (
            str(entry.get("booking_id", "")).strip().lower() == booking_id.lower()
            and str(entry.get("transaction_type", "")).strip().upper() == REWARD_TX_REDEEM
        ):
            redeemed_pts += int(entry.get("points_redeemed", 0))

    if redeemed_pts <= 0:
        return {"restored_points": 0, "skipped": True}

    prev_bal = int(customer["reward_points"])
    new_bal = prev_bal + redeemed_pts
    customer["reward_points"] = new_bal
    append_reward_entry(
        rewards_ledger=rewards_ledger,
        customer_id=customer["customer_id"],
        booking_id=booking_id,
        transaction_id=tx_id,
        points_earned=redeemed_pts,
        points_redeemed=0,
        transaction_type=REWARD_TX_RESTORE,
        description=f"Restored {redeemed_pts} redeemed points after confirmed refund on {booking_id}.",
        previous_balance=prev_bal,
        updated_balance=new_bal,
    )
    return {"restored_points": redeemed_pts, "skipped": False}


def get_customer_rewards_history(
    rewards_ledger: list[dict[str, Any]], customer_id: str
) -> list[dict[str, Any]]:
    """Return all reward ledger entries for ``customer_id``, newest first."""
    target = normalize_id(customer_id).lower()
    rows = [
        e for e in rewards_ledger if str(e.get("customer_id", "")).strip().lower() == target
    ]
    rows.sort(key=lambda x: str(x.get("timestamp", "")), reverse=True)
    return rows
