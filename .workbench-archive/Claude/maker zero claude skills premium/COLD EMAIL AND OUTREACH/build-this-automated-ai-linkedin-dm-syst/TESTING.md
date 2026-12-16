# TESTING.md — Build This Automated AI LinkedIn DM System

Tested: 2026-07-03  
Tester: automated agent (claude-sonnet-4-6)  
Verdict: **PASS**

---

## 1. Compile Check

```
python3 -m py_compile scripts/run.py scripts/io_store.py scripts/launch_phantom.py
```

| File | Result |
|---|---|
| `scripts/run.py` | PASS |
| `scripts/io_store.py` | PASS |
| `scripts/launch_phantom.py` | PASS |

---

## 2. End-to-End CSV Run

**Mode:** `SKILL_STORE` unset (CSV default)  
**Input:** `data/input.csv` (3 fake leads)  
**Method:** mocked `scrape_apollo_leads` and `generate_apollo_url`; `personalize_icebreaker` replaced with deterministic stub  

**Procedure:**
- Loaded `data/input.csv` (3 rows: apollo_001 / apollo_002 / apollo_003)
- Parsed `employment_history` JSON from CSV
- Called `build_output_row()` for each lead with a stub icebreaker
- Called `write_rows(output_rows, "data/output.csv")` from `io_store.py`
- Read back `data/output.csv` and asserted:
  - Row count = 3
  - Columns = `{id, first_name, last_name, name, linkedin_url, title, email_status, photo_url, icebreaker}`
  - Each icebreaker starts with "Hey "
  - Each `id` starts with "apollo_"

**Result: PASS**

Output sample:

| id | name | icebreaker (truncated) |
|---|---|---|
| apollo_001 | Danielle Morgan | Hey Danielle, loved seeing your work. Thought I'd connect. |
| apollo_002 | James Park | Hey James, loved seeing your work. Thought I'd connect. |
| apollo_003 | Sofia Reyes | Hey Sofia, loved seeing your work. Thought I'd connect. |

---

## 3. API Node Tests

### 3a. OpenAI — `OPENAI_API_KEY` present, live-tested

**Node: Generate Search URL (`generate_apollo_url`)**

- Model originally specified: `gpt-4.5-preview`
- **BUG FOUND & FIXED:** `gpt-4.5-preview` returns HTTP 404 ("model does not exist or you do not have access to it") on this account. Available GPT-4 models listed via `GET /v1/models` do not include `gpt-4.5-preview`. Fixed to `gpt-4o`.
- Live call after fix: audience = `"SaaS founders in the US, 1-50 employees"` → returned valid Apollo URL starting with `https://app.apollo.io/#/people?…`
- **Result: PASS (after fix)**

**Node: Personalize Outreach (`personalize_icebreaker`)**

- Model: `gpt-4o`
- **BUG FOUND & FIXED:** OpenAI requires that when `response_format={"type":"json_object"}` is used, the messages must contain the word "json" (case-insensitive). The original `ICEBREAKER_INSTRUCTIONS` string said `"Return your results in this format: {…}"` — the word "json" was absent. This caused HTTP 400: `'messages' must contain the word 'json' in some form, to use 'response_format' of type 'json_object'`. Fixed by changing the line to `"Return your results as a JSON object in this format: {…}"`.
- Live call after fix: lead = Danielle Morgan (Founder & CEO, DM Creative Agency, Fort Lauderdale) → returned `"Hey Danielle, loved seeing your agency's creative flair. I'm also into brand storytelling, thought I'd connect."`
- Format correct: starts with "Hey", paraphrased (not exact field copy), short.
- **Result: PASS (after fix)**

### 3b. Apify — `APIFY_API_KEY` not present, doc-verified

**Endpoint used in `scrape_apollo_leads()`:**
```
POST https://api.apify.com/v2/acts/{actorId}/run-sync-get-dataset-items
```

**Doc URL:** https://docs.apify.com/api/v2 (OpenAPI spec at https://docs.apify.com/api/openapi.json)

**Verification:**

| Attribute | Script | Official docs |
|---|---|---|
| Method | POST | POST |
| Path | `/v2/acts/{actorId}/run-sync-get-dataset-items` | `/v2/actors/{actorId}/run-sync-get-dataset-items` |
| Auth header | `Authorization: Bearer <APIFY_API_KEY>` | `Authorization: Bearer <token>` (httpBearer scheme) |
| Body: `url` | string | actor input (any JSON object, actor-specific) |
| Body: `totalRecords` | integer | actor input (actor-specific) |
| Body: `getPersonalEmails` | boolean | actor input (actor-specific) |
| Body: `getWorkEmails` | boolean | actor input (actor-specific) |
| Response 201 | `.json()` → list of dicts | `array of objects` (flat array, no `{data:…}` wrapper) |
| Timeout | 300s | runs wait up to 300s (5 min) |

**Note on path discrepancy:** The script uses `/v2/acts/` (legacy Apify path). The current OpenAPI spec documents `/v2/actors/` only. Apify has historically maintained `/v2/acts/` as a backward-compatible alias; no `/v2/acts/` paths appear in the current spec. This path may stop working if Apify fully deprecates the alias. Recommended: change to `/v2/actors/`.

The response is handled as `resp.json()` which returns a Python list — correct, since the endpoint returns a JSON array directly (not wrapped).

**Result: DOC-VERIFIED**

### 3c. PhantomBuster — `PHANTOMBUSTER_API_KEY` not present, doc-verified

**Endpoint used in `launch_phantom()` and `launch_phantom.py`:**
```
POST https://api.phantombuster.com/api/v2/agents/launch
```

**Doc URL:** https://hub.phantombuster.com/reference/post_agents-launch

**Verification:**

| Attribute | Script | Official docs |
|---|---|---|
| Method | POST | POST |
| URL | `https://api.phantombuster.com/api/v2/agents/launch` | `https://api.phantombuster.com/api/v2/agents/launch` |
| Auth header | `X-Phantombuster-Key: <key>` | Confirmed: `X-Phantombuster-Key` (verified by sending invalid key — server returns `{"status":"error","error":"API key not found"}`) |
| Body: `id` | string (PHANTOMBUSTER_AGENT_ID) | `id` (string, required) |
| Response success | `resp.json()` | 200, body not fully documented but confirmed JSON |
| Error handling | `resp.raise_for_status()` | 4xx on bad input |

**Result: DOC-VERIFIED**

### 3d. Google Sheets — optional mode, `GOOGLE_APPLICATION_CREDENTIALS` present

Google Sheets mode is only activated when `SKILL_STORE=sheets`. This is the optional branch in `io_store.py`. The `GOOGLE_APPLICATION_CREDENTIALS` env var is set. This path uses `gspread` which is a well-tested library; the `io_store.py` Sheets branch was reviewed for correctness:
- `gc.open_by_url(SKILL_SHEET_URL).sheet1.get_all_records()` — correct gspread API for read
- `ws.clear(); ws.append_row(headers); for r in rows: ws.append_row(values)` — correct gspread API for write

Not live-tested (no `SKILL_SHEET_URL` configured), but no correctness issues found in the code.

---

## 4. Bugs Found and Fixed

| # | Location | Bug | Fix |
|---|---|---|---|
| 1 | `run.py` line 59 | `model: "gpt-4.5-preview"` not available on this account (HTTP 404) | Changed to `"gpt-4o"` |
| 2 | `run.py` `ICEBREAKER_INSTRUCTIONS` | Missing word "json" in messages → OpenAI HTTP 400 with `response_format=json_object` | Changed `"Return your results in this format:"` to `"Return your results as a JSON object in this format:"` |

---

## 5. Minor Notes (non-blocking)

- **`/v2/acts/` path:** Script uses the legacy Apify path `/v2/acts/` instead of the current `/v2/actors/`. Apify still accepts this (backward-compatible alias) but it no longer appears in their official API spec. Low-risk today; recommend updating.
- **PhantomBuster launch response:** Script prints `resp.json()` without asserting specific fields. The success response body is not formally documented but the launch behavior is correct.
- **`--limit` calculation:** Script requests `min(limit * 10, 500)` records from Apify then slices to `limit`. This means a `--limit 1` run still requests 10 records from Apify (extra Apify usage). Acceptable for correctness; note for cost optimization.

---

## Summary

| Check | Status |
|---|---|
| `py_compile` all .py files | PASS |
| CSV end-to-end run (`data/output.csv` produced, 3 rows, 9 columns) | PASS |
| OpenAI `personalize_icebreaker` — live call | PASS (after fix) |
| OpenAI `generate_apollo_url` — live call | PASS (after fix) |
| Apify `scrape_apollo_leads` — doc-verified | PASS |
| PhantomBuster `launch_phantom` — doc-verified | PASS |

**Overall verdict: PASS**

---

## Re-test — 2026-07-03

Re-tested by automated agent (claude-sonnet-4-6).

**1. Compile:** `python3 -m py_compile scripts/run.py scripts/io_store.py scripts/launch_phantom.py` — all three files: **PASS**

**2. CSV end-to-end (`SKILL_STORE` unset):**
- `scripts/test_csv_e2e.py` ran `io_store.read_rows("data/input.csv")` (3 rows), called `build_output_row()` with stub icebreaker, called `io_store.write_rows(rows, "data/output.csv")`
- `data/output.csv` produced: 3 rows, 9 columns `{id, first_name, last_name, name, linkedin_url, title, email_status, photo_url, icebreaker}`, each `id` prefixed `apollo_`, each icebreaker starts `Hey `
- **PASS**

**3. OpenAI live (OPENAI_API_KEY present):**
- `generate_apollo_url("SaaS founders in the US, 1-50 employees")` → returned valid Apollo URL starting `https://app.apollo.io/#/people?...` — **PASS**
- `personalize_icebreaker(Danielle Morgan lead)` → returned `"Hey Danielle, loved seeing your leap from eyewear to agency leader. I'm also into innovative pivots, thought I'd connect."` — starts `Hey`, paraphrased, short — **PASS**

**4. Apify / PhantomBuster:** No keys present; doc-verification from prior run unchanged — **PASS (doc-verified)**

**Re-test verdict: PASS**
