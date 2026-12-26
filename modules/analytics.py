"""Module C: Rental Analytics engine for EcoRide.

All metrics are derived directly from saved CSV/JSON records:
- Realised Revenue = sum of transaction amounts where booking is ``Completed``
  AND transaction payment status is ``Paid``.
- Cancelled, Pending, and Failed transactions NEVER contribute to realised revenue.
- Ties in top bikes or most popular categories are handled explicitly.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Any

import pandas as pd

from modules.constants import MONTH_FORMAT, parse_datetime


def _to_date(value: date | datetime | str | None) -> date | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return parse_datetime(value).date()


def filter_bookings_by_date_range(
    bookings: list[dict[str, Any]],
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
) -> list[dict[str, Any]]:
    """Filter bookings whose ``start_time`` date lies within ``[start_date, end_date]``."""
    start_d = _to_date(start_date)
    end_d = _to_date(end_date)
    if start_d is None and end_d is None:
        return list(bookings)

    filtered: list[dict[str, Any]] = []
    for booking in bookings:
        try:
            b_date = parse_datetime(booking["start_time"]).date()
        except (KeyError, ValueError):
            continue
        if start_d is not None and b_date < start_d:
            continue
        if end_d is not None and b_date > end_d:
            continue
        filtered.append(booking)
    return filtered


def _realised_amount_for_booking(
    booking: dict[str, Any], tx_map: dict[str, dict[str, Any]]
) -> float:
    """Return realised revenue for a booking (0.0 unless Completed and Paid)."""
    if booking.get("status") != "Completed":
        return 0.0
    key = str(booking.get("booking_id", "")).strip().lower()
    tx = tx_map.get(key)
    if not tx or tx.get("payment_status") != "Paid":
        return 0.0
    return round(float(tx.get("amount", 0.0)), 2)


def compute_analytics(
    bikes: list[dict[str, Any]],
    customers: list[dict[str, Any]],
    bookings: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    rewards_ledger: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Compute all Module C analytics KPIs, rewards metrics, and summary DataFrames."""
    scoped_bookings = filter_bookings_by_date_range(bookings, start_date, end_date)

    bike_map = {str(b.get("bike_id", "")).strip().lower(): b for b in bikes}
    cust_map = {str(c.get("customer_id", "")).strip().lower(): c for c in customers}
    tx_map = {str(t.get("booking_id", "")).strip().lower(): t for t in transactions}

    completed_bookings = [b for b in scoped_bookings if b.get("status") == "Completed"]
    cancelled_bookings = [b for b in scoped_bookings if b.get("status") == "Cancelled"]
    active_upcoming = [b for b in scoped_bookings if b.get("status") in ("Confirmed", "Active")]

    total_realised_revenue = 0.0
    pending_revenue = 0.0
    durations: list[float] = []

    bike_agg: dict[str, dict[str, Any]] = {}
    category_agg: dict[str, dict[str, Any]] = {}
    customer_agg: dict[str, dict[str, Any]] = {}
    monthly_agg: dict[str, dict[str, Any]] = {}
    monthly_cat_agg: dict[tuple[str, str], dict[str, Any]] = {}

    # Count cancelled bookings per month for reporting context.
    for booking in cancelled_bookings:
        try:
            month_key = parse_datetime(booking["start_time"]).strftime(MONTH_FORMAT)
        except (KeyError, ValueError):
            continue
        monthly_agg.setdefault(
            month_key,
            {"month": month_key, "completed_rentals": 0, "cancelled_rentals": 0, "total_revenue": 0.0, "durations": []},
        )
        monthly_agg[month_key]["cancelled_rentals"] += 1

    # Track pending amount on non-cancelled bookings separately (informational only).
    for booking in scoped_bookings:
        if booking.get("status") == "Cancelled":
            continue
        tx = tx_map.get(str(booking.get("booking_id", "")).strip().lower())
        if tx and tx.get("payment_status") == "Pending":
            pending_revenue += float(tx.get("amount", 0.0))

    for booking in completed_bookings:
        b_id_key = str(booking.get("bike_id", "")).strip().lower()
        c_id_key = str(booking.get("customer_id", "")).strip().lower()
        bike = bike_map.get(b_id_key, {})
        cust = cust_map.get(c_id_key, {})

        bike_id = bike.get("bike_id", booking.get("bike_id", "Unknown"))
        bike_model = bike.get("model", "Unknown Bike")
        category = bike.get("category", "Uncategorized")
        cust_id = cust.get("customer_id", booking.get("customer_id", "Unknown"))
        cust_name = cust.get("full_name", "Unknown Customer")

        duration = float(booking.get("duration_hours", 0.0))
        realised = _realised_amount_for_booking(booking, tx_map)
        total_realised_revenue += realised
        durations.append(duration)

        # Bike aggregation
        b_entry = bike_agg.setdefault(
            bike_id,
            {
                "bike_id": bike_id,
                "model": bike_model,
                "category": category,
                "completed_rentals": 0,
                "total_hours": 0.0,
                "realised_revenue": 0.0,
            },
        )
        b_entry["completed_rentals"] += 1
        b_entry["total_hours"] += duration
        b_entry["realised_revenue"] += realised

        # Category aggregation
        cat_entry = category_agg.setdefault(
            category,
            {
                "category": category,
                "completed_rentals": 0,
                "total_hours": 0.0,
                "realised_revenue": 0.0,
            },
        )
        cat_entry["completed_rentals"] += 1
        cat_entry["total_hours"] += duration
        cat_entry["realised_revenue"] += realised

        # Customer aggregation
        cust_entry = customer_agg.setdefault(
            cust_id,
            {
                "customer_id": cust_id,
                "full_name": cust_name,
                "completed_rentals": 0,
                "total_hours": 0.0,
                "total_spend": 0.0,
            },
        )
        cust_entry["completed_rentals"] += 1
        cust_entry["total_hours"] += duration
        cust_entry["total_spend"] += realised

        # Monthly aggregation
        try:
            month_key = parse_datetime(booking["start_time"]).strftime(MONTH_FORMAT)
        except (KeyError, ValueError):
            continue

        m_entry = monthly_agg.setdefault(
            month_key,
            {"month": month_key, "completed_rentals": 0, "cancelled_rentals": 0, "total_revenue": 0.0, "durations": []},
        )
        m_entry["completed_rentals"] += 1
        m_entry["total_revenue"] += realised
        m_entry["durations"].append(duration)

        mc_entry = monthly_cat_agg.setdefault(
            (month_key, category),
            {
                "month": month_key,
                "category": category,
                "completed_rentals": 0,
                "revenue": 0.0,
            },
        )
        mc_entry["completed_rentals"] += 1
        mc_entry["revenue"] += realised

    # Build bike rankings & top 3 (detect ties cleanly)
    bike_cols = ["rank", "bike_id", "model", "category", "completed_rentals", "total_hours", "realised_revenue", "is_tied"]
    if bike_agg:
        sorted_bikes = sorted(
            bike_agg.values(),
            key=lambda x: (-x["completed_rentals"], -x["realised_revenue"], x["bike_id"]),
        )
        count_freq: dict[int, int] = {}
        for row in sorted_bikes:
            c = row["completed_rentals"]
            count_freq[c] = count_freq.get(c, 0) + 1
        bike_rows = []
        for idx, row in enumerate(sorted_bikes, start=1):
            bike_rows.append(
                {
                    "rank": idx,
                    **row,
                    "total_hours": round(row["total_hours"], 2),
                    "realised_revenue": round(row["realised_revenue"], 2),
                    "is_tied": count_freq[row["completed_rentals"]] > 1,
                }
            )
        all_bikes_df = pd.DataFrame(bike_rows, columns=bike_cols)
        # Include any bikes tied with the 3rd-place rental count? Keep strictly top 3 for chart/cards
        # while surfacing the tie indicator and providing all_bikes_ranked for transparency.
        top_bikes_df = all_bikes_df.head(3).copy()
        top_bikes_has_ties = bool(top_bikes_df["is_tied"].any())
    else:
        all_bikes_df = pd.DataFrame(columns=bike_cols)
        top_bikes_df = pd.DataFrame(columns=bike_cols)
        top_bikes_has_ties = False

    # Category popularity
    cat_cols = ["category", "completed_rentals", "total_hours", "realised_revenue"]
    if category_agg:
        sorted_cats = sorted(
            category_agg.values(),
            key=lambda x: (-x["completed_rentals"], -x["realised_revenue"], x["category"]),
        )
        for row in sorted_cats:
            row["total_hours"] = round(row["total_hours"], 2)
            row["realised_revenue"] = round(row["realised_revenue"], 2)
        category_df = pd.DataFrame(sorted_cats, columns=cat_cols)
        max_cat_count = int(category_df["completed_rentals"].max())
        popular_categories = sorted(
            category_df[category_df["completed_rentals"] == max_cat_count]["category"].tolist()
        )
    else:
        category_df = pd.DataFrame(columns=cat_cols)
        popular_categories = []

    # Frequent customers
    cust_cols = ["rank", "customer_id", "full_name", "completed_rentals", "total_hours", "total_spend"]
    if customer_agg:
        sorted_custs = sorted(
            customer_agg.values(),
            key=lambda x: (-x["completed_rentals"], -x["total_spend"], x["customer_id"]),
        )
        cust_rows = []
        for idx, row in enumerate(sorted_custs, start=1):
            cust_rows.append(
                {
                    "rank": idx,
                    **row,
                    "total_hours": round(row["total_hours"], 2),
                    "total_spend": round(row["total_spend"], 2),
                }
            )
        frequent_customers_df = pd.DataFrame(cust_rows, columns=cust_cols)
    else:
        frequent_customers_df = pd.DataFrame(columns=cust_cols)

    # Monthly trend table
    monthly_cols = [
        "month",
        "completed_rentals",
        "total_revenue",
        "avg_duration_hours",
        "cancelled_rentals",
    ]
    if monthly_agg:
        monthly_rows = []
        for month_key in sorted(monthly_agg.keys()):
            entry = monthly_agg[month_key]
            d_list = entry["durations"]
            avg_dur = round(sum(d_list) / len(d_list), 2) if d_list else 0.0
            monthly_rows.append(
                {
                    "month": month_key,
                    "completed_rentals": int(entry["completed_rentals"]),
                    "total_revenue": round(float(entry["total_revenue"]), 2),
                    "avg_duration_hours": avg_dur,
                    "cancelled_rentals": int(entry["cancelled_rentals"]),
                }
            )
        monthly_df = pd.DataFrame(monthly_rows, columns=monthly_cols)
    else:
        monthly_df = pd.DataFrame(columns=monthly_cols)

    # Monthly category breakdown
    mc_cols = ["month", "category", "completed_rentals", "revenue"]
    if monthly_cat_agg:
        mc_rows = sorted(monthly_cat_agg.values(), key=lambda x: (x["month"], -x["completed_rentals"], x["category"]))
        for row in mc_rows:
            row["revenue"] = round(float(row["revenue"]), 2)
        monthly_category_df = pd.DataFrame(mc_rows, columns=mc_cols)
    else:
        monthly_category_df = pd.DataFrame(columns=mc_cols)

    avg_duration = round(sum(durations) / len(durations), 2) if durations else 0.0

    # --- Rewards, Discounts & Membership Analytics (Feature 6) ---
    gross_charges = 0.0
    total_mem_discounts = 0.0
    total_red_discounts = 0.0
    paid_completed_count = 0
    for booking in completed_bookings:
        tx = tx_map.get(str(booking.get("booking_id", "")).strip().lower())
        if not tx or tx.get("payment_status") != "Paid":
            continue
        paid_completed_count += 1
        gross_charges += float(tx.get("base_charge", booking.get("base_charge", tx.get("amount", 0.0))))
        total_mem_discounts += float(tx.get("membership_discount", booking.get("membership_discount", 0.0)))
        total_red_discounts += float(tx.get("redemption_discount", booking.get("redemption_discount", 0.0)))

    total_discounts = round(total_mem_discounts + total_red_discounts, 2)
    avg_discount_per_paid = round(total_discounts / paid_completed_count, 2) if paid_completed_count else 0.0

    tier_counts: dict[str, int] = {"Bronze": 0, "Silver": 0, "Gold": 0, "Platinum": 0}
    for cust in customers:
        t = str(cust.get("membership_tier", "Bronze"))
        tier_counts[t] = tier_counts.get(t, 0) + 1
    tier_dist_df = pd.DataFrame(
        [{"tier": k, "customers": v} for k, v in tier_counts.items()]
    )

    total_points_earned = 0
    total_points_redeemed = 0
    monthly_rewards_agg: dict[str, dict[str, int]] = {}
    for entry in (rewards_ledger or []):
        pe = int(entry.get("points_earned", 0) or 0)
        pr = int(entry.get("points_redeemed", 0) or 0)
        if str(entry.get("transaction_type", "")).upper() == "EARN":
            total_points_earned += pe
        elif str(entry.get("transaction_type", "")).upper() == "REDEEM":
            total_points_redeemed += pr
        ts = str(entry.get("timestamp", ""))
        if len(ts) >= 7:
            mk = ts[:7]
            m_row = monthly_rewards_agg.setdefault(mk, {"month": mk, "points_earned": 0, "points_redeemed": 0})
            if str(entry.get("transaction_type", "")).upper() == "EARN":
                m_row["points_earned"] += pe
            elif str(entry.get("transaction_type", "")).upper() == "REDEEM":
                m_row["points_redeemed"] += pr

    monthly_rewards_df = (
        pd.DataFrame([monthly_rewards_agg[k] for k in sorted(monthly_rewards_agg.keys())])
        if monthly_rewards_agg
        else pd.DataFrame(columns=["month", "points_earned", "points_redeemed"])
    )

    return {
        "scoped_bookings_count": len(scoped_bookings),
        "active_upcoming_count": len(active_upcoming),
        "total_completed_rentals": len(completed_bookings),
        "total_paid_completed_rentals": paid_completed_count,
        "cancelled_bookings_count": len(cancelled_bookings),
        "gross_rental_charges": round(gross_charges, 2),
        "total_membership_discounts": round(total_mem_discounts, 2),
        "total_redemption_discounts": round(total_red_discounts, 2),
        "total_discounts_granted": total_discounts,
        "avg_discount_per_paid_rental": avg_discount_per_paid,
        "total_realised_revenue": round(total_realised_revenue, 2),
        "net_revenue": round(total_realised_revenue, 2),
        "pending_revenue": round(pending_revenue, 2),
        "total_points_earned": total_points_earned,
        "total_points_redeemed": total_points_redeemed,
        "tier_distribution": tier_dist_df,
        "monthly_rewards_stats": monthly_rewards_df,
        "avg_rental_duration": avg_duration,
        "top_bikes": top_bikes_df,
        "top_bikes_has_ties": top_bikes_has_ties,
        "all_bikes_ranked": all_bikes_df,
        "popular_categories": popular_categories,
        "category_stats": category_df,
        "frequent_customers": frequent_customers_df,
        "monthly_stats": monthly_df,
        "monthly_category_stats": monthly_category_df,
    }
