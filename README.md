# docparser

Local document **classification + parsing** with a Streamlit GUI. Everything runs on your machine:
upload a document, it is classified (Aadhaar / PAN / Voter ID / bank statement / salary slip / other), then
sent to the cheapest engine that can read it correctly.

```
upload ─► profile (per page: native text layer? scanned?) ─► classify (text layer or RapidOCR, page 1-2)
          │
          ├─ simple ID card (Aadhaar, PAN, Voter ID)
          │     rule-based field extraction (checksum-validated)  ── fields weak/missing? ──► re-read with GLM-OCR, merge
          │
          └─ everything else (bank statement, salary slip, unknown, spreadsheets, office files)
                native pages ─► DocVortex (pdfplumber / pandas fallback)
                scanned pages ─► GLM-OCR via local Ollama      (mixed PDFs: per-page, stitched in order)
                └─► tables · key-values · metadata ─► dual verification ─► md + json on disk
```

Native documents never touch Ollama; RapidOCR only loads when a scanned page has to be read.

## Setup (uv)

```bash
# uv:  https://docs.astral.sh/uv/   (curl -LsSf https://astral.sh/uv/install.sh | sh)
cd docparser
uv sync --extra docvortex        # creates .venv and installs everything (drop --extra to skip DocVortex)

# Ollama is a system app, not a Python package: https://ollama.com
uv run docparse pull-model       # starts `ollama serve` if needed, pulls glm-ocr:q8_0 (one time)
uv run docparse doctor --deep    # checks every dependency, loads RapidOCR models, checks Ollama + model
uv run docparse ui               # Streamlit GUI on http://localhost:8501
```

`doctor --deep` is worth running once with network access: RapidOCR may need to set up its models on first use, and
you want that to happen now rather than during the first upload. After that, everything works offline.

## Usage

GUI: upload one or more files → **Process documents**. ID numbers are masked on screen by default
(sidebar toggle reveals them); the files on disk always hold the full values.

CLI:

```bash
uv run docparse classify card.jpg statement.pdf          # type only, fast, writes nothing
uv run docparse parse card.jpg statement.pdf -o out/     # classify + extract/parse
uv run docparse parse slip.pdf --route ocr --workers 2   # force GLM-OCR; 2 parallel requests
uv run docparse parse aadhaar.png --show-sensitive       # print unmasked numbers
```

Python:

```python
from docparser import DocumentPipeline, PipelineConfig
res = DocumentPipeline(PipelineConfig.from_env()).process("pan.jpg")
res.doc_type, res.id_fields["fields"]["pan_number"]["value"]
```

Environment overrides: `DOCPARSER_OUTPUT`, `DOCPARSER_OLLAMA_HOST` (or `OLLAMA_HOST`), `DOCPARSER_OCR_MODEL`.

## Output (`parsed_output/<name>__<hash>/`)

| File | When |
|---|---|
| `classification.json` | always (type, confidence, per-type scores, evidence) |
| `id_fields.json` | ID cards: fields with confidence + source, missing fields, `needs_review` |
| `document.md`, `tables_only.*`, `basic_info.*`, `combined_document.*`, `metadata_evidence.json` | complex documents |
| `dual_verification_report.json` | every value checked against the source text |
| `pipeline_report.json` | route taken, fallbacks, warnings, timings, per-page OCR stats |

Results are cached by file hash + settings; changing a setting that affects output re-processes the file.
**Privacy:** outputs and `parsed_output/_uploads/` contain personal data in clear text. They are git-ignored; delete them when done.

## Layout

```
src/docparser/
  config.py            typed settings (routing / glm / fast_ocr / classifier), env overrides, cache key
  models.py            plain dataclasses shared by all modules
  pipeline.py          DocumentPipeline: orchestration, routing, self-healing fallbacks
  routing/profiler.py  file kind + per-page native/scanned detection (magic bytes over extension)
  classification/      rules.py = declarative registry of document types · classifier.py = scorer
  engines/             native.py (DocVortex+fallbacks) · fast_ocr.py/fast_text.py (RapidOCR / text layer)
                       glm_ocr.py + ollama_client.py (GLM-OCR) · imaging.py
  extraction/          ids.py (Aadhaar/PAN/EPIC extractors) · validators.py (Verhoeff, PAN, EPIC) · masking.py
  structure/           tables.py · basic_info.py · metadata.py   (markdown → tables / key-values / fields)
  verification.py      checks extracted values against the source
  outputs.py           writes md/json
  ui/app.py            Streamlit app          cli.py  `docparse` command          health.py  `doctor` checks
tests/                 pytest, no models or network needed (scripted fake OCR engines)
```

## Adding a document type

1. Append a `DocTypeSpec` (keywords + optional validated patterns) to `DOC_TYPES` in `classification/rules.py`.
   Use `tier="simple"` for small ID-style cards, `tier="complex"` for table-heavy documents.
2. For a simple card, write `extract_<type>(text) -> IdExtraction` in `extraction/ids.py` and register it in `EXTRACTORS`
   (+ `REQUIRED`), and add its sensitive fields to `extraction/masking.py`.
3. Add a test in `tests/test_classifier.py` / `tests/test_id_extraction.py`.

## Tuning

All thresholds live in `config.py`: `routing.*` (what counts as scanned), `classifier.min_confidence`,
`classifier.escalate_below` (when a weak ID read is re-done by GLM-OCR), `glm.*` (resolution, context, retries, workers).

## Tests

```bash
uv run pytest
```

The suite drives the real pipeline with synthetic PDFs/images and scripted stand-ins for RapidOCR and GLM-OCR. It does
not load the actual OCR models or DocVortex, so accuracy on your real scans has to be judged on your own sample documents.
