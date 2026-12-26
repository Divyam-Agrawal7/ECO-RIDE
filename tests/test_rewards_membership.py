"""Automated tests for Rewards Points, Membership Tiers, Discounts, and Redemption."""

from __future__ import annotations

import pytest

from modules.customers import add_customer
from modules.inventory import add_bike
from modules.rentals import cancel_booking, complete_rental, create_booking
from modules.rewards import (
    calculate_booking_pricing,
    calculate_points_earned,
    determine_membership_tier,
    ensure_customer_rewards_fields,
    get_tier_discount_rate,
    points_to_discount_amount,
    process_completed_paid_rewards,
    restore_redeemed_points_on_refund,
)


def test_points_calculation_complete_10_rule() -> None:
    assert calculate_points_earned(450.0) == 45
    assert calculate_points_earned(457.0) == 45
    assert calculate_points_earned(9.99) == 0
    assert calculate_points_earned(0.0) == 0


def test_membership_tiers_and_discount_rates() -> None:
    assert determine_membership_tier(0) == "Bronze"
    assert determine_membership_tier(4) == "Bronze"
    assert determine_membership_tier(5) == "Silver"
    assert determine_membership_tier(9) == "Silver"
    assert determine_membership_tier(10) == "Gold"
    assert determine_membership_tier(19) == "Gold"
    assert determine_membership_tier(20) == "Platinum"
    assert determine_membership_tier(35) == "Platinum"

    assert get_tier_discount_rate("Bronze") == 0.00
    assert get_tier_discount_rate("Silver") == 0.05
    assert get_tier_discount_rate("Gold") == 0.10
    assert get_tier_discount_rate("Platinum") == 0.15


def test_customer_migration_defaults_without_fictional_points() -> None:
    legacy = {"customer_id": "CUS-OLD", "full_name": "Legacy", "phone": "9999999999"}
    ensure_customer_rewards_fields(legacy)
    assert legacy["reward_points"] == 0
    assert legacy["lifetime_rentals"] == 0
    assert legacy["lifetime_spending"] == 0.0
    assert legacy["membership_tier"] == "Bronze"
    assert legacy["total_discounts_received"] == 0.0


def test_redemption_and_combined_25_percent_cap() -> None:
    cust = {
        "customer_id": "C1",
        "reward_points": 600,
        "lifetime_rentals": 20,  # Platinum -> 15% discount
        "lifetime_spending": 5000.0,
        "membership_tier": "Platinum",
        "total_discounts_received": 0.0,
    }
    # Base = ₹100 * 2 = ₹200. Membership 15% = ₹30. Max total 25% = ₹50 -> max redeem = ₹20 (200 pts).
    pricing = calculate_booking_pricing(100.0, 2.0, customer=cust, redeem_points=200)
    assert pricing["base_charge"] == 200.00
    assert pricing["membership_discount"] == 30.00
    assert pricing["redemption_discount"] == 20.00
    assert pricing["final_price"] == 150.00
    assert pricing["expected_points_earned"] == 15

    # Exceeding 25% cap (300 pts = ₹30 -> ₹30+₹30=₹60 > ₹50) must be rejected.
    with pytest.raises(ValueError, match="25%"):
        calculate_booking_pricing(100.0, 2.0, customer=cust, redeem_points=300)

    # Exceeding max 500 pts per booking must be rejected.
    with pytest.raises(ValueError, match="Maximum redemption"):
        calculate_booking_pricing(100.0, 10.0, customer=cust, redeem_points=600)

    # Below min 100 pts must be rejected.
    with pytest.raises(ValueError, match="Minimum redemption"):
        calculate_booking_pricing(100.0, 5.0, customer=cust, redeem_points=50)

    # Insufficient balance must be rejected.
    poor_cust = {**cust, "reward_points": 120}
    with pytest.raises(ValueError, match="Insufficient reward points"):
        calculate_booking_pricing(100.0, 5.0, customer=poor_cust, redeem_points=200)

    assert points_to_discount_amount(100) == 10.00


def test_booking_rewards_lifecycle_idempotency_and_refund() -> None:
    bikes, customers, bookings, transactions, ledger = [], [], [], [], []
    add_bike(bikes, "BK-1", "Ather", "Electric Bike", 150.0, "Available")
    add_customer(customers, "CUS-1", "Tester", "9845011223")
    customers[0]["reward_points"] = 200
    customers[0]["lifetime_rentals"] = 4  # One more paid rental upgrades to Silver!

    bkg, tx = create_booking(
        bikes, customers, bookings, transactions,
        booking_id="BKG-1",
        customer_id="CUS-1",
        bike_id="BK-1",
        start_time="2026-12-24 10:00",
        duration_hours=2.0,
        redeem_points=100,  # ₹10 off ₹300 -> ₹290
    )
    # Points must NOT be deducted before payment!
    assert customers[0]["reward_points"] == 200
    # With 1 available bike (< 2), Peak Demand Surge (1.2x) applies:
    # 150 * 1.2 = 180/hr * 2 hrs = ₹360 base - ₹10 redemption = ₹350.00
    assert bkg["final_price"] == 350.00

    # Complete & pay -> deduct 100, earn 35 (₹350 // 10), upgrade Bronze -> Silver!
    complete_rental(
        bikes, bookings, transactions, "BKG-1",
        payment_status="Paid", payment_method="UPI",
        customers=customers, rewards_ledger=ledger,
    )
    assert customers[0]["reward_points"] == 135
    assert customers[0]["lifetime_rentals"] == 5
    assert customers[0]["membership_tier"] == "Silver"
    assert len(ledger) == 2  # REDEEM + EARN

    # Calling settlement again must NOT duplicate entries!
    dup = process_completed_paid_rewards(customers[0], bkg, tx, ledger)
    assert dup["skipped_duplicate"] is True
    assert len(ledger) == 2

    # Refund restores redeemed 100 points once only.
    res = restore_redeemed_points_on_refund(customers[0], bkg, tx, ledger)
    assert res["restored_points"] == 100
    assert customers[0]["reward_points"] == 235
    res2 = restore_redeemed_points_on_refund(customers[0], bkg, tx, ledger)
    assert res2["skipped"] is True

    # Cancelled unpaid booking earns 0 points and deducts 0 points.
    create_booking(
        bikes, customers, bookings, transactions,
        "BKG-2", "CUS-1", "BK-1", "2026-12-25 10:00", 2.0, redeem_points=100,
    )
    cancel_booking(bikes, bookings, transactions, "BKG-2")
    assert customers[0]["reward_points"] == 235
