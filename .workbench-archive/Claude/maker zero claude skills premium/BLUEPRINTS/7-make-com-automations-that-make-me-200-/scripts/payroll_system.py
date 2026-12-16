#!/usr/bin/env python3
"""
payroll_system.py
Make workflow: "Payroll" System for Hourly Contractors
Source nodes: harvest:getUsers -> harvest:getTimeEntries -> aggregate hours
              -> pandadoc:createADocuments (contractor invoice)
Local CSV: input rows = contractor records (if not pulling live from Harvest),
           output = invoice statuses.
Usage:
  python scripts/payroll_system.py \
    --output data/output.csv \
    --pay-period biweekly|monthly \
    [--input data/input.csv]   # optional override; skips Harvest if provided
    [--dry-run]
Env vars required:
  HARVEST_ACCOUNT_ID
  HARVEST_ACCESS_TOKEN
  PANDADOC_API_KEY
  PANDADOC_TEMPLATE_ID       (contractor invoice template UUID)
  PANDADOC_FOLDER_UUID       (PandaDoc folder to store invoices)
"""
import argparse, json, os, sys, time
from datetime import date, timedelta
import urllib.request
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows


def harvest_get(path: str) -> dict | list:
    account_id = os.environ["HARVEST_ACCOUNT_ID"]
    token = os.environ["HARVEST_ACCESS_TOKEN"]
    req = urllib.request.Request(
        f"https://api.harvestapp.com/v2{path}",
        headers={"Authorization": f"Bearer {token}",
                 "Harvest-Account-Id": account_id,
                 "User-Agent": "PayrollScript/1.0"},
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def get_pay_period_dates(period: str) -> tuple[str, str]:
    today = date.today()
    if period == "biweekly":
        # last completed 2-week block ending last Sunday
        days_since_sunday = (today.weekday() + 1) % 7
        end = today - timedelta(days=days_since_sunday + 1)
        start = end - timedelta(days=13)
    else:  # monthly
        first_of_this_month = today.replace(day=1)
        end = first_of_this_month - timedelta(days=1)
        start = end.replace(day=1)
    return start.isoformat(), end.isoformat()


def get_harvest_contractors() -> list:
    data = harvest_get("/users?is_active=true")
    return data.get("users", [])


def get_time_entries(user_id: int, start: str, end: str) -> float:
    data = harvest_get(f"/time_entries?user_id={user_id}&from={start}&to={end}")
    entries = data.get("time_entries", [])
    return sum(e.get("hours", 0) for e in entries)


def create_pandadoc_invoice(contractor: dict, hours: float, rate_usd: float,
                             period_start: str, period_end: str) -> str:
    key = os.environ["PANDADOC_API_KEY"]
    template_id = os.environ["PANDADOC_TEMPLATE_ID"]
    folder_uuid = os.environ.get("PANDADOC_FOLDER_UUID", "")
    total = round(hours * rate_usd, 2)
    payload = json.dumps({
        "name": f"Invoice — {contractor['name']} — {period_start} to {period_end}",
        "template_uuid": template_id,
        "folder_uuid": folder_uuid,
        "recipients": [{"email": contractor["email"], "first_name": contractor["name"], "role": "Signer"}],
        "tokens": [
            {"name": "contractor_name", "value": contractor["name"]},
            {"name": "period_start", "value": period_start},
            {"name": "period_end", "value": period_end},
            {"name": "hours", "value": str(hours)},
            {"name": "rate_usd", "value": str(rate_usd)},
            {"name": "total_usd", "value": str(total)},
        ],
        "pricing_tables": [{
            "name": "Services",
            "data_merge": True,
            "sections": [{"default": True, "rows": [{
                "data": {"name": "Hourly Services", "price": rate_usd, "qty": hours},
                "options": {"optional": False, "optional_selected": True, "qty_editable": False},
            }]}],
        }],
        "send": True,
    }).encode()
    req = urllib.request.Request(
        "https://api.pandadoc.com/public/v1/documents",
        data=payload,
        headers={"Authorization": f"API-Key {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read()).get("id", "")


def run(input_path: str | None, output_path: str, pay_period: str, dry_run: bool):
    period_start, period_end = get_pay_period_dates(pay_period)
    print(f"Pay period: {period_start} to {period_end}")

    # Use CSV if provided, else pull from Harvest
    if input_path and os.path.exists(input_path):
        contractors = read_rows(input_path)
    else:
        raw = get_harvest_contractors()
        contractors = [{"name": u["first_name"] + " " + u["last_name"],
                        "email": u["email"],
                        "harvest_user_id": u["id"],
                        "rate_usd": 50} for u in raw]

    output_rows = []
    for c in contractors:
        name = c.get("name", "")
        email = c.get("email", "")
        harvest_id = int(c.get("harvest_user_id", 0) or 0)
        rate = float(c.get("rate_usd", 50) or 50)
        print(f"  {name}: fetching time entries...")

        hours = 0.0
        if harvest_id and not dry_run:
            hours = get_time_entries(harvest_id, period_start, period_end)
        elif c.get("hours", ""):
            hours = float(c["hours"])

        doc_id = ""
        if not dry_run and hours > 0:
            doc_id = create_pandadoc_invoice(
                {"name": name, "email": email}, hours, rate, period_start, period_end
            )
            time.sleep(1)

        output_rows.append({
            "name": name,
            "email": email,
            "period_start": period_start,
            "period_end": period_end,
            "hours": hours,
            "rate_usd": rate,
            "total_usd": round(hours * rate, 2),
            "pandadoc_id": doc_id,
            "status": "sent" if doc_id else ("dry_run" if dry_run else "skipped_zero_hours"),
        })

    write_rows(output_rows, output_path)
    print(f"Done. {len(output_rows)} invoices processed.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", default=None)
    p.add_argument("--output", default="data/output.csv")
    p.add_argument("--pay-period", default="biweekly", choices=["biweekly", "monthly"])
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    run(args.input, args.output, args.pay_period, args.dry_run)
