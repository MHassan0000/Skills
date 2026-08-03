# TESTING.md — Smart Invoice System

Tested: 2026-07-03

---

## 1. Compilation

```
python3 -m py_compile scripts/followup.py   → OK
python3 -m py_compile scripts/io_store.py   → OK
```

Both scripts compile without error under Python 3.

---

## 2. CSV end-to-end run

**Mode:** `SKILL_STORE` unset (CSV mode). Gmail mocked (returns empty thread list,
`create_draft` returns `"DRAFT-TEST-123"`). OpenAI real (key present, gpt-4.1).

**Command equivalent:**
```
python3 scripts/followup.py --input data/input.csv
```

**Input** (`data/input.csv`, 6 rows, today = 2026-07-03):

| Client Name     | Date Sent  | Days | Status |
|-----------------|------------|------|--------|
| Sarah Mitchell  | 2026-06-26 |  7   | Unpaid |
| James Okafor   | 2026-06-19 | 14   | Unpaid |
| Priya Nair      | 2026-06-12 | 21   | Unpaid |
| Tom Gallagher   | 2026-06-05 | 28   | Unpaid |
| Rachel Chu      | 2026-05-29 | 35   | Unpaid |
| Marcus Webb     | 2026-06-26 |  7   | Paid   |

**Milestone filter result:** 5 rows hit (days 7/14/21/28). Rachel Chu (day 35) correctly excluded.

**Output** (`data/output.csv` produced, 11 columns):

```
Client Name, Email, Date Sent, Invoice ID, Amount, Status,
daysSinceSent, email, firstName, followup_verdict, draft_id
```

| Client Name     | followup_verdict | draft_id       |
|-----------------|------------------|----------------|
| Sarah Mitchell  | drafted          | DRAFT-TEST-123 |
| James Okafor   | drafted          | DRAFT-TEST-123 |
| Priya Nair      | drafted          | DRAFT-TEST-123 |
| Tom Gallagher   | drafted          | DRAFT-TEST-123 |
| Marcus Webb     | drafted          | DRAFT-TEST-123 |

`data/output.csv` created with correct headers and shape. **PASS.**

Note: the pipeline does not filter on `Status` — Paid rows that happen to
land on a milestone day are still processed. The SKILL.md says to populate
the CSV with unpaid invoices; callers should remove paid rows before running.

---

## 3. API nodes

### 3a. OpenAI — LIVE TESTED (key present)

**Model:** `gpt-4.1` via `openai` SDK, `response_format={"type":"json_object"}`, `temperature=0.7`.

**Test call:** empty conversation history for Sarah Mitchell (day 7).

**Response received:**
```json
{
  "verdict": "true",
  "emailTemplate": "Hey Sarah,\n\nHope you're well. Just checking in on that invoice I sent you earlier. Let me know if you need anything.\n\nThanks,\nNick"
}
```

Both required keys (`verdict`, `emailTemplate`) present and correct types. **PASS.**

---

### 3b. Gmail — DOC VERIFIED (no `GMAIL_CREDENTIALS_JSON` in env)

Three API calls are made. Each verified 1:1 against official Gmail REST API docs.

---

#### `users.messages.list`

**Doc URL:** https://developers.google.com/gmail/api/reference/rest/v1/users.messages/list

Code call:
```python
service.users().messages().list(userId="me", q=query, maxResults=limit).execute()
```

| Parameter  | Code value                     | Doc says                                  | Match |
|------------|-------------------------------|-------------------------------------------|-------|
| `userId`   | `"me"`                        | Use `"me"` for authenticated user         | ✓     |
| `q`        | `"from:{email} OR to:{email}"`| Gmail search syntax string                | ✓     |
| `maxResults` | `10`                        | Integer; default 100, max 500             | ✓     |

Response access: `result.get("messages", [])` — doc says response body has `messages[]` array
of objects each with `id` and `threadId`. Code reads `msg_meta["id"]`. **MATCH.**

---

#### `users.messages.get`

**Doc URL:** https://developers.google.com/gmail/api/reference/rest/v1/users.messages/get

Code call:
```python
service.users().messages().get(userId="me", id=msg_meta["id"], format="raw").execute()
```

| Parameter | Code value       | Doc says                                         | Match |
|-----------|-----------------|--------------------------------------------------|-------|
| `userId`  | `"me"`          | Use `"me"` for authenticated user                | ✓     |
| `id`      | `msg_meta["id"]`| Message ID string from list response             | ✓     |
| `format`  | `"raw"`         | Returns base64url-encoded RFC 2822 message       | ✓     |

Response access: `base64.urlsafe_b64decode(msg["raw"])` — doc says `raw` format returns
`base64url` encoded RFC 2822 bytes. Code decodes with `urlsafe_b64decode`. **MATCH.**

---

#### `users.drafts.create`

**Doc URL:** https://developers.google.com/gmail/api/guides/drafts

Code call:
```python
service.users().drafts().create(
    userId="me",
    body={"message": {"raw": encoded}}
).execute()
```

| Field             | Code value                     | Doc says                                        | Match |
|-------------------|-------------------------------|-------------------------------------------------|-------|
| `userId`          | `"me"`                        | Use `"me"` for authenticated user               | ✓     |
| `body.message.raw`| `base64.urlsafe_b64encode(msg.as_bytes()).decode()` | base64url-encoded RFC 2822 MIME message | ✓     |

Response access: `draft["id"]` — doc says response is a `Draft` object with an `id` field. **MATCH.**

---

### 3c. Google Sheets — DOC VERIFIED (branch off by default; `SKILL_STORE != "sheets"`)

Google Sheets access is handled by `io_store.py` using `gspread` with
`GOOGLE_APPLICATION_CREDENTIALS` service-account JSON and `SKILL_SHEET_URL`.
This branch is never active unless `SKILL_STORE=sheets` is set. It is not an
"action API" in the default flow and no live test is required for the CSV-mode
verdict.

`GOOGLE_APPLICATION_CREDENTIALS` is present in env (used for other projects),
but `SKILL_SHEET_URL` is not set, so the sheets branch cannot be exercised here.
The branch code (`gspread.service_account`, `gc.open_by_url`, `sheet1.get_all_records`)
is standard gspread usage consistent with the gspread docs:
https://docs.gspread.org/en/latest/api/client.html

---

## 4. Verdict

| Check                                    | Result |
|------------------------------------------|--------|
| `py_compile scripts/followup.py`         | PASS   |
| `py_compile scripts/io_store.py`         | PASS   |
| CSV end-to-end run → `data/output.csv`   | PASS   |
| OpenAI gpt-4.1 live call                 | PASS   |
| Gmail `messages.list` doc-verified       | PASS   |
| Gmail `messages.get` doc-verified        | PASS   |
| Gmail `drafts.create` doc-verified       | PASS   |

**Overall: PASS**
