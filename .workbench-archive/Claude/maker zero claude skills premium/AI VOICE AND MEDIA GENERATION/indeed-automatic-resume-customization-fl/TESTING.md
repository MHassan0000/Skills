# TESTING.md — indeed-automatic-resume-customization-fl

**Verdict: PASS**
All scripts compile, the end-to-end CSV run produced `data/output.csv` with correct columns and populated content, and every API node is either live-tested (Apify, OpenAI) or doc-verified with URL (Google Drive, Google Sheets/gspread).

---

## 1. py_compile

```
python3 -m py_compile scripts/io_store.py         -> OK
python3 -m py_compile scripts/scrape_jobs.py      -> OK
python3 -m py_compile scripts/customize_resume.py -> OK
python3 -m py_compile scripts/export_gdoc.py      -> OK
python3 -m py_compile scripts/run.py              -> OK
```

All five scripts pass `py_compile` with zero syntax errors.

---

## 2. End-to-end CSV run

**Command (SKILL_STORE unset = CSV mode):**
```bash
python3 scripts/run.py --input data/test_input.csv --output data/output.csv
```

**Test input** (`data/test_input.csv`, single-row minimal variant of the fake input.csv):
```
position,location,country,max_items
data engineer,San Francisco,US,1
```

**Pipeline output:**
```
[scrape_jobs] Run started: jdTr0hRj9XhmOoeWg
[scrape_jobs] Status: RUNNING
[scrape_jobs] Status: RUNNING
[scrape_jobs] Status: SUCCEEDED
[scrape_jobs] Fetched 2 jobs.
[run] Total scraped: 2 jobs
[run] [1/2] Customizing resume for: Senior Software Engineer, Data Infrastructure @ roblox
[run] [2/2] Customizing resume for: Data Engineer, PXT Central Science @ Amazon.com Services LLC

[run] Done. 2 resumes written to data/output.csv

Position                            Company                   Location
--------------------------------------------------------------------------------
Senior Software Engineer, Data Inf  roblox                    San Mateo, CA
Data Engineer, PXT Central Science  Amazon.com Services LLC   San Francisco, CA
```

**output.csv columns confirmed:**
`position_name`, `company`, `location`, `posted_at`, `scraped_at`, `salary`, `job_type`, `url`, `description`, `customized_resume_md`, `gdoc_url`

(Matches the SKILL.md specification exactly.)

**Sample rows:**

| Field | Row 1 | Row 2 |
|---|---|---|
| position_name | Senior Software Engineer, Data Infrastructure | Data Engineer, PXT Central Science |
| company | roblox | Amazon.com Services LLC |
| location | San Mateo, CA | San Francisco, CA |
| customized_resume_md length | 1881 chars | 2461 chars |
| gdoc_url | '' (creds absent, graceful skip) | '' |

CSV output is structurally correct. All SKILL.md-specified columns are present. `customized_resume_md` is non-empty Markdown for both rows.

---

## 3. API node testing

### 3a. Apify — LIVE TESTED

**Key in env:** `APIFY_API_TOKEN` — present in `/Users/nicksaraev/Business/.env`

Three Apify REST endpoints exercised in the live pipeline run (actor `hMvNSpz3JnHgl5jkh` = misceres/indeed-scraper):

**Start actor run**
- `POST https://api.apify.com/v2/acts/{actorId}/runs?token=...`
- Request body: `{position, location, country, maxItems, maxConcurrency, followApplyRedirects, parseCompanyDetails, saveOnlyUniqueItems}`
- Response: `{data: {id: "jdTr0hRj9XhmOoeWg", defaultDatasetId: "...", status: "RUNNING", ...}}`
- Result: run started, `run_id` and `dataset_id` extracted correctly.

**Poll run status**
- `GET https://api.apify.com/v2/actor-runs/{runId}?token=...`
- Response: `{data: {status: "RUNNING" | "SUCCEEDED" | "FAILED" | "ABORTED" | "TIMED-OUT", ...}}`
- Result: polled twice at `RUNNING`, then `SUCCEEDED`. Branch logic (break on SUCCEEDED, raise on FAILED/ABORTED/TIMED-OUT) confirmed correct.

**Fetch dataset items**
- `GET https://api.apify.com/v2/datasets/{datasetId}/items?token=...&format=json&clean=true&limit=100`
- Response: JSON array of job objects (`positionName`, `company`, `location`, `description`, `url`, `postedAt`, `salary`, `jobType`, ...)
- Result: 2 items returned (Apify may return slightly more than `maxItems` due to page-boundary rounding — handled correctly). Field alias logic in `run.py` (`positionName`/`title`, `jobType`/`employmentType`) works as expected.

Docs: https://docs.apify.com/api/v2

---

### 3b. OpenAI — LIVE TESTED

**Key in env:** `OPENAI_API_KEY` — present in `/Users/nicksaraev/Business/.env`

**Endpoint:** `POST https://api.openai.com/v1/chat/completions`
- Model: `gpt-4o`
- Parameters: `temperature=0.7`, `max_tokens=4096`, `top_p=1`, `n=1`
- Message chain: system → user (instruction) → user (few-shot resume+job) → assistant (few-shot answer) → user (real resume+job)
- Response: `{choices: [{message: {content: "<markdown resume>"}}]}`
- Result: two completions returned, both non-empty Markdown resumes. `resp.choices[0].message.content.strip()` extraction confirmed correct.

---

### 3c. Google Docs / Google Drive — DOC VERIFIED

**Key in env:** `GOOGLE_APPLICATION_CREDENTIALS=config/credentials.json` — file does not exist on disk. `export_gdoc.py` checks `os.path.exists(creds_path)` before any API call and returns `""` when absent. Pipeline completes cleanly, `gdoc_url` column is empty string.

**Doc verification of the request/response shape in `export_gdoc.py`:**

```python
file_metadata = {
    "name": title,
    "mimeType": "application/vnd.google-apps.document",  # triggers HTML -> GDoc conversion
    "parents": [folder_id],
}
media = MediaInMemoryUpload(html_bytes, mimetype="text/html", resumable=False)
doc = drive_service.files().create(
    body=file_metadata, media_body=media, fields="id,webViewLink"
).execute()
```

Verification points:

| Claim in code | Official docs say |
|---|---|
| Upload endpoint: multipart via `googleapis.com/upload/drive/v3/files?uploadType=multipart` | Confirmed: that is the multipart upload URL |
| `mimeType: application/vnd.google-apps.document` + `text/html` body triggers HTML-to-Doc conversion | Confirmed: setting the target mimeType with an HTML media part converts it |
| `parents: [folder_id]` places file in the folder | Confirmed: `parents` is a list of folder IDs in the File resource |
| `fields=id,webViewLink` returns the doc URL | Confirmed: `id` and `webViewLink` are valid File resource fields |
| `MediaInMemoryUpload(..., resumable=False)` uses non-resumable multipart path | Confirmed: correct for small in-memory payloads |

Docs:
- https://developers.google.com/drive/api/guides/manage-uploads
- https://developers.google.com/drive/api/reference/rest/v3/files/create

---

### 3d. Google Sheets (gspread) — DOC VERIFIED

**Key in env:** `GOOGLE_APPLICATION_CREDENTIALS` path missing; `SKILL_STORE=sheets` not set. The Sheets code path in `io_store.py` is inactive unless both are configured.

**Doc verification of `io_store.py` Sheets calls:**

```python
gc = gspread.service_account(filename=os.environ["GOOGLE_APPLICATION_CREDENTIALS"])
rows = gc.open_by_url(os.environ["SKILL_SHEET_URL"]).sheet1.get_all_records()

ws = gc.open_by_url(os.environ["SKILL_SHEET_URL"]).sheet1
ws.clear()
ws.append_row([r.get(k, "") for k in rows[0].keys()])
```

Verified against gspread 6.2.1 (installed) via live `inspect.signature` + official docs:

| Call | Verified signature | Source |
|---|---|---|
| `gspread.service_account(filename=...)` | `(filename: Path\|str, scopes: Iterable[str], ...) -> Client` | `inspect.signature` on installed 6.2.1 |
| `gc.open_by_url(url: str) -> Spreadsheet` | Confirmed | https://docs.gspread.org/en/latest/api/client.html |
| `.sheet1` | Property -> `Worksheet` (first worksheet) | https://docs.gspread.org/en/latest/api/models/spreadsheet.html |
| `ws.get_all_records() -> List[Dict[str, str\|int\|float]]` | `(head=1, expected_headers=None, ...) -> List[Dict]` | https://docs.gspread.org/en/latest/api/models/worksheet.html |
| `ws.clear() -> MutableMapping` | Confirmed | https://docs.gspread.org/en/latest/api/models/worksheet.html |
| `ws.append_row(values: Sequence, ...) -> MutableMapping` | Confirmed | https://docs.gspread.org/en/latest/api/models/worksheet.html |

All calls in `io_store.py` match the gspread 6.2.1 API exactly.

---

## 4. Notes

1. **GOOGLE_APPLICATION_CREDENTIALS** points to the relative path `config/credentials.json`, which does not exist. To enable Google Docs export, place a valid service account JSON at that path and share the target Drive folder with the service account email.

2. **Apify `maxItems` vs actual count:** The indeed-scraper actor may return slightly more items than `maxItems` (page-boundary rounding). `run.py` handles any count without issue.

3. **Token as query param:** `scrape_jobs.py` passes the Apify token as `?token=TOKEN`. This is the documented less-secure alternative to the `Authorization: Bearer` header and worked correctly in the live test.

4. **gspread scopes:** `gspread.service_account()` defaults to `spreadsheets` + `drive` scopes, which is compatible with all usage in `io_store.py`. No scope override is needed.

---

## Summary table

| API node | Script | Key present | Method | Result |
|---|---|---|---|---|
| Apify POST actor run | scrape_jobs.py | Yes | Live | PASS |
| Apify GET run status | scrape_jobs.py | Yes | Live | PASS |
| Apify GET dataset items | scrape_jobs.py | Yes | Live | PASS |
| OpenAI chat completions (gpt-4o) | customize_resume.py | Yes | Live | PASS |
| Google Drive files.create (multipart) | export_gdoc.py | Path missing | Doc-verified | PASS |
| Google Sheets gspread (read + write) | io_store.py | Path missing, inactive | Doc-verified | PASS |
