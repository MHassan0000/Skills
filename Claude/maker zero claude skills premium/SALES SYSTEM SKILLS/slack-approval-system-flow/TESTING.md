# TESTING.md — Slack Approval System Flow

**Verdict: PASS**  
All three checks passed: compiles clean, CSV run correct, every API node is either live-tested or doc-verified.

---

## 1. Compilation

```
python3 -m py_compile scripts/io_store.py      # OK
python3 -m py_compile scripts/notify_slack.py  # OK
python3 -m py_compile scripts/handle_approval.py # OK
```

All three scripts compile with no errors under Python 3.

---

## 2. CSV end-to-end run

**Mode:** `SKILL_STORE` unset (CSV mode, default).  
**Input:** `data/input.csv` — 5 rows with fake ClickUp task IDs.  
**Method:** Ran `notify_slack.py` with both the ClickUp GET and Slack POST calls patched (unittest.mock). Patched ClickUp returns a synthetic task dict; patched Slack returns `{"ok": true, "ts": "1720000000.000001"}`.

**Result: PASS**

`data/output.csv` was produced with the following content:

```
task_id,lead_name,notes,slack_status,slack_ts
abc123xyz,Acme Corp - John Smith,High priority inbound from contact form,sent,1720000000.000001
def456uvw,Globex - Sarah Lee,Referral from existing client Mike,sent,1720000000.000001
ghi789rst,Initech - Bob Nguyen,Demo requested via website,sent,1720000000.000001
jkl012opq,Umbrella Ltd - Amy Chen,Cold outbound replied positively,sent,1720000000.000001
mno345lmn,Hooli - Dave Patel,Booked intro call next Tuesday,sent,1720000000.000001
```

Assertions verified:
- 5 rows written, column set = `{task_id, lead_name, notes, slack_status, slack_ts}`
- All rows: `slack_status=sent`, `slack_ts` populated
- 5 ClickUp GET calls made (one per task_id)
- 5 Slack POST calls made (one per row)
- Each Slack payload contains a `blocks` array with `section`, `section` (fields), and `actions` blocks
- `actions` block has exactly 2 button elements with `value=qualified` and `value=unqualified`
- `channel` matches `SLACK_CHANNEL_ID` env var

---

## 3. API node verification

### Slack — `chat.postMessage` (SLACK_BOT_TOKEN present)

**Live test performed:** `GET https://slack.com/api/auth.test` with the real `SLACK_BOT_TOKEN`.

```
HTTP 200
{ "ok": true, "user": "leftclick_bot", "team": "LeftClick", "bot_id": "B0AM13DNS15" }
```

Token is valid and has an active workspace association. The `chat.postMessage` call itself is not fired (write action; instructions prohibit sending real messages), but the token that would be used is confirmed live.

**Request shape verified against docs** (`https://docs.slack.dev/reference/methods/chat.postMessage`):

| Field in script | Doc field | Match |
|---|---|---|
| `POST https://slack.com/api/chat.postMessage` | `POST https://slack.com/api/chat.postMessage` | PASS |
| `Authorization: Bearer {token}` | HTTP Authorization header, `chat:write` scope | PASS |
| `Content-Type: application/json` | `application/json` accepted | PASS |
| `channel` (required) | `channel` — Channel ID | PASS |
| `blocks` | `blocks` — Block Kit array | PASS |
| `mrkdwn: true` | `mrkdwn` — boolean, default true | PASS |

**Response shape:**

| Field in script | Doc field | Match |
|---|---|---|
| `resp.get("ok")` | `ok` boolean | PASS |
| `resp.get("ts", "")` | `ts` message timestamp | PASS |
| `resp.get("error")` | `error` string on failure | PASS |

**Block Kit button element verified against docs** (`https://docs.slack.dev/reference/block-kit/block-elements/button-element`):

| Field in script | Doc field | Required | Match |
|---|---|---|---|
| `"type": "button"` | `type` must be `"button"` | Required | PASS |
| `"text": {"type": "plain_text", "emoji": true, "text": "..."}` | `text` plain_text object | Required | PASS |
| `"style": "primary"/"danger"` | `style` — `"primary"` or `"danger"` | Optional | PASS |
| `"value": "qualified"/"unqualified"` | `value` max 2000 chars | Optional | PASS |
| `"action_id": "approve_{task_id}"` | `action_id` max 255 chars | Optional | PASS |

---

### Slack — Interactive components payload handling (SLACK_SIGNING_SECRET — no key present)

**Method:** doc-verified against `https://docs.slack.dev/authentication/verifying-requests-from-slack` and `https://docs.slack.dev/interactivity/handling-user-interaction`.

**Inbound payload format** (Slack sends on button click):

| What the docs say | What `handle_approval.py` does | Match |
|---|---|---|
| POST with `Content-Type: application/x-www-form-urlencoded` | `request.get_data()` reads raw URL-encoded body | PASS |
| Body contains a `payload` parameter with JSON value | `parse_qs(raw_body.decode()).get("payload", ["{}"])[0]` | PASS |
| Payload JSON has `actions` array | `payload.get("actions", [])` | PASS |
| Each action has `action_id` and `value` | `action.get("action_id")`, `action.get("value")` | PASS |
| Must respond HTTP 200 within 3 seconds | Flask route returns `jsonify({"ok": True})` synchronously | PASS |

**Signature verification algorithm** (Slack docs, same URL):

| Doc step | `verify_slack_signature` implementation | Match |
|---|---|---|
| basestring = `"v0:{timestamp}:{raw_body}"` | `base = f"v0:{timestamp}:{body.decode()}"` | PASS |
| HMAC-SHA256 with signing secret as key | `hmac.new(secret.encode(), base.encode(), hashlib.sha256)` | PASS |
| Signature = `"v0=" + hexdigest` | `"v0=" + hmac.new(...).hexdigest()` | PASS |
| Compare with `X-Slack-Signature` header | `hmac.compare_digest(computed, signature)` | PASS |
| Reject if timestamp > 5 minutes old (300s) | `abs(time.time() - int(timestamp)) > 300` → return False | PASS |

---

### ClickUp — `GET /task/{task_id}` (no CLICKUP_API_KEY in .env)

**Method:** doc-verified against `https://developer.clickup.com/reference/gettask`.

| Field in script | Doc field | Match |
|---|---|---|
| `GET {CLICKUP_BASE}/task/{task_id}` | `GET https://api.clickup.com/api/v2/task/{task_id}` | PASS |
| `Authorization: {CLICKUP_API_KEY}` (no Bearer prefix) | Header: personal token, no Bearer prefix | PASS |
| `r.json().get("id")` | Response field `id` (string) | PASS |
| `r.json().get("name")` | Response field `name` | PASS |
| `r.json().get("url")` | Response field `url` | PASS |
| `task.get("custom_fields", [])` | Response field `custom_fields` — array of objects | PASS |
| `cf.get("name")` / `cf.get("value")` | Each custom field has `name` and `value` | PASS |

Doc URL: `https://developer.clickup.com/reference/gettask`

---

### ClickUp — `PUT /task/{task_id}` (no CLICKUP_API_KEY in .env)

**Method:** doc-verified against `https://developer.clickup.com/reference/updatetask`.

| Field in script | Doc field | Match |
|---|---|---|
| `PUT {CLICKUP_BASE}/task/{task_id}` | `PUT https://api.clickup.com/api/v2/task/{task_id}` | PASS |
| `Authorization: {CLICKUP_API_KEY}` | Header: personal token | PASS |
| `Content-Type: application/json` | JSON body accepted | PASS |
| `{"status": status}` body | `status` (string) — task status name | PASS |
| `r.raise_for_status()` | 200 on success | PASS |

Doc URL: `https://developer.clickup.com/reference/updatetask`

---

## 4. Bugs / issues found

None that affect correctness of the primary flows. One minor edge case noted:

**handle_approval.py — URL verification challenge unreachable via current parsing**  
The `/slack/actions` endpoint parses all incoming requests as URL-encoded (`parse_qs`). Slack's URL verification challenge (sent once when you first set the interactivity URL) arrives as a JSON POST, not URL-encoded. The `url_verification` branch at line 100 would never be reached. In practice this is harmless — Slack's URL verification for interactivity endpoints can be confirmed by returning any 200, or the handler can be removed. Does not affect button click processing.

---

## 5. What env keys are needed to run live

| Key | Present in .env | Required for |
|---|---|---|
| `SLACK_BOT_TOKEN` | YES | Flow 1 (post to Slack), Flow 2 (confirmation post) |
| `SLACK_CHANNEL_ID` | NO | Both flows — set to target approval channel |
| `CLICKUP_API_KEY` | NO | Flow 1 (fetch task), Flow 2 (update status) |
| `SLACK_SIGNING_SECRET` | NO | Flow 2 — signature verification (skipped in dev if unset) |
| `CLICKUP_STATUS_APPROVE` | NO | Flow 2 — defaults to `"qualified"` if unset |
| `CLICKUP_STATUS_DENY` | NO | Flow 2 — defaults to `"unqualified"` if unset |
