"""End to end: security gate + content gate + audit wired into DocumentPipeline."""
import textwrap

import attack_fixtures as A
from conftest import FakeGlm, FakeRapid, PAN_TEXT, make_text_pdf
from content_corpus import ARTICLES, DOCUMENTS
from docparser.security import AuditLog


def _wrap(text):
    return [ln for para in text.splitlines() for ln in (textwrap.wrap(para, 90) or [""])]


def _log(cfg):
    return AuditLog(__import__("pathlib").Path(cfg.output_root) / "_security" / "audit.sqlite3")


def _events(cfg, res):
    return _log(cfg).events(res.attempt_id)


def test_blocked_file_never_parsed_and_audited(cfg, make_pipeline, tmp_path):
    rapid, glm = FakeRapid(), FakeGlm()
    base = make_text_pdf(tmp_path / "base.pdf", PAN_TEXT)
    p = A.pdf_with_js(tmp_path / "evil.pdf", base)
    res = make_pipeline(rapid, glm).process(p)
    assert not res.ok and res.status == "blocked" and res.security["decision"] == "block"
    assert glm.calls == [] and not list((tmp_path / "out").glob("evil__*"))
    evs = _events(cfg, res)
    assert [e["event"] for e in evs] == ["admission"] and evs[0]["decision"] == "block"


def test_clean_document_flows_through_and_is_audited(cfg, make_pipeline, tmp_path):
    p = make_text_pdf(tmp_path / "pan.pdf", PAN_TEXT)
    res = make_pipeline().process(p)
    assert res.ok, res.error
    assert res.status == "ok" and res.security["decision"] == "allow" and res.content_gate["decision"] == "allow"
    assert [e["event"] for e in _events(cfg, res)] == ["admission", "content_gate", "processed"]
    assert _log(cfg).verify()["ok"]


def test_article_is_rejected_and_leaves_no_outputs(cfg, make_pipeline, tmp_path):
    p = make_text_pdf(tmp_path / "chapter.pdf", _wrap(ARTICLES["chapter_summary"]))
    res = make_pipeline().process(p)
    assert not res.ok and res.status == "not_document"
    assert res.content_gate["decision"] == "block" and res.content_gate["reasons"]
    assert not list((tmp_path / "out").glob("chapter__*"))
    assert [e["event"] for e in _events(cfg, res)][-1] == "content_gate"


def test_article_about_pan_card_is_rejected(cfg, make_pipeline, tmp_path):
    p = make_text_pdf(tmp_path / "howto.pdf", _wrap(ARTICLES["article_about_pan"]))
    assert make_pipeline().process(p).status == "not_document"


def test_bank_statement_passes(cfg, make_pipeline, tmp_path):
    p = make_text_pdf(tmp_path / "stmt.pdf", DOCUMENTS["bank_statement"].splitlines())
    res = make_pipeline().process(p)
    assert res.ok, res.error


def test_content_gate_can_be_disabled(cfg, make_pipeline, tmp_path):
    cfg.content_gate.enabled = False
    p = make_text_pdf(tmp_path / "chapter.pdf", _wrap(ARTICLES["chapter_summary"]))
    assert make_pipeline().process(p).ok


def test_password_flow_end_to_end(cfg, make_pipeline, tmp_path):
    base = make_text_pdf(tmp_path / "pan.pdf", PAN_TEXT)
    enc = A.pdf_encrypted(tmp_path / "locked.pdf", base, user="hunter2")
    pipe = make_pipeline()
    r1 = pipe.process(enc)
    assert r1.status == "needs_password" and not r1.ok
    r2 = pipe.process(enc, passwords=["wrong"])
    assert r2.status == "needs_password"
    r3 = pipe.process(enc, passwords=["hunter2"])
    assert r3.ok, r3.error
    assert r3.security["decrypted"] is True
    blob = (__import__("pathlib").Path(cfg.output_root) / "_security" / "audit.sqlite3").read_bytes()
    assert b"hunter2" not in blob


def test_security_can_be_disabled(cfg, make_pipeline, tmp_path):
    cfg.security.enabled = False
    p = make_text_pdf(tmp_path / "pan.pdf", PAN_TEXT)
    res = make_pipeline().process(p)
    assert res.ok and res.security == {}


def test_not_document_after_parse_when_no_text_up_front(cfg, make_pipeline, tmp_path):
    """Scanned article, RapidOCR returned nothing usable: gate must run on the GLM output and delete outputs."""
    from conftest import make_scanned_pdf
    p = make_scanned_pdf(tmp_path / "scan.pdf", ["x"])
    glm = FakeGlm({1: "\n\n".join(_wrap(ARTICLES["news_article"]))})
    res = make_pipeline(FakeRapid(), glm).process(p)
    assert res.status == "not_document", (res.status, res.error)
    assert not list((tmp_path / "out").glob("scan__*"))
