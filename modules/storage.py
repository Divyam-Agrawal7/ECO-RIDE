"""Module D (Persistence): Local CSV and JSON storage for EcoRide.

Keeps all four data files cleanly separated inside ``data/``:
- ``data/bikes.csv`` — bike inventory (CSV)
- ``data/customers.json`` — customer records (JSON)
- ``data/bookings.json`` — reservations and rental lifecycle (JSON)
- ``data/transactions.json`` — rental charges and payment records (JSON)

Design guarantees:
- Missing directories and files are initialized automatically.
- Existing records are NEVER overwritten with demo data on restart.
- Writes are atomic (write to a temporary file, then replace) to avoid corruption.
- Malformed JSON, invalid CSV rows, and permission errors raise clear messages
  or are surfaced in ``warnings`` so the UI can inform the user gracefully.
"""

from __future__ import annotations

import csv
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from modules.constants import (
    BIKE_CSV_COLUMNS,
    BIKE_STATUSES,
    BIKES_FILE,
    BOOKINGS_FILE,
    CUSTOMERS_FILE,
    DATA_DIR,
    EXTENSIONS_FILE,
    GREEN_IMPACT_FILE,
    REVIEWS_FILE,
    REWARDS_FILE,
    STATIONS_FILE,
    TRANSACTIONS_FILE,
    USERS_FILE,
    safe_float,
)
from modules.rewards import ensure_customer_rewards_fields


class StorageError(Exception):
    """Raised when a storage read/write operation cannot be completed."""


def get_data_paths(data_dir: Path | str | None = None) -> dict[str, Path]:
    """Return the resolved paths for the four EcoRide data files."""
    base = Path(data_dir) if data_dir is not None else DATA_DIR
    return {
        "data_dir": base,
        "bikes": base / BIKES_FILE.name,
        "customers": base / CUSTOMERS_FILE.name,
        "bookings": base / BOOKINGS_FILE.name,
        "transactions": base / TRANSACTIONS_FILE.name,
        "rewards": base / REWARDS_FILE.name,
        "stations": base / STATIONS_FILE.name,
        "users": base / USERS_FILE.name,
        "reviews": base / REVIEWS_FILE.name,
        "extensions": base / EXTENSIONS_FILE.name,
        "green_impact": base / GREEN_IMPACT_FILE.name,
    }


def _atomic_write_text(target: Path, content: str) -> None:
    """Write text atomically to ``target`` using a sibling temporary file."""
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_path = tempfile.mkstemp(
            dir=str(target.parent), prefix=f".{target.name}.", suffix=".tmp"
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
                handle.write(content)
            os.chmod(temp_path, 0o644)
            os.replace(temp_path, target)
        except Exception:
            if os.path.exists(temp_path):
                os.unlink(temp_path)
            raise
    except PermissionError as exc:
        raise StorageError(
            f"Permission denied while writing '{target.name}'. "
            "Check file permissions or close any program locking this file."
        ) from exc
    except OSError as exc:
        raise StorageError(f"Could not save '{target.name}': {exc}") from exc


def initialize_data_files(data_dir: Path | str | None = None) -> list[str]:
    """Create ``data/`` and any missing data files without overwriting existing data.

    Returns a list of filenames that were newly created.
    """
    paths = get_data_paths(data_dir)
    created: list[str] = []

    try:
        paths["data_dir"].mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise StorageError(
            f"Could not create data directory '{paths['data_dir']}': {exc}"
        ) from exc

    # Initialize bikes.csv with headers if missing.
    if not paths["bikes"].exists():
        header_line = ",".join(BIKE_CSV_COLUMNS) + "\n"
        _atomic_write_text(paths["bikes"], header_line)
        created.append(paths["bikes"].name)

    # Initialize JSON files with empty lists if missing.
    for key in ("customers", "bookings", "transactions", "rewards", "stations", "users", "reviews", "extensions", "green_impact"):
        if not paths[key].exists():
            _atomic_write_text(paths[key], "[]\n")
            created.append(paths[key].name)

    return created


def _validate_bike_row(row: dict[str, Any], row_num: int) -> tuple[dict[str, Any] | None, str | None]:
    """Validate and normalize a single bike row loaded from CSV."""
    bike_id = str(row.get("bike_id") or "").strip()
    model = str(row.get("model") or "").strip()
    category = str(row.get("category") or "").strip()
    raw_price = row.get("price_per_hour")
    status = str(row.get("status") or "Available").strip()

    if not bike_id or not model or not category:
        return None, f"bikes.csv row {row_num}: skipped because required fields are missing."

    try:
        price = float(raw_price)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None, f"bikes.csv row {row_num} ({bike_id}): invalid price '{raw_price}', skipped."

    if price < 0:
        return None, f"bikes.csv row {row_num} ({bike_id}): negative price {price}, skipped."

    if status not in BIKE_STATUSES:
        return (
            {
                "bike_id": bike_id,
                "model": model,
                "category": category,
                "price_per_hour": round(price, 2),
                "status": "Available",
            },
            f"bikes.csv row {row_num} ({bike_id}): unknown status '{status}' defaulted to 'Available'.",
        )

    return (
        {
            "bike_id": bike_id,
            "model": model,
            "category": category,
            "price_per_hour": round(price, 2),
            "status": status,
        },
        None,
    )


def load_bikes(data_dir: Path | str | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Load bike inventory from ``bikes.csv``.

    Returns ``(bikes, warnings)``.
    """
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    bikes: list[dict[str, Any]] = []
    warnings: list[str] = []

    try:
        with paths["bikes"].open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                warnings.append("bikes.csv is empty; initialized with no bikes.")
                return [], warnings

            missing_cols = [c for c in BIKE_CSV_COLUMNS if c not in reader.fieldnames]
            if missing_cols:
                warnings.append(
                    f"bikes.csv is missing expected columns: {', '.join(missing_cols)}."
                )

            seen_ids: set[str] = set()
            for idx, row in enumerate(reader, start=2):
                bike, warning = _validate_bike_row(row, idx)
                if warning:
                    warnings.append(warning)
                if bike is None:
                    continue
                lower_id = bike["bike_id"].lower()
                if lower_id in seen_ids:
                    warnings.append(
                        f"bikes.csv row {idx}: duplicate bike_id '{bike['bike_id']}' skipped."
                    )
                    continue
                seen_ids.add(lower_id)
                bikes.append(bike)
    except PermissionError as exc:
        raise StorageError(
            f"Permission denied while reading '{paths['bikes'].name}'."
        ) from exc
    except OSError as exc:
        raise StorageError(f"Error reading '{paths['bikes'].name}': {exc}") from exc

    return bikes, warnings


def save_bikes(bikes: list[dict[str, Any]], data_dir: Path | str | None = None) -> Path:
    """Save the bike inventory list to ``bikes.csv`` atomically."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)

    lines: list[str] = []
    import io

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=BIKE_CSV_COLUMNS)
    writer.writeheader()
    for bike in bikes:
        writer.writerow(
            {
                "bike_id": str(bike.get("bike_id", "")).strip(),
                "model": str(bike.get("model", "")).strip(),
                "category": str(bike.get("category", "")).strip(),
                "price_per_hour": f"{round(safe_float(bike.get('price_per_hour')), 2):.2f}",
                "status": str(bike.get("status", "Available")).strip(),
            }
        )
    content = buffer.getvalue()
    _atomic_write_text(paths["bikes"], content)
    return paths["bikes"]


def _load_json_list(
    path: Path, required_keys: tuple[str, ...], id_key: str
) -> tuple[list[dict[str, Any]], list[str]]:
    """Load and lightly validate a list of record dicts from a JSON file."""
    warnings: list[str] = []
    try:
        raw_text = path.read_text(encoding="utf-8").strip()
    except PermissionError as exc:
        raise StorageError(f"Permission denied while reading '{path.name}'.") from exc
    except OSError as exc:
        raise StorageError(f"Error reading '{path.name}': {exc}") from exc

    if not raw_text:
        warnings.append(f"{path.name} was empty; treated as an empty list.")
        return [], warnings

    try:
        parsed = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        warnings.append(
            f"{path.name} contains malformed JSON (line {exc.lineno}, col {exc.colno}): "
            f"{exc.msg}. Loaded empty list without overwriting the file."
        )
        return [], warnings

    if not isinstance(parsed, list):
        warnings.append(
            f"{path.name} must contain a JSON array at top level; loaded empty list."
        )
        return [], warnings

    records: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(parsed, start=1):
        if not isinstance(item, dict):
            warnings.append(f"{path.name} record #{idx}: expected an object, skipped.")
            continue
        missing = [k for k in required_keys if k not in item or str(item[k]).strip() == ""]
        if missing:
            warnings.append(
                f"{path.name} record #{idx}: missing required field(s) {', '.join(missing)}, skipped."
            )
            continue
        record_id = str(item[id_key]).strip().lower()
        if record_id in seen_ids:
            warnings.append(
                f"{path.name} record #{idx}: duplicate {id_key} '{item[id_key]}', skipped."
            )
            continue
        seen_ids.add(record_id)
        records.append(item)

    return records, warnings


def _save_json_list(path: Path, records: list[dict[str, Any]]) -> Path:
    """Save a list of dictionaries to JSON with pretty formatting."""
    content = json.dumps(records, indent=2, ensure_ascii=False) + "\n"
    _atomic_write_text(path, content)
    return path


def load_customers(data_dir: Path | str | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Load customer records from ``customers.json`` and safely migrate rewards fields."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    records, warnings = _load_json_list(
        paths["customers"],
        required_keys=("customer_id", "full_name", "phone"),
        id_key="customer_id",
    )
    for rec in records:
        ensure_customer_rewards_fields(rec)
    return records, warnings


def save_customers(
    customers: list[dict[str, Any]], data_dir: Path | str | None = None
) -> Path:
    """Save customer records to ``customers.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _save_json_list(paths["customers"], customers)


def load_bookings(data_dir: Path | str | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Load booking records from ``bookings.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _load_json_list(
        paths["bookings"],
        required_keys=("booking_id", "customer_id", "bike_id", "start_time", "end_time", "status"),
        id_key="booking_id",
    )


def save_bookings(
    bookings: list[dict[str, Any]], data_dir: Path | str | None = None
) -> Path:
    """Save booking records to ``bookings.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _save_json_list(paths["bookings"], bookings)


def load_transactions(
    data_dir: Path | str | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Load rental transaction records from ``transactions.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _load_json_list(
        paths["transactions"],
        required_keys=("transaction_id", "booking_id", "amount", "payment_status"),
        id_key="transaction_id",
    )


def save_transactions(
    transactions: list[dict[str, Any]], data_dir: Path | str | None = None
) -> Path:
    """Save rental transaction records to ``transactions.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _save_json_list(paths["transactions"], transactions)


def load_rewards(data_dir: Path | str | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Load rewards ledger entries from ``rewards.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _load_json_list(
        paths["rewards"],
        required_keys=("entry_id", "customer_id", "booking_id", "transaction_type"),
        id_key="entry_id",
    )


def save_rewards(
    rewards_ledger: list[dict[str, Any]], data_dir: Path | str | None = None
) -> Path:
    """Save rewards ledger entries to ``rewards.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _save_json_list(paths["rewards"], rewards_ledger)


def load_stations(data_dir: Path | str | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Load rental station locations from ``stations.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _load_json_list(
        paths["stations"],
        required_keys=("station_id", "name"),
        id_key="station_id",
    )


def save_stations(
    stations: list[dict[str, Any]], data_dir: Path | str | None = None
) -> Path:
    """Save rental station locations to ``stations.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _save_json_list(paths["stations"], stations)


def load_users(data_dir: Path | str | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Load authenticated user accounts from ``users.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _load_json_list(
        paths["users"],
        required_keys=("user_id", "username", "role"),
        id_key="user_id",
    )


def save_users(
    users: list[dict[str, Any]], data_dir: Path | str | None = None
) -> Path:
    """Save authenticated user accounts to ``users.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _save_json_list(paths["users"], users)


def load_reviews(data_dir: Path | str | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Load bike ratings & reviews from ``reviews.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _load_json_list(
        paths["reviews"],
        required_keys=("review_id", "booking_id", "bike_id", "customer_id", "rating"),
        id_key="review_id",
    )


def save_reviews(reviews: list[dict[str, Any]], data_dir: Path | str | None = None) -> Path:
    """Save bike ratings & reviews to ``reviews.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _save_json_list(paths["reviews"], reviews)


def load_extensions(data_dir: Path | str | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Load rental extension audit log entries from ``extensions.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _load_json_list(
        paths["extensions"],
        required_keys=("extension_id", "booking_id", "bike_id", "extension_minutes"),
        id_key="extension_id",
    )


def save_extensions(extensions: list[dict[str, Any]], data_dir: Path | str | None = None) -> Path:
    """Save rental extension audit log entries to ``extensions.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _save_json_list(paths["extensions"], extensions)


def load_green_impact(data_dir: Path | str | None = None) -> tuple[list[dict[str, Any]], list[str]]:
    """Load carbon footprint impact entries from ``green_impact.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _load_json_list(
        paths["green_impact"],
        required_keys=("impact_id", "booking_id", "customer_id", "bike_id"),
        id_key="impact_id",
    )


def save_green_impact(entries: list[dict[str, Any]], data_dir: Path | str | None = None) -> Path:
    """Save carbon footprint impact entries to ``green_impact.json``."""
    paths = get_data_paths(data_dir)
    initialize_data_files(data_dir)
    return _save_json_list(paths["green_impact"], entries)


def load_all_data(data_dir: Path | str | None = None) -> dict[str, Any]:
    """Load all EcoRide data files and return records plus collected warnings."""
    initialize_data_files(data_dir)
    bikes, w_bikes = load_bikes(data_dir)
    customers, w_customers = load_customers(data_dir)
    bookings, w_bookings = load_bookings(data_dir)
    transactions, w_tx = load_transactions(data_dir)
    rewards, w_rewards = load_rewards(data_dir)
    stations, w_stations = load_stations(data_dir)
    users, w_users = load_users(data_dir)
    reviews, w_reviews = load_reviews(data_dir)
    extensions, w_ext = load_extensions(data_dir)
    green_impact, w_green = load_green_impact(data_dir)
    return {
        "bikes": bikes,
        "customers": customers,
        "bookings": bookings,
        "transactions": transactions,
        "rewards": rewards,
        "stations": stations,
        "users": users,
        "reviews": reviews,
        "extensions": extensions,
        "green_impact": green_impact,
        "warnings": (
            w_bikes + w_customers + w_bookings + w_tx + w_rewards
            + w_stations + w_users + w_reviews + w_ext + w_green
        ),
    }


def save_all_data(
    bikes: list[dict[str, Any]],
    customers: list[dict[str, Any]],
    bookings: list[dict[str, Any]],
    transactions: list[dict[str, Any]],
    rewards: list[dict[str, Any]] | None = None,
    stations: list[dict[str, Any]] | None = None,
    data_dir: Path | str | None = None,
) -> dict[str, Path]:
    """Persist EcoRide datasets to their respective CSV/JSON files."""
    saved = {
        "bikes": save_bikes(bikes, data_dir),
        "customers": save_customers(customers, data_dir),
        "bookings": save_bookings(bookings, data_dir),
        "transactions": save_transactions(transactions, data_dir),
    }
    if rewards is not None:
        saved["rewards"] = save_rewards(rewards, data_dir)
    if stations is not None:
        saved["stations"] = save_stations(stations, data_dir)
    return saved
