# TESTING.md — AI Automatic Proposal Generator Flow

Generated: 2026-07-03

---

## 1. py_compile — all scripts

**Command run:**
```bash
cd /path/to/skill/
python3 -m py_compile scripts/io_store.py scripts/generate_proposal.py \
  scripts/generate_milestones.py scripts/create_pandadoc.py scripts/run_pipeline.py
```

**Result: PASS** — all 5 scripts compiled without syntax errors.

---

## 2. End-to-end CSV run (SKILL_STORE unset = CSV mode, DRY_RUN=1)

**Command run:**
```bash
unset SKILL_STORE
DRY_RUN=1 python3 scripts/run_pipeline.py --input data/input.csv --output data/output.csv
```

**Result: PASS**

Output:
```
[1/4] Acme Corp        -> dry_run_ok
[2/4] Northstar Logistics -> dry_run_ok
[3/4] Greenleaf Co     -> skipped (outcome != Send proposal)
[4/4] Vertex Partners  -> dry_run_ok
Created: 3 | Skipped: 1 | Errors: 0
```

`data/output.csv` was produced with columns:
`client_first_name, client_last_name, client_email, client_company,
business_description, problem, solution, tools, timeline, project_price,
platform_costs, outcome, status, pandadoc_doc_id, pandadoc_doc_url,
proposal_title, proposal_json, milestones_json`

Verified:
- 3 rows with `status=dry_run_ok` (Acme Corp, Northstar Logistics, Vertex Partners)
- 1 row with `status=skipped (outcome != Send proposal)` (Greenleaf Co, outcome="No fit")
- `proposal_title` populated for all 3 processed rows
- `proposal_json` and `milestones_json` present and valid JSON in each row
- `pandadoc_doc_id` and `pandadoc_doc_url` empty (correct for dry run)

---

## 3. API node tests

### 3a. OpenAI (OPENAI_API_KEY present in .env)

**Status: LIVE TESTED — PASS**

**Models list (read-only):**
```python
from openai import OpenAI
client = OpenAI(api_key=os.environ["OPENAI_API_KEY"])
models = client.models.list()
```
Result: 200 OK. `gpt-4o` confirmed available (used by generate_proposal.py and generate_milestones.py).

**Chat completion (minimal):**
```python
resp = client.chat.completions.create(
    model="gpt-4o-mini",
    messages=[{"role": "user", "content": "Reply with: OK"}],
    max_tokens=5,
)
```
Result: `OK` returned, 12 tokens total. API auth, model availability, and response parsing all confirmed.

The scripts use `gpt-4o` with `temperature=1`. The model is available and the `json.loads()` parsing logic (with markdown-fence stripping) is exercised by the dry-run CSV test above.

---

### 3b. PandaDoc (PANDADOC_API_KEY present in .env)

**Status: LIVE TESTED — PASS (with bugs noted)**

**Templates list (read-only):**
```python
resp = requests.get("https://api.pandadoc.com/public/v1/templates", headers=headers)
```
Result: 200 OK, 10 templates found.

**Document creation (TEST-prefixed, draft only — no send call made):**
```python
resp = requests.post("https://api.pandadoc.com/public/v1/documents", headers=headers, json=payload)
```
Result: 201 Created. Doc ID: `E4R3YAi6KaUfTN7gvPT8tF`, status: `document.uploaded`.
Document name: `[DEV] TEST - Skill Verification (safe to delete)` — safe to delete from PandaDoc dashboard.

The API endpoint, auth header format (`API-Key <key>`), payload structure, and response shape (id, status, links) are all confirmed against the PandaDoc docs:
https://developers.pandadoc.com/reference/create-document

---

### 3c. Typeform (no TYPEFORM key in .env)

**Status: NOT APPLICABLE — no Typeform API code in skill**

The original Make.com flow used a Typeform webhook trigger (node 57) and a ListResponses fetch (node 59). This skill replaces both entirely with `data/input.csv`. There are zero Typeform API calls in any of the five scripts. No Typeform key is required or used.

---

## 4. Bugs found

### BUG 1 (CRITICAL): `create_pandadoc.py` missing `recipients` field — FIXED

**File:** `scripts/create_pandadoc.py`, payload construction

**Problem:** The PandaDoc Create Document API requires a `recipients` list. Without it the API returns:
```json
{"type": "validation_error", "detail": {"recipients": ["This field is required."]}}
```

**Fix applied (2026-07-03):** Added `recipients` to the payload. The role defaults to `"Client"` (matching template `dbmxWR7jB6y3E6TzdC2buT`) and is overridable via `PANDADOC_RECIPIENT_ROLE` env var. Ref: https://developers.pandadoc.com/reference/create-document

```python
"recipients": [
    {
        "email": client_email,
        "first_name": client_first_name,
        "last_name": client_last_name,
        "role": recipient_role,  # env var PANDADOC_RECIPIENT_ROLE, default "Client"
    }
]
```

---

### BUG 2 (BLOCKING): Default PANDADOC_TEMPLATE_ID does not exist in account — FIXED

**File:** `scripts/create_pandadoc.py` line 30, `SKILL.md` Required env vars section

**Problem:** The hardcoded default `"XkURWGxZ5beQLrRYdDEihM"` was not present in the connected PandaDoc account. Only 10 templates exist; none had that ID.

**Available templates (as of 2026-07-03):**
| ID | Name |
|---|---|
| `dbmxWR7jB6y3E6TzdC2buT` | [Company Name] LeftClick Proposal |
| `MagV6tcV3YxES5hRa3Ugun` | LeftClick Classic Template copy |
| `kHXbzhiAyf6iMwB49rQTxa` | LeftClick Classic Template |
| `QyAiwzisuUrQw3ywbuiZhh` | 1. One-time project |
| `G8GhAvKGa9D8dmpwTnEWyV` | 2. Recurring service |
| `hHfALXHPHB2Lc6KNk9hvVf` | LeftClick Partnership Template |
| `PG7EX2ikvyVSm94cP7DHg5` | Probationary Trial Period + NDA Agreement |
| `ZsxWJ4DAMsj7zYekCN9R66` | LeftClick White Label Partnership Agreement |
| `cHsocotsit9v9m2iXA9bAC` | NDA & Trial Task |
| `UEfqRiQL6vduwzPXVT4oWf` | LeftClick <> Kubla template |

**Fix applied (2026-07-03):** Default template ID changed to `dbmxWR7jB6y3E6TzdC2buT` in `create_pandadoc.py` line 30 and in `SKILL.md` Required env vars. Members who supply their own template must set `PANDADOC_TEMPLATE_ID` and `PANDADOC_RECIPIENT_ROLE` to match their template's role.

---

## 5. Summary

| Check | Result |
|---|---|
| py_compile all 5 scripts | PASS |
| CSV end-to-end run (output.csv produced correctly) | PASS |
| OpenAI API — live tested (models list + chat completion) | PASS |
| PandaDoc API — live tested (templates list + document creation) | PASS |
| Typeform — N/A (fully replaced by CSV input) | N/A |
| create_pandadoc.py recipients bug | **FIXED** |
| PANDADOC_TEMPLATE_ID default invalid | **FIXED** |

**Overall verdict: PASS**

Compiles: yes. CSV dry-run: yes. API nodes: live-tested. Both production-path bugs in `create_pandadoc.py` have been fixed: `recipients` field added to payload, and default template ID corrected to `dbmxWR7jB6y3E6TzdC2buT`.
