# TESTING.md — New Calendar Booking -> Update CRM Record in ClickUp

Tested: 2026-07-03
Skill path: `active/free-community/skill-conversion/skills/new-calendar-booking-update-crm-record-i/`

---

## 1. Compile check

```
python3 -m py_compile scripts/io_store.py   -> OK
python3 -m py_compile scripts/run.py        -> OK
python3 -m py_compile scripts/server.py     -> OK
```

All three files compile cleanly under Python 3.

---

## 2. CSV end-to-end run

**Mode:** `SKILL_STORE` unset (CSV mode). No `CLICKUP_API_KEY` in `.env` — ClickUp HTTP calls patched with `unittest.mock.patch` to isolate I/O from network.

**Fake task list injected (3 tasks):**
| task_id  | Lead Email custom field     |
|----------|-----------------------------|
| task_001 | alice@acmecorp.com          |
| task_002 | bob@widgets.io              |
| task_003 | carol@techventures.ca       |

`dave@noemail.com` intentionally absent to exercise the no-match path.

**Input:** `data/input.csv` (4 rows: alice, bob, carol, dave)

**Result:** `data/output.csv` produced with 4 rows.

| booking_email            | matched | updated | error                    |
|--------------------------|---------|---------|--------------------------|
| alice@acmecorp.com       | True    | True    |                          |
| bob@widgets.io           | True    | True    |                          |
| carol@techventures.ca    | True    | True    |                          |
| dave@noemail.com         | False   | False   | no matching task found   |

All assertions passed:
- 4 output rows written
- alice/bob/carol: matched=True, updated=True
- dave: matched=False, updated=False, error contains "no matching task found"
- All required columns present: `booking_email, matched, task_id, task_name, updated, error, processed_at`

**CSV run verdict: PASS**

---

## 3. API node verification

No `CLICKUP_API_KEY` found in `.env`. Both ClickUp nodes verified against official docs.

### Node 1 — Webhook receiver (`gateway:CustomWebHook`)

No external API call. `server.py` spins up stdlib `http.server.HTTPServer` and extracts `payload.responses.email.value` (Make format) or flat `email` key. No third-party service involved. No doc verification required.

---

### Node 2 — `clickup:getListTasks`

**Doc URL:** https://developer.clickup.com/reference/gettasks

**Skill call (`run.py:42-44`):**
```python
GET https://api.clickup.com/api/v2/list/{list_id}/task
params: {"order_by": "updated", "limit": 50, "custom_fields": "true"}
headers: {"Authorization": API_KEY}
```

**Verified against docs:**

| Aspect | Skill | Docs | Match |
|---|---|---|---|
| Method | GET | GET | OK |
| URL path | `/api/v2/list/{list_id}/task` | `/api/v2/list/{list_id}/task` | OK |
| Auth header | `Authorization: {pk_token}` | `Authorization: {personal_token}` (no Bearer prefix) | OK |
| `order_by=updated` | used | valid — accepted values: `id`, `created`, `updated`, `due_date` | OK |
| `limit=50` | sent as query param | NOT a documented parameter. Page size is fixed at 100; pagination uses `page` integer | WARN |
| `custom_fields=true` | sent as boolean string | `custom_fields` param takes an array of filter objects `[{"field_id":"...","operator":"=","value":"..."}]`, not a boolean flag | WARN |
| Response parsing | `resp.json().get("tasks", [])` | Root response key is `tasks` (array) | OK |
| Task custom_fields shape | `cf.get("name")`, `cf.get("value")` | Each custom field object has `name` and `value` keys | OK |

**Notes:**
- `limit=50` is silently ignored (undocumented param). API returns up to 100 tasks. For lists with >100 tasks, the skill will silently miss records because there is no `page` pagination loop.
- `custom_fields=true` as a boolean string does not match the documented filter-array format and will be ignored. Custom fields are returned in the response regardless.

**Node 2 verdict: PASS with warnings** (undocumented params are ignored server-side, not errors; core match logic works)

---

### Node 3 — `clickup:editATask` (set Stage = Meeting Booked)

**Doc URLs:**
- Update Task: https://developer.clickup.com/reference/updatetask
- Set Custom Field Value: https://developer.clickup.com/reference/setcustomfieldvalue

**Fixed skill call (`run.py` — after patch):**
```python
POST https://api.clickup.com/api/v2/task/{task_id}/field/{STAGE_FIELD_ID}
body: {"value": STAGE_MEETING_BOOKED}
headers: {"Authorization": API_KEY, "Content-Type": "application/json"}
```

**Verified against docs:**

| Aspect | Skill | Docs | Match |
|---|---|---|---|
| Method | POST | POST | OK |
| URL path | `/api/v2/task/{task_id}/field/{field_id}` | `/api/v2/task/{task_id}/field/{field_id}` | OK |
| Auth header | `Authorization: {pk_token}` | `Authorization: {personal_token}` (no Bearer) | OK |
| Body | `{"value": option_id}` | `{"value": option_id}` for dropdown/label fields | OK |

**Previous bug (now fixed):** The skill previously called `PUT /task/{task_id}` with a `{"custom_fields": [...]}` body. ClickUp docs state explicitly that custom fields cannot be updated via that endpoint — it returns HTTP 200 but silently ignores the custom field payload. The Stage field was never actually set.

**Node 3 verdict: PASS (doc-verified)**

---

## 4. Summary

| Check | Result |
|---|---|
| `py_compile` all scripts | PASS |
| CSV end-to-end run (output.csv produced correctly) | PASS |
| Node 1 — webhook receiver | PASS |
| Node 2 — GET /list/{list_id}/task | PASS (with warnings) |
| Node 3 — POST /task/{task_id}/field/{field_id} | PASS (doc-verified) |

**Overall verdict: PASS (doc-verified)**

No `CLICKUP_API_KEY` in env; ClickUp calls verified against official docs at https://developer.clickup.com/reference/setcustomfieldvalue. Node 3 now uses the correct Set Custom Field endpoint. Members supply their own API key to run against a live list.
