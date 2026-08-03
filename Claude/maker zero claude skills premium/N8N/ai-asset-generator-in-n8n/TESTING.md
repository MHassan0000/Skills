# TESTING.md — AI Asset Generator in n8n

Tested: 2026-07-03 (initial run) + 2026-07-03 final-pass review. Tester: automated subagent.

---

## 1. Compile check

```
python3 -m py_compile scripts/generate_asset.py  → OK
python3 -m py_compile scripts/io_store.py         → OK
python3 -m py_compile scripts/upscale.py          → OK
```

**Result: PASS**

---

## 2. End-to-end CSV run (SKILL_STORE unset)

Command:
```bash
unset SKILL_STORE
python3 scripts/generate_asset.py --batch --input data/input.csv --output data/output.csv
```

Input: `data/input.csv` — 4 jobs (logo, style_guide, gradient, edit).

Bugs found and fixed before final run (see section 5):
- `response_format` param rejected by gpt-image-1 (removed)
- `1792x1024` size rejected (corrected to `1536x1024` in input.csv and SKILL.md)
- Wikipedia reference URL returns 400 (replaced with `https://httpbin.org/image/png`)
- `sys.exit()` in `_post_multipart` / `_post_json` crashed the batch instead of writing an error row (changed to `raise RuntimeError`)
- `Content-Type: application/octet-stream` rejected by `/v1/images/edits`; fixed to auto-detect from extension (defaults `image/png`)

Final run output:
```
[job001] Generating logo...
  Saved: data/outputs/job001.png
[job002] Generating style_guide...
  Saved: data/outputs/job002.png
[job003] Generating gradient...
  Saved: data/outputs/job003.png
[job004] Generating edit...
  Saved: data/outputs/job004.png

Done. Results written to data/output.csv
```

`data/output.csv` after run:
```
job_id,asset_type,prompt,local_path,status,error
job001,logo,"Minimal logo for a specialty coffee brand called Ember Roast...",data/outputs/job001.png,ok,
job002,style_guide,"Brand style guide for a B2B SaaS startup called Stackly...",data/outputs/job002.png,ok,
job003,gradient,"Mesh gradient background for a landing page...",data/outputs/job003.png,ok,
job004,edit,"Add a subtle warm glow around the edges...",data/outputs/job004.png,ok,
```

PNG files produced: job001.png (968 KB), job002.png (1.5 MB), job003.png (1.6 MB), job004.png (1.2 MB).

**Result: PASS**

---

## 3. API nodes — live tested (key present)

### 3a. OpenAI — images/generations (gpt-image-1, logo / style_guide / gradient without reference)

- Endpoint: `POST https://api.openai.com/v1/images/generations`
- Auth: `Authorization: Bearer $OPENAI_API_KEY`
- Request: `{"model":"gpt-image-1","prompt":"...","n":1,"size":"1024x1024","quality":"low"}`
- Response: `{"data":[{"b64_json":"..."}]}` — `b64_json` key confirmed present via live call
- Live call result: all three of job001, job002, job003 returned valid base64 PNG data
- **Result: PASS (live)**

### 3b. OpenAI — images/edits (gpt-image-1, edit with reference image)

- Endpoint: `POST https://api.openai.com/v1/images/edits`
- Auth: `Authorization: Bearer $OPENAI_API_KEY`
- Request: multipart/form-data with fields `model`, `prompt`, `size` and file field `image[]` (Content-Type: `image/png`)
- Response: `{"data":[{"b64_json":"..."}]}`
- Live call result: job004 returned valid base64 PNG data
- **Result: PASS (live)**

---

## 4. API nodes — doc verified (no key present)

### 4a. Replicate — google/upscaler predictions (`upscale.py`, `generate_asset.upscale_image`)

**Key absent:** `REPLICATE_API_KEY` not set in `.env`. Not live-tested.

Doc source: https://replicate.com/docs/reference/http  
Model schema source: https://replicate.com/google/upscaler (OpenAPI schema embedded in page, version `5981c9b9...`)

| Item | Code | Docs | Match |
|---|---|---|---|
| Endpoint | `POST https://api.replicate.com/v1/models/google/upscaler/predictions` | `POST https://api.replicate.com/v1/models/{model_owner}/{model_name}/predictions` | YES |
| Auth header | `Authorization: Bearer {key}` | `Authorization: Bearer {API_TOKEN}` | YES |
| Content-Type | `application/json` | `application/json` | YES |
| Prefer header | `Prefer: wait=60` | `Prefer: wait=n` (n=1-60) | YES (fixed from `wait` to `wait=60`) |
| Request body | `{"input":{"image":url,"upscale_factor":"x2"}}` | `input.image` (required, URI), `input.upscale_factor` (enum: `"x2"`,`"x4"`, default `"x2"`) | YES |
| Response output field | handles `str` or `list` | `output` is a single URI string (`"type":"string","format":"uri"`) | YES (fixed — original code did `list[0]` on a string) |

Bug found and fixed: original code did `resp.get("output", [])` then `outputs[0]`, which would return the first character of the URL string. Fixed to `isinstance(output_val, str)` branch first.

**Result: PASS (doc-verified)**

---

## 5. Bugs fixed during testing

| # | File | Bug | Fix |
|---|---|---|---|
| 1 | `generate_asset.py` | `"response_format":"b64_json"` causes HTTP 400 — gpt-image-1 does not accept this param (returns b64_json by default) | Removed the field from both `generate_logo` and `generate_with_reference` payloads |
| 2 | `generate_asset.py`, `_post_multipart` | Image uploaded with `Content-Type: application/octet-stream`; OpenAI rejects with "unsupported mimetype" | Auto-detect MIME from filename extension; default to `image/png` |
| 3 | `generate_asset.py`, `_post_json` / `_post_multipart` | HTTP errors call `sys.exit()` which raises `SystemExit` (BaseException), not caught by `except Exception` in `run_job` — kills entire batch | Changed to `raise RuntimeError(...)` so errors are caught per-job and written to output.csv |
| 4 | `upscale.py` | Same `sys.exit()` pattern | Changed to `raise RuntimeError(...)` |
| 5 | `generate_asset.py`, `upscale_image()` | `resp.get("output",[])` then `outputs[0]` returns first char of a string URL (per model schema, `output` is a URI string not a list) | Added `isinstance` check: handles both str and list |
| 6 | `upscale.py` | Same output parsing bug | Same fix |
| 7 | `generate_asset.py`, `upscale_image()` | `"Prefer":"wait"` missing required numeric suffix | Changed to `"Prefer":"wait=60"` |
| 8 | `upscale.py` | Same Prefer header bug | Changed to `"Prefer":"wait=60"` |
| 9 | `data/input.csv` | `1792x1024` not a valid gpt-image-1 size; valid sizes are `1024x1024`, `1536x1024`, `1024x1536`, `auto` | Changed job003 size to `1536x1024` |
| 10 | `data/input.csv` | Wikipedia reference image URL returns 400 | Replaced with `https://httpbin.org/image/png` |
| 11 | `SKILL.md` | Documents `1792x1024` as valid landscape size | Corrected to `1536x1024`; `1024x1792` → `1024x1536` |
| 12 | `generate_asset.py`, `_openai_headers()` | `sys.exit()` on missing key raises `SystemExit` (BaseException); not caught by `except Exception` in `run_job`, crashes the full batch | Changed to `raise RuntimeError(...)` |
| 13 | `generate_asset.py`, `upscale_image()` | Same `sys.exit()` pattern for missing `REPLICATE_API_KEY` | Changed to `raise RuntimeError(...)` |

---

## 6. Not tested / out of scope

- **Google Sheets mode** (`SKILL_STORE=sheets`): `GOOGLE_APPLICATION_CREDENTIALS` is present in `.env` but no test Sheet URL was configured. The `gspread` import path in `io_store.py` is correct; this path is not exercised in CSV mode (the default).
- **Google Drive upload/share**: explicitly skipped in the converted skill (files saved locally). No code path exists for it.
- **Replicate upscale live call**: `REPLICATE_API_KEY` not present; doc-verified instead (section 4a).

---

## Verdict

| Check | Result |
|---|---|
| py_compile all scripts | PASS |
| CSV end-to-end (all 4 jobs, data/output.csv produced) | PASS |
| OpenAI images/generations — live | PASS |
| OpenAI images/edits — live | PASS |
| Replicate google/upscaler — doc verified with URL | PASS |

**Overall: PASS** (after 13 bugs fixed; 11 in initial pass, 2 in final-pass review)
