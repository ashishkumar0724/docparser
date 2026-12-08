"""Streamlit GUI.  Launch with:  uv run docparse ui   (or: uv run streamlit run src/docparser/ui/app.py)

Everything runs locally: classification uses RapidOCR / the PDF text layer, complex documents use
DocVortex or GLM-OCR through your local Ollama server. Nothing is uploaded anywhere.
"""
from __future__ import annotations

import json
import shutil
import uuid
from pathlib import Path
from typing import Any, Dict, List

import streamlit as st

from docparser.config import PipelineConfig
from docparser.extraction.masking import mask_value
from docparser.health import run_checks
from docparser.pipeline import DocumentPipeline
from docparser.utils import safe_name

ACCEPTED = ["pdf", "png", "jpg", "jpeg", "tif", "tiff", "bmp", "webp",
            "xlsx", "xls", "xlsm", "csv", "tsv", "docx", "pptx", "txt", "md"]
TYPE_ICON = {"aadhaar": "🪪", "pan": "💳", "voter_id": "🗳️", "bank_statement": "🏦",
             "salary_slip": "💰", "unknown": "📄"}

st.set_page_config(page_title="Document Parser", page_icon="📄", layout="wide")


# ---------------------------------------------------------------------------
# state / helpers
# ---------------------------------------------------------------------------
@st.cache_resource(show_spinner=False)
def get_pipeline(cfg_json: str) -> DocumentPipeline:
    """One pipeline per distinct config, kept alive across reruns (RapidOCR models stay loaded)."""
    return DocumentPipeline(PipelineConfig.from_json(cfg_json))


def read_json(path: str | None) -> Any:
    if not path or not Path(path).exists():
        return None
    return json.loads(Path(path).read_text(encoding="utf-8"))


def read_text(path: str | None) -> str:
    return Path(path).read_text(encoding="utf-8") if path and Path(path).exists() else ""


def sidebar_config() -> tuple[PipelineConfig, bool]:
    base = PipelineConfig.from_env()
    st.sidebar.header("Settings")
    cfg = base
    cfg.output_root = st.sidebar.text_input("Output folder", base.output_root)
    cfg.routing.force_route = st.sidebar.selectbox(
        "Parsing route", ["auto", "native", "ocr"],
        help="auto = classify first, then pick the best engine per document/page.")
    cfg.classifier.enabled = st.sidebar.toggle("Classify document first", True,
                                               help="Reads page 1 with RapidOCR / text layer.")
    cfg.classifier.escalate_to_glm = st.sidebar.toggle("Re-read weak ID cards with GLM-OCR", True)
    cfg.verify = st.sidebar.toggle("Verify output against source", True)
    cfg.use_cache = st.sidebar.toggle("Use cache", True)
    with st.sidebar.expander("GLM-OCR / Ollama"):
        cfg.glm.model = st.text_input("Model", base.glm.model)
        cfg.glm.host = st.text_input("Ollama host", base.glm.host)
        cfg.glm.workers = int(st.number_input("Parallel OCR requests", 1, 8, base.glm.workers))
    with st.sidebar.expander("Security & content checks", expanded=False):
        cfg.security.enabled = st.toggle("Scan every upload before processing", base.security.enabled,
                                         help="Zip bombs, malicious code, structure checks in a sandbox. Every attempt is logged.")
        cfg.security.policy = st.selectbox("Policy", ["balanced", "strict", "permissive"],
                                           index=["balanced", "strict", "permissive"].index(base.security.policy),
                                           help="strict also blocks 'suspicious' files; permissive only blocks clearly malicious ones.")
        cfg.content_gate.enabled = st.toggle("Only accept real documents", base.content_gate.enabled,
                                             help="Rejects articles, essays, chapter summaries, blog/news text.")
        cfg.content_gate.use_llm = st.toggle("Ask local chat model on borderline texts", base.content_gate.use_llm)
        cfg.content_gate.llm_model = st.text_input("Chat model", base.content_gate.llm_model)
        cfg.content_gate.uncertain_action = st.selectbox(
            "If undecided", ["allow", "block"], index=["allow", "block"].index(base.content_gate.uncertain_action),
            help="What to do when neither the rules nor the model can decide.")
    reveal = st.sidebar.toggle("Show full ID numbers", False,
                               help="Off by default: Aadhaar / PAN / EPIC numbers are masked on screen.")

    with st.sidebar.expander("System check"):
        if st.button("Run checks", key="run_checks"):
            for c in run_checks(cfg):
                icon = "✅" if c.ok else ("❌" if c.required else "⚠️")
                st.write(f"{icon} **{c.name}** - {c.detail}")
    return cfg, reveal


def stage_upload(uploaded, root: Path) -> Path:
    """Write the raw bytes to a private staging folder under a neutral name; the security gate sees the original
    name separately (`original_name=`), so a hostile file name never reaches the file system."""
    d = root / "_staging" / uuid.uuid4().hex[:12]
    d.mkdir(parents=True, exist_ok=True)
    dest = d / "upload.bin"
    dest.write_bytes(uploaded.getbuffer())
    return dest


def drop_staged(path: str) -> None:
    p = Path(path)
    if p.name == "upload.bin" and p.parent.parent.name == "_staging":
        shutil.rmtree(p.parent, ignore_errors=True)


# ---------------------------------------------------------------------------
# rendering
# ---------------------------------------------------------------------------
def render_summary(res) -> None:
    s, cls = res.summary, res.classification or {}
    cols = st.columns(5)
    label = cls.get("label", "Unknown")
    cols[0].metric("Document type", f"{TYPE_ICON.get(res.doc_type, '📄')} {label}")
    cols[1].metric("Classifier confidence", f"{cls.get('confidence', 0):.0%}")
    cols[2].metric("Route", res.route)
    cols[3].metric("Engine", s.get("engine") or "-")
    acc = s.get("overall_accuracy")
    cols[4].metric("Verification", f"{acc:.0f}%" if acc is not None else "off")
    st.caption(f"{s.get('pages') or '?'} page(s) · {s.get('total_seconds', '?')}s"
               + (" · served from cache" if res.cached else ""))


def render_id_fields(res, reveal: bool, key: str) -> None:
    data = res.id_fields
    if res.summary.get("needs_review"):
        missing = data.get("missing_required", []) + data.get("missing_expected", [])
        st.warning(f"Needs review - could not read: {', '.join(missing)}")
    rows = [{"Field": k.replace("_", " ").title(),
             "Value": v["value"] if reveal else mask_value(k, v["value"]),
             "Confidence": f"{v['confidence']:.0%}", "Source": v["source"]}
            for k, v in data["fields"].items()]
    st.dataframe(rows, hide_index=True)
    for n in data.get("notes", []):
        st.info(n)

    masked = {"document_type": res.doc_type,
              "fields": {k: mask_value(k, v["value"]) for k, v in data["fields"].items()}}
    c1, c2 = st.columns(2)
    c1.download_button("⬇ Fields (masked JSON)", json.dumps(masked, indent=2, ensure_ascii=False),
                       f"{key}_fields_masked.json", "application/json", key=f"dl_m_{key}")
    c2.download_button("⬇ Fields (full JSON)", json.dumps(data, indent=2, ensure_ascii=False),
                       f"{key}_fields.json", "application/json", key=f"dl_f_{key}")


def render_general(res, key: str) -> None:
    import pandas as pd
    combined = read_json(res.files.get("combined_json")) or {}
    basic = read_json(res.files.get("basic_json")) or {}
    tables = (read_json(res.files.get("tables_json")) or {}).get("tables", [])

    meta = combined.get("financial_metadata", {})
    t_meta, t_tables, t_kv, t_md = st.tabs(
        ["Key information", f"Tables ({len(tables)})", "Key-value pairs", "Markdown"])
    with t_meta:
        if meta:
            st.dataframe([{"Field": k.replace("_", " ").title(), "Value": v} for k, v in meta.items()],
                         hide_index=True)
        else:
            st.caption("No key fields detected.")
    with t_tables:
        if not tables:
            st.caption("No tables found.")
        for t in tables:
            pages = f" · pages {t['pages']}" if t.get("pages") else ""
            st.markdown(f"**Table {t['table_number']}** - {t['row_count']} rows × {t['column_count']} cols{pages}")
            st.dataframe(pd.DataFrame(t["data"]))
            if t.get("warnings"):
                with st.expander(f"{len(t['warnings'])} parsing warning(s)"):
                    st.json(t["warnings"])
    with t_kv:
        kvs = basic.get("key_value_pairs", [])
        if kvs:
            st.dataframe([{"Key": k["key"], "Value": k["value"]} for k in kvs],
                         hide_index=True)
        else:
            st.caption("No key-value pairs found.")
    with t_md:
        st.markdown(read_text(res.files.get("document_md")) or "_empty_")

    c1, c2 = st.columns(2)
    if res.files.get("combined_json"):
        c1.download_button("⬇ Combined JSON", read_text(res.files["combined_json"]),
                           f"{key}_combined.json", "application/json", key=f"dl_c_{key}")
    if res.files.get("document_md"):
        c2.download_button("⬇ Markdown", read_text(res.files["document_md"]),
                           f"{key}_document.md", "text/markdown", key=f"dl_d_{key}")


def render_details(res, key: str) -> None:
    with st.expander("Classification evidence"):
        cls = res.classification or {}
        st.write("Scores:", cls.get("scores", {}))
        st.write("Evidence:", ", ".join(cls.get("evidence", [])) or "-")
    rep = read_json(res.files.get("report")) or {}
    if rep.get("fallbacks") or rep.get("warnings"):
        with st.expander("Fallbacks & warnings"):
            for f in rep.get("fallbacks", []):
                st.write("↪", f)
            for w in rep.get("warnings", []):
                st.write("⚠️", w)
    ver = read_json(res.files.get("verification"))
    if ver:
        with st.expander("Verification report"):
            st.json(ver, expanded=False)
    with st.expander("Pipeline report"):
        st.json(rep, expanded=False)
    st.caption(f"Files on disk: `{res.out_dir}` (contain the full, unmasked values)")


def render_security(sec: Dict[str, Any]) -> None:
    if not sec:
        return
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Verdict", str(sec.get("verdict", "-")).upper())
    c2.metric("Risk score", sec.get("score", 0))
    c3.metric("Detected type", sec.get("detected_type", "-"))
    c4.metric("Isolation", sec.get("isolation", "-"))
    rows = [{"Severity": f["severity"], "Finding": f["title"], "Detail": f["detail"],
             "Kind": "advisory" if f.get("advisory") else ("BLOCKING" if f.get("blocking") else "scored")}
            for f in sec.get("findings", []) if f["severity"] != "info" or f.get("advisory")]
    if rows:
        st.dataframe(rows, hide_index=True)
    st.caption(f"SHA-256 `{sec.get('sha256', '')}` · attempt `{sec.get('attempt_id', '')}` - recorded in the audit log.")


def render_trust(res) -> None:
    """Security verdict, content-gate verdict and provenance of an accepted file."""
    sec, cg, prov = res.security or {}, res.content_gate or {}, res.provenance or {}
    if not (sec or cg or prov):
        return
    with st.expander("Safety & authenticity"):
        if sec:
            st.markdown(f"**Security scan:** {str(sec.get('verdict', '')).upper()} (score {sec.get('score', 0)}), "
                        f"isolation `{sec.get('isolation', '-')}`"
                        + (" · password removed" if sec.get("decrypted") else ""))
            render_security(sec)
        if cg:
            st.markdown(f"**Document check:** {cg.get('decision')} via {cg.get('method')} "
                        f"(document {cg.get('document_score', 0):.0%} / prose {cg.get('prose_score', 0):.0%})")
        if prov:
            st.markdown(f"**Generated by:** {prov.get('generator', 'unknown')} ({prov.get('generator_category', '-')})")
            for sig in prov.get("tamper_signals", []):
                st.write("⚠️", sig)
            for f in prov.get("findings", []):
                st.write("•", f["title"])
            with st.expander("Raw metadata"):
                st.json((sec or {}).get("metadata", {}), expanded=False)


def render_password_prompt(item: Dict[str, Any], idx: int) -> None:
    st.info("🔒 This file is password-protected. Enter the password to unlock and process it. "
            "The password is used once, in memory only - it is never saved or logged. (Passwords are not guessed or cracked.)")
    pw = st.text_input("Password", type="password", key=f"pw_{idx}")
    if st.button("Unlock & process", key=f"unlock_{idx}", disabled=not pw):
        st.session_state["unlock"] = {"idx": idx, "password": pw}
        st.rerun()


def render_audit(cfg: PipelineConfig) -> None:
    from docparser.security import AuditLog
    db = Path(cfg.output_root) / "_security" / "audit.sqlite3"
    st.subheader("Upload audit log")
    if not db.exists():
        st.info("No uploads recorded yet.")
        return
    log = AuditLog(db)
    f1, f2, f3, f4 = st.columns(4)
    decision = f1.selectbox("Decision", ["", "allow", "block", "needs_password"])
    verdict = f2.selectbox("Verdict", ["", "clean", "suspicious", "malicious", "unsupported"])
    text = f3.text_input("File name / hash contains")
    limit = int(f4.number_input("Rows", 10, 1000, 100))
    rows = log.attempts(limit=limit, decision=decision, verdict=verdict, text=text)
    st.dataframe([{"Time (UTC)": r["ts"][:19], "File": r["filename"], "Decision": r["decision"], "Verdict": r["verdict"],
                   "Score": r["score"], "Content check": r.get("content_decision") or "-", "Type": r.get("doc_type") or "-",
                   "Outcome": r.get("outcome") or "-", "Source": r["source"], "User": r["user"],
                   "SHA-256": r["sha256"][:16], "Why": "; ".join(r["reasons"][:2])} for r in rows], hide_index=True)
    c1, c2, c3 = st.columns(3)
    if c1.button("Verify log integrity"):
        v = log.verify()
        (st.success if v["ok"] else st.error)(
            f"Chain intact - {v['count']} events" if v["ok"] else f"TAMPERED at event {v['bad_seq']}: {v['reason']}")
    seq, h = log.head()
    c2.caption(f"Chain head (store externally to anchor): `{seq}:{h[:24]}…`")
    import tempfile
    with tempfile.TemporaryDirectory() as td:
        n = log.export_csv(Path(td) / "audit.csv")
        c3.download_button(f"⬇ Export CSV ({n})", (Path(td) / "audit.csv").read_bytes(), "upload_audit.csv", "text/csv")
    sel = st.text_input("Attempt id for full detail")
    if sel:
        st.json(log.events(sel.strip()), expanded=False)


def render_result(item: Dict[str, Any], reveal: bool, idx: int) -> None:
    res = item["result"]
    key = f"{idx}_{safe_name(Path(res.source).stem)}"
    if res.status == "blocked":
        st.error(f"🛑 Upload refused - {res.error}")
        render_security(res.security)
        return
    if res.status == "not_document":
        st.warning(f"📰 Not processed - {res.error}")
        cg = res.content_gate
        c1, c2, c3 = st.columns(3)
        c1.metric("Looks like a document", f"{cg.get('document_score', 0):.0%}")
        c2.metric("Looks like prose", f"{cg.get('prose_score', 0):.0%}")
        c3.metric("Decided by", cg.get("method", "-"))
        with st.expander("Why", expanded=True):
            for r in cg.get("reasons", []):
                st.write("•", r)
        return
    if res.status == "needs_password":
        render_password_prompt(item, idx)
        return
    if not res.ok:
        st.error(f"Failed: {res.error}")
        return
    render_summary(res)
    if res.id_fields:
        st.subheader("Extracted details")
        render_id_fields(res, reveal, key)
        if item.get("image"):
            with st.expander("Uploaded image"):
                st.image(item["image"])
        with st.expander("OCR text"):
            st.code(read_text(res.files.get("document_md")), language="markdown")
    else:
        render_general(res, key)
    render_details(res, key)
    render_trust(res)


# ---------------------------------------------------------------------------
# page
# ---------------------------------------------------------------------------
def run_one(pipe: DocumentPipeline, name: str, staged: Path, passwords=None):
    with st.status(f"Processing {name}", expanded=True) as status:
        pipe.on_event = lambda m: st.write(m)
        res = pipe.process(staged, original_name=name, passwords=passwords, source="ui")
        label = {"ok": "done", "blocked": "refused (security)", "not_document": "rejected (not a document)",
                 "needs_password": "password required"}.get(res.status, "failed")
        status.update(label=f"{name}: {label}", state="complete" if res.ok or res.status == "needs_password" else "error",
                      expanded=False)
    return res


def main() -> None:
    st.title("📄 Document Parser")
    st.caption("Upload Aadhaar / PAN / Voter ID cards, bank statements, salary slips or any document. "
               "Every file is security-checked first and must be a real document. 100% local.")
    cfg, reveal = sidebar_config()
    tab_main, tab_audit = st.tabs(["Process", "Audit log"])
    with tab_audit:
        render_audit(cfg)
    with tab_main:
        process_tab(cfg, reveal)


def process_tab(cfg: PipelineConfig, reveal: bool) -> None:
    root = Path(cfg.output_root)
    uploads = st.file_uploader("Upload documents", type=ACCEPTED, accept_multiple_files=True)
    run = st.button("Process documents", type="primary", disabled=not uploads)

    if run and uploads:
        pipe = get_pipeline(cfg.to_json())
        results: List[Dict[str, Any]] = []
        bar = st.progress(0.0)
        for i, up in enumerate(uploads):
            staged = stage_upload(up, root)
            res = run_one(pipe, up.name, staged)
            item = {"name": up.name, "staged": str(staged), "result": res}
            if Path(up.name).suffix.lower() in {".png", ".jpg", ".jpeg", ".bmp", ".webp"} and res.ok and up.size < 10_000_000:
                item["image"] = up.getvalue()
            if res.status != "needs_password":
                drop_staged(str(staged))
            results.append(item)
            bar.progress((i + 1) / len(uploads))
        st.session_state["results"] = results

    results = st.session_state.get("results", [])
    unlock = st.session_state.pop("unlock", None)
    if unlock and 0 <= unlock["idx"] < len(results):
        item = results[unlock["idx"]]
        if Path(item["staged"]).exists():
            pipe = get_pipeline(cfg.to_json())
            res = run_one(pipe, item["name"], Path(item["staged"]), passwords=[unlock["password"]])
            item["result"] = res
            if res.status != "needs_password":
                drop_staged(item["staged"])
        unlock["password"] = ""

    if not results:
        st.info("Upload one or more documents and click **Process documents**.")
        return
    st.divider()
    for idx, item in enumerate(results):
        res = item["result"]
        icon = {"blocked": "🛑", "not_document": "📰", "needs_password": "🔒"}.get(res.status) or (
            TYPE_ICON.get(res.doc_type, "📄") if res.ok else "❌")
        with st.expander(f"{icon} {item['name']}", expanded=(idx == 0)):
            render_result(item, reveal, idx)


main()
