"""Streamlit GUI.  Launch with:  uv run docparse ui   (or: uv run streamlit run src/docparser/ui/app.py)

Everything runs locally: classification uses RapidOCR / the PDF text layer, complex documents use
DocVortex or GLM-OCR through your local Ollama server. Nothing is uploaded anywhere.
"""
from __future__ import annotations

import json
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
    reveal = st.sidebar.toggle("Show full ID numbers", False,
                               help="Off by default: Aadhaar / PAN / EPIC numbers are masked on screen.")

    with st.sidebar.expander("System check"):
        if st.button("Run checks", key="run_checks"):
            for c in run_checks(cfg):
                icon = "✅" if c.ok else ("❌" if c.required else "⚠️")
                st.write(f"{icon} **{c.name}** - {c.detail}")
    return cfg, reveal


def save_upload(uploaded, root: Path) -> Path:
    updir = root / "_uploads"
    updir.mkdir(parents=True, exist_ok=True)
    dest = updir / safe_name(uploaded.name)
    dest.write_bytes(uploaded.getbuffer())
    return dest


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


def render_result(item: Dict[str, Any], reveal: bool, idx: int) -> None:
    res = item["result"]
    key = f"{idx}_{safe_name(Path(res.source).stem)}"
    if not res.ok:
        st.error(f"Failed: {res.error}")
        return
    render_summary(res)
    if res.id_fields:
        st.subheader("Extracted details")
        render_id_fields(res, reveal, key)
        if Path(item["path"]).suffix.lower() in {".png", ".jpg", ".jpeg", ".bmp", ".webp"}:
            with st.expander("Uploaded image"):
                st.image(item["path"])
        with st.expander("OCR text"):
            st.code(read_text(res.files.get("document_md")), language="markdown")
    else:
        render_general(res, key)
    render_details(res, key)


# ---------------------------------------------------------------------------
# page
# ---------------------------------------------------------------------------
def main() -> None:
    st.title("📄 Document Parser")
    st.caption("Upload Aadhaar / PAN / Voter ID cards, bank statements, salary slips or any document. "
               "Simple ID cards are read with a lightweight OCR; complex documents go to DocVortex or GLM-OCR. "
               "100% local.")
    cfg, reveal = sidebar_config()

    uploads = st.file_uploader("Upload documents", type=ACCEPTED, accept_multiple_files=True)
    run = st.button("Process documents", type="primary", disabled=not uploads)

    if run and uploads:
        pipe = get_pipeline(cfg.to_json())
        results: List[Dict[str, Any]] = []
        bar = st.progress(0.0)
        for i, up in enumerate(uploads):
            path = save_upload(up, Path(cfg.output_root))
            with st.status(f"Processing {up.name}", expanded=True) as status:
                pipe.on_event = lambda m: st.write(m)
                res = pipe.process(path)
                status.update(label=f"{up.name}: {'done' if res.ok else 'failed'}",
                              state="complete" if res.ok else "error", expanded=False)
            results.append({"name": up.name, "path": str(path), "result": res})
            bar.progress((i + 1) / len(uploads))
        st.session_state["results"] = results

    results = st.session_state.get("results", [])
    if not results:
        st.info("Upload one or more documents and click **Process documents**.")
        return
    st.divider()
    for idx, item in enumerate(results):
        res = item["result"]
        icon = TYPE_ICON.get(res.doc_type, "📄") if res.ok else "❌"
        with st.expander(f"{icon} {item['name']}", expanded=(idx == 0)):
            render_result(item, reveal, idx)


main()
