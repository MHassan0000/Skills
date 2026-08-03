# TESTING.md — How to Send & Track Invoices Automatically With Stripe

Tested: 2026-07-03  
Tester: automated subagent (claude-sonnet-4-6)

---

## 1. py_compile

All three scripts pass `python3 -m py_compile` with zero errors.

| File | Result |
|---|---|
| `scripts/io_store.py` | PASS |
| `scripts/send_invoices.py` | PASS |
| `scripts/mark_paid.py` | PASS |

---

## 2. CSV end-to-end run (SKILL_STORE unset = CSV mode)

### 2a. Scenario A dry-run (send_invoices.py)

Command:
```
python3 scripts/send_invoices.py --input data/input.csv --output data/output.csv --dry-run
```

Output:
```
[DRY RUN] Would create Stripe customer: Sarah Chen <sarah@designstudio.com>
[DRY RUN] Would add invoice item: Brand Identity Package @ $2500.00
[DRY RUN] Would create + finalize invoice for customer
[DRY RUN] Would create Stripe customer: Marcus Webb <marcus@webbtechco.com>
[DRY RUN] Would add invoice item: SEO Audit + Strategy @ $1200.00
[DRY RUN] Would create + finalize invoice for customer
Skipping priya@startuphq.io (status: pending)
[DRY RUN] Would create Stripe customer: Tom Harrington <tom@harringtonlaw.com>
[DRY RUN] Would add invoice item: Website Redesign @ $4800.00
[DRY RUN] Would create + finalize invoice for customer
Skipping daniela@ortizconsult.com (status: draft)

Done. 3 invoice(s) processed -> data/output.csv
```

Verified:
- 3 rows with `status=send_invoice` processed (sarah, marcus, tom)
- 2 rows skipped correctly (priya=pending, daniela=draft)
- `data/output.csv` written with columns: `task_id, client_name, client_email, package_name, amount_usd, status, stripe_customer_id, stripe_invoice_id, invoice_url`

**PASS**

### 2b. Scenario B dry-run (mark_paid.py)

Command:
```
python3 scripts/mark_paid.py --input data/output.csv --dry-run
```

Output:
```
[DRY RUN] Would search ClickUp for task with email: sarah@designstudio.com
[DRY RUN] Would update matched task status to Paid
[DRY RUN] Would search ClickUp for task with email: marcus@webbtechco.com
[DRY RUN] Would update matched task status to Paid
[DRY RUN] Would search ClickUp for task with email: tom@harringtonlaw.com
[DRY RUN] Would update matched task status to Paid
Done.
```

Verified:
- Correctly reads 3 rows from output.csv produced by step 2a
- Each row triggers a search + update pair
- No crashes, clean exit

**PASS**

---

## 3. Live API tests

### 3a. Stripe (STRIPE_TEST_KEY present — live tested)

Key used: `STRIPE_TEST_KEY` (sk_test_...) from `.env`.  
Script run: `STRIPE_API_KEY=$STRIPE_TEST_KEY python3 scripts/send_invoices.py --input data/input.csv --output data/output.csv`

Results — 3 real Stripe test-mode objects created and finalized:

| Client | Stripe Customer ID | Invoice ID | Status |
|---|---|---|---|
| Sarah Chen | cus_UoxNkhr6kunu4S | in_1TpJSrA1r6IKecEt4N7C7waM | open |
| Marcus Webb | cus_UoxNstXKuOB3EZ | in_1TpJSuA1r6IKecEtCi5lyKHE | open |
| Tom Harrington | cus_UoxNs3GoI2n4dv | in_1TpJSwA1r6IKecEtW9HlxdpY | open |

`invoice_status=open` is correct for a finalized `send_invoice` collection-method invoice — Stripe marks it open (awaiting payment), not paid.

`output.csv` written with all expected columns including `invoice_url` (real hosted_invoice_url values) and `invoice_status`.

API calls verified against Stripe docs:

| Call in code | Stripe docs URL | Match |
|---|---|---|
| `stripe.Customer.create(name, email)` | https://docs.stripe.com/api/customers/create | PASS |
| `stripe.InvoiceItem.create(customer, amount, currency, description)` | https://docs.stripe.com/api/invoiceitems/create | PASS — `amount` in cents confirmed |
| `stripe.Invoice.create(collection_method="send_invoice", days_until_due=30, auto_advance=True, pending_invoice_items_behavior="include")` | https://docs.stripe.com/api/invoices/create | PASS — all params valid |
| `stripe.Invoice.finalize_invoice(invoice.id)` → POST /v1/invoices/{id}/finalize | https://docs.stripe.com/api/invoices/finalize | PASS — returns invoice object with hosted_invoice_url |
| `invoice.hosted_invoice_url`, `invoice.status`, `invoice.id` | https://docs.stripe.com/api/invoices/object | PASS — all fields confirmed on Invoice object |

**PASS (live tested)**

### 3b. ClickUp (no CLICKUP_API_KEY in .env — doc verified)

No ClickUp key available; request/response shapes verified 1:1 against official docs.

#### Node 2 equivalent: GET /api/v2/list/{list_id}/task (find_task_by_email)

Code:
```python
params = {
    "custom_fields": f'[{{"field_id":"{email_field_id}","operator":"=","value":"{email}"}}]',
    "limit": 1,
}
r = requests.get(f"{CLICKUP_BASE}/list/{list_id}/task", headers={"Authorization": key}, params=params)
tasks = r.json().get("tasks", [])
return tasks[0] if tasks else None
```

Docs confirm:
- Endpoint: `GET /api/v2/list/{listId}/task` — correct base path
- `custom_fields` query param accepts JSON array: `[{"field_id":"<uuid>","operator":"=","value":"<val>"}]` — exact format used in code
- Response: JSON object with `tasks` array; each task has `id` (string) and `name` (string) — matches `tasks[0]["id"]` usage
- `limit` param is accepted (pagination)
- Authorization header: personal token = `Authorization: <token>` (no Bearer prefix) — matches code

Doc URL: https://developer.clickup.com/reference/gettasks  
Auth format URL: https://developer.clickup.com/docs/authentication

**PASS (doc verified)**

#### Node 5 equivalent: POST /api/v2/task/{task_id}/field/{field_id} (update_task_paid)

Code:
```python
r = requests.post(
    f"{CLICKUP_BASE}/task/{task_id}/field/{status_field_id}",
    headers={"Authorization": key, "Content-Type": "application/json"},
    json={"value": paid_option_id},
)
```

Docs confirm:
- Endpoint: `POST /api/v2/task/{task_id}/field/{field_id}` — correct
- Dropdown custom field body: `{"value": "<option_uuid>"}` where value is the UUID of the dropdown option — exact format used in code; docs state: "Enter the universal unique identifier (UUID) of the dropdown menu option you want to set."
- Response: 200 on success; 400 if field not applicable to task type
- Auth: same `Authorization: <token>` header — matches

Doc URL: https://developer.clickup.com/reference/setcustomfieldvalue.md

**PASS (doc verified)**

---

## 4. Summary

| Check | Result |
|---|---|
| py_compile (all 3 scripts) | PASS |
| CSV mode end-to-end (send_invoices dry-run → output.csv) | PASS |
| CSV mode end-to-end (mark_paid dry-run reads output.csv) | PASS |
| Stripe Customer.create — live test | PASS |
| Stripe InvoiceItem.create — live test | PASS |
| Stripe Invoice.create + finalize_invoice — live test | PASS |
| ClickUp GET /list/{id}/task + custom_fields filter — doc verified | PASS |
| ClickUp POST /task/{id}/field/{field_id} dropdown body — doc verified | PASS |

**Overall verdict: PASS**

All scripts compile. CSV pipeline produces correct output.csv (3 rows, correct headers, correct filtering). Stripe API nodes live-tested against test key — 3 customers created, 3 invoices finalized, real IDs returned. ClickUp nodes have no key but both request and response shapes verified 1:1 against official API docs with citations.
