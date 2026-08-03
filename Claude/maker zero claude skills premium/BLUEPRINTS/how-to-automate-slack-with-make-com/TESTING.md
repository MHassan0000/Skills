# TESTING.md — how-to-automate-slack-with-make-com

Tested: 2026-07-03  
Tester: Claude Code (automated)  
Verdict: **PASS**

---

## 1. Compilation

All five scripts pass `python3 -m py_compile` with zero errors.

| File | Result |
|------|--------|
| `scripts/io_store.py` | OK |
| `scripts/classify.py` | OK |
| `scripts/slack_notify.py` | OK |
| `scripts/run_batch.py` | OK |
| `scripts/run_webhook.py` | OK |

---

## 2. CSV End-to-End Run

**Command:**
```
unset SKILL_STORE
python3 scripts/run_batch.py --dry-run \
  --input data/input.csv --output data/output.csv
```
(`--dry-run` suppresses live Slack posts; OpenAI classify calls still execute.)

**Output written to `data/output.csv`:**

| lead_email | firstName | lastName | category | domain |
|---|---|---|---|---|
| peter@acmecorp.com | Peter | Nguyen | Positive | acmecorp.com |
| sarah@bluefinancial.io | Sarah | Okafor | Not Interested | bluefinancial.io |
| mike@redwoodventures.com | Mike | Torres | Unsubscribe | redwoodventures.com |
| jessica@brightpath.co | Jessica | Kim | Positive | brightpath.co |
| david@northstarsolutions.ca | David | Patel | Positive | northstarsolutions.ca |

All five rows classified correctly against expected labels. Output CSV contains all original columns plus `category` and `domain`. `data/output.csv` created as expected.

---

## 3. API Node Tests

### Node 1: `gateway:CustomWebHook` (Make.com internal trigger)

This is a Make.com platform module, not a third-party API. In the skill it is implemented as a plain Python `http.server.HTTPServer`. No external API key or third-party service is involved. No doc verification required.

### Node 2 & 3: `openai-gpt-3:CreateCompletion` + `json:ParseJSON`

**Key present:** `OPENAI_API_KEY` in `.env`  
**Test type:** Live (real API call)

**Standalone verify call:**
```python
client.chat.completions.create(
    model="gpt-4",
    messages=[{"role": "user", "content": 'Reply with: {"category":"Positive"}'}],
    max_tokens=20,
    temperature=0,
)
```
Result: model resolved to `gpt-4-0613`, response `{"category":"Positive"}` — confirms JSON output path works.

**Batch test:** 5 real classify calls executed during the CSV run above. Results matched expected labels for all five rows. The JSON parse fallback in `classify_reply()` (keyword scan on `JSONDecodeError`) was not triggered — all responses returned valid JSON.

**Params verified against code:**

| Parameter | Value in code | Notes |
|---|---|---|
| `model` | `"gpt-4"` | Resolves to `gpt-4-0613` |
| `messages` | system + few-shot + user turn | Correct chat format |
| `max_tokens` | `300` | Sufficient for a short JSON label |
| `temperature` | `1` | Allows natural variation; fallback handles any non-JSON |

### Node 4: `slack:CreateMessage`

**Key present:** `SLACK_BOT_TOKEN` in `.env`  
**Test type:** Live read-only (`auth.test`)

Posting a real message to `#sales` was deliberately skipped (production channel). The token was verified with a read-only call instead:

```python
from slack_sdk import WebClient
client = WebClient(token=os.environ["SLACK_BOT_TOKEN"])
resp = client.auth_test()
# ok: True | user: leftclick_bot | team: LeftClick | bot_id: B0AM13DNS15
```

Token is valid, bot is active, SDK integration works.

**Block Kit payload structure verified against Slack docs**  
Doc URL: https://docs.slack.dev/reference/methods/chat.postMessage

| Parameter | Code usage | Doc requirement | Status |
|---|---|---|---|
| `channel` | `SLACK_CHANNEL_ID` env var (channel ID string) | Required, must be a channel ID | Correct |
| `blocks` | `json.dumps(list_of_blocks)` — JSON string | JSON array or URL-encoded string | Correct — SDK accepts JSON string |
| `username` | `"Lead Notifier"` | Optional; requires `chat:write.customize` scope | Works if scope granted; silently ignored otherwise (not a blocker) |
| `mrkdwn` | `True` | Boolean, default `True`, affects `text` field only | Redundant on a blocks-only message but harmless |

**Minor note:** The `chat_postMessage` call omits a top-level `text` field. Slack recommends including `text` as a fallback for push notifications and accessibility. Not a functional error (messages post without it), but worth adding in a future revision.

Block types used (`header`, `section` with `mrkdwn` text, `section` with `fields`) are all valid standard Block Kit types.

### Node 5: `regexp:AdvancedParser` (domain extraction)

Implemented in `classify.extract_domain()` using Python `re.search(r"@(.*)", email)`. Verified inline during batch run — all five domains extracted correctly.

---

## 4. Summary

| Check | Result |
|---|---|
| All `.py` files compile | PASS |
| `data/output.csv` produced with correct schema and values | PASS |
| OpenAI API — live call, correct JSON response | PASS |
| Slack API — live token validation via `auth.test` | PASS |
| Slack `chat.postMessage` Block Kit structure — doc-verified | PASS |
| Webhook server (`run_webhook.py`) — no third-party API, compile-only check | PASS |

**Overall: PASS**
