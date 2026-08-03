#!/usr/bin/env python3
"""
convert_currency_wise.py
Make workflow: Convert Currency & Queue Up Wise Payment
Source nodes: pandadoc:getADocument -> airtable:searchRecords -> currency:convert
              -> wise:createQuote -> wise:createTransfer
Local CSV: input rows = payment records from Airtable (team member + invoice amount),
           output = Wise transfer IDs.
Usage:
  python scripts/convert_currency_wise.py \
    --input data/input.csv \
    --output data/output.csv \
    [--dry-run]
Env vars required:
  WISE_API_TOKEN
  WISE_PROFILE_ID    (your Wise profile ID)
  EXCHANGERATE_API_KEY   (optional; falls back to exchangerate.host free tier)
"""
import argparse, json, os, sys, time
import urllib.request
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows


def get_exchange_rate(from_currency: str, to_currency: str, amount: float) -> float:
    """Convert amount from_currency -> to_currency using exchangerate.host."""
    api_key = os.environ.get("EXCHANGERATE_API_KEY", "")
    base_url = "https://api.exchangerate.host/convert"
    url = f"{base_url}?from={from_currency}&to={to_currency}&amount={amount}"
    if api_key:
        url += f"&access_key={api_key}"
    with urllib.request.urlopen(url) as r:
        data = json.loads(r.read())
    return float(data.get("result", data.get("info", {}).get("quote", 1.0) * amount))


def wise_request(method: str, path: str, body: dict | None = None) -> dict:
    token = os.environ["WISE_API_TOKEN"]
    url = f"https://api.transferwise.com{path}"
    data = json.dumps(body).encode() if body else None
    req = urllib.request.Request(url, data=data, method=method,
                                  headers={"Authorization": f"Bearer {token}",
                                           "Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def create_quote(profile_id: str, source_currency: str, target_currency: str, target_amount: float) -> str:
    res = wise_request("POST", "/v3/profiles/{}/quotes".format(profile_id), {
        "sourceCurrency": source_currency,
        "targetCurrency": target_currency,
        "targetAmount": target_amount,
        "payOut": "BANK_TRANSFER",
    })
    return res["id"]


def create_transfer(quote_uuid: str, target_account_id: str, reference: str) -> dict:
    import uuid
    return wise_request("POST", "/v1/transfers", {
        "targetAccount": target_account_id,
        "quoteUuid": quote_uuid,
        "customerTransactionId": str(uuid.uuid4()),
        "details": {"reference": reference},
    })


def run(input_path: str, output_path: str, dry_run: bool):
    rows = read_rows(input_path)
    if not rows:
        print("No input rows. Add payment records to data/input.csv.")
        sys.exit(1)

    profile_id = os.environ.get("WISE_PROFILE_ID", "")
    output_rows = []

    for row in rows:
        name = row.get("name", "")
        email = row.get("email", "")
        raw_amount = row.get("invoice_amount_usd", "") or "0"
        invoice_amount = float(raw_amount)
        pay_currency = row.get("pay_currency", "USD")
        target_account_id = row.get("wise_account_id", "")
        reference = row.get("invoice_reference", f"Payment for {name}")

        print(f"Processing payment for {name}: ${invoice_amount} USD -> {pay_currency}")

        converted_amount = invoice_amount
        if pay_currency != "USD":
            converted_amount = get_exchange_rate("USD", pay_currency, invoice_amount)
            print(f"  Converted: {converted_amount:.2f} {pay_currency}")

        transfer_id = ""
        status = "dry_run"
        if not dry_run and profile_id and target_account_id:
            quote_id = create_quote(profile_id, "USD", pay_currency, converted_amount)
            transfer = create_transfer(quote_id, target_account_id, reference)
            transfer_id = str(transfer.get("id", ""))
            status = transfer.get("status", "created")
            time.sleep(1)

        output_rows.append({
            "name": name,
            "email": email,
            "invoice_amount_usd": invoice_amount,
            "pay_currency": pay_currency,
            "converted_amount": round(converted_amount, 2),
            "wise_transfer_id": transfer_id,
            "status": status,
        })

    write_rows(output_rows, output_path)
    print(f"Done. {len(output_rows)} payments queued.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", default="data/input.csv")
    p.add_argument("--output", default="data/output.csv")
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    run(args.input, args.output, args.dry_run)
