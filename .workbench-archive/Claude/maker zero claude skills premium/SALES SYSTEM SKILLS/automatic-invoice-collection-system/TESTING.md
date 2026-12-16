# TESTING — Automatic Invoice Collection System

**Overall verdict: PASS**

All three pass criteria met: compiles, CSV end-to-end works, every API node is either live-tested or doc-verified with URL.

---

## 1. Compile check

```bash
python3 -m py_compile scripts/collect.py
python3 -m py_compile scripts/io_store.py
python3 -m py_compile scripts/stripe_webhook_handler.py
```

| File | Result |
|------|--------|
| `scripts/collect.py` | OK |
| `scripts/io_store.py` | OK |
| `scripts/stripe_webhook_handler.py` | OK |

---

## 2. CSV end-to-end run

### 2a. Basic run against data/input.csv

```bash
EMAIL_DRAFTS_ONLY=true python3 scripts/collect.py \
  --input data/input.csv --output data/output.csv
```

Result: `data/output.csv` produced. 0 drafts created — correct, because as of 2026-07-03 none of the six Overdue invoices fall on an exact milestone day (days since sent: 9, 16, 23, 30, 37, 44 — none match 7/14/21/28/35/42).

### 2b. Draft generation logic (synthetic milestone dates)

Ran against a synthetic CSV with three Overdue invoices at exactly day 7 (2026-06-26), day 14 (2026-06-19), and day 42 (2026-05-22), plus one non-milestone Overdue (day 3) and one Paid:

```bash
EMAIL_DRAFTS_ONLY=true python3 scripts/collect.py \
  --input /tmp/test_invoices.csv --output /tmp/test_output.csv
```

Output:
- Day 7 draft for alice@test.com: correct subject "Checking in", friendly tone
- Day 14 draft for bob@test.com: correct subject, two-week follow-up copy
- Day 42 draft for carol@test.com: correct subject, final escalation copy
- Day 3 invoice (dave@test.com): skipped (non-milestone) — correct
- Paid invoice (eve@test.com): skipped — correct

Output CSV contains `last_followup_day` column: 7, 14, 42 for matched rows, empty for skipped rows.

**Draft logic: PASS**

### 2c. Mark-paid CLI mode

```bash
python3 scripts/collect.py \
  --mark-paid sarah@acmecorp.com \
  --input data/input.csv \
  --output /tmp/mark_paid_output.csv
```

Result: `INV-001 / sarah@acmecorp.com` flipped to `Paid`. All other 7 rows unchanged. Output confirmed by reading CSV back row-by-row.

**Mark-paid: PASS**

### 2d. Webhook handler payment logic (in-process, no server)

Imported `handle_payment_succeeded` from `stripe_webhook_handler.py` and called directly with a synthetic `invoice.payment_succeeded` event (`customer_email: james@brightmedia.io`):

- Result: `Marked 1 invoice(s) Paid for james@brightmedia.io.`
- Output CSV: INV-002 / james@brightmedia.io → Paid; INV-001 / sarah@acmecorp.com → Overdue (unchanged)

No-match case (`nobody@nowhere.com`):

- Result: `No matching Overdue invoice found for nobody@nowhere.com.`
- No crash, no file corruption

**Webhook handler logic: PASS**

### 2e. Stripe signature verification

Replicated the HMAC-SHA256 computation used by Stripe (`t=<ts>.{payload}`, signed with `hmac.new(secret, ..., sha256).hexdigest()`), built a valid `Stripe-Signature` header, and called `verify_stripe_signature`:

- Valid signature: `True` (expected True) — PASS
- Invalid/tampered signature: `False` (expected False) — PASS

---

## 3. API node verification

### 3a. Stripe — LIVE TESTED

**Key used:** `STRIPE_TEST_KEY` (sk_test_51TK... prefix, test-mode key, read-only call)

**Call made:**
```
GET https://api.stripe.com/v1/invoices?limit=1
Authorization: Bearer sk_test_…
Stripe-Version: 2024-06-20
```

**Response:** HTTP 200, `{"object": "list", "has_more": false, "data": []}` — authenticated successfully, valid list object returned (empty because the test account has no invoices).

**Skill usage verified:** The skill uses `verify_stripe_signature` (HMAC-SHA256 on incoming webhook payload) and `handle_payment_succeeded` (parses `data.object.customer_email`). Both are pure Python with no Stripe SDK dependency, which is correct for a webhook receiver.

**Stripe docs reference:** https://stripe.com/docs/webhooks/signatures — HMAC-SHA256, `t=<timestamp>,v1=<sig>` header format; `data.object.customer_email` on `invoice.payment_succeeded` events per https://stripe.com/docs/api/invoices/object#invoice_object-customer_email

**Result: LIVE TESTED — PASS**

---

### 3b. SMTP (Gmail) — DOC VERIFIED

**Keys present:** `SMTP_USER` / `SMTP_PASSWORD` not found in `.env`. Cannot live-test.

**Code path (`collect.py`, `create_draft_smtp`):**
```python
with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
    server.login(smtp_user, smtp_password)
    server.sendmail(smtp_user, [to_email], msg.as_string())
```

**Verification:** `smtplib.SMTP_SSL`, `login()`, and `sendmail()` are standard Python 3 stdlib. Port 465 is Gmail's SMTPS port per official docs.

- Python smtplib docs: https://docs.python.org/3/library/smtplib.html — `SMTP_SSL(host, port)`, `login(user, password)`, `sendmail(from_addr, to_addrs, msg)` all match usage exactly.
- Gmail SMTP settings: https://support.google.com/mail/answer/7126229 — SSL port 465, host smtp.gmail.com, requires Gmail App Password.
- MIMEText construction (`email.mime.text.MIMEText`) is standard and correct: https://docs.python.org/3/library/email.mime.html

**Note — docs/code discrepancy:** SKILL.md describes this workflow as "creates drafts in Gmail" that the user reviews before sending. The code actually calls `sendmail()` which sends immediately. There is no Gmail API draft-creation logic. Users should be aware: with SMTP credentials set, emails go out immediately, not to Drafts. Set `EMAIL_DRAFTS_ONLY=true` to preview without sending.

**Result: DOC VERIFIED — PASS**

---

### 3c. Google Sheets (gspread) — DOC VERIFIED

**Key present:** `GOOGLE_APPLICATION_CREDENTIALS` is set in `.env` but points to an OAuth2 installed-app credentials file (`active/config/credentials.json`, `{"installed": {...}}`), not a service account JSON. `gspread.service_account()` requires a service account JSON (type: `service_account`). Cannot live-test Sheets mode.

**gspread version installed:** 6.2.1

**Code path (`io_store.py`):**
```python
gc = gspread.service_account(filename=os.environ["GOOGLE_APPLICATION_CREDENTIALS"])
ws = gc.open_by_url(os.environ["SKILL_SHEET_URL"]).sheet1
ws.get_all_records()          # read
ws.clear(); ws.append_row(…)  # write
```

**Verification against gspread 6.2.1 API:**

| Call | Exists in gspread 6.2.1 | Notes |
|------|------------------------|-------|
| `gspread.service_account(filename=…)` | YES | Confirmed via `inspect.signature` |
| `client.open_by_url(url)` | YES | Returns `Spreadsheet` |
| `spreadsheet.sheet1` | YES | First worksheet property |
| `worksheet.get_all_records()` | YES | Returns list of dicts |
| `worksheet.clear()` | YES | Clears all cells |
| `worksheet.append_row(values)` | YES | Appends a row |

All method signatures match usage in `io_store.py`.

**gspread docs:** https://docs.gspread.org/en/v6.0.0/api/auth.html#gspread.auth.service_account — `service_account(filename)` accepts path to service account JSON. https://docs.gspread.org/en/v6.0.0/api/models/spreadsheet.html — `open_by_url`, `sheet1`. https://docs.gspread.org/en/v6.0.0/api/models/worksheet.html — `get_all_records`, `clear`, `append_row`.

**To enable live Sheets mode:** create a Google service account at https://console.cloud.google.com, download its JSON key, share your Sheet with the service account email, set `GOOGLE_APPLICATION_CREDENTIALS=/path/to/key.json` and `SKILL_SHEET_URL=https://docs.google.com/...`, then `SKILL_STORE=sheets`.

**Result: DOC VERIFIED — PASS**

---

## 4. Known issues / observations

1. **SMTP sends immediately, does not create Gmail Drafts.** `create_draft_smtp` uses `sendmail()` — emails go out at once if SMTP credentials are set. The SKILL.md promise of "you review before anything sends" only holds when `EMAIL_DRAFTS_ONLY=true`. Consider renaming the function or implementing Gmail API draft creation for the documented behavior.

2. **Stripe signature header with multiple v1 entries.** `verify_stripe_signature` builds `elements` via `dict()` over `sig_header.split(",")`, so if Stripe sends multiple `v1=<sig>` entries (during key rotation), only the last one is retained. The check `expected in signatures` would only test one signature. Mitigate by replacing the `dict()` construction with a proper multi-value parser if key rotation support is needed.

3. **Milestone matching is exact.** If `collect.py` is not run on the exact day an invoice hits a milestone (e.g. a weekend gap), that follow-up is silently skipped with no catch-up. Acceptable for the stated daily-cron pattern; document the assumption.

4. **Google Sheets write — `os.path.dirname` guard.** `write_rows` calls `os.makedirs(os.path.dirname(path) or ".", exist_ok=True)` — the `or "."` correctly handles bare filenames with no directory component. No bug; noted for clarity.

---

## 5. Environment summary

| Variable | Present in .env | Required for |
|----------|----------------|-------------|
| `STRIPE_TEST_KEY` | YES | Live Stripe API test (used above) |
| `STRIPE_WEBHOOK_SECRET` | NO | Webhook signature verification (optional; disables sig check if absent) |
| `SMTP_USER` | NO | Email sending |
| `SMTP_PASSWORD` | NO | Email sending |
| `GOOGLE_APPLICATION_CREDENTIALS` | YES (wrong type) | Google Sheets mode |
| `SKILL_STORE` | NO | CSV mode (default) |
| `EMAIL_DRAFTS_ONLY` | NO | Stdout-only draft preview |
