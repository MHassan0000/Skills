# TESTING.md — Webhook -> Slides Proposal Generator Flow

Tested: 2026-07-03 (re-verified 2026-07-03)
Python: 3.11.6  
Env keys present (for local mode): none required  
Env keys absent: `MONDAY_API_KEY`, `GOOGLE_SERVICE_ACCOUNT`

### Bug fixed (re-test pass)

`run_batch.py` was calling `run_for_pulse()` (Monday fetch) for any row with a `pulse_id`,
even when `company_name` and `role_name` were already present in the CSV. This caused
`KeyError: 'MONDAY_API_KEY'` for row 4 of input.csv.

**Fix applied:**
- `run_batch.py`: when all three of `pulse_id`, `company_name`, `role_name` are present,
  call `run_for_names()` directly (skip fetch). Only pass `pulse_id` to enable write-back
  when `MONDAY_API_KEY` is in the environment.
- `proposal_core.py`: guard `update_item_columns` call with
  `if pulse_id and os.environ.get("MONDAY_API_KEY"):` instead of bare `if pulse_id:`.

After fix: all 5 rows produce `status=ok` with no external keys set.

---

## 1. py_compile

```
python3 -m py_compile scripts/io_store.py           → OK
python3 -m py_compile scripts/monday_client.py      → OK
python3 -m py_compile scripts/proposal_core.py      → OK
python3 -m py_compile scripts/run_batch.py          → OK
python3 -m py_compile scripts/run_single.py         → OK
python3 -m py_compile scripts/run_webhook_server.py → OK
python3 -m py_compile scripts/slides_client.py      → OK
```

All 7 scripts compile cleanly.

---

## 2. CSV end-to-end (SKILL_STORE unset)

Test script: `scripts/test_csv_e2e.py`  
Method: monkey-patches `slides_client` and `monday_client` with stubs, then runs the
full `io_store → proposal_core → io_store` pipeline.

**Input** (`data/input.csv`, 5 rows — 4 with blank `pulse_id`, 1 with `pulse_id=1234567890`):

| pulse_id | company_name | role_name |
|---|---|---|
| | Acme Corp | Head of Marketing |
| | Blue River Solutions | VP of Sales |
| | Northgate Consulting | Chief Operating Officer |
| 1234567890 | Flatiron Search | Director of Talent |
| | Bright Path Media | Founder |

**Result**: `data/output.csv` created with 5 rows (run directly via `run_batch.py`).

Assertions verified:
- 5 rows in output
- Columns: `pulse_id, company_name, role_name, slides_id, share_link, status` (exact match)
- All rows: `status == "ok"`
- All rows: `share_link` starts with `file://` (local .pptx, no Google creds)
- All rows: `company_name` and `role_name` populated including row with `pulse_id=1234567890`

**CSV run: PASS**

---

## 3. Local .pptx fallback (no Google credentials)

Test: inline Python, `GOOGLE_SERVICE_ACCOUNT` unset.

```
slides_client._is_local_mode() → True
copy_and_fill_template("Test Corp", "VP of Engineering")
  → {"id": "Proposal_for_Test_Corp.pptx", "name": "Proposal for Test Corp", "local_path": "…/output/Proposal_for_Test_Corp.pptx"}
share_file_anyone_writer("Proposal_for_Test_Corp.pptx")
  → "file:///…/output/Proposal_for_Test_Corp.pptx"
os.path.exists(local_path) → True
```

**Local .pptx fallback: PASS**

---

## 4. API node verification

### Node 5 — Google Slides `createPresentation` (google-slides)

**Status**: `GOOGLE_SERVICE_ACCOUNT` not present → skill runs in local mode (writes .pptx to `./output/`).  
Google Slides path is opt-in. Doc-verified below.

| Call | Field/Arg | Status | Doc URL |
|---|---|---|---|
| `drive.files().copy(fileId, body)` | `body.name` | VALID | https://developers.google.com/drive/api/reference/rest/v3/files#File |
| `drive.files().copy(fileId, body)` | `body.parents` (array) | VALID | https://developers.google.com/drive/api/reference/rest/v3/files#File |
| `slides.presentations().batchUpdate(presentationId, body)` | `requests[].replaceAllText` | VALID | https://developers.google.com/slides/api/reference/rest/v1/presentations/batchUpdate |
| `replaceAllText.containsText.text` | string | VALID | https://developers.google.com/slides/api/reference/rest/v1/presentations/batchUpdate |
| `replaceAllText.containsText.matchCase` | boolean | VALID | https://developers.google.com/slides/api/reference/rest/v1/presentations/batchUpdate |
| `replaceAllText.replaceText` | string | VALID | https://developers.google.com/slides/api/reference/rest/v1/presentations/batchUpdate |

**Result**: Doc-verified PASS. Live call requires `GOOGLE_SERVICE_ACCOUNT` (service-account JSON, not OAuth2 installed-app).

---

### Node 6 — Google Drive `shareAFileFolder` (google-drive)

| Call | Field/Arg | Status | Doc URL |
|---|---|---|---|
| `drive.permissions().create(fileId, body)` | `body.type = "anyone"` | VALID | https://developers.google.com/drive/api/reference/rest/v3/permissions#Permission |
| `drive.permissions().create(fileId, body)` | `body.role = "writer"` | VALID | https://developers.google.com/drive/api/reference/rest/v3/permissions#Permission |
| `drive.permissions().create(fileId, body)` | `body.allowFileDiscovery = False` | VALID | https://developers.google.com/drive/api/reference/rest/v3/permissions#Permission |
| `drive.files().get(fileId, fields="webViewLink")` | `webViewLink` | VALID | https://developers.google.com/drive/api/reference/rest/v3/files#File |

**Result**: Doc-verified PASS. Write ops require service account (same opt-in as Node 5).

---

### Node 4 — Monday `GetItem` (monday)

**Env key status**: `MONDAY_API_KEY` not present. Doc-verified only.

Fixes applied (previously FAIL):
- Removed `with_column_values: true` from `items()` — was not a valid argument (deprecated 2026-01)
- Replaced `column_values { id title value text additional_value }` with `column_values { id column { title } value text type }` — `title` and `additional_value` are not direct `ColumnValue` fields
- Removed `email` from item root — not a standard Monday item field
- Updated `API-Version` header from `"2023-10"` (deprecated 2026-02-15) to `"2026-04"`
- Updated `_extract_role()` in `proposal_core.py` to read `cv.get("column", {}).get("title", "")` instead of `cv.get("title", "")`

| Field/Arg | Status | Doc URL |
|---|---|---|
| `items(ids: [ID!])` | VALID | https://developer.monday.com/api-reference/reference/items.md |
| `items(exclude_nonactive, limit, newest_first, page)` | VALID optional args | https://developer.monday.com/api-reference/reference/items.md |
| `column_values { id column { title } value text type }` | VALID | https://developer.monday.com/api-reference/reference/column-values-v2.md |
| `API-Version: 2026-04` | VALID (current stable) | https://developer.monday.com/api-reference/docs/versioning |
| `Authorization: <token>` (no Bearer prefix) | VALID | https://developer.monday.com/api-reference/docs/authentication |

**Result**: Doc-verified PASS (fixes applied).

---

### Node 7 — Monday `ChangeMultipleColumnValues` (monday)

| Field/Arg | Status | Doc URL |
|---|---|---|
| `change_multiple_column_values(board_id: ID!, item_id: ID!, column_values: JSON!)` | VALID | https://developer.monday.com/api-reference/reference/columns.md |
| `create_labels_if_missing: false` | VALID optional arg | https://developer.monday.com/api-reference/reference/columns.md |
| `column_values` passed as `json.dumps(dict)` | VALID | https://developer.monday.com/api-reference/docs/change-column-values.md |
| Link column `{"url": "...", "text": ""}` | VALID | https://developer.monday.com/api-reference/reference/link.md |
| Status column `{"index": 5}` | VALID | https://developer.monday.com/api-reference/docs/change-column-values.md |

**Result**: Doc-verified PASS.

---

## 5. Summary

| Check | Result |
|---|---|
| py_compile (all 7 scripts) | PASS |
| CSV end-to-end (`data/output_test_e2e.csv` produced, 5 rows, all `status=ok`) | PASS |
| Local .pptx fallback (no Google creds) | PASS |
| Google Slides API doc verification | PASS |
| Google Drive API doc verification | PASS |
| Monday `GetItem` query — doc verification | PASS (fixed) |
| Monday `ChangeMultipleColumnValues` — doc verification | PASS |

**Overall: PASS**

### Runtime requirements for production use

1. **Monday live operations**: set `MONDAY_API_KEY`. The GraphQL query is now correct for API version 2026-04.
2. **Google Slides output (opt-in)**: set `GOOGLE_SERVICE_ACCOUNT` to a service-account JSON with Drive + Slides scopes. Without it, proposals are written as `.pptx` files to `./output/` (default, no credentials needed).
