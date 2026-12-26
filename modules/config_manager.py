"""Dynamic Rewards & Membership Configuration persisted in ``data/config.json``.

Allows authorized admins to tune tier thresholds, discount rates, point
conversion rates, redemption bounds, and the combined discount cap without
retroactively altering historical bookings or transactions.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from modules.constants import (
    CONFIG_FILE,
    MAX_COMBINED_DISCOUNT_RATE,
    MAX_REDEMPTION_POINTS,
    MEMBERSHIP_TIERS,
    MIN_REDEMPTION_POINTS,
    POINTS_RUPEE_DIVISOR,
    REWARD_REDEEM_POINTS_UNIT,
    REWARD_REDEEM_RUPEES_UNIT,
)


def get_default_config() -> dict[str, Any]:
    """Return the default EcoRide rewards, discount, late-fee, trip, and carbon policy."""
    return {
        "points_rupee_divisor": int(POINTS_RUPEE_DIVISOR),
        "redeem_points_unit": int(REWARD_REDEEM_POINTS_UNIT),
        "redeem_rupees_unit": float(REWARD_REDEEM_RUPEES_UNIT),
        "min_redemption_points": int(MIN_REDEMPTION_POINTS),
        "max_redemption_points": int(MAX_REDEMPTION_POINTS),
        "max_combined_discount_rate": float(MAX_COMBINED_DISCOUNT_RATE),
        "membership_tiers": [dict(t) for t in MEMBERSHIP_TIERS],
        # Feature 1: Late-return & extension policy
        "extensions_enabled": True,
        "turnaround_buffer_minutes": 15,
        "late_grace_period_minutes": 10,
        "late_billing_interval_minutes": 15,
        "late_fee_per_interval": 20.0,
        "late_initial_flat_fee": 0.0,
        "late_max_fee": 500.0,
        # Feature 3: Trip cost & battery estimator defaults
        "petrol_cab_base_fare": 50.0,
        "petrol_cab_per_km": 18.0,
        "petrol_cab_min_fare": 80.0,
        "battery_safety_reserve_pct": 15.0,
        "default_battery_capacity_kwh": 2.9,
        "default_energy_kwh_per_km": 0.032,
        # Feature 4: Environmental impact baseline factors (methodology v1)
        "carbon_methodology_version": "v1-simplified-ev-vs-petrol-car",
        "petrol_car_kg_co2_per_km": 0.171,
        "grid_kg_co2_per_kwh": 0.70,
        # Feature 5: Weather cache refresh interval
        "weather_cache_ttl_seconds": 600,
    }


def validate_config(cfg: dict[str, Any]) -> dict[str, Any]:
    """Validate admin-submitted rewards/discount configuration values."""
    div = int(cfg.get("points_rupee_divisor", POINTS_RUPEE_DIVISOR))
    r_pts = int(cfg.get("redeem_points_unit", REWARD_REDEEM_POINTS_UNIT))
    r_rs = float(cfg.get("redeem_rupees_unit", REWARD_REDEEM_RUPEES_UNIT))
    min_pts = int(cfg.get("min_redemption_points", MIN_REDEMPTION_POINTS))
    max_pts = int(cfg.get("max_redemption_points", MAX_REDEMPTION_POINTS))
    cap = float(cfg.get("max_combined_discount_rate", MAX_COMBINED_DISCOUNT_RATE))

    if div <= 0:
        raise ValueError("Points earning divisor (INR per point) must be > 0.")
    if r_pts <= 0 or r_rs <= 0:
        raise ValueError("Redemption conversion values must be > 0.")
    if min_pts < 0 or max_pts < min_pts:
        raise ValueError("Maximum redemption points must be >= minimum redemption points (>= 0).")
    if cap < 0.0 or cap > 0.75:
        raise ValueError("Combined discount cap must be between 0% and 75%.")

    raw_tiers = cfg.get("membership_tiers") or get_default_config()["membership_tiers"]
    cleaned_tiers: list[dict[str, Any]] = []
    last_min = -1
    for t in raw_tiers:
        name = str(t.get("tier", "")).strip()
        min_r = int(t.get("min_rentals", 0))
        rate = float(t.get("discount_rate", 0.0))
        if not name:
            raise ValueError("Tier name cannot be empty.")
        if min_r < 0 or min_r <= last_min:
            raise ValueError("Tier thresholds must be strictly increasing non-negative integers.")
        if rate < 0.0 or rate > cap:
            raise ValueError(
                f"Tier '{name}' discount ({int(rate * 100)}%) cannot exceed combined cap ({int(cap * 100)}%)."
            )
        last_min = min_r
        cleaned_tiers.append({"tier": name, "min_rentals": min_r, "discount_rate": round(rate, 4)})

    defaults = get_default_config()
    out: dict[str, Any] = {
        "points_rupee_divisor": div,
        "redeem_points_unit": r_pts,
        "redeem_rupees_unit": round(r_rs, 2),
        "min_redemption_points": min_pts,
        "max_redemption_points": max_pts,
        "max_combined_discount_rate": round(cap, 4),
        "membership_tiers": cleaned_tiers,
        "extensions_enabled": bool(cfg.get("extensions_enabled", defaults["extensions_enabled"])),
        "turnaround_buffer_minutes": max(0, int(cfg.get("turnaround_buffer_minutes", defaults["turnaround_buffer_minutes"]))),
        "late_grace_period_minutes": max(0, int(cfg.get("late_grace_period_minutes", defaults["late_grace_period_minutes"]))),
        "late_billing_interval_minutes": max(1, int(cfg.get("late_billing_interval_minutes", defaults["late_billing_interval_minutes"]))),
        "late_fee_per_interval": round(max(0.0, float(cfg.get("late_fee_per_interval", defaults["late_fee_per_interval"]))), 2),
        "late_initial_flat_fee": round(max(0.0, float(cfg.get("late_initial_flat_fee", defaults["late_initial_flat_fee"]))), 2),
        "late_max_fee": round(max(0.0, float(cfg.get("late_max_fee", defaults["late_max_fee"]))), 2),
        "petrol_cab_base_fare": round(max(0.0, float(cfg.get("petrol_cab_base_fare", defaults["petrol_cab_base_fare"]))), 2),
        "petrol_cab_per_km": round(max(0.0, float(cfg.get("petrol_cab_per_km", defaults["petrol_cab_per_km"]))), 2),
        "petrol_cab_min_fare": round(max(0.0, float(cfg.get("petrol_cab_min_fare", defaults["petrol_cab_min_fare"]))), 2),
        "battery_safety_reserve_pct": round(min(50.0, max(0.0, float(cfg.get("battery_safety_reserve_pct", defaults["battery_safety_reserve_pct"])))), 2),
        "default_battery_capacity_kwh": round(max(0.2, float(cfg.get("default_battery_capacity_kwh", defaults["default_battery_capacity_kwh"]))), 3),
        "default_energy_kwh_per_km": round(max(0.005, float(cfg.get("default_energy_kwh_per_km", defaults["default_energy_kwh_per_km"]))), 4),
        "carbon_methodology_version": str(cfg.get("carbon_methodology_version", defaults["carbon_methodology_version"])),
        "petrol_car_kg_co2_per_km": round(max(0.0, float(cfg.get("petrol_car_kg_co2_per_km", defaults["petrol_car_kg_co2_per_km"]))), 4),
        "grid_kg_co2_per_kwh": round(max(0.0, float(cfg.get("grid_kg_co2_per_kwh", defaults["grid_kg_co2_per_kwh"]))), 4),
        "weather_cache_ttl_seconds": max(60, int(cfg.get("weather_cache_ttl_seconds", defaults["weather_cache_ttl_seconds"]))),
    }
    return out


def load_config(path: Path | None = None) -> dict[str, Any]:
    """Load config from ``data/config.json``, falling back safely to defaults."""
    target = path or CONFIG_FILE
    if not target.exists():
        return get_default_config()
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
        return validate_config(raw)
    except Exception:
        return get_default_config()


def save_config(cfg: dict[str, Any], path: Path | None = None) -> Path:
    """Validate and save dynamic rewards configuration to ``data/config.json``."""
    validated = validate_config(cfg)
    target = path or CONFIG_FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(validated, indent=2) + "\n", encoding="utf-8")
    return target
