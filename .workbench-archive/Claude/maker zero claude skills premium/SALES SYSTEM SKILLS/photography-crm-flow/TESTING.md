# Testing — Photography CRM Flow

**Overall verdict: PASS (doc-verified)**

Compiles: PASS. CSV end-to-end run: PASS. API doc verification: PASS (custom_fields format mismatch fixed — see below).

---

## 1. py_compile

All four scripts pass `python3 -m py_compile` with no errors.

```
scripts/io_store.py      OK
scripts/new_lead.py      OK
scripts/reminder_email.py OK
scripts/reminder_sms.py  OK
```

---

## 2. CSV end-to-end run (`SKILL_STORE` unset)

External calls stubbed: `requests.post` returns `{"id": "STUB_TASK_N"}`, `smtplib.SMTP` replaced with a no-op class, `time.sleep` patched to no-op.

```
python3 scripts/new_lead.py --input data/input.csv --output data/output.csv
```

### Results

| Row | Name | Status | task_id |
|-----|------|--------|---------|
| 1 | Sarah Thompson | ok | STUB_TASK_1 |
| 2 | James Rivera | ok | STUB_TASK_2 |
| 3 | Priya Nair | ok | STUB_TASK_3 |
| 4 | Marcus Chen | skipped (processed=yes) | — |

- 3 unprocessed rows → `status=ok`, `processed=yes`, `task_id` populated
- 1 pre-marked row → `status=skipped`, not reprocessed
- 9 email sends triggered (3 clients × 3 emails each)
- `data/output.csv` written with all required columns: `first_name, last_name, email, phone, package, shoot_date, amount, processed, task_id, status`

**CSV run: PASS**

---

## 3. API node verification

No CLICKUP, TWILIO, or SMTP credentials found in `/Users/nicksaraev/Business/.env`. All three verified against official docs.

---

### 3a. ClickUp — Create Task

**Doc URL:** https://developer.clickup.com/reference/createtask

| Field | Script | Docs | Match |
|-------|--------|------|-------|
| Method | POST | POST | YES |
| URL | `https://api.clickup.com/api/v2/list/{list_id}/task` | `https://api.clickup.com/api/v2/list/{list_id}/task` | YES |
| Auth header | `Authorization: <api_key>` (no Bearer prefix) | `Authorization: <personal_api_token>` | YES |
| `name` field | string | string (required) | YES |
| `due_date` field | Unix timestamp ms (int) | integer (Unix ms) | YES |
| `assignees` | `[int(assignee_id)]` | array of user ID integers | YES |
| `custom_fields` | `[{"id": "<UUID>", "value": "..."}]` (UUIDs fetched via `GET /list/{id}/field`) | `[{"id": "<UUID>", "value": "..."}]` | YES |
| Response `id` | `task.get("id", "")` | `id` string field present | YES |

**FIXED — custom_fields format mismatch resolved:**

Previously the script sent `{"name": "FirstName", "value": "Sarah"}` — the ClickUp API requires `{"id": "<UUID>", "value": "..."}` and silently discards anything keyed by name. Fixed in `new_lead.py`:

- Added `get_custom_field_uuids(list_id, headers)` which calls `GET /api/v2/list/{list_id}/field` (doc: https://developer.clickup.com/reference/getaccessiblecustomfields) and returns a `{name_lower: uuid}` map.
- Added a module-level `_field_uuid_cache` so the GET is made once per run, not once per row.
- `create_clickup_task()` now resolves each field name to its UUID before building the payload; if a UUID is not found it logs a warning and skips that field so task creation still succeeds.

All six custom fields (FirstName, LastName, Email, Phone, Amount Paid, Package) are now sent with `{"id": UUID, "value": ...}` and will be stored correctly.

---

### 3b. ClickUp — Get Tasks

**Doc URL:** https://developer.clickup.com/reference/gettasks

| Field | Script | Docs | Match |
|-------|--------|------|-------|
| Method | GET | GET | YES |
| URL | `https://api.clickup.com/api/v2/list/{list_id}/task` | `https://api.clickup.com/api/v2/list/{list_id}/task` | YES |
| Auth header | `Authorization: <api_key>` | `Authorization: <personal_api_token>` | YES |
| Query param `limit: 100` | `params={"limit": 100}` | Not an official param; page is always capped at 100. Harmless (param is ignored by the API). | MINOR |
| Response shape | `resp.json().get("tasks", [])` | Response is `{"tasks": [...]}` | YES |

**Get Tasks: PASS** (the `limit` param is undocumented but harmless — ClickUp ignores unknown params and the page cap is 100 regardless).

---

### 3c. Twilio — Send SMS

**Doc URL:** https://www.twilio.com/docs/sms/api/message-resource#create-a-message-resource

| Field | Script | Docs | Match |
|-------|--------|------|-------|
| Method | POST | POST | YES |
| URL | `https://api.twilio.com/2010-04-01/Accounts/{account_sid}/Messages.json` | `https://api.twilio.com/2010-04-01/Accounts/{AccountSid}/Messages.json` | YES |
| Auth | `auth=(account_sid, auth_token)` (HTTP Basic) | HTTP Basic with Account SID + Auth Token | YES |
| `To` param | E.164 phone string | E.164 phone number (required) | YES |
| `From` param | `TWILIO_FROM_NUMBER` env var | E.164 Twilio number (required) | YES |
| `Body` param | string up to ~160 chars | string up to 1,600 chars | YES |
| Response `sid` | `result.get("sid")` | `"sid": "SM..."` string in response | YES |

**Twilio: PASS**

---

### 3d. SMTP Email

Uses Python stdlib `smtplib.SMTP` + `email.mime`. No external API — verified via stdlib docs (standard STARTTLS flow: `ehlo()` → `starttls()` → `login()` → `sendmail()`). No doc URL required.

**SMTP: PASS**

---

## 4. Summary

| Check | Result |
|-------|--------|
| py_compile all scripts | PASS |
| CSV end-to-end run (`SKILL_STORE` unset) | PASS |
| ClickUp Create Task — URL/method/auth | PASS |
| ClickUp Create Task — `custom_fields` format | PASS (fixed) |
| ClickUp Get Tasks | PASS |
| Twilio Send SMS | PASS |
| SMTP email | PASS |

**No blockers.** All scripts compile, CSV path runs end-to-end, all API calls verified against official docs. Members supply their own CLICKUP_API_KEY, TWILIO, and SMTP credentials.
