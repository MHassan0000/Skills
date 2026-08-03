"""
run_batch.py
Batch mode entry point.
Reads data/input.csv, classifies each reply, posts Slack for Positive ones,
writes results to data/output.csv.

Usage:
    python3 scripts/run_batch.py
    python3 scripts/run_batch.py --input data/my_replies.csv --output data/results.csv
"""
import sys, os, argparse

# Allow running from project root
sys.path.insert(0, os.path.dirname(__file__))

from io_store import read_rows, write_rows
from classify import classify_reply, extract_domain
from slack_notify import post_warm_lead


def main():
    parser = argparse.ArgumentParser(description="Batch classify email replies and notify Slack.")
    parser.add_argument("--input",  default="data/input.csv",  help="Path to input CSV")
    parser.add_argument("--output", default="data/output.csv", help="Path to output CSV")
    parser.add_argument("--dry-run", action="store_true", help="Classify but don't post to Slack")
    args = parser.parse_args()

    rows = read_rows(args.input)
    if not rows:
        print(f"No rows found in {args.input}. Exiting.")
        return

    results = []
    for i, row in enumerate(rows, 1):
        lead_email    = row.get("lead_email", "")
        first_name    = row.get("firstName", "")
        last_name     = row.get("lastName", "")
        reply_text    = row.get("reply_text", "")
        reply_snippet = row.get("reply_text_snippet", reply_text[:200])

        print(f"[{i}/{len(rows)}] Classifying reply from {first_name} {last_name} <{lead_email}>...")
        category = classify_reply(reply_text)
        domain   = extract_domain(lead_email)

        print(f"  Category: {category} | Domain: {domain}")

        if category == "Positive" and not args.dry_run:
            try:
                post_warm_lead(
                    first_name=first_name,
                    last_name=last_name,
                    reply_snippet=reply_snippet,
                )
                print("  Slack notification sent.")
            except Exception as e:
                print(f"  Slack error: {e}")

        results.append({
            **row,
            "category": category,
            "domain":   domain,
        })

    out_path = write_rows(results, args.output)
    print(f"\nDone. {len(results)} rows processed. Output: {out_path or 'Google Sheets'}")


if __name__ == "__main__":
    main()
