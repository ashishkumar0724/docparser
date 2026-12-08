"""End-to-end pipeline behaviour with scripted fake OCR engines (no models, no network)."""
import json
from pathlib import Path

from conftest import (
    AADHAAR_TEXT, BANK_TEXT, FakeGlm, FakeRapid, PAN_TEXT, SALARY_TEXT, VALID_AADHAAR_SPACED, VOTER_TEXT,
    make_scanned_pdf, make_text_image, make_text_pdf,
)


def load(res, key):
    return json.loads(Path(res.files[key]).read_text(encoding="utf-8"))


# ---------------------------------------------------------------- ID cards: fast path -----
def test_native_pan_pdf_uses_text_layer_and_never_touches_ocr(tmp_path, make_pipeline):
    rapid, glm = FakeRapid(), FakeGlm()
    p = make_text_pdf(tmp_path / "pan.pdf", PAN_TEXT)
    res = make_pipeline(rapid, glm).process(p)
    assert res.ok, res.error
    assert res.doc_type == "pan" and res.route == "fast_id"
    assert res.id_fields["fields"]["pan_number"]["value"] == "ABCPK1234F"
    assert rapid.calls == 0 and glm.calls == []
    assert res.summary["overall_accuracy"] == 100.0
    assert not res.summary["needs_review"]


def test_scanned_aadhaar_image_uses_rapidocr_only(tmp_path, make_pipeline):
    rapid, glm = FakeRapid(AADHAAR_TEXT), FakeGlm()
    p = make_text_image(tmp_path / "aadhaar.jpg", ["x"])
    res = make_pipeline(rapid, glm).process(p)
    assert res.ok, res.error
    assert res.doc_type == "aadhaar" and res.route == "fast_id"
    f = res.id_fields["fields"]
    assert f["aadhaar_number"]["value"] == VALID_AADHAAR_SPACED
    assert f["name"]["value"] == "Rahul Kumar Sharma"
    assert glm.calls == []                       # complete extraction: no escalation


def test_scanned_voter_pdf(tmp_path, make_pipeline):
    rapid = FakeRapid(VOTER_TEXT)
    p = make_scanned_pdf(tmp_path / "v.pdf", ["x"])
    res = make_pipeline(rapid).process(p)
    assert res.doc_type == "voter_id" and res.id_fields["fields"]["epic_number"]["value"] == "ABC1234567"


def test_weak_id_escalates_to_glm_and_merges(tmp_path, make_pipeline):
    # RapidOCR only sees the PAN number; GLM-OCR reads the whole card as markdown.
    rapid = FakeRapid(["INCOME TAX DEPARTMENT", "Permanent Account Number", "ABCPK1234F"])
    glm_md = ("| Name | RAHUL KUMAR SHARMA |\n| --- | --- |\n| Father's Name | SURESH SHARMA |\n"
              "| Date of Birth | 15/08/1990 |\n")
    glm = FakeGlm({1: glm_md})
    p = make_text_image(tmp_path / "pan.png", ["x"])
    res = make_pipeline(rapid, glm).process(p)
    assert res.ok, res.error
    assert res.route == "fast_id+glm"
    assert len(glm.calls) == 1 and glm.calls[0]["kind"] == "image"
    f = res.id_fields["fields"]
    assert f["name"]["value"] == "RAHUL KUMAR SHARMA" and f["dob"]["value"] == "15/08/1990"
    assert not res.summary["needs_review"]


def test_escalation_can_be_disabled_and_flags_review(tmp_path, make_pipeline, cfg):
    cfg.classifier.escalate_to_glm = False
    rapid = FakeRapid(["INCOME TAX DEPARTMENT", "Permanent Account Number", "ABCPK1234F"])
    glm = FakeGlm()
    res = make_pipeline(rapid, glm, cfg).process(make_text_image(tmp_path / "pan.png", ["x"]))
    assert glm.calls == [] and res.summary["needs_review"] is True


def test_glm_unavailable_degrades_gracefully(tmp_path, make_pipeline):
    from docparser.errors import OcrUnavailable

    class DeadGlm(FakeGlm):
        def run(self, *a, **k):
            raise OcrUnavailable("Ollama is not installed")

    rapid = FakeRapid(["INCOME TAX DEPARTMENT", "Permanent Account Number", "ABCPK1234F"])
    res = make_pipeline(rapid, DeadGlm()).process(make_text_image(tmp_path / "pan.png", ["x"]))
    assert res.ok                                   # fast result is still returned
    assert res.id_fields["fields"]["pan_number"]["value"] == "ABCPK1234F"
    rep = load(res, "report")
    assert any("escalation skipped" in w for w in rep["warnings"])


# ------------------------------------------------------ complex documents: general path -----
def test_native_bank_statement_goes_to_native_engine_not_ocr(tmp_path, make_pipeline):
    rapid, glm = FakeRapid(), FakeGlm()
    p = make_text_pdf(tmp_path / "bank.pdf", BANK_TEXT)
    res = make_pipeline(rapid, glm).process(p)
    assert res.ok, res.error
    assert res.doc_type == "bank_statement"
    assert res.route == "native"
    assert glm.calls == [] and rapid.calls == 0
    assert (Path(res.out_dir) / "combined_document.json").exists()


def test_scanned_salary_slip_is_sent_to_glm_with_page_markers(tmp_path, make_pipeline):
    rapid = FakeRapid(SALARY_TEXT)                          # classifier read
    md = ("Salary Slip for the month of March 2024\n\n| Earnings | Amount |\n| --- | --- |\n"
          "| Basic Pay | 50000 |\n| HRA | 20000 |\n\n| Deductions | Amount |\n| --- | --- |\n| Provident Fund | 6000 |\n")
    glm = FakeGlm({1: md})
    p = make_scanned_pdf(tmp_path / "slip.pdf", ["x"])
    res = make_pipeline(rapid, glm).process(p)
    assert res.ok, res.error
    assert res.doc_type == "salary_slip" and res.route == "ocr"
    assert glm.calls[0]["pages"] == [1]
    tables = load(res, "tables_json")
    assert tables["tables_count"] == 2
    assert "<!-- page 1 -->" in Path(res.files["document_md"]).read_text()


def _hybrid_pdf(tmp_path):
    """Page 1 native text, page 2 scanned image, page 3 native text."""
    import pypdfium2 as pdfium
    a = make_text_pdf(tmp_path / "a.pdf", BANK_TEXT + ["Balance 1,000.00"] * 5)
    b = make_scanned_pdf(tmp_path / "b.pdf", ["x"])
    out = pdfium.PdfDocument.new()
    for src_path in (a, b, a):
        src = pdfium.PdfDocument(str(src_path))
        out.import_pages(src, [0])
        src.close()
    dest = tmp_path / "hybrid.pdf"
    out.save(str(dest))
    out.close()
    return dest


def test_hybrid_pdf_only_scanned_pages_go_to_glm(tmp_path, make_pipeline):
    glm = FakeGlm({2: "| Txn Date | Narration | Balance |\n| --- | --- | --- |\n| 01-04-2024 | UPI | 900 |\n"})
    p = _hybrid_pdf(tmp_path)
    res = make_pipeline(FakeRapid(), glm).process(p)
    assert res.ok, res.error
    assert res.route == "hybrid"
    assert [(Path(c["source"]).name, c["kind"], c["pages"]) for c in glm.calls] == [(p.name, "pdf", [2])]
    md = Path(res.files["document_md"]).read_text()
    assert "<!-- segment: native pages 1-1 -->" in md and "<!-- segment: native pages 3-3 -->" in md
    assert "<!-- page 2 -->" in md
    assert md.index("native pages 1-1") < md.index("<!-- page 2 -->") < md.index("native pages 3-3")


# -------------------------------------------------------------------- robustness / cache ----
def test_second_run_is_served_from_cache(tmp_path, make_pipeline):
    pipe = make_pipeline()
    p = make_text_pdf(tmp_path / "pan.pdf", PAN_TEXT)
    first, second = pipe.process(p), pipe.process(p)
    assert not first.cached and second.cached
    assert second.doc_type == "pan" and second.id_fields == first.id_fields
    assert not pipe.process(p, force=True).cached


def test_changing_a_setting_invalidates_cache(tmp_path, make_pipeline, cfg):
    p = make_text_pdf(tmp_path / "pan.pdf", PAN_TEXT)
    make_pipeline(config=cfg).process(p)
    cfg.classifier.min_confidence = 0.9
    assert not make_pipeline(config=cfg).process(p).cached


def test_bad_file_does_not_stop_the_batch(tmp_path, make_pipeline):
    good = make_text_pdf(tmp_path / "pan.pdf", PAN_TEXT)
    results = make_pipeline().process_many([tmp_path / "missing.pdf", good])
    assert [r.ok for r in results] == [False, True]
    assert "not found" in results[0].error.lower()


def test_corrupt_pdf_fails_cleanly(tmp_path, make_pipeline):
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"%PDF-1.4 this is not really a pdf")
    res = make_pipeline().process(bad)
    assert res.ok is False and res.error


def test_without_rapidocr_scanned_doc_still_parses_via_glm(tmp_path, make_pipeline):
    from docparser.errors import FastOcrUnavailable

    class NoRapid:
        def read(self, img):
            raise FastOcrUnavailable("RapidOCR is not installed")

    glm = FakeGlm({1: "Salary Slip\n\n| Earnings | Amount |\n| --- | --- |\n| Basic Pay | 50000 |\n"
                      "| Deductions | 100 |\n\nNet Pay 49900 Employee ID : E1 Designation : Dev"})
    res = make_pipeline(NoRapid(), glm).process(make_scanned_pdf(tmp_path / "s.pdf", ["x"]))
    assert res.ok, res.error
    assert res.route == "ocr" and glm.calls
    assert res.doc_type == "salary_slip"                         # classified after parsing instead
    assert any("Classification skipped" in w for w in load(res, "report")["warnings"])


def test_csv_runs_native_without_any_ocr(tmp_path, make_pipeline):
    p = tmp_path / "stmt.csv"
    p.write_text("Txn Date,Narration,Withdrawal,Deposit,Balance\n01-04-2024,UPI,100,,900\n02-04-2024,NEFT,,500,1400\n")
    rapid, glm = FakeRapid(), FakeGlm()
    res = make_pipeline(rapid, glm).process(p)
    assert res.ok, res.error
    assert res.route == "native" and rapid.calls == 0 and glm.calls == []
    assert res.summary["tables"] == 1 and res.summary["table_rows"] == 2


def test_classify_only_api_writes_nothing(tmp_path, make_pipeline, cfg):
    prof, cls = make_pipeline().classify(make_text_pdf(tmp_path / "pan.pdf", PAN_TEXT))
    assert cls.doc_type == "pan" and prof.kind == "pdf"
    assert not Path(cfg.output_root).exists() or not any(Path(cfg.output_root).iterdir())


def test_force_route_skips_classification(tmp_path, make_pipeline, cfg):
    cfg.routing.force_route = "native"
    res = make_pipeline(config=cfg).process(make_text_pdf(tmp_path / "pan.pdf", PAN_TEXT))
    assert res.ok and res.route == "native" and not res.id_fields


def test_events_are_emitted_for_the_ui(tmp_path, cfg):
    from docparser.pipeline import DocumentPipeline
    seen = []
    pipe = DocumentPipeline(cfg, fast_ocr=FakeRapid(), glm=FakeGlm(), on_event=seen.append)
    pipe.process(make_text_pdf(tmp_path / "pan.pdf", PAN_TEXT))
    assert any("Classified as PAN Card" in m for m in seen)


def test_broken_ui_callback_never_breaks_parsing(tmp_path, cfg):
    from docparser.pipeline import DocumentPipeline

    def boom(_):
        raise RuntimeError("ui died")
    pipe = DocumentPipeline(cfg, fast_ocr=FakeRapid(), glm=FakeGlm(), on_event=boom)
    assert pipe.process(make_text_pdf(tmp_path / "pan.pdf", PAN_TEXT)).ok


def test_id_card_classified_only_after_glm_still_gets_fields_extracted(tmp_path, make_pipeline):
    """RapidOCR unavailable -> general GLM path. A PAN found there must still yield PAN fields."""
    from docparser.errors import FastOcrUnavailable

    class NoRapid:
        def read(self, img):
            raise FastOcrUnavailable("RapidOCR is not installed")

    md = ("INCOME TAX DEPARTMENT\n\nPermanent Account Number\n\nABCPK1234F\n\n"
          "| Name | RAHUL KUMAR SHARMA |\n| --- | --- |\n| Father's Name | SURESH SHARMA |\n"
          "| Date of Birth | 15/08/1990 |\n")
    res = make_pipeline(NoRapid(), FakeGlm({1: md})).process(make_text_image(tmp_path / "pan.png", ["x"]))
    assert res.ok, res.error
    assert res.doc_type == "pan"
    assert res.id_fields["fields"]["pan_number"]["value"] == "ABCPK1234F"
    assert res.id_fields["fields"]["name"]["value"] == "RAHUL KUMAR SHARMA"
    assert (Path(res.out_dir) / "id_fields.json").exists()
