# io_store.py — CSV by default, Google Sheets when configured. No hardcoded creds.
import csv, os, json

def _mode():
    # Sheets only if the user explicitly configured it via env; else CSV.
    return "sheets" if os.environ.get("SKILL_STORE") == "sheets" else "csv"

def read_rows(path_or_sheet="data/input.csv"):
    if _mode() == "csv":
        if not os.path.exists(path_or_sheet):
            return []
        with open(path_or_sheet, newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    # sheets branch: uses gspread + GOOGLE_APPLICATION_CREDENTIALS; documented, not default
    import gspread
    gc = gspread.service_account(filename=os.environ["GOOGLE_APPLICATION_CREDENTIALS"])
    return gc.open_by_url(os.environ["SKILL_SHEET_URL"]).sheet1.get_all_records()

def write_rows(rows, path_or_sheet="data/output.csv"):
    if not rows:
        return
    if _mode() == "csv":
        os.makedirs(os.path.dirname(path_or_sheet) or ".", exist_ok=True)
        with open(path_or_sheet, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            w.writeheader(); w.writerows(rows)
        return path_or_sheet
    import gspread
    gc = gspread.service_account(filename=os.environ["GOOGLE_APPLICATION_CREDENTIALS"])
    ws = gc.open_by_url(os.environ["SKILL_SHEET_URL"]).sheet1
    ws.clear(); ws.append_row(list(rows[0].keys()))
    for r in rows: ws.append_row([r.get(k, "") for k in rows[0].keys()])
