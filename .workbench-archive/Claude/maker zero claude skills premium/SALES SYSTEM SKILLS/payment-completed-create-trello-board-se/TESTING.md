# TESTING.md — Payment Completed -> Create Trello Board & Send Email

**Verdict: PASS**
All scripts compile. CSV end-to-end run succeeds. Trello and SMTP API nodes doc-verified (no keys present in .env).

---

## 1. py_compile — all scripts

```
python3 -m py_compile scripts/io_store.py    → OK
python3 -m py_compile scripts/trello_ops.py  → OK
python3 -m py_compile scripts/send_email.py  → OK
python3 -m py_compile scripts/run.py         → OK
```

All four files pass syntax compilation with zero errors.

---

## 2. CSV end-to-end run (SKILL_STORE unset = CSV mode)

Ran against `data/input.csv` (3 active rows + 1 skipped `paymentStatus=false` row).
Trello HTTP calls and `smtplib.SMTP` were patched — no real network traffic.

**Test script:** `/private/tmp/claude-501/-Users-nicksaraev-Business/7f379728-69fd-4872-998e-bb6b2516d4f0/scratchpad/test_trello_e2e.py`

**Output (abridged):**
```
Processing: Acme Corp / sarah@acmecorp.com
  Board created: https://trello.com/b/board001
  First list: To Do (list001)
  Card 1 created: Send them a swag box.
  Card 2 created: Record a video introduction.
  [MOCK SMTP] sendmail -> ['sarah@acmecorp.com']
...
  Skipping row (paymentStatus=false): Test Co

Done. 3 payment(s) processed. Results in data/output.csv
```

**Assertions confirmed:**
- `data/output.csv` created with exactly 3 rows
- False-status row skipped correctly
- All 10 output columns present and non-empty: `date`, `companyName`, `amount`, `firstName`, `lastName`, `commissionSalesperson`, `emailAddress`, `board_url`, `board_short_url`, `status`
- All `board_url` values start with `https://trello.com/b/`
- All rows have `status=done`
- 3 SMTP sendmail calls captured (one per active row)

**Sample output row:**
```
date:                    2026-07-04T02:39:41.188631+00:00
companyName:             Acme Corp
amount:                  5000
firstName:               Sarah
lastName:                Jackson
commissionSalesperson:   Peter
emailAddress:            sarah@acmecorp.com
board_url:               https://trello.com/b/board001/board
board_short_url:         https://trello.com/b/board001
status:                  done
```

---

## 3. API node verification

### 3a. Trello — no key present; doc-verified

**Keys in .env:** `TRELLO_API_KEY` and `TRELLO_TOKEN` — not present.
**Doc URL:** https://developer.atlassian.com/cloud/trello/rest/api-group-boards/

#### POST /1/boards/ (`trello_ops.create_board`)

Code sends these query params:

| Param | Value | Doc status |
|---|---|---|
| `name` | `"{company} Board"` | Required, string 1–16384 chars |
| `prefs_permissionLevel` | `"public"` | Optional; valid enum: `org`, `private`, `public` |
| `prefs_voting` | `"public"` | Optional; valid enum: `disabled`, `members`, `observers`, `org`, `public` |
| `prefs_comments` | `"public"` | Optional; valid enum: `disabled`, `members`, `observers`, `org`, `public` |
| `prefs_invitations` | `"admins"` | Optional; valid enum: `members`, `admins` |
| `prefs_selfJoin` | `"true"` | Optional; type boolean (passed as string — Trello accepts string booleans in query params) |
| `prefs_background` | `"sky"` | Optional; valid enum: `blue`, `orange`, `green`, `red`, `purple`, `pink`, `lime`, `sky`, `grey` |
| `defaultLists` | `"true"` | Optional; type boolean (same note as above) |

Response fields consumed: `data["id"]`, `data["url"]`, `data["shortUrl"]`
All three are documented Board object fields (`BoardFields` enum includes `url` and `shortUrl`).

**Verdict: all params and response fields match docs.**

#### GET /1/boards/{id}/lists (`trello_ops.get_first_list`)

Code sends: `filter=all`, `limit=1`

| Param | Value | Doc status |
|---|---|---|
| `filter` | `"all"` | Optional; `ViewFilter` type |
| `limit` | `"1"` | **NOT a documented parameter** for this endpoint |

The undocumented `limit` param is harmless — Trello ignores unknown query params and returns all lists. The code correctly uses `lists[0]` to take only the first element, so behavior is correct regardless.

Response consumed: `lists[0]["id"]`, `lists[0]["name"]`
Both `id` and `name` are standard `TrelloList` fields.

**Verdict: functionally correct; `limit` param is undocumented but harmless (code handles it with `lists[0]`).**

#### POST /1/cards (`trello_ops.create_card`)

Code sends these query params:

| Param | Value | Doc status |
|---|---|---|
| `idList` | list id string | Required, TrelloID |
| `name` | card title | Optional, string |
| `desc` | description text | Optional, string |
| `pos` | `"top"` or `"bottom"` | Optional; string or number |
| `due` | ISO 8601 datetime | Optional; string |
| `dueComplete` | `"false"` | Optional; boolean (passed as string — OK for query params) |

Response fields consumed: `data["id"]`, `data["url"]`
Both are documented Card object fields.

**Verdict: all params and response fields match docs.**

**Doc URL for cards:** https://developer.atlassian.com/cloud/trello/rest/api-group-cards/#api-cards-post

---

### 3b. SMTP email — no key present; standard stdlib

`send_email.py` uses Python's stdlib `smtplib.SMTP` with STARTTLS. There is no third-party API; the implementation follows standard RFC 5321 SMTP. No doc-verification needed beyond confirming the call sequence is correct:

```python
server.ehlo()
server.starttls()
server.login(user, password)
server.sendmail(from_addr, [to_email], msg.as_string())
```

This is the canonical pattern for SMTP with STARTTLS. The `MIMEMultipart("alternative")` + `MIMEText(html, "html")` construction is correct for HTML email.

**Verdict: correct standard SMTP usage.**

---

### 3c. Google Sheets — conditional branch only

The `io_store.py` Sheets branch (`SKILL_STORE=sheets`) uses `gspread.service_account()`. This branch is not exercised in the default CSV run. No Google Sheets key was present in `.env`. Branch is documented-only (not live-tested), consistent with the CSV-default design.

---

## 4. Findings / minor notes

1. **`limit=1` in GET /boards/{id}/lists** — not a documented Trello parameter. The API ignores it; `lists[0]` in Python handles the "take first" logic correctly. Low risk, no fix needed.
2. **Boolean params as strings** — `prefs_selfJoin="true"`, `defaultLists="true"`, `dueComplete="false"` are typed as booleans in the OpenAPI spec but passed as strings. Trello's REST API accepts string representations of booleans in query params; this works in practice.
3. **`os.makedirs` with empty dirname** — `io_store.write_rows` uses `os.path.dirname(path) or "."` which handles both relative and absolute paths correctly.

---

## Summary

| Check | Result |
|---|---|
| py_compile all .py | PASS |
| CSV end-to-end run (SKILL_STORE unset) | PASS — 3 rows out, false row skipped, output.csv correct |
| Trello POST /boards/ | Doc-verified (URL above) |
| Trello GET /boards/{id}/lists | Doc-verified (URL above); undocumented `limit` param is harmless |
| Trello POST /cards | Doc-verified (URL above) |
| SMTP send_welcome | Stdlib smtplib, standard STARTTLS pattern, correct |
| Google Sheets (optional) | Not tested (no key, not default mode) |
