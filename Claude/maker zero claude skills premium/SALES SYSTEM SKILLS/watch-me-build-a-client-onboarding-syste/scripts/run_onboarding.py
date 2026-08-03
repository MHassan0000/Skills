"""
run_onboarding.py

Entry point for the client onboarding skill.
Reads data/input.csv, processes each unfinished row:
  1. (Optional) Enrich from Stripe if STRIPE_API_KEY is set
  2. Duplicate + rename ClickUp template dashboard (hidden API)
  3. Send internal team notification email
  4. Send client welcome email
  5. Write results to data/output.csv with status=done

Usage:
    python3 scripts/run_onboarding.py
    python3 scripts/run_onboarding.py --input path/to/custom.csv
    python3 scripts/run_onboarding.py --dry-run   # validate env + CSV, no API calls
"""

import argparse
import os
import sys
import traceback

# Make scripts/ importable when running from the skill root
sys.path.insert(0, os.path.dirname(__file__))

from io_store import read_rows, write_rows
from clickup_client import onboard_client_dashboard
from email_client import send_team_notification, send_welcome_email


def enrich_from_stripe(customer_id: str) -> dict:
    """
    Optional: hit Stripe to get fresh customer data.
    Returns a dict with email, name, metadata — falls back to empty dict
    if STRIPE_API_KEY isn't set or customer_id is blank.
    """
    api_key = os.environ.get("STRIPE_API_KEY")
    if not api_key or not customer_id:
        return {}
    try:
        import urllib.request
        import json
        import base64

        token = base64.b64encode(f"{api_key}:".encode()).decode()
        req = urllib.request.Request(
            f"https://api.stripe.com/v1/customers/{customer_id}",
            headers={"Authorization": f"Basic {token}"},
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read())
        return {
            "email": data.get("email", ""),
            "name": data.get("name", ""),
            "first_name": (data.get("metadata") or {}).get("firstName", ""),
            "metadata": data.get("metadata") or {},
        }
    except Exception as exc:
        print(f"  [warn] Stripe enrichment failed for {customer_id}: {exc}")
        return {}


def process_row(row: dict, dry_run: bool = False) -> dict:
    """
    Processes a single CSV row. Returns updated row with status, dashboard_id, dashboard_url.
    """
    if row.get("status") == "done":
        print(f"  [skip] {row.get('email')} — already done")
        return row

    # Enrich from Stripe if available
    stripe_data = enrich_from_stripe(row.get("stripe_customer_id", ""))

    email = stripe_data.get("email") or row.get("email", "")
    name = stripe_data.get("name") or row.get("name", "")
    first_name = (
        stripe_data.get("first_name")
        or row.get("first_name")
        or name.split()[0]
        or "there"
    )
    metadata = stripe_data.get("metadata") or {}

    print(f"  [process] {name} <{email}>")

    if dry_run:
        print(f"    [dry-run] would duplicate dashboard, send 2 emails")
        row["status"] = "dry-run"
        return row

    # Step 1: Duplicate + rename ClickUp dashboard
    try:
        dashboard = onboard_client_dashboard(name)
        print(f"    [clickup] dashboard created: {dashboard['url']}")
    except Exception as exc:
        print(f"    [error] ClickUp dashboard failed: {exc}")
        row["status"] = f"error: clickup - {exc}"
        return row

    # Step 2: Internal team email
    try:
        send_team_notification(email, name, metadata)
        print(f"    [email] team notification sent")
    except Exception as exc:
        print(f"    [warn] team email failed (continuing): {exc}")

    # Step 3: Welcome email to client
    try:
        send_welcome_email(email, first_name, dashboard["url"])
        print(f"    [email] welcome email sent to {email}")
    except Exception as exc:
        print(f"    [warn] welcome email failed (continuing): {exc}")

    row["status"] = "done"
    row["clickup_dashboard_id"] = dashboard["id"]
    row["clickup_dashboard_url"] = dashboard["url"]
    return row


def main():
    parser = argparse.ArgumentParser(description="Run client onboarding")
    parser.add_argument("--input", default="data/input.csv", help="Input CSV path")
    parser.add_argument("--output", default="data/output.csv", help="Output CSV path")
    parser.add_argument("--dry-run", action="store_true", help="Validate only, no API calls")
    args = parser.parse_args()

    rows = read_rows(args.input)
    if not rows:
        print(f"No rows found in {args.input}. Add clients to process.")
        return

    # Ensure output columns exist
    for row in rows:
        row.setdefault("status", "")
        row.setdefault("clickup_dashboard_id", "")
        row.setdefault("clickup_dashboard_url", "")

    pending = [r for r in rows if r.get("status") != "done"]
    print(f"Found {len(rows)} rows total, {len(pending)} pending.")

    updated = []
    for row in rows:
        try:
            updated.append(process_row(row, dry_run=args.dry_run))
        except Exception:
            print(f"  [error] unhandled exception on row {row}:")
            traceback.print_exc()
            row["status"] = "error: unhandled"
            updated.append(row)

    write_rows(updated, args.output)
    done = sum(1 for r in updated if r.get("status") == "done")
    print(f"\nDone. {done}/{len(updated)} rows processed successfully. Output: {args.output}")


if __name__ == "__main__":
    main()
