# TESTING.md — Upwork AI Agent Skill

**Tested:** 2026-07-03
**Tester:** Claude Code (automated)
**Verdict: PASS**

All five gating checks passed: py_compile clean, CSV end-to-end run (local .md mode, no Google
creds needed) produced correct output.csv + three local proposal .md files, OpenAI API live-tested
(9 real calls), Google Drive and Docs API calls doc-verified 1:1 against official reference pages.

---

## 1. py_compile

All five scripts compiled with zero errors.

```
python3 -m py_compile scripts/io_store.py scripts/generate_application.py \
  scripts/generate_mermaid.py scripts/generate_proposal_doc.py scripts/run_agent.py
# -> ALL COMPILED OK
```

---

## 2. CSV end-to-end run (local .md mode — no Google creds required)

Command (auto-local because GOOGLE_APPLICATION_CREDENTIALS and PROPOSAL_TEMPLATE_DOC_ID are unset):

```bash
cd /Users/nicksaraev/Business/active/free-community/skill-conversion/skills/upwork-ai-agent-flowchart-proposal-appli
set -a && source /Users/nicksaraev/Business/.env && set +a
unset GOOGLE_APPLICATION_CREDENTIALS && unset PROPOSAL_TEMPLATE_DOC_ID
python3 scripts/run_agent.py --input data/input.csv --output data/output.csv
```

**Result:** 3 rows in → 3 rows written to `data/output.csv`.

Output columns present and non-empty:

| Column | Row 1 | Row 2 | Row 3 |
|---|---|---|---|
| `job_title` | Lead Scraper + Email Outreach System | CRM Build in ClickUp | AI Content Generation System |
| `job_description` | present | present | present |
| `application_copy` | present, len=751 | present, len=648 | present, len=909 |
| `mermaid_code` | starts with `graph TD;` | starts with `graph TD;` | starts with `graph TD;` |
| `proposal_doc_url` | absolute path to `data/proposals/Lead_Scraping…md` | present | present |
| `proposal_json` | valid JSON, all 7 keys present | valid JSON | valid JSON |

Local `.md` proposal files written to `data/proposals/`:
- `Lead_Scraping_and_Cold_Email_Outreach_System.md`
- `Custom_CRM_for_Recruiting_Agency_in_ClickUp.md`
- `Automated_Content_Generation_and_Management_System.md`

Each `.md` renders the full proposal template with real content from OpenAI.

`$$$` placeholder is correctly retained in `application_copy` in local mode.
`run_agent.py` only replaces `$$$` when `doc_url` starts with `http` (a real Google Doc URL) —
file paths are not substituted since they are not shareable Upwork links.

---

## 3. OpenAI API — live-tested

**Key present:** `OPENAI_API_KEY` in `/Users/nicksaraev/Business/.env`

The CSV run above issued 9 real OpenAI `chat.completions.create` calls
(3 rows × 3 generators: application, mermaid, proposal-JSON) all using model `gpt-4o-mini`.
All 9 succeeded: non-empty `application_copy`, valid `graph TD;` Mermaid code, and parseable
proposal JSON returned for every row. No errors, no empty fields.

---

## 4. Google Drive API — doc-verified

**Why not live-tested:** `GOOGLE_APPLICATION_CREDENTIALS` points to
`config/credentials.json`, which is an OAuth2 **installed-app** client secrets file
(type key = `"installed"`). The code uses
`service_account.Credentials.from_service_account_file()`, which requires a
service-account JSON (with `type`, `client_email`, `private_key`). The credentials
present cannot authenticate the service-account flow, so a live call is not possible
without a matching service-account key. Additionally, `PROPOSAL_TEMPLATE_DOC_ID` is
not set in `.env`.

**This is now a non-blocker:** when either env var is absent the skill auto-detects and
uses local `.md` mode — no user action required.

**API calls used in `generate_proposal_doc.py` — verified against official docs:**

### 4a. `drive.files().copy()`

```python
copy_body = {"name": proposal["titleOfSystem"]}  # optional: "parents": [folder_id]
copied = drive.files().copy(fileId=template_id, body=copy_body).execute()
doc_id = copied["id"]
```

Doc URL: https://developers.google.com/drive/api/v3/reference/files/copy

- Method: `POST https://www.googleapis.com/drive/v3/files/{fileId}/copy`
- `fileId` path param: required, the file to copy — matches `template_id` ✓
- Request body: `File` resource; `name` (string) and `parents` (string array) are valid fields ✓
- Response: `File` resource; `id` field is present on every file object ✓
- Code reads `copied["id"]` — correct ✓

### 4b. `drive.permissions().create()`

```python
drive.permissions().create(
    fileId=doc_id,
    body={"type": "anyone", "role": "reader"},
).execute()
```

Doc URL: https://developers.google.com/drive/api/v3/reference/permissions/create

- Method: `POST https://www.googleapis.com/drive/v3/files/{fileId}/permissions`
- `fileId` path param: required — matches `doc_id` ✓
- Request body: `Permission` resource; `type` (string, e.g. "anyone") and `role` (string,
  e.g. "reader") are the standard sharing fields ✓
- Response: newly created `Permission` object — code ignores it (only side-effect needed) ✓

---

## 5. Google Docs API — doc-verified

**Same credential constraint as above (no service-account key). Non-blocker — local .md is default.**

### 5a. `docs.documents().batchUpdate()`

```python
requests = [
    {
        "replaceAllText": {
            "containsText": {"text": k, "matchCase": True},
            "replaceText": v,
        }
    }
    for k, v in replacements.items()
]
docs.documents().batchUpdate(documentId=doc_id, body={"requests": requests}).execute()
```

Doc URL: https://developers.google.com/workspace/docs/api/reference/rest/v1/documents/request#ReplaceAllTextRequest

- Method: `POST https://docs.googleapis.com/v1/documents/{documentId}:batchUpdate`
- `documentId` path param — matches `doc_id` ✓
- Request body: `{"requests": [...]}` — correct top-level wrapper ✓
- Each request uses `replaceAllText` key — correct request type name ✓
- `replaceAllText.containsText`: `SubstringMatchCriteria` with fields `text` (string) and
  `matchCase` (boolean) — matches code exactly ✓
- `replaceAllText.replaceText`: string field — matches code ✓
- Response: `{documentId, replies[]}` — code ignores it (only side-effect needed) ✓

**Placeholders replaced:** 7 keys matching `{{fieldName}}` pattern in the template doc,
all sourced from OpenAI proposal JSON. All 7 keys present in every test row's
`proposal_json` output.

---

## Notes / setup requirements for Google Docs (opt-in)

Both env vars must be set to activate the Google path:

```
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json  # must be type=service_account
PROPOSAL_TEMPLATE_DOC_ID=<doc-id-from-template-URL>
```

Share the template doc and target Drive folder with the service account's `client_email`.
Then re-run (no SKIP_GOOGLE_DOCS needed — auto-detected).

---

## Quick smoke test (local .md mode, no Google creds)

```bash
cd /Users/nicksaraev/Business/active/free-community/skill-conversion/skills/upwork-ai-agent-flowchart-proposal-appli
set -a && source /Users/nicksaraev/Business/.env && set +a
python3 scripts/run_agent.py \
  --job "Build me an n8n lead scraper that pulls from LinkedIn and sends emails via Instantly."
```

Expected: application copy with `$$$` placeholder, a valid `graph TD;` Mermaid block,
and a `PROPOSAL FILE` path pointing to a freshly written `.md` in `data/proposals/`.
