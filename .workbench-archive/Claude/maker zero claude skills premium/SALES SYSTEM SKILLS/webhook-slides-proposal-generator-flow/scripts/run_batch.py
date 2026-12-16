"""run_batch.py — process all rows in data/input.csv.

Input CSV columns: pulse_id, company_name, role_name
  - If pulse_id is provided, fetches from Monday first (company_name/role_name override skipped).
  - If pulse_id is blank, uses company_name + role_name directly (no Monday fetch or write-back).

Usage:
  python3 scripts/run_batch.py
  python3 scripts/run_batch.py --input data/input.csv --output data/output.csv
"""
import argparse, sys, os

sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows
from proposal_core import run_for_pulse, run_for_names


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/input.csv")
    parser.add_argument("--output", default="data/output.csv")
    args = parser.parse_args()

    rows = read_rows(args.input)
    if not rows:
        print(f"No rows found in {args.input}. Add some and re-run.")
        return

    results = []
    for i, row in enumerate(rows, 1):
        pulse_id = row.get("pulse_id", "").strip()
        company = row.get("company_name", "").strip()
        role = row.get("role_name", "").strip()

        print(f"[{i}/{len(rows)}] Processing: {company or pulse_id} ...")
        try:
            if pulse_id and company and role:
                # All data available in CSV — skip Monday fetch.
                # Pass pulse_id for write-back only if MONDAY_API_KEY is set.
                effective_pid = int(pulse_id) if os.environ.get("MONDAY_API_KEY") else None
                result = run_for_names(pulse_id=effective_pid, company_name=company, role_name=role)
            elif pulse_id:
                # pulse_id present but company/role missing — must fetch from Monday.
                result = run_for_pulse(int(pulse_id))
            else:
                result = run_for_names(pulse_id=None, company_name=company, role_name=role)
            results.append(result)
            print(f"  -> {result['share_link']}")
        except Exception as e:
            print(f"  ERROR: {e}")
            results.append({
                "pulse_id": pulse_id,
                "company_name": company,
                "role_name": role,
                "slides_id": "",
                "share_link": "",
                "status": f"error: {e}",
            })

    write_rows(results, args.output)
    print(f"\nDone. {len(results)} rows written to {args.output}")


if __name__ == "__main__":
    main()
