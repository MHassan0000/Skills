"""
run_pipeline.py
Entry point. Reads input CSV, runs the full pipeline for each row,
writes results to output CSV.

Usage:
    python3 scripts/run_pipeline.py --input data/input.csv --output data/output.csv
    python3 scripts/run_pipeline.py --input data/input.csv --output data/output.csv --limit 1
"""

import argparse
import sys
import os

# Allow running from project root or scripts/ dir
sys.path.insert(0, os.path.dirname(__file__))

from io_store import read_rows, write_rows
from generate_copy import generate_copy
from slides_builder import build_slide
from drive_share import share_file
from email_sender import send_delivery_email


def process_row(row: dict) -> dict:
    topic = row["topic"]
    summary = row["summary"]
    company_name = row.get("company_name", "")
    recipient_name = row.get("recipient_name", "there")
    recipient_email = row["recipient_email"]

    result = {**row, "slide_id": "", "share_link": "", "status": "error", "error": ""}

    try:
        # Step 1: generate copy
        copy = generate_copy(topic=topic, summary=summary, company_name=company_name)

        # Step 2: build slide
        slide_id, slide_url = build_slide(copy, title=copy.get("title", "Lead Magnet"))

        # Step 3: share
        share_link = share_file(slide_id)

        # Step 4: send email
        send_delivery_email(
            recipient_name=recipient_name,
            recipient_email=recipient_email,
            lead_magnet_title=copy.get("title", "Your Lead Magnet"),
            share_link=share_link,
        )

        result.update({
            "slide_id": slide_id,
            "share_link": share_link,
            "status": "done",
            "error": "",
        })
        print(f"[OK] {recipient_email} -> {share_link}")

    except Exception as e:
        result["error"] = str(e)
        print(f"[ERROR] {recipient_email}: {e}", file=sys.stderr)

    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/input.csv")
    parser.add_argument("--output", default="data/output.csv")
    parser.add_argument("--limit", type=int, default=None, help="Process only N rows (for testing)")
    args = parser.parse_args()

    rows = read_rows(args.input)
    if args.limit:
        rows = rows[:args.limit]

    results = [process_row(row) for row in rows]
    write_rows(results, args.output)
    print(f"Done. {len(results)} rows written to {args.output}.")


if __name__ == "__main__":
    main()
