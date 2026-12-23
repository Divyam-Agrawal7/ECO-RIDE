"""Module D (Reports): Monthly report generation and CSV/JSON export helpers."""

from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from modules.analytics import compute_analytics


def generate_monthly_report(
    bikes: list[dict[str, Any]],
    customers: list[dict[str, Any]],
    bookings: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    start_date: date | datetime | str | None = None,
    end_date: date | datetime | str | None = None,
    selected_month: str | None = None,
    include_categories: bool = True,
) -> dict[str, Any]:
    """Generate monthly rental and revenue report tables and totals."""
    analytics = compute_analytics(
        bikes=bikes,
        customers=customers,
        bookings=bookings,
        transactions=transactions,
        start_date=start_date,
        end_date=end_date,
    )

    summary_df: pd.DataFrame = analytics["monthly_stats"].copy()
    category_df: pd.DataFrame = analytics["monthly_category_stats"].copy()

    if selected_month and selected_month != "All":
        summary_df = summary_df[summary_df["month"] == selected_month].reset_index(drop=True)
        category_df = category_df[category_df["month"] == selected_month].reset_index(drop=True)

    totals = {
        "months_covered": int(len(summary_df)),
        "completed_rentals": int(summary_df["completed_rentals"].sum()) if not summary_df.empty else 0,
        "cancelled_rentals": int(summary_df["cancelled_rentals"].sum()) if not summary_df.empty else 0,
        "total_revenue": round(float(summary_df["total_revenue"].sum()), 2) if not summary_df.empty else 0.0,
        "avg_duration_hours": round(
            float(
                (summary_df["avg_duration_hours"] * summary_df["completed_rentals"]).sum()
                / max(summary_df["completed_rentals"].sum(), 1)
            ),
            2,
        )
        if not summary_df.empty and summary_df["completed_rentals"].sum() > 0
        else 0.0,
    }

    return {
        "summary_df": summary_df,
        "category_df": category_df if include_categories else pd.DataFrame(columns=category_df.columns),
        "totals": totals,
    }


def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize a Pandas DataFrame to UTF-8 CSV bytes."""
    return df.to_csv(index=False).encode("utf-8")


def records_to_json_bytes(records: Any) -> bytes:
    """Serialize records (list or dict) to pretty UTF-8 JSON bytes."""
    return (json.dumps(records, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def build_monthly_report_json_payload(
    report: dict[str, Any], include_categories: bool = True
) -> dict[str, Any]:
    """Combine report summary, totals, and optional category breakdown into one JSON object."""
    payload: dict[str, Any] = {
        "report_name": "EcoRide Monthly Rental & Revenue Report",
        "totals": report["totals"],
        "monthly_summary": report["summary_df"].to_dict(orient="records"),
    }
    if include_categories:
        payload["category_breakdown"] = report["category_df"].to_dict(orient="records")
    return payload


def save_export_file(content: bytes, destination: Path) -> Path:
    """Write exported bytes safely to ``destination`` creating parent folders as needed."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)
    return destination
