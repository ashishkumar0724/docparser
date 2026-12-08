# Security gate and content gate - design

## 1. Goals

1. **Before anything is parsed**, every upload is inspected; malicious or unsafe files are refused and never reach
   the parsers, OCR or disk outside quarantine.
2. **Every attempt is recorded** (allowed, blocked, needs-password, rejected) in a tamper-evident audit log.
3. **Password-protected files** are detected; with a password the user supplies they are decrypted, re-scanned, then processed.
4. **Provenance**: extract metadata, recognise the generating system, flag signs of editing or tampering.
5. **Only real documents** (ID cards, statements, slips, forms, invoices, certificates, letters, agreements) are
   processed. Articles, essays, book/chapter summaries, blog/news text are refused.

## 2. Principles

* **Cheapest check first, fail fast.** Bytes-only checks run before anything is parsed; parsers run last, and only in a sandbox.
* **The parent process never trusts a parser.** Everything that touches complex formats (pypdf, pdfium, Pillow,
  zip/XML) runs in a separate, resource-limited, network-less process (the *worker*). The worker returns **facts**
  (JSON); the **rules** that turn facts into findings live in the parent, are pure functions, and are unit-tested
  without a subprocess.
* **Scan exactly what you process.** The upload is streamed once into quarantine (size-capped, hashed while
  copying); all scans and the later parse use that same copy, so there is no time-of-check/time-of-use gap.
* **Explainable verdicts.** Every finding has a code, severity, weight and plain-language detail; the verdict is
  a sum, not a black box. Nothing blocks silently.
* **Escalate, don't always pay.** The content gate uses free rules first; a local chat model is consulted only in
  the grey zone.

## 3. Admission pipeline

```
upload ─► quarantine copy (size cap, SHA-256)
  │         │ known-bad hash (deny list / earlier block)?  ─────────────────────────────► BLOCK
  ▼
 S1 bytes-only      extension allow-list · magic-byte type · mismatch/double extension · polyglot
                    · executable signatures · trailing data after EOF · EICAR · optional ClamAV
  ▼
 S2 worker (sandbox) inspect: zip central directory (bombs, overlap, traversal, encrypted, macros, external
                    refs), PDF object walk incl. object streams (JS, Launch, OpenAction, embedded files, XFA,
                    JBIG2), image header (pixel bomb, frames), metadata, signatures, "can it be opened/rendered?"
  ▼
 encrypted? ── no password / wrong ─► NEEDS_PASSWORD (not an attack; UI asks)
           └─ password works ─► worker decrypts to a new file ─► S1+S2 again on the decrypted copy
  ▼
 rules: facts ─► findings ─► score ─► CLEAN | SUSPICIOUS | MALICIOUS ─► policy ─► ALLOW | BLOCK
  ▼
 audit log (hash-chained SQLite) ── always, for every outcome
  ▼
 admitted copy ─► existing pipeline (cache, profile, classify, ...)
```

### Verdicts and policy

| Verdict | Trigger | `balanced` (default) | `strict` | `permissive` |
|---|---|---|---|---|
| MALICIOUS | any blocking finding (executable payload, macro, `/Launch`, zip bomb, path traversal, parser crash, known-bad hash) or score >= 60 | block | block | block |
| SUSPICIOUS | score 25-59 | allow, shown as warning | block | allow |
| CLEAN | score < 25 | allow | allow | allow |

Parser crash / timeout / out-of-memory **inside the sandbox is itself a blocking finding**: a file that can
crash a parser must never reach the same parser in the main process.

### What "sandbox" means here (and does not)

The worker is a locked-down child process: isolated interpreter (`python -I`), empty temp working directory,
scrubbed environment (no proxy variables, no secrets), CPU/memory/file-size limits (`RLIMIT_*` on POSIX plus a
cross-platform memory watchdog), a hard wall-clock timeout, its own process group (killed as a unit) and, when the
OS allows it, **no network** (bubblewrap or an unprivileged network namespace). The achieved level is recorded in
every report (`bwrap`, `netns`, `limits-only`).

It is a *containment and static-analysis* sandbox. It does **not** detonate documents in a VM and watch behaviour,
and it has no signature database of its own beyond a few high-confidence patterns. For signature coverage it calls
ClamAV when installed (`clamscan`/`clamdscan`), and it supports a local SHA-256 deny list.

## 4. Passwords

* Detection: PDF `/Encrypt`; OOXML wrapped in an OLE `EncryptedPackage`.
* PDFs whose *user* password is empty (restrictions only) are opened automatically and re-saved without encryption.
* Otherwise the user supplies the password (UI prompt, `--password`, or a list of candidates they own).
  Passwords travel to the worker over stdin, are never written to disk, argv, logs or the audit log.
* **No cracking.** There is no dictionary or brute-force attack; removing a password requires knowing it.
* The decrypted copy is **scanned again**: encryption can hide a payload from the first scan.

## 5. Provenance (metadata and generator fingerprints)

The worker extracts PDF Info/XMP, EXIF, OOXML core properties and PDF structure traits (incremental updates,
signatures, whether a signature still covers the whole file). The parent then:

1. maps Producer/Creator/Software to a **generator category**: `report_engine` (system-generated),
   `office_suite`, `editor`, `converter`, `scanner`, `camera`, `unknown`;
2. flags **tamper signals**: edited by a general PDF/image editor, modified after creation, saved incrementally
   after a digital signature, dates in the future, producer/creator mismatch;
3. after classification, compares against **expectations for the document type** (a "bank statement" produced in
   Word or Canva is suspicious; a PAN card photo with camera EXIF is normal);
4. compares against **learned issuer fingerprints**: `docparse fingerprint learn genuine.pdf --issuer "..."` records
   the generator traits of a document you know is genuine; later uploads are scored against them.

Built-in knowledge is deliberately generic. Specific banks' internal generator strings are not guessed;
they are learned from your own genuine samples. Provenance findings flag documents for review; they never block on their own.
A cryptographic signature is checked for **coverage** (modified after signing?), not validated against a trust chain.

## 6. Audit log

Append-only SQLite (`<output>/_security/audit.sqlite3`). One event row per step (`admission`, `content_gate`,
`processed`, `error`) tied to an `attempt_id`. Each row stores `prev_hash` and `hash = SHA-256(prev_hash || canonical row)`,
so editing or deleting a past row breaks the chain; `docparse audit verify` detects it. Stored: timestamp, sanitised
file name, SHA-256, size, detected type, verdict, score, findings, source (ui/cli/api), OS user. Never stored: file
contents, passwords. Anyone with write access to the database *and* the code can rebuild the chain; export
`audit head` to an external place to anchor it.

## 7. Content gate - "is this really a document?"

Stages, cheapest first:

1. **Features** (pure Python, microseconds): label:value density, table-like lines, numeric/date/ID-token density,
   official-vocabulary rate, average line/sentence length, long-paragraph ratio, stop-word rate, narrative and
   essay markers ("chapter", "in conclusion", "the author"...), word count.
2. **Score**: a transparent linear model produces `document_score` and `prose_score`; every contribution is listed
   as a reason. A confidently classified ID card or statement short-circuits, *unless* the text is clearly prose
   (an article *about* PAN cards must not pass because it says "PAN").
3. **Grey zone only -> local chat model** (default `qwen2.5:3b` via Ollama): a constrained-JSON classification of
   the first ~2000 characters (`category`, `is_document`, `confidence`). If the model is unavailable the
   configured fallback applies (`allow` with a warning, or `block`).
4. Runs **before** the expensive parse when text is available cheaply (text layer / RapidOCR); otherwise right after
   parsing, in which case the generated outputs of a rejected file are deleted.

Calibrated on a small hand-written corpus (`tests/content_corpus.py`: 15 documents, 10 articles incl. articles *about* PAN
cards and bank statements); thresholds live in `ContentGateConfig` and every rejection shows its reasons. The corpus was
used for tuning, so treat its 100% as optimistic and re-check on your own files.

Scores (0..1): `document` = 0.40 structure (label:value, table, clause lines) + 0.25 dates/amounts/ID tokens + 0.25 paperwork
phrases + 0.10 official vocabulary; `prose` = 0.30 long paragraphs + 0.30 essay/story wording + 0.25 long sentences +
0.10 pronouns + 0.10 headings (+0.10 when there are no fields at all). Decision: prose >= 0.60 and document < 0.40 -> reject;
document >= 0.45 and prose < 0.50 -> accept; large gap either way -> decide; else grey zone -> chat model -> fallback.

## 8. Integration order in `DocumentPipeline.process`

security admit -> (blocked | needs_password return) -> cache -> profile -> classify -> content gate (pre-parse if text is
available, else right after parsing) -> parse -> provenance assessment -> report + audit (`admission`, `content_gate`,
`processed` / `error`). A rejected file's generated outputs and admitted copy are deleted; the audit row remains.
