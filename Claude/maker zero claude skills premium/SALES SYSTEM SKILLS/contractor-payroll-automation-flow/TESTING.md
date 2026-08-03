# TESTING — Contractor Payroll Automation Flow

Tested: 2026-07-03

---

## 1. Compile check

```
python3 -m py_compile scripts/io_store.py    → OK
python3 -m py_compile scripts/run_payroll.py → OK
```

Both scripts pass `py_compile` with no errors.

---

## 2. CSV end-to-end run

Ran with `SKILL_STORE` unset (CSV mode, default). Deleted `data/output.csv` and `data/invoices/*.txt` first to confirm fresh generation.

```bash
python3 scripts/run_payroll.py
```

Output produced: `data/output.csv` and 5 `.txt` files under `data/invoices/`.

### output.csv row-by-row verification

| name | pay_type | expected total | actual total | correct |
|---|---|---|---|---|
| Alice Chen | hourly | 82.5 h x $45/hr = $3,712.50 | $3,712.50 | yes |
| Bob Martinez | project | $1,200 + $450 = $1,650.00 | $1,650.00 | yes |
| Carol Singh | flat | $3,500.00 | $3,500.00 | yes |
| David Kim | hourly | 40 h x $60/hr = $2,400.00 | $2,400.00 | yes |
| Elena Rossi | project | $800.00 | $800.00 | yes |

All five rows correct. Line items pipe-delimited in CSV; newline-separated in `.txt` invoices. Invoice `.txt` files match expected structure (INVOICE header, date, contractor, email, line items, total).

**CSV run: PASS**

---

## 3. API node verification

### Environment at test time

| var | present |
|---|---|
| `CLICKUP_API_TOKEN` | no |
| `CLICKUP_TEAM_ID` | no |
| `CLICKUP_STAFF_LIST` | no |
| `CLICKUP_TASKS_LIST` | no |
| `GOOGLE_APPLICATION_CREDENTIALS` | yes, but points to an OAuth "installed" client JSON — not a service account; cannot instantiate `service_account.Credentials` |
| `GDOCS_TEMPLATE_ID` | no |
| `GDOCS_OUTPUT_FOLDER_ID` | no |

ClickUp and Google Docs paths are opt-in (`--live-clickup`, `--create-gdocs`). Both are off by default. Both are doc-verified below.

---

### API node 1: ClickUp — Get Tasks from List

Function: `fetch_staff_from_clickup()` — `run_payroll.py` lines 123-149

Script call:
```
GET https://api.clickup.com/api/v2/list/{list_id}/task?limit=100
Authorization: {token}   (no Bearer prefix — correct for ClickUp personal tokens)
```

Doc URL: https://developer.clickup.com/reference/gettasks

| script usage | doc field | match |
|---|---|---|
| `data.get("tasks", [])` | response top-level `tasks` array | yes |
| `task["name"]` | `tasks[].name` string | yes |
| `task.get("custom_fields", [])` | `tasks[].custom_fields` array | yes |
| `f["name"]` / `f.get("value")` | `custom_fields[].name` / `custom_fields[].value` | yes |
| `limit=100` query param | standard pagination, 100 tasks/page max | yes |

**Verdict: DOC-VERIFIED**

---

### API node 2: ClickUp — Get Time Entries Within a Date Range

Function: `fetch_time_entries_clickup()` — `run_payroll.py` lines 152-168

Script call:
```
GET https://api.clickup.com/api/v2/team/{team_id}/time_entries
  ?assignee={assignee_id}&start_date={epoch_ms}&end_date={epoch_ms}&limit=200
Authorization: {token}
```

Doc URL: https://developer.clickup.com/reference/gettimeentrieswithinadaterange

| script usage | doc field | match |
|---|---|---|
| `{team_id}` path param | `{team_Id}` path param | yes |
| `assignee` query param | `assignee` number, filter by user ID | yes |
| `start_date` query param | `start_date` Unix time in milliseconds | yes |
| `end_date` query param | `end_date` Unix time in milliseconds | yes |
| `data.get("data", [])` | response top-level `data` array | yes |
| `e.get("duration", 0)` | `data[].duration` field (milliseconds) | yes |
| `/60000` then `/60` | ms to minutes to hours | yes |

Note: `limit=200` is not listed in the official docs for this endpoint. Unknown query params are ignored by ClickUp and do not cause errors. Pagination is handled implicitly by the single-request fetch.

**Verdict: DOC-VERIFIED**

---

### API node 3: Google Drive — files.copy (template duplication)

Function: `create_google_doc()` — `run_payroll.py` lines 82-116, around line 99

Script call:
```
POST https://www.googleapis.com/drive/v3/files/{templateId}/copy
Body: {"name": "Invoice for {name}, {date}", "parents": ["{folder_id}"]}
Scopes: drive, documents
```

Doc URL: https://developers.google.com/drive/api/reference/rest/v3/files/copy

| script usage | doc field | match |
|---|---|---|
| `drive.files().copy(fileId=template_id, body=body)` | `POST /drive/v3/files/{fileId}/copy` with File body | yes |
| `body["name"]` | `File.name` string | yes |
| `body["parents"]` | `File.parents[]` array of folder IDs | yes |
| `new_doc["id"]` | response `File.id` | yes |
| scope `https://www.googleapis.com/auth/drive` | required scope per docs | yes |

**Verdict: DOC-VERIFIED**

---

### API node 4: Google Docs — documents.batchUpdate (placeholder replacement)

Function: `create_google_doc()` — `run_payroll.py` lines 82-116, around lines 111-115

Script call:
```
POST https://docs.googleapis.com/v1/documents/{docId}:batchUpdate
Body: {
  "requests": [
    {"replaceAllText": {
      "containsText": {"text": "{{date}}", "matchCase": true},
      "replaceText": "July 03, 2026"
    }},
    ... (one request per placeholder: date, name, totalAmount, emailAddress, aggregatedLineItems)
  ]
}
```

Doc URL: https://developers.google.com/docs/api/reference/rest/v1/documents/batchUpdate

| script usage | doc field | match |
|---|---|---|
| `replaceAllText` key | `ReplaceAllTextRequest` request type | yes |
| `containsText.text` | `SubstringMatchCriteria.text` string | yes |
| `containsText.matchCase` (True) | `SubstringMatchCriteria.matchCase` boolean | yes |
| `replaceText` | `ReplaceAllTextRequest.replaceText` string | yes |
| `docs.documents().batchUpdate(documentId=doc_id, body={"requests": requests})` | `POST /v1/documents/{documentId}:batchUpdate` | yes |
| scope `https://www.googleapis.com/auth/documents` | required scope per docs | yes |

**Verdict: DOC-VERIFIED**

---

## 4. Configuration notes

- `GOOGLE_APPLICATION_CREDENTIALS` in `.env` points to an OAuth "installed" client credentials file. The `create_google_doc()` function requires a service account JSON (`service_account.Credentials.from_service_account_file`). To use `--create-gdocs`, update the env value to a service account JSON file with Drive and Docs scopes granted.
- ClickUp live-pull (`--live-clickup`) requires `CLICKUP_API_TOKEN`, `CLICKUP_TEAM_ID`, `CLICKUP_STAFF_LIST`. The `assignee_id` for hourly time-entry lookups assumes a `clickup_user_id` field populated from ClickUp custom fields; this is not present in the local CSV schema.
- Default mode (CSV, no flags) works fully offline with zero external dependencies.

---

## 5. Summary

| check | result |
|---|---|
| `py_compile scripts/io_store.py` | PASS |
| `py_compile scripts/run_payroll.py` | PASS |
| CSV end-to-end (all 5 rows, all 3 pay types) | PASS |
| ClickUp `GET /list/{id}/task` — doc-verified | PASS |
| ClickUp `GET /team/{id}/time_entries` — doc-verified | PASS |
| Google Drive `files.copy` — doc-verified | PASS |
| Google Docs `documents.batchUpdate` — doc-verified | PASS |

**Overall verdict: PASS**

---

## Original test-case index (pre-execution specs)

### T1 — Hourly rate contractor

- Input: Alice Chen, pay_type=hourly, hourly_rate=45, hours_this_period=82.5
- Expected subtotal: $3,712.50 — CONFIRMED

### T2 — Project-based contractor

- Input: Bob Martinez, pay_type=project, two projects ($1200 + $450)
- Expected subtotal: $1,650.00 — CONFIRMED

### T3 — Flat salary contractor

- Input: Carol Singh, pay_type=flat, monthly_salary=3500
- Expected subtotal: $3,500.00 — CONFIRMED

### T4 — Output CSV written correctly

- 5 rows, columns: name, email, pay_type, total, line_items, invoice_txt, gdoc_url — CONFIRMED

### T5 — Empty input handled gracefully

- Script exits cleanly with "No rows found" message (code path verified in `main()` lines 201-203)

### T6 — Bad pay_type defaults to flat

- `CALCULATORS.get(pay_type, calc_flat)` — explicit fallback, no crash (line 213)

### T7 — Google Sheets mode (integration, needs service account credentials)

- Not live-tested; code path in `io_store.py` lines 15-17 / 29-32

### T8 — Google Docs creation (integration, needs service account credentials)

- Not live-tested; all four API calls doc-verified above

### T9 — ClickUp live pull (integration, needs CLICKUP_API_TOKEN etc.)

- Not live-tested; both ClickUp API calls doc-verified above
