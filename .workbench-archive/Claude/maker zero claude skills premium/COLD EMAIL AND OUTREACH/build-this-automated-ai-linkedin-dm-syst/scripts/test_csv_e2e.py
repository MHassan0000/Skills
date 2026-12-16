#!/usr/bin/env python3
"""
End-to-end CSV path test (SKILL_STORE unset).
- Reads data/input.csv via io_store.read_rows()
- Calls build_output_row() for each lead with a stub icebreaker
- Writes via io_store.write_rows() to data/output.csv
- Asserts shape and content of output.csv
"""
import sys
import os
import csv
import json

# Run from skill root so relative paths work
os.chdir(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Make sure SKILL_STORE is not set (CSV mode)
os.environ.pop("SKILL_STORE", None)

sys.path.insert(0, "scripts")
from io_store import read_rows, write_rows
from run import build_output_row

EXPECTED_COLS = {"id", "first_name", "last_name", "name", "linkedin_url", "title", "email_status", "photo_url", "icebreaker"}

def main():
    # 1. Read input
    leads = read_rows("data/input.csv")
    assert len(leads) == 3, f"Expected 3 leads, got {len(leads)}"
    print(f"[OK] Read {len(leads)} leads from data/input.csv")

    # 2. Build output rows with stub icebreaker
    output_rows = []
    for lead in leads:
        # Parse employment_history if it's a string (CSV stores it as JSON string)
        if isinstance(lead.get("employment_history"), str):
            lead["employment_history"] = json.loads(lead["employment_history"])
        icebreaker = f"Hey {lead['first_name']}, loved seeing your work. Thought I'd connect."
        output_rows.append(build_output_row(lead, icebreaker))

    # 3. Write to output.csv
    out_path = "data/output.csv"
    result = write_rows(output_rows, out_path)
    assert os.path.exists(out_path), f"output.csv not created at {out_path}"
    print(f"[OK] Wrote {len(output_rows)} rows to {out_path}")

    # 4. Read back and verify
    with open(out_path, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    assert len(rows) == 3, f"Expected 3 rows in output, got {len(rows)}"
    assert set(rows[0].keys()) == EXPECTED_COLS, f"Column mismatch: {set(rows[0].keys())} vs {EXPECTED_COLS}"

    for row in rows:
        assert row["id"].startswith("apollo_"), f"Bad id: {row['id']}"
        assert row["icebreaker"].startswith("Hey "), f"Bad icebreaker: {row['icebreaker']}"

    print(f"[OK] Row count=3, columns={sorted(EXPECTED_COLS)}")
    print(f"[OK] Sample: {rows[0]['name']} | {rows[0]['icebreaker']}")

    print("\nCSV END-TO-END: PASS")

if __name__ == "__main__":
    main()
