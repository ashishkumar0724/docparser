"""Command line interface:  docparse {parse,classify,doctor,pull-model,ui}"""
from __future__ import annotations

import argparse
import json
import logging
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

from docparser.config import PipelineConfig
from docparser.extraction.masking import mask_value


def _config_from_args(a: argparse.Namespace) -> PipelineConfig:
    cfg = PipelineConfig.from_env()
    if getattr(a, "output", None):
        cfg.output_root = a.output
    if getattr(a, "route", None):
        cfg.routing.force_route = a.route
    if getattr(a, "model", None):
        cfg.glm.model = a.model
    if getattr(a, "host", None):
        cfg.glm.host = a.host
    if getattr(a, "workers", None):
        cfg.glm.workers = a.workers
    if getattr(a, "no_verify", False):
        cfg.verify = False
    if getattr(a, "no_classify", False):
        cfg.classifier.enabled = False
    if getattr(a, "no_escalate", False):
        cfg.classifier.escalate_to_glm = False
    return cfg


def _cmd_parse(a: argparse.Namespace) -> int:
    from docparser.pipeline import DocumentPipeline
    pipe = DocumentPipeline(_config_from_args(a), on_event=lambda m: print(f"  .. {m}", file=sys.stderr))
    results = pipe.process_many(a.files, force=a.force)
    for r in results:
        print(r)
        if r.ok and r.id_fields:
            for name, f in r.id_fields["fields"].items():
                val = f["value"] if a.show_sensitive else mask_value(name, f["value"])
                print(f"        {name:<22} {val}   ({f['confidence']:.0%})")
            if r.summary.get("needs_review"):
                print("        ! needs review: missing", r.id_fields["missing_required"] + r.id_fields["missing_expected"])
    return 0 if all(r.ok for r in results) else 1


def _cmd_classify(a: argparse.Namespace) -> int:
    from docparser.pipeline import DocumentPipeline
    pipe = DocumentPipeline(_config_from_args(a))
    code = 0
    for f in a.files:
        try:
            prof, cls = pipe.classify(f)
        except Exception as e:
            print(f"{f}: FAILED {type(e).__name__}: {e}")
            code = 1
            continue
        if cls is None:
            print(f"{prof.filename}: not classified (kind={prof.kind}); route would be {prof.route}")
        else:
            print(f"{prof.filename}: {cls.label} [{cls.tier}] confidence={cls.confidence:.0%} via {cls.method}")
            if a.verbose:
                print("   scores:", json.dumps(cls.scores))
                print("   evidence:", ", ".join(cls.evidence))
    return code


def _cmd_doctor(a: argparse.Namespace) -> int:
    from docparser.health import run_checks
    bad = False
    for c in run_checks(_config_from_args(a), deep=a.deep):
        mark = "OK  " if c.ok else ("FAIL" if c.required else "WARN")
        print(f"[{mark}] {c.name}: {c.detail}")
        bad |= (not c.ok) and c.required
    return 1 if bad else 0


def _cmd_pull_model(a: argparse.Namespace) -> int:
    from docparser.engines.ollama_client import OllamaClient
    from docparser.errors import OcrUnavailable
    cfg = _config_from_args(a)
    client = OllamaClient(cfg.glm)
    try:
        client.ensure_ready()
    except OcrUnavailable as e:
        print(f"Error: {e}")
        return 1
    print(f"Model {cfg.glm.model} is ready on {cfg.glm.host}.")
    return 0


def _cmd_ui(a: argparse.Namespace) -> int:
    app = Path(__file__).parent / "ui" / "app.py"
    cmd = [sys.executable, "-m", "streamlit", "run", str(app), "--server.port", str(a.port)]
    if a.headless:
        cmd += ["--server.headless", "true"]
    return subprocess.call(cmd)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="docparse", description="Local document classification + parsing pipeline")
    ap.add_argument("-v", "--verbose", action="store_true")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--model", help="Ollama OCR model (default glm-ocr:q8_0)")
        p.add_argument("--host", help="Ollama host (default http://localhost:11434)")

    p = sub.add_parser("parse", help="classify + parse documents")
    p.add_argument("files", nargs="+")
    p.add_argument("-o", "--output", default=None)
    p.add_argument("--route", choices=["auto", "native", "ocr"], default="auto")
    p.add_argument("--workers", type=int, default=1, help="parallel GLM-OCR requests")
    p.add_argument("--force", action="store_true", help="ignore cache")
    p.add_argument("--no-verify", action="store_true")
    p.add_argument("--no-classify", action="store_true", help="skip classification / ID fast path")
    p.add_argument("--no-escalate", action="store_true", help="never re-read weak ID cards with GLM-OCR")
    p.add_argument("--show-sensitive", action="store_true", help="print full Aadhaar/PAN/EPIC numbers")
    common(p)
    p.set_defaults(fn=_cmd_parse)

    p = sub.add_parser("classify", help="only classify documents (fast, no extraction)")
    p.add_argument("files", nargs="+")
    common(p)
    p.set_defaults(fn=_cmd_classify)

    p = sub.add_parser("doctor", help="check dependencies, Ollama and model availability")
    p.add_argument("--deep", action="store_true", help="also load the RapidOCR models (triggers one-time setup)")
    common(p)
    p.set_defaults(fn=_cmd_doctor)

    p = sub.add_parser("pull-model", help="start Ollama if needed and pull the OCR model")
    common(p)
    p.set_defaults(fn=_cmd_pull_model)

    p = sub.add_parser("ui", help="launch the Streamlit GUI")
    p.add_argument("--port", type=int, default=8501)
    p.add_argument("--headless", action="store_true")
    p.set_defaults(fn=_cmd_ui)
    return ap


def main(argv: Optional[List[str]] = None) -> int:
    a = build_parser().parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if a.verbose else logging.WARNING, format="%(levelname)s %(message)s")
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
