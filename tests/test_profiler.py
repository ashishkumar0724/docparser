from conftest import PAN_TEXT, make_scanned_pdf, make_text_image, make_text_pdf
from docparser.config import PipelineConfig
from docparser.routing.profiler import profile_document

CFG = PipelineConfig()


def test_native_pdf(tmp_path):
    p = make_text_pdf(tmp_path / "a.pdf", ["hello world " * 10] * 5, pages=2)
    prof = profile_document(p, CFG)
    assert (prof.kind, prof.route, prof.page_count) == ("pdf", "native", 2)
    assert prof.scanned_pages == []


def test_scanned_pdf_goes_to_ocr(tmp_path):
    p = make_scanned_pdf(tmp_path / "s.pdf", PAN_TEXT, pages=2)
    prof = profile_document(p, CFG)
    assert prof.route == "ocr" and prof.scanned_pages == [1, 2]


def test_image_is_ocr(tmp_path):
    prof = profile_document(make_text_image(tmp_path / "c.png", PAN_TEXT), CFG)
    assert (prof.kind, prof.route, prof.page_count) == ("image", "ocr", 1)


def test_mislabelled_extension_trusts_content(tmp_path):
    p = make_text_image(tmp_path / "c.png", PAN_TEXT)
    q = tmp_path / "photo.pdf"
    q.write_bytes(p.read_bytes())
    assert profile_document(q, CFG).kind == "image"


def test_csv_is_native_spreadsheet(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("a,b\n1,2\n")
    prof = profile_document(p, CFG)
    assert (prof.kind, prof.route) == ("spreadsheet", "native")
