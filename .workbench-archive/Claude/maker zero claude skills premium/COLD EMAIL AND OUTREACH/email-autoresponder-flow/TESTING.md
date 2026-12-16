# TESTING.md — Email Autoresponder Flow

**Overall verdict: PASS**
All scripts compile. CSV end-to-end run produces correct output. OpenAI API live-tested. SMTP doc-verified.

---

## 1. py_compile

```
python3 -m py_compile scripts/autoresponder.py  → OK
python3 -m py_compile scripts/io_store.py       → OK
```

Both scripts parse and compile without errors.

---

## 2. End-to-end CSV run

**Command run:**
```bash
python3 scripts/autoresponder.py --dry-run --delay 0 \
  --input data/input.csv --output data/output.csv
```

`SKILL_STORE` was unset (CSV mode). `--dry-run` suppresses actual SMTP sends; `--delay 0` skips the 90 s humanizing sleep.

**Result: PASS**

- Exit code: `0`
- Rows processed: 4/4
- `data/output.csv` produced with correct columns: `id, recipient_email, reply_body, sent_at, status, error`
- All 4 rows have `status=sent`
- Email extraction accurate for every row:

| id | Expected email | Extracted email | Match |
|----|---------------|-----------------|-------|
| 1  | sarah.conner@gmail.com | sarah.conner@gmail.com | ✓ |
| 2  | jamespark.biz@outlook.com | jamespark.biz@outlook.com | ✓ |
| 3  | priya.sharma.brand@gmail.com | priya.sharma.brand@gmail.com | ✓ |
| 4  | marcus.w.fba@gmail.com | marcus.w.fba@gmail.com | ✓ |

- All `reply_body` values are non-empty, personalized by prospect name, spartan tone, no placeholder text.
- `sent_at` is a valid ISO 8601 UTC timestamp on all rows.

---

## 3. API nodes

### 3a. OpenAI (`chat/completions`) — LIVE TESTED

**Key present:** Yes (`OPENAI_API_KEY` in `.env`, length 164)

**Real calls made during dry-run:** 8 total (2 per row × 4 rows — one for reply, one for extraction). All returned `HTTP/1.1 200 OK` from `https://api.openai.com/v1/chat/completions`.

**Code verified:**
```python
client.chat.completions.create(
    model="gpt-4",
    temperature=0.7,
    messages=[...]
)
# response.choices[0].message.content.strip()
```

Call shape matches the OpenAI Chat Completions API. Return path `response.choices[0].message.content` is correct.

**Note:** The script uses `model="gpt-4"`. As of mid-2026 this resolves to `gpt-4-0613` by default; all calls succeeded. If OpenAI retires that snapshot, update to `gpt-4o` or `gpt-4-turbo`.

---

### 3b. SMTP email (`smtplib`) — DOC VERIFIED

**Keys present:** None (`SMTP_USER`/`SMTP_PASS` absent from `.env`). No real send attempted.

**Doc URL:** https://docs.python.org/3/library/smtplib.html

**Code under review:**
```python
with smtplib.SMTP(host, port) as server:
    server.ehlo()
    server.starttls()
    server.login(user, password)
    server.sendmail(from_addr, [to_address], msg.as_string())
```

**Method-by-method verification:**

| Method call | Docs signature | Match? | Notes |
|-------------|---------------|--------|-------|
| `smtplib.SMTP(host, port)` | `SMTP(host='', port=0, ...)` | ✓ | Calls `connect()` automatically |
| `with ... as server:` | Context manager (Python 3.3+) | ✓ | Issues `QUIT` on exit |
| `server.ehlo()` | `SMTP.ehlo(name='')` | ✓ | Sets `esmtp_features`, raises `SMTPHeloError` on failure |
| `server.starttls()` | `SMTP.starttls(context=None)` | ✓ | Puts connection in TLS mode; all subsequent commands encrypted |
| `server.login(user, password)` | `SMTP.login(user, password, *, initial_response_ok=True)` | ✓ | Tries `CRAM-MD5 → PLAIN → LOGIN`; raises `SMTPAuthenticationError` on bad creds |
| `server.sendmail(from_addr, [to_address], msg.as_string())` | `SMTP.sendmail(from_addr, to_addrs, msg, ...)` | ✓ | `to_addrs` accepts list; returns dict of refused recipients (empty = all accepted) |

**`MIMEText` construction:**
```python
from email.mime.text import MIMEText
msg = MIMEText(body, "plain")
msg["Subject"] = subject
msg["From"] = from_addr
msg["To"] = to_address
```
This is the standard Python `email.mime.text.MIMEText` API (stdlib). Header assignment and `msg.as_string()` are correct per https://docs.python.org/3/library/email.mime.html.

**Minor note (non-blocking):** Best practice per docs is to call `ehlo()` again after `starttls()` to re-negotiate ESMTP features over TLS. The script calls `ehlo()` only before `starttls()`. In practice this is harmless because `login()` will implicitly re-issue `EHLO` if ESMTP features are not yet set for the TLS session. No bug, but worth noting if debugging auth issues against strict MTAs.

---

## 4. Edge-case checks

**Empty `email_body` handling:** Code path at `autoresponder.py:154-162` catches empty body before any API call, appends `status=error, error=empty email_body`, and continues. Not run live but logic verified by code read.

**Missing `OPENAI_API_KEY`:** `main()` calls `sys.exit("ERROR: OPENAI_API_KEY not set in environment")` before `process()` is entered. Verified by code read.

**Missing `SMTP_USER`/`SMTP_PASS` on live run:** Same early-exit guard in `main()` at lines 224-227. Verified by code read.

---

## 5. What was not tested

- **Google Sheets mode** (`SKILL_STORE=sheets`): No `GOOGLE_APPLICATION_CREDENTIALS` available. The `gspread` branch in `io_store.py` is isolated behind an `import` guard; it does not affect CSV-mode operation.
- **Live SMTP send:** No SMTP credentials in `.env`. The `smtp_send()` function's structure is doc-verified correct (see §3b).
- **Rate-limit / retry:** No retry logic exists. If OpenAI returns 429 mid-batch, that row gets `status=error`. Acceptable for the current use case; add `tenacity` if batches exceed ~50 rows.
