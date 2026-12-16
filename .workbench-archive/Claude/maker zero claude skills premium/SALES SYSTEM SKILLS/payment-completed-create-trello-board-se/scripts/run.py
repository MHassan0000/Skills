"""
run.py — Entry point for payment-completed skill.

Reads rows from data/input.csv (or --input path), processes each payment,
and appends results to data/output.csv (or --output path).

Usage:
  python3 scripts/run.py
  python3 scripts/run.py --input /path/to/payments.csv --output /path/to/results.csv
"""
import sys, os, argparse
from datetime import datetime, timezone

# Allow imports from scripts/ dir when run directly
sys.path.insert(0, os.path.dirname(__file__))

import io_store
import trello_ops
import send_email as email_mod


def process_row(row: dict) -> dict:
    payment_status = str(row.get("paymentStatus", "")).strip().lower()
    if payment_status not in ("true", "1", "yes"):
        print(f"  Skipping row (paymentStatus={row.get('paymentStatus')}): {row.get('companyName')}")
        return None

    company = row["companyName"].strip()
    first_name = row["firstName"].strip()
    last_name = row["lastName"].strip()
    email = row["emailAddress"].strip()
    amount = row["amount"].strip()
    salesperson = row["commissionSalesperson"].strip()

    print(f"Processing: {company} / {email}")

    # Step 1: create board
    board = trello_ops.create_board(company)
    print(f"  Board created: {board['shortUrl']}")

    # Step 2: get first list
    lst = trello_ops.get_first_list(board["id"])
    print(f"  First list: {lst['name']} ({lst['id']})")

    # Step 3: swag card (due in 2 days, top)
    trello_ops.create_card(
        list_id=lst["id"],
        name="Send them a swag box.",
        description="Log into swag.com, enter the client information, and ship their swag box (type A).",
        position="top",
        due_days=2,
    )
    print("  Card 1 created: Send them a swag box.")

    # Step 4: video intro card (due in 3 days, bottom)
    trello_ops.create_card(
        list_id=lst["id"],
        name="Record a video introduction.",
        description="Salesperson to record a brief, customized 3min Loom introduction to welcome them aboard and improve consolidation/reduce churn.",
        position="bottom",
        due_days=3,
    )
    print("  Card 2 created: Record a video introduction.")

    # Step 5: send welcome email
    email_mod.send_welcome(
        to_email=email,
        first_name=first_name,
        company_name=company,
        salesperson=salesperson,
        board_url=board["url"],
        board_short_url=board["shortUrl"],
    )

    return {
        "date": datetime.now(timezone.utc).isoformat(),
        "companyName": company,
        "amount": amount,
        "firstName": first_name,
        "lastName": last_name,
        "commissionSalesperson": salesperson,
        "emailAddress": email,
        "board_url": board["url"],
        "board_short_url": board["shortUrl"],
        "status": "done",
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/input.csv")
    parser.add_argument("--output", default="data/output.csv")
    args = parser.parse_args()

    rows = io_store.read_rows(args.input)
    if not rows:
        print(f"No rows found in {args.input}. Add payment data and rerun.")
        return

    results = []
    for row in rows:
        try:
            result = process_row(row)
            if result:
                results.append(result)
        except Exception as e:
            print(f"  ERROR processing {row.get('companyName', '?')}: {e}")

    if results:
        io_store.write_rows(results, args.output)
        print(f"\nDone. {len(results)} payment(s) processed. Results in {args.output}")
    else:
        print("No payments processed.")


if __name__ == "__main__":
    main()
