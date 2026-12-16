"""
send_invoices.py — Scenario A
Reads input CSV, finds rows with status == "send_invoice", creates Stripe
customer + invoice item + invoice + finalizes, writes results to output CSV.

Usage:
    python3 scripts/send_invoices.py --input data/input.csv --output data/output.csv
    python3 scripts/send_invoices.py --input data/input.csv --dry-run
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from io_store import read_rows, write_rows

def get_stripe():
    import stripe
    key = os.environ.get("STRIPE_API_KEY")
    if not key:
        raise EnvironmentError("STRIPE_API_KEY not set")
    stripe.api_key = key
    return stripe

def create_and_send_invoice(stripe, row, dry_run=False):
    name = row["client_name"]
    email = row["client_email"]
    package = row["package_name"]
    amount_cents = int(float(row["amount_usd"]) * 100)

    if dry_run:
        print(f"[DRY RUN] Would create Stripe customer: {name} <{email}>")
        print(f"[DRY RUN] Would add invoice item: {package} @ ${row['amount_usd']}")
        print(f"[DRY RUN] Would create + finalize invoice for customer")
        return {**row, "stripe_customer_id": "cus_DRY", "stripe_invoice_id": "in_DRY", "invoice_url": "https://example.com/dry"}

    # Node 7: create Stripe customer
    customer = stripe.Customer.create(name=name, email=email)

    # Node 12: create invoice item (amount in cents)
    stripe.InvoiceItem.create(
        customer=customer.id,
        amount=amount_cents,
        currency="usd",
        description=package,
    )

    # Node 13: create invoice (send_invoice = email the PDF)
    invoice = stripe.Invoice.create(
        customer=customer.id,
        collection_method="send_invoice",
        days_until_due=30,
        auto_advance=True,
        pending_invoice_items_behavior="include",
    )

    # Node 15: finalize (locks the invoice and sends the email)
    invoice = stripe.Invoice.finalize_invoice(invoice.id)

    print(f"Sent invoice {invoice.id} to {email} — {invoice.hosted_invoice_url}")
    return {
        **row,
        "stripe_customer_id": customer.id,
        "stripe_invoice_id": invoice.id,
        "invoice_url": invoice.hosted_invoice_url or "",
        "invoice_status": invoice.status,
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", default="data/input.csv")
    parser.add_argument("--output", default="data/output.csv")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    rows = read_rows(args.input)
    if not rows:
        print("No rows found in input.")
        return

    stripe = None if args.dry_run else get_stripe()

    results = []
    for row in rows:
        if row.get("status", "").strip().lower() == "send_invoice":
            result = create_and_send_invoice(stripe, row, dry_run=args.dry_run)
            results.append(result)
        else:
            print(f"Skipping {row.get('client_email')} (status: {row.get('status')})")

    if results:
        write_rows(results, args.output)
        print(f"\nDone. {len(results)} invoice(s) processed -> {args.output}")
    else:
        print("No rows with status=send_invoice found.")

if __name__ == "__main__":
    main()
