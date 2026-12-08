"""Environment checks shared by the CLI (`docparse doctor`) and the Streamlit sidebar."""
from __future__ import annotations

import importlib.util
from dataclasses import dataclass
from typing import List

from docparser.config import PipelineConfig
from docparser.engines.ollama_client import OllamaClient, find_ollama_exe


@dataclass
class Check:
    name: str
    ok: bool
    detail: str
    required: bool = False        # a failed required check means the app cannot work at all


def _has(mod: str) -> bool:
    return importlib.util.find_spec(mod) is not None


def run_checks(cfg: PipelineConfig, deep: bool = False) -> List[Check]:
    checks: List[Check] = []
    for mod, label, required, hint in [
        ("pypdfium2", "pypdfium2 (PDF rendering/profiling)", True, "uv sync"),
        ("PIL", "Pillow (images)", True, "uv sync"),
        ("requests", "requests (Ollama client)", True, "uv sync"),
        ("pdfplumber", "pdfplumber (native PDF fallback)", False, "uv sync"),
        ("pandas", "pandas (spreadsheet fallback)", False, "uv sync"),
        ("docvortex", "DocVortex (primary native parser)", False, "uv sync --extra docvortex"),
        ("streamlit", "Streamlit (GUI)", False, "uv sync"),
    ]:
        ok = _has(mod)
        checks.append(Check(label, ok, "installed" if ok else f"missing - run `{hint}`", required))

    rapid = _has("rapidocr") or _has("rapidocr_onnxruntime")
    checks.append(Check("RapidOCR (classifier / ID-card OCR)", rapid,
                        "installed" if rapid else "missing - scanned IDs cannot be classified; run `uv sync`"))

    if rapid and deep:
        # Instantiating the engine forces any one-time model setup to happen now, not on the first upload.
        from docparser.engines.fast_ocr import RapidOcrEngine
        from docparser.errors import FastOcrUnavailable
        try:
            RapidOcrEngine(cfg.fast_ocr)._load()
            checks.append(Check("RapidOCR models", True, "loaded"))
        except FastOcrUnavailable as e:
            checks.append(Check("RapidOCR models", False, str(e)))

    exe = find_ollama_exe()
    checks.append(Check("Ollama binary", bool(exe), exe or "not found - install from https://ollama.com"))
    client = OllamaClient(cfg.glm)
    up = client.is_up()
    checks.append(Check(f"Ollama server ({cfg.glm.host})", up,
                        "running" if up else "not running - it is started automatically when OCR is needed"))
    if up:
        has = client.has_model()
        checks.append(Check(f"GLM-OCR model ({cfg.glm.model})", has,
                            "available" if has else f"not pulled - run `docparse pull-model` (auto-pulled on first use)"))
    return checks
