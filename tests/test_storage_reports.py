"""Unit tests for Module D: CSV/JSON Storage, Persistence, Recovery & Reports."""

from __future__ import annotations

import json
from pathlib import Path

from modules.demo_data import get_demo_dataset
from modules.reports import (
    build_monthly_report_json_payload,
    dataframe_to_csv_bytes,
    generate_monthly_report,
    records_to_json_bytes,
)
from modules.storage import (
    get_data_paths,
    initialize_data_files,
    load_all_data,
    save_all_data,
)


def test_initialize_creates_all_four_files_without_overwriting(tmp_path: Path) -> None:
    created = initialize_data_files(tmp_path)
    assert set(created) == {
        "bikes.csv",
        "customers.json",
        "bookings.json",
        "transactions.json",
        "rewards.json",
        "stations.json",
        "users.json",
        "reviews.json",
        "extensions.json",
        "green_impact.json",
    }

    # Save real data, then call initialize again -> must NOT overwrite.
    demo = get_demo_dataset()
    save_all_data(demo["bikes"], demo["customers"], demo["bookings"], demo["transactions"], data_dir=tmp_path)
    created_again = initialize_data_files(tmp_path)
    assert created_again == []

    reloaded = load_all_data(tmp_path)
    assert len(reloaded["bikes"]) == len(demo["bikes"])
    assert len(reloaded["customers"]) == len(demo["customers"])
    assert len(reloaded["bookings"]) == len(demo["bookings"])
    assert len(reloaded["transactions"]) == len(demo["transactions"])
    assert reloaded["warnings"] == []


def test_malformed_json_and_invalid_csv_handled_gracefully(tmp_path: Path) -> None:
    paths = get_data_paths(tmp_path)
    initialize_data_files(tmp_path)

    # Write malformed JSON into customers.json
    paths["customers"].write_text("{not valid json", encoding="utf-8")
    # Write one valid row and one invalid negative-price row into bikes.csv
    paths["bikes"].write_text(
        "bike_id,model,category,price_per_hour,status\n"
        "BK-1,Good Bike,Hybrid,80.00,Available\n"
        "BK-2,Bad Price,Hybrid,-50.00,Available\n",
        encoding="utf-8",
    )

    loaded = load_all_data(tmp_path)
    assert len(loaded["bikes"]) == 1
    assert loaded["customers"] == []
    assert any("malformed JSON" in w for w in loaded["warnings"])
    assert any("negative price" in w for w in loaded["warnings"])


def test_monthly_report_and_exports(tmp_path: Path) -> None:
    demo = get_demo_dataset()
    report = generate_monthly_report(
        bikes=demo["bikes"],
        customers=demo["customers"],
        bookings=demo["bookings"],
        transactions=demo["transactions"],
        selected_month="All",
        include_categories=True,
    )
    assert not report["summary_df"].empty
    assert not report["category_df"].empty
    assert report["totals"]["months_covered"] == 4
    assert report["totals"]["total_revenue"] > 0

    csv_bytes = dataframe_to_csv_bytes(report["summary_df"])
    assert b"month,completed_rentals,total_revenue" in csv_bytes

    payload = build_monthly_report_json_payload(report, include_categories=True)
    json_bytes = records_to_json_bytes(payload)
    parsed = json.loads(json_bytes.decode("utf-8"))
    assert "monthly_summary" in parsed
    assert "category_breakdown" in parsed
    assert parsed["totals"]["completed_rentals"] == report["totals"]["completed_rentals"]

    # Single-month filter works accurately
    nov_report = generate_monthly_report(
        bikes=demo["bikes"],
        customers=demo["customers"],
        bookings=demo["bookings"],
        transactions=demo["transactions"],
        selected_month="2026-11",
    )
    assert list(nov_report["summary_df"]["month"]) == ["2026-11"]
    # In Nov demo data: BKG-1008 (490 Paid) + BKG-1009 (140 Paid) + BKG-1010 (360 Paid); BKG-1011 is Pending (excluded)
    assert float(nov_report["summary_df"].iloc[0]["total_revenue"]) == 990.00
