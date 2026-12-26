"""Safe CLI helper to create the initial EcoRide administrator account.

Usage:
    cd EcoRide
    .venv/bin/python scripts/create_admin.py --username admin --password "YourStrongPassword"
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from modules.auth import AuthError, create_admin_account
from modules.storage import load_users, save_users


def main() -> None:
    parser = argparse.ArgumentParser(description="Create an EcoRide administrator account.")
    parser.add_argument("--username", required=True, help="Admin username (min 3 chars, no spaces)")
    parser.add_argument("--password", required=True, help="Strong password (min 6 chars)")
    parser.add_argument("--name", default="EcoRide Administrator", help="Admin display name")
    parser.add_argument("--email", default="", help="Optional admin email")
    args = parser.parse_args()

    users, _ = load_users()
    try:
        record = create_admin_account(
            users, username=args.username, password=args.password, full_name=args.name, email=args.email
        )
        save_users(users)
        print(f"Created admin account: {record['username']} (user_id={record['user_id']})")
    except AuthError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
