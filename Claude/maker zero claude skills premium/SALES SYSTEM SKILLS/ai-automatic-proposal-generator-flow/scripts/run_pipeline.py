"""
run_pipeline.py
Entry point for the AI Automatic Proposal Generator skill.

Usage:
    python3 scripts/run_pipeline.py [--input PATH] [--output PATH] [--dry-run]

Reads rows from input CSV, processes only rows where outcome == "Send proposal",
generates proposal + milestones via GPT-4, creates PandaDoc document, writes results
to output CSV.

Set DRY_RUN=1 env var (or pass --dry-run) to skip PandaDoc and only write output CSV.
"""
import argparse, json, os, sys, traceback
from pathlib import Path

# Allow running from repo root or from skill dir
sys.path.insert(0, str(Path(__file__).parent))

from io_store import read_rows, write_rows
from generate_proposal import generate_proposal
from generate_milestones import generate_milestones
from create_pandadoc import create_document

REQUIRED_COLS = [
    "client_first_name", "client_last_name", "client_email", "client_company",
    "business_description", "problem", "solution", "tools", "timeline",
    "project_price", "platform_costs", "outcome",
]


def process_row(row: dict, dry_run: bool) -> dict:
    outcome_row = {**row, "status": "", "pandadoc_doc_id": "", "pandadoc_doc_url": "", "proposal_title": ""}

    if row.get("outcome", "").strip() != "Send proposal":
        outcome_row["status"] = "skipped (outcome != Send proposal)"
        return outcome_row

    try:
        print(f"  Generating proposal for {row['client_company']}...")
        proposal = generate_proposal(
            business_description=row["business_description"],
            problem=row["problem"],
            solution=row["solution"],
            tools=row["tools"],
        )
        outcome_row["proposal_title"] = proposal.get("title", "")
        outcome_row["proposal_json"] = json.dumps(proposal)

        print(f"  Generating milestones...")
        milestones = generate_milestones(
            solution=row["solution"],
            rough_timetable=row["timeline"],
        )
        outcome_row["milestones_json"] = json.dumps(milestones)

        if dry_run or os.environ.get("DRY_RUN") == "1":
            outcome_row["status"] = "dry_run_ok"
            print(f"  Dry run — skipping PandaDoc.")
            return outcome_row

        print(f"  Creating PandaDoc document...")
        doc = create_document(
            proposal=proposal,
            milestones=milestones,
            client_first_name=row["client_first_name"],
            client_last_name=row["client_last_name"],
            client_email=row["client_email"],
            client_company=row["client_company"],
            project_price=float(row.get("project_price") or 0),
            platform_costs=float(row.get("platform_costs") or 0),
        )
        outcome_row["pandadoc_doc_id"] = doc.get("id", "")
        # PandaDoc returns a links list; extract view URL if present
        links = doc.get("links", [])
        for link in links:
            if link.get("rel") == "document.viewer":
                outcome_row["pandadoc_doc_url"] = link.get("href", "")
                break
        outcome_row["status"] = "created"
        print(f"  Done: {doc.get('id')}")

    except Exception as e:
        outcome_row["status"] = f"error: {e}"
        print(f"  ERROR: {e}")
        traceback.print_exc()

    return outcome_row


def main():
    parser = argparse.ArgumentParser(description="AI Proposal Generator Pipeline")
    parser.add_argument("--input", default="data/input.csv", help="Path to input CSV")
    parser.add_argument("--output", default="data/output.csv", help="Path to output CSV")
    parser.add_argument("--dry-run", action="store_true", help="Skip PandaDoc, write output CSV only")
    args = parser.parse_args()

    rows = read_rows(args.input)
    if not rows:
        print(f"No rows found in {args.input}. Exiting.")
        sys.exit(0)

    # Validate columns
    missing = [c for c in REQUIRED_COLS if c not in rows[0]]
    if missing:
        print(f"Input CSV missing columns: {missing}")
        sys.exit(1)

    results = []
    for i, row in enumerate(rows):
        print(f"\n[{i+1}/{len(rows)}] {row.get('client_company', 'unknown')}")
        result = process_row(row, dry_run=args.dry_run)
        results.append(result)

    write_rows(results, args.output)
    print(f"\nDone. Results written to {args.output}")

    ok = sum(1 for r in results if r["status"] in ("created", "dry_run_ok"))
    skipped = sum(1 for r in results if r["status"].startswith("skipped"))
    errors = sum(1 for r in results if r["status"].startswith("error"))
    print(f"  Created: {ok} | Skipped: {skipped} | Errors: {errors}")


if __name__ == "__main__":
    main()
