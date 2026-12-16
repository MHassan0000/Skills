# TESTING.md — My 7-Figure Hiring System

**Test date:** 2026-07-03  
**Tester:** Claude Code (automated)  
**Verdict: PASS** — compiles, CSV path runs, all API nodes doc-verified. Previous Bearer-prefix bug is fixed.

---

## 1. py_compile

All three scripts compile without errors.

| Script | Result |
|---|---|
| `scripts/io_store.py` | PASS |
| `scripts/ingest_application.py` | PASS |
| `scripts/send_interview_email.py` | PASS |

---

## 2. CSV end-to-end run (SKILL_STORE unset)

`data/input.csv` (3 fake candidates) was read, logic exercised, and `data/output.csv` produced with correct columns.

Checks:

| Check | Result |
|---|---|
| `read_rows` returns 3 rows from `data/input.csv` | PASS |
| `token`, `first_name` fields present | PASS |
| First row values correct (`abc123xyz`, `Sarah`) | PASS |
| Missing file returns `[]` without error | PASS |
| `write_rows` creates `data/output.csv` | PASS |
| Header order: `token, submitted_at, first_name, last_name, email, loom_url, sold_5k, clickup_task_id, status, stage1_sent, stage2_sent` | PASS |
| Merge/append: 4 rows after adding new row | PASS |
| Email value preserved across write→read round-trip | PASS |
| `extract_answer`: text/email/url/boolean/choice types all return correct values | PASS |
| `extract_answer`: missing field ID returns `""` | PASS |
| Token dedup: known tokens found; unknown not found | PASS |
| Batch skip: rows with `stage1_sent=1` or empty `clickup_task_id` skipped | PASS |
| `_template_stage_1`: first_name, booking_link, company_name present | PASS |
| `_template_stage_2`: correct values; distinct from stage 1 | PASS |

---

## 3. API node verification

No live API keys for Typeform/ClickUp/SMTP in `.env`. All nodes doc-verified.

### 3a. Typeform — GET responses

**Doc URL:** https://www.typeform.com/developers/responses/reference/retrieve-responses/

- Endpoint: `GET https://api.typeform.com/forms/{form_id}/responses?page_size=10&sort=submitted_at,desc` ✓
- Auth: `Authorization: Bearer {token}` (Typeform PATs use Bearer) ✓
- `page_size` max 1000, default 25; script uses 10 ✓
- `sort` format `{fieldID},{asc|desc}`; script uses `submitted_at,desc` ✓
- Response: `{ items: [ { token, submitted_at, answers: [...] } ] }` ✓
- `extract_answer` handles all Typeform answer type keys: `text/email/url/boolean/number/long_text/short_text/phone_number/choice` ✓

**Verdict:** 1:1 match.

---

### 3b. ClickUp — POST create task

**Doc URL:** https://developer.clickup.com/reference/createtask  
**Auth doc:** https://developer.clickup.com/docs/authentication

- Endpoint: `POST https://api.clickup.com/api/v2/list/{list_id}/task` ✓
- Auth: `Authorization: {personal_token}` — **no Bearer prefix** (docs: "Add the token to the header: `Authorization: {personal_token}`") ✓
- `name` (string, required) ✓
- `assignees` (array of int) ✓
- `notify_all` (boolean) ✓
- `custom_fields`: array of `{id, value}` ✓
- Response: `{ id: string, ... }` — script uses `result.get("id", "")` ✓

**Previously reported bug (Bearer prefix):** Fixed. `_post` in `ingest_application.py` now sends `"Authorization": token` (no Bearer prefix), matching the ClickUp personal-token spec. The `_get` helper still uses `Bearer` for Typeform only — correct, since Typeform PATs do use Bearer.

**Verdict:** 1:1 match. Bug fixed.

---

### 3c. ClickUp — GET task

**Doc URL:** https://developer.clickup.com/reference/gettask

- Endpoint: `GET https://api.clickup.com/api/v2/task/{task_id}` ✓
- Auth: `Authorization: {personal_token}` (no Bearer) ✓
- Response includes `custom_fields: [{id, name, type, value, ...}]` ✓
- `extract_cf` matches on `cf.get("name").lower()` against `custom_fields[n].name` ✓

**Verdict:** 1:1 match.

---

### 3d. ClickUp — POST create task comment

**Doc URL:** https://developer.clickup.com/reference/createtaskcomment

- Endpoint: `POST https://api.clickup.com/api/v2/task/{task_id}/comment` ✓
- `comment_text` (string, required) ✓
- `notify_all` (boolean, required) ✓
- Auth: `Authorization: {personal_token}` (no Bearer) ✓

**Verdict:** 1:1 match.

---

### 3e. SMTP — send email

SMTP is Python stdlib (`smtplib`). Standard STARTTLS submission pattern:

```python
with smtplib.SMTP(smtp_host, smtp_port) as server:
    server.ehlo()
    server.starttls()
    server.login(smtp_user, smtp_pass)
    server.sendmail(from_addr, [to_addr], msg.as_string())
```

Canonical pattern per [Python docs](https://docs.python.org/3/library/smtplib.html) and RFC 3207. Port 587 with STARTTLS is correct for Gmail App Passwords. Message uses `MIMEMultipart("alternative")` with `MIMEText(html_body, "html")` — correct for HTML email.

**Verdict:** Standard and correct.

---

## 4. Summary

| Check | Result |
|---|---|
| `py_compile` all scripts | PASS |
| CSV end-to-end (`data/output.csv` produced) | PASS |
| Typeform GET responses — doc-verified | PASS |
| ClickUp POST create task — body shape | PASS |
| ClickUp POST create task — auth header (no Bearer) | PASS (bug fixed) |
| ClickUp GET task — doc-verified | PASS |
| ClickUp POST comment — doc-verified | PASS |
| SMTP send — stdlib verified | PASS |

**Overall verdict: PASS.**
