#!/usr/bin/env python3
"""
run_payroll.py — Contractor Payroll Automation Flow

Three pay modes, all driven by data/input.csv (or env-configured Google Sheet):
  - hourly    : contractor has hourly_rate + hours_this_period columns
  - project   : contractor has a list of project:budget pairs
  - flat       : contractor has monthly_salary column

Outputs:
  - data/output.csv          : payroll summary (one row per contractor)
  - data/invoices/<name>.txt : plaintext invoice body ready to paste into Google Docs template

Environment variables required for ClickUp (if pulling live data instead of CSV):
  CLICKUP_API_TOKEN   — ClickUp personal API token
  CLICKUP_TEAM_ID     — workspace / team ID
  CLICKUP_STAFF_LIST  — list ID for staff tracker
  CLICKUP_TASKS_LIST  — list ID for project tasks (project-based mode only)

Google Docs (optional — generates real docs in Drive):
  GOOGLE_APPLICATION_CREDENTIALS — path to service account JSON
  GDOCS_TEMPLATE_ID               — Google Docs template document ID
  GDOCS_OUTPUT_FOLDER_ID          — Drive folder ID to save invoices into

Set SKILL_STORE=sheets + SKILL_SHEET_URL to use Google Sheets instead of CSV (see io_store.py).
"""

import os, sys, json, datetime, argparse
from io_store import read_rows, write_rows

DATE_STR = datetime.date.today().strftime("%B %d, %Y")


# ---------------------------------------------------------------------------
# Pay calculation helpers
# ---------------------------------------------------------------------------

def calc_hourly(row: dict) -> dict:
    hours = float(row.get("hours_this_period", 0) or 0)
    rate  = float(row.get("hourly_rate", 0) or 0)
    subtotal = hours * rate
    line_items = f"{hours:.2f} hours at ${rate:.2f}/hr: ${subtotal:.2f}"
    return {"subtotal": subtotal, "line_items": line_items}


def calc_project(row: dict) -> dict:
    """
    Expects 'projects' column as JSON string: [{"name": "...", "budget": 123.45}, ...]
    """
    raw = row.get("projects", "[]")
    try:
        projects = json.loads(raw)
    except Exception:
        projects = []
    lines = []
    subtotal = 0.0
    for p in projects:
        budget = float(p.get("budget", 0))
        subtotal += budget
        lines.append(f"{p['name']}: ${budget:.2f}")
    line_items = "\n".join(lines) if lines else "No projects"
    return {"subtotal": subtotal, "line_items": line_items}


def calc_flat(row: dict) -> dict:
    salary = float(row.get("monthly_salary", 0) or 0)
    line_items = f"Monthly Fee: ${salary:.2f}"
    return {"subtotal": salary, "line_items": line_items}


CALCULATORS = {
    "hourly":  calc_hourly,
    "project": calc_project,
    "flat":    calc_flat,
}


# ---------------------------------------------------------------------------
# Google Docs integration (optional)
# ---------------------------------------------------------------------------

def create_google_doc(name: str, email: str, total: str, line_items: str, template_id: str, folder_id: str):
    """Creates a Google Doc from template. Only runs if GOOGLE_APPLICATION_CREDENTIALS is set."""
    from googleapiclient.discovery import build
    from google.oauth2 import service_account

    creds_path = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS")
    if not creds_path:
        return None

    SCOPES = ["https://www.googleapis.com/auth/drive", "https://www.googleapis.com/auth/documents"]
    creds = service_account.Credentials.from_service_account_file(creds_path, scopes=SCOPES)
    drive  = build("drive", "v3", credentials=creds)
    docs   = build("docs", "v1", credentials=creds)

    doc_title = f"Invoice for {name}, {DATE_STR}"

    # Copy template
    body = {"name": doc_title, "parents": [folder_id] if folder_id else []}
    new_doc = drive.files().copy(fileId=template_id, body=body).execute()
    doc_id = new_doc["id"]

    # Replace template variables
    replacements = {
        "{{date}}":                DATE_STR,
        "{{name}}":                name,
        "{{totalAmount}}":         total,
        "{{emailAddress}}":        email,
        "{{aggregatedLineItems}}": line_items,
    }
    requests = [
        {"replaceAllText": {"containsText": {"text": k, "matchCase": True}, "replaceText": v}}
        for k, v in replacements.items()
    ]
    docs.documents().batchUpdate(documentId=doc_id, body={"requests": requests}).execute()
    return f"https://docs.google.com/document/d/{doc_id}/edit"


# ---------------------------------------------------------------------------
# ClickUp live-pull (optional — replaces CSV input)
# ---------------------------------------------------------------------------

def fetch_staff_from_clickup() -> list[dict]:
    """Pulls staff rows from ClickUp Staff Tracker list. Returns dicts mimicking input.csv schema."""
    import urllib.request, urllib.parse

    token   = os.environ["CLICKUP_API_TOKEN"]
    team_id = os.environ["CLICKUP_TEAM_ID"]
    list_id = os.environ["CLICKUP_STAFF_LIST"]
    headers = {"Authorization": token, "Content-Type": "application/json"}

    url = f"https://api.clickup.com/api/v2/list/{list_id}/task?limit=100"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read())

    rows = []
    for task in data.get("tasks", []):
        cf = {f["name"]: f.get("value") for f in task.get("custom_fields", [])}
        rows.append({
            "name":           task["name"],
            "email":          cf.get("Email address", ""),
            "pay_type":       cf.get("Pay type", "flat").lower(),
            "hourly_rate":    cf.get("Hourly rate", 0),
            "hours_this_period": 0,   # populated later via time entries
            "monthly_salary": cf.get("Monthly salary", 0),
            "projects":       cf.get("Projects JSON", "[]"),
        })
    return rows


def fetch_time_entries_clickup(assignee_id: str, team_id: str) -> float:
    """Returns total hours tracked in the last 30 days for a given user."""
    import urllib.request, time as _time

    token   = os.environ["CLICKUP_API_TOKEN"]
    headers = {"Authorization": token}
    now_ms  = int(_time.time() * 1000)
    month_ago_ms = now_ms - 30 * 24 * 60 * 60 * 1000

    url = (f"https://api.clickup.com/api/v2/team/{team_id}/time_entries"
           f"?assignee={assignee_id}&start_date={month_ago_ms}&end_date={now_ms}&limit=200")
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req) as resp:
        data = json.loads(resp.read())

    total_minutes = sum(int(e.get("duration", 0)) for e in data.get("data", [])) / 60000
    return total_minutes / 60  # convert to hours


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Contractor Payroll Automation")
    parser.add_argument("--input",  default="data/input.csv",  help="Input CSV path")
    parser.add_argument("--output", default="data/output.csv", help="Output CSV path")
    parser.add_argument("--invoices-dir", default="data/invoices", help="Dir to write .txt invoices")
    parser.add_argument("--live-clickup", action="store_true",
                        help="Pull staff + time data from ClickUp (requires env vars)")
    parser.add_argument("--create-gdocs", action="store_true",
                        help="Create real Google Docs invoices (requires GOOGLE_APPLICATION_CREDENTIALS etc.)")
    args = parser.parse_args()

    # -- Load staff rows
    if args.live_clickup:
        print("Pulling staff from ClickUp...")
        rows = fetch_staff_from_clickup()
        # fill in hours for hourly contractors
        for row in rows:
            if row["pay_type"] == "hourly":
                assignee_id = row.get("clickup_user_id", "")
                if assignee_id:
                    row["hours_this_period"] = fetch_time_entries_clickup(
                        assignee_id, os.environ["CLICKUP_TEAM_ID"]
                    )
    else:
        rows = read_rows(args.input)

    if not rows:
        print("No rows found in input. Exiting.")
        sys.exit(0)

    os.makedirs(args.invoices_dir, exist_ok=True)

    template_id = os.environ.get("GDOCS_TEMPLATE_ID", "")
    folder_id   = os.environ.get("GDOCS_OUTPUT_FOLDER_ID", "")

    output_rows = []
    for row in rows:
        pay_type = row.get("pay_type", "flat").strip().lower()
        calc = CALCULATORS.get(pay_type, calc_flat)
        result = calc(row)

        subtotal   = result["subtotal"]
        line_items = result["line_items"]
        total_fmt  = f"${subtotal:,.2f}"

        name  = row.get("name", "Unknown")
        email = row.get("email", "")

        # Write plaintext invoice
        invoice_path = os.path.join(args.invoices_dir, f"{name.replace(' ','_')}.txt")
        with open(invoice_path, "w", encoding="utf-8") as f:
            f.write(f"INVOICE\n")
            f.write(f"Date: {DATE_STR}\n")
            f.write(f"Contractor: {name}\n")
            f.write(f"Email: {email}\n\n")
            f.write("Line Items:\n")
            f.write(line_items + "\n\n")
            f.write(f"Total: {total_fmt}\n")
        print(f"  [invoice] {invoice_path}")

        gdoc_url = ""
        if args.create_gdocs and template_id:
            gdoc_url = create_google_doc(name, email, total_fmt, line_items, template_id, folder_id) or ""
            print(f"  [gdoc]    {gdoc_url}")

        output_rows.append({
            "name":        name,
            "email":       email,
            "pay_type":    pay_type,
            "total":       total_fmt,
            "line_items":  line_items.replace("\n", " | "),
            "invoice_txt": invoice_path,
            "gdoc_url":    gdoc_url,
        })

    write_rows(output_rows, args.output)
    print(f"\nDone. {len(output_rows)} invoices processed. Summary: {args.output}")


if __name__ == "__main__":
    main()
