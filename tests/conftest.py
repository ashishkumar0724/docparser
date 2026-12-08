"""Shared fixtures: synthetic documents and scripted fake OCR engines (no models, no network)."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

import pytest
from PIL import Image, ImageDraw

from docparser.config import PipelineConfig
from docparser.extraction.validators import _D, _P
from docparser.models import OcrLine, PageOcr
from docparser.pipeline import DocumentPipeline

_INV = [0, 4, 3, 2, 1, 5, 6, 7, 8, 9]


def verhoeff_check_digit(payload: str) -> str:
    c = 0
    for i, ch in enumerate(reversed(payload)):
        c = _D[c][_P[(i + 1) % 8][int(ch)]]
    return str(_INV[c])


def make_aadhaar(first11: str = "23456789012") -> str:
    return first11 + verhoeff_check_digit(first11)


VALID_AADHAAR = make_aadhaar()                       # 12 digits, passes Verhoeff
VALID_AADHAAR_SPACED = f"{VALID_AADHAAR[:4]} {VALID_AADHAAR[4:8]} {VALID_AADHAAR[8:]}"

# ---- realistic OCR text for each document type ------------------------------------------
PAN_TEXT = ["INCOME TAX DEPARTMENT", "GOVT. OF INDIA", "Permanent Account Number", "ABCPK1234F",
            "Name", "RAHUL KUMAR SHARMA", "Father's Name", "SURESH SHARMA", "Date of Birth", "15/08/1990",
            "Signature"]
AADHAAR_TEXT = ["Government of India", "Rahul Kumar Sharma", "DOB: 15/08/1990", "Male", VALID_AADHAAR_SPACED,
                "VID : 9123 4567 8901 2345", "Aadhaar - Aam Admi ka Adhikar"]
VOTER_TEXT = ["ELECTION COMMISSION OF INDIA", "ELECTORS PHOTO IDENTITY CARD", "ABC1234567",
              "Elector's Name : Rahul Sharma", "Father's Name : Suresh Sharma", "Sex : Male",
              "Date of Birth : 15/08/1990"]
BANK_TEXT = ["State Bank of India", "Statement of Account", "Account Number : 30123456789",
             "IFSC : SBIN0001234", "Statement Period : 01-04-2024 to 30-06-2024",
             "Opening Balance : 10,000.00",
             "Txn Date | Value Date | Narration | Withdrawal | Deposit | Balance"]
SALARY_TEXT = ["ACME Pvt Ltd", "Salary Slip for the month of March 2024", "Employee ID : E1042",
               "Employee Name : Rahul Sharma", "Designation : Engineer",
               "Earnings", "Basic Pay 50000", "HRA 20000", "Deductions", "Provident Fund 6000",
               "Professional Tax 200", "Gross Salary 70000", "Net Pay 63800"]


# ---- synthetic file builders --------------------------------------------------------------
def make_text_pdf(path: Path, lines: List[str], pages: int = 1) -> Path:
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=A4)
    for _ in range(pages):
        y = 800
        for ln in lines:
            c.drawString(50, y, ln)
            y -= 18
        c.showPage()
    c.save()
    return path


def make_text_image(path: Path, lines: List[str], size=(900, 560)) -> Path:
    img = Image.new("RGB", size, "white")
    d = ImageDraw.Draw(img)
    y = 20
    for ln in lines:
        d.text((20, y), ln, fill="black")
        y += 22
    img.save(path)
    return path


def make_scanned_pdf(path: Path, lines: List[str], pages: int = 1) -> Path:
    """Image-only PDF (no text layer) - what a scanner produces."""
    imgs = []
    for _ in range(pages):
        img = Image.new("RGB", (1240, 1754), "white")
        d = ImageDraw.Draw(img)
        y = 60
        for ln in lines:
            d.text((60, y), ln, fill="black")
            y += 28
        imgs.append(img)
    imgs[0].save(path, "PDF", save_all=True, append_images=imgs[1:], resolution=150)
    return path


# ---- fake engines ---------------------------------------------------------------------------
class FakeRapid:
    """Stands in for RapidOcrEngine: returns scripted lines (with boxes so reading order is rebuilt)."""

    def __init__(self, lines: Optional[List[str]] = None):
        self.lines = lines or []
        self.calls = 0

    def read(self, img) -> List[OcrLine]:
        self.calls += 1
        return [OcrLine(t, 0.95, [[10, 20 * i], [200, 20 * i], [200, 20 * i + 14], [10, 20 * i + 14]])
                for i, t in enumerate(self.lines)]


class FakeGlm:
    """Stands in for GlmOcrEngine: returns scripted markdown per page and records how it was called."""

    def __init__(self, markdown_by_page: Optional[Dict[int, str]] = None, default: str = ""):
        self.by_page, self.default = markdown_by_page or {}, default
        self.calls: List[dict] = []

    def run(self, source, kind, pages_1based, out_dir, cache_tag):
        pages = pages_1based or [1]
        self.calls.append({"source": str(source), "kind": kind, "pages": list(pages)})
        out = []
        for p in pages:
            md = self.by_page.get(p, self.default)
            out.append(PageOcr(p, "success" if md else "empty", md, len(md)))
        return out


@pytest.fixture
def cfg(tmp_path) -> PipelineConfig:
    c = PipelineConfig()
    c.output_root = str(tmp_path / "out")
    return c


@pytest.fixture
def make_pipeline(cfg):
    def _make(rapid: Optional[FakeRapid] = None, glm: Optional[FakeGlm] = None, config=None):
        return DocumentPipeline(config or cfg, fast_ocr=rapid or FakeRapid(), glm=glm or FakeGlm())
    return _make
