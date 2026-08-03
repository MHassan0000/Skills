"""test_csv_e2e.py — end-to-end CSV pipeline test with mocked Google/Monday APIs.

Patches slides_client and monday_client so no live credentials are needed.
Validates that run_batch writes a correct output.csv for every row in input.csv.

Run from the skill root:
  python3 scripts/test_csv_e2e.py
"""
import sys, os, csv, json, importlib, types, tempfile, shutil

SKILL_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS_DIR = os.path.join(SKILL_DIR, "scripts")
sys.path.insert(0, SCRIPTS_DIR)

# ── mock modules before any import of proposal_core ──────────────────────────

# Mock slides_client
slides_mock = types.ModuleType("slides_client")
FAKE_ID_COUNTER = [0]

def _fake_copy(company_name, role_name):
    FAKE_ID_COUNTER[0] += 1
    return {"id": f"FAKE_SLIDES_ID_{FAKE_ID_COUNTER[0]:03d}", "name": f"Proposal for {company_name}"}

def _fake_share(file_id):
    return f"https://docs.google.com/presentation/d/{file_id}/edit?usp=sharing"

slides_mock.copy_and_fill_template = _fake_copy
slides_mock.share_file_anyone_writer = _fake_share
sys.modules["slides_client"] = slides_mock

# Mock monday_client
monday_mock = types.ModuleType("monday_client")

def _fake_get_item(pulse_id):
    # column_values uses nested column { title } as returned by Monday API 2026-04+
    return {
        "id": str(pulse_id),
        "name": "Flatiron Search",
        "column_values": [
            {"id": "role", "column": {"title": "Role"}, "text": "Director of Talent", "value": "", "type": "text"},
        ],
    }

def _fake_update_item(board_id, item_id, column_values):
    return {"data": {"change_multiple_column_values": {"id": str(item_id), "name": "Flatiron Search"}}}

monday_mock.get_item = _fake_get_item
monday_mock.update_item_columns = _fake_update_item
sys.modules["monday_client"] = monday_mock

# ── now import the real pipeline modules ──────────────────────────────────────
import io_store
import proposal_core
import run_batch as rb

# ── helpers ───────────────────────────────────────────────────────────────────

def run_test():
    input_path  = os.path.join(SKILL_DIR, "data", "input.csv")
    output_path = os.path.join(SKILL_DIR, "data", "output_test_e2e.csv")

    # Clean up any leftover test output
    if os.path.exists(output_path):
        os.remove(output_path)

    rows = io_store.read_rows(input_path)
    assert len(rows) == 5, f"Expected 5 input rows, got {len(rows)}"

    results = []
    for i, row in enumerate(rows, 1):
        pulse_id = row.get("pulse_id", "").strip()
        company  = row.get("company_name", "").strip()
        role     = row.get("role_name", "").strip()

        if pulse_id:
            result = proposal_core.run_for_pulse(int(pulse_id))
        else:
            result = proposal_core.run_for_names(pulse_id=None, company_name=company, role_name=role)

        results.append(result)

    io_store.write_rows(results, output_path)

    # ── assertions ────────────────────────────────────────────────────────────
    assert os.path.exists(output_path), "output CSV was not created"

    with open(output_path, newline="", encoding="utf-8") as f:
        out_rows = list(csv.DictReader(f))

    assert len(out_rows) == 5, f"Expected 5 output rows, got {len(out_rows)}"

    expected_cols = {"pulse_id", "company_name", "role_name", "slides_id", "share_link", "status"}
    actual_cols   = set(out_rows[0].keys())
    assert expected_cols == actual_cols, f"Column mismatch: {actual_cols}"

    for r in out_rows:
        assert r["status"] == "ok",         f"Row status not ok: {r}"
        assert r["share_link"].startswith("https://docs.google.com"), f"Bad share_link: {r}"
        assert r["slides_id"].startswith("FAKE_SLIDES_ID"),            f"Bad slides_id: {r}"
        assert r["company_name"],           f"Missing company_name: {r}"
        assert r["role_name"],              f"Missing role_name: {r}"

    # Spot-check row with pulse_id: Monday fetch should have returned "Flatiron Search"
    pulse_rows = [r for r in out_rows if r["pulse_id"] == "1234567890"]
    assert len(pulse_rows) == 1, "pulse_id=1234567890 row missing from output"
    assert pulse_rows[0]["company_name"] == "Flatiron Search", "company_name wrong for pulse row"
    assert pulse_rows[0]["role_name"] == "Director of Talent",  "role_name wrong for pulse row"

    print("ALL ASSERTIONS PASSED")
    print(f"Output CSV: {output_path}")
    print("Rows:")
    for r in out_rows:
        print(f"  {r['company_name']} | {r['role_name']} | {r['slides_id']} | {r['status']}")

    return True


if __name__ == "__main__":
    ok = run_test()
    sys.exit(0 if ok else 1)
