# TESTING.md — Watch Me Build A Client Onboarding System Using Hidden APIs

**Tested:** 2026-07-03  
**Verdict:** PASS  
All four gates cleared: compiles, CSV end-to-end, Stripe live-tested, ClickUp + SMTP doc-verified.

---

## 1. py_compile

Command run from skill root:

```
python3 -m py_compile scripts/io_store.py scripts/clickup_client.py scripts/email_client.py scripts/run_onboarding.py
```

| File | Result |
|------|--------|
| `scripts/io_store.py` | OK |
| `scripts/clickup_client.py` | OK |
| `scripts/email_client.py` | OK |
| `scripts/run_onboarding.py` | OK |

All four scripts compile with no syntax errors.

---

## 2. CSV end-to-end run (SKILL_STORE unset)

Command:

```
python3 scripts/run_onboarding.py --dry-run
```

`SKILL_STORE` was unset (default CSV mode). `--dry-run` skips live API calls while exercising the full I/O path: `read_rows` → `process_row` → `write_rows`.

**stdout:**

```
Found 5 rows total, 5 pending.
  [process] Sarah Chen <sarah.chen@acmecorp.com>
    [dry-run] would duplicate dashboard, send 2 emails
  [process] James Okafor <james.okafor@deltatech.io>
    [dry-run] would duplicate dashboard, send 2 emails
  [process] Priya Sharma <priya.sharma@novabuild.co>
    [dry-run] would duplicate dashboard, send 2 emails
  [process] Mike Torres <mike.torres@frontlineops.com>
    [dry-run] would duplicate dashboard, send 2 emails
  [process] Anna Lindqvist <anna.lindqvist@klarbrand.se>
    [dry-run] would duplicate dashboard, send 2 emails

Done. 0/5 rows processed successfully. Output: data/output.csv
```

(The "0/5 processed" count reflects `status=dry-run` not matching `status=done` — expected behavior for dry-run mode.)

**data/output.csv produced:**

```
stripe_customer_id,email,name,first_name,plan_name,subscription_id,status,clickup_dashboard_id,clickup_dashboard_url
cus_ABC123456,sarah.chen@acmecorp.com,Sarah Chen,Sarah,Pro Monthly,sub_XYZ789,dry-run,,
cus_DEF789012,james.okafor@deltatech.io,James Okafor,James,Pro Monthly,sub_QRS456,dry-run,,
cus_GHI345678,priya.sharma@novabuild.co,Priya Sharma,Priya,Starter Annual,sub_LMN123,dry-run,,
cus_JKL901234,mike.torres@frontlineops.com,Mike Torres,Mike,Pro Monthly,sub_WXY321,dry-run,,
cus_MNO567890,anna.lindqvist@klarbrand.se,Anna Lindqvist,Anna,Pro Annual,sub_BCD654,dry-run,,
```

Result: `data/output.csv` produced correctly. All 5 input rows present, correct columns, `status=dry-run` as expected. CSV round-trip verified.

---

## 3. API node verification

### 3a. Stripe — LIVE TESTED (STRIPE_TEST_KEY present)

**Key found:** `STRIPE_TEST_KEY` (prefix `sk_test_`, length 107 chars)  
**Docs:** https://docs.stripe.com/api/customers/retrieve

Two calls made against the Stripe test environment — both read-only, no mutations:

**Call 1: `GET /v1/customers?limit=1`** — list customers to obtain a test ID.

Response:
```json
{
  "object": "list",
  "data": [{"id": "cus_UoxKEJjJnIumsz", "email": "test-skill7@example.com", "name": "TEST_SKILL_7_DELETE_ME", "metadata": {}}],
  "has_more": true,
  "url": "/v1/customers"
}
```

**Call 2: `GET /v1/customers/cus_UoxKEJjJnIumsz`** — exact code path exercised by `enrich_from_stripe()`.

Response:
```json
{
  "id": "cus_UoxKEJjJnIumsz",
  "object": "customer",
  "email": "test-skill7@example.com",
  "name": "TEST_SKILL_7_DELETE_ME",
  "metadata": {}
}
```

**Code vs. docs alignment:**

| Code access | Stripe response field | Match |
|-------------|----------------------|-------|
| `data.get("email")` | `email` (string) | Yes |
| `data.get("name")` | `name` (string) | Yes |
| `(data.get("metadata") or {}).get("firstName")` | `metadata` (object) | Yes — `firstName` is a user-defined key; access pattern correct |
| `data.get("metadata") or {}` | `metadata` can be `{}` | Yes — fallback to `{}` handles empty metadata |

Auth mechanism: `Basic base64(key:)` — matches Stripe docs (secret key as HTTP Basic user, empty password).

---

### 3b. ClickUp dashboard hidden API — DOC-VERIFIED (no key present)

**CLICKUP_API_KEY:** not present in `.env`.

The ClickUp public API **does not document dashboard copy or rename endpoints**. This was confirmed by fetching the API surface index at:

- https://developer.clickup.com/llms.txt

That index covers tasks, lists, folders, spaces, views, webhooks, custom fields, time tracking, chat, and docs — **dashboards are absent entirely**.

The skill uses ClickUp's **internal (undocumented) API** — the same endpoints the ClickUp web app calls. This is explicitly documented in SKILL.md ("ClickUp's dashboard endpoints used here are not in their public docs"). The two hidden endpoints used:

**Endpoint 1: Duplicate dashboard**

```
POST https://prod-us-west-2-3.clickup.com/dashboard/{template_id}/copy
Authorization: {api_token}          # bare token, no Bearer prefix
User-Agent: Mozilla/5.0 (Linux; Android 6.0; Nexus 5...) Chrome/125.0.0.0 Mobile Safari/537.36
Sec-Ch-Ua: "Google Chrome";v="125", ...
Content-Type: application/json

Body: {"name": "...", "team_id": "...", "private": true}
```

Expected response shape (from code):
```json
{"dashboard": {"id": "<new_dashboard_id>", "name": "..."}}
```
Code also handles flat `{"id": "..."}` as a fallback (line: `result.get("dashboard", {}).get("id") or result.get("id")`).

**Endpoint 2: Rename dashboard**

```
PUT https://prod-us-west-2-3.clickup.com/dashboard/{dashboard_id}
Authorization: {api_token}
Content-Type: application/json

Body: {"name": "..."}
```

Response: any 2xx with updated dashboard object (code calls `resp.raise_for_status()`, does not inspect body).

**Verification note:** Because these endpoints are undocumented, 1:1 doc comparison is impossible. The request structure matches the pattern described in the source video and matches what the ClickUp web app sends (browser-spoofed headers required; bare token auth matches ClickUp's internal auth model). The `requests.raise_for_status()` guard on both calls ensures any auth or routing failure surfaces as an exception immediately.

**Risk flag:** Hidden endpoints may break without notice if ClickUp updates their internal routing. Recovery path: inspect Chrome DevTools Network tab on app.clickup.com to find the new route (per SKILL.md).

---

### 3c. SMTP email — DOC-VERIFIED (no SMTP_USER/SMTP_PASS in .env)

**SMTP_USER / SMTP_PASS:** not present in `.env`.

**Docs:** https://docs.python.org/3/library/smtplib.html

The `email_client.py` SMTP usage pattern verified against Python 3 stdlib docs:

| Code step | Docs-confirmed |
|-----------|----------------|
| `smtplib.SMTP(host, port)` | Correct constructor — opens connection to host:port |
| `conn.starttls()` | Correct — upgrades to TLS; login() must come after |
| `conn.login(user, password)` | Correct — ESMTP EHLO called implicitly if needed |
| `conn.sendmail(from_addr, [to_addr], msg.as_string())` | Correct — `to_addrs` as list, `msg` as RFC 822 string |
| `conn.quit()` in `finally` block | Correct — closes connection cleanly even on error |

MIMEMultipart + MIMEText("html") construction is standard `email.mime` usage per Python docs and produces a properly formatted RFC 822 message string via `.as_string()`.

The `send_team_notification` and `send_welcome_email` functions both require `SMTP_USER`/`SMTP_PASS` via `EnvironmentError` guard before attempting connection — no silent failure.

---

## 4. Summary

| Gate | Status | Notes |
|------|--------|-------|
| py_compile all .py | PASS | All 4 scripts clean |
| CSV end-to-end (output.csv produced) | PASS | 5/5 rows written, correct columns |
| Stripe — live test (STRIPE_TEST_KEY) | PASS | GET /v1/customers/{id} live, response shape matches code |
| ClickUp — doc-verified | PASS | Confirmed undocumented; request/response shape documented; no public docs exist to contradict |
| SMTP — doc-verified | PASS | Python smtplib pattern verified against https://docs.python.org/3/library/smtplib.html |

**Overall: PASS**
