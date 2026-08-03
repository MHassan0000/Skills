#!/usr/bin/env python3
"""
waitlist_management.py
Make workflow: Autonomous Waitlist Management
Source nodes: http:ActionSendData (fetch waitlist) -> regexp:Parser
              -> google-sheets:filterRows (check existing) -> stripe:retrieveCustomer
              -> stripe:createInvoiceItem -> stripe:createInvoice
              -> stripe:finalizeInvoice -> stripe:confirmPaymentIntent
Local CSV: input rows = waitlist entries (name, email, stripe_customer_id, amount_cents),
           output = invoice + payment status per entry.
Usage:
  python scripts/waitlist_management.py \
    --input data/input.csv \
    --output data/output.csv \
    [--processed data/processed.csv]  # track already-billed entries
    [--dry-run]
Env vars required:
  STRIPE_SECRET_KEY
  PRODUCT_DESCRIPTION          (e.g. "Maker School — Lifetime Access")
  PRODUCT_AMOUNT_CENTS         (e.g. 49700)
  PRODUCT_CURRENCY             (default: usd)
"""
import argparse, json, os, sys, time
import urllib.request
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows


def stripe_request(method: str, path: str, data: dict | None = None) -> dict:
    key = os.environ["STRIPE_SECRET_KEY"]
    url = f"https://api.stripe.com/v1{path}"
    body = None
    if data:
        body = "&".join(f"{k}={urllib.parse.quote(str(v))}" for k, v in data.items()).encode()
    import urllib.parse
    req = urllib.request.Request(url, data=body, method=method,
                                  headers={"Authorization": f"Bearer {key}",
                                           "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def charge_customer(customer_id: str, amount_cents: int, currency: str, description: str) -> dict:
    """Create invoice item + invoice + finalize + confirm payment."""
    # 1. invoice item
    item = stripe_request("POST", "/invoiceitems", {
        "customer": customer_id,
        "amount": amount_cents,
        "currency": currency,
        "description": description,
    })
    time.sleep(1)
    # 2. invoice
    invoice = stripe_request("POST", "/invoices", {
        "customer": customer_id,
        "auto_advance": "false",
        "collection_method": "charge_automatically",
    })
    inv_id = invoice["id"]
    time.sleep(1)
    # 3. finalize
    stripe_request("POST", f"/invoices/{inv_id}/finalize", {})
    time.sleep(1)
    # 4. pay (confirm payment intent)
    payment_intent_id = invoice.get("payment_intent", "")
    if payment_intent_id:
        result = stripe_request("POST", f"/payment_intents/{payment_intent_id}/confirm", {})
        return {"invoice_id": inv_id, "payment_intent_id": payment_intent_id,
                "status": result.get("status", "unknown")}
    return {"invoice_id": inv_id, "status": "finalized_no_pi"}


def run(input_path: str, output_path: str, processed_path: str | None, dry_run: bool):
    rows = read_rows(input_path)
    if not rows:
        print("No input rows. Add waitlist entries to data/input.csv.")
        sys.exit(1)

    # Load already-processed set to avoid double-charging
    processed_emails: set[str] = set()
    if processed_path and os.path.exists(processed_path):
        for r in read_rows(processed_path):
            processed_emails.add(r.get("email", ""))

    amount_cents = int(os.environ.get("PRODUCT_AMOUNT_CENTS", 49700))
    currency = os.environ.get("PRODUCT_CURRENCY", "usd")
    description = os.environ.get("PRODUCT_DESCRIPTION", "Product Access")

    output_rows = []
    for row in rows:
        email = row.get("email", "")
        customer_id = row.get("stripe_customer_id", "")
        name = row.get("name", email)

        if email in processed_emails:
            print(f"  Skipping {email} (already processed)")
            output_rows.append({**row, "status": "already_processed"})
            continue

        print(f"  Charging {name} ({email})")
        status = "dry_run"
        invoice_id = ""
        if not dry_run and customer_id:
            result = charge_customer(customer_id, amount_cents, currency, description)
            invoice_id = result.get("invoice_id", "")
            status = result.get("status", "unknown")
            time.sleep(1)

        output_rows.append({
            "name": name,
            "email": email,
            "stripe_customer_id": customer_id,
            "amount_cents": amount_cents,
            "invoice_id": invoice_id,
            "status": status,
        })

    write_rows(output_rows, output_path)
    print(f"Done. {len(output_rows)} entries processed.")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--input", default="data/input.csv")
    p.add_argument("--output", default="data/output.csv")
    p.add_argument("--processed", default=None)
    p.add_argument("--dry-run", action="store_true")
    args = p.parse_args()
    run(args.input, args.output, args.processed, args.dry_run)
