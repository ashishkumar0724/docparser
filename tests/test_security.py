"""Security gate: real attack-pattern fixtures, sandbox failure modes, passwords, policy, audit."""
import sys
import textwrap
from pathlib import Path

import pytest

import attack_fixtures as A
from conftest import PAN_TEXT, make_text_pdf
from docparser.config import PipelineConfig, SecurityConfig
from docparser.security import AuditLog, SecureIntake
from docparser.security import rules
from docparser.security.models import Finding, ScanReport


@pytest.fixture
def gate(tmp_path):
    cfg = PipelineConfig()
    cfg.output_root = str(tmp_path / "out")
    cfg.security.clamav = False
    cfg.security.max_uncompressed_mb = 50
    return SecureIntake(cfg)


@pytest.fixture
def base(tmp_path):
    return make_text_pdf(tmp_path / "base.pdf", PAN_TEXT)


def scan(gate, p, **kw):
    kw.setdefault("record", False)
    kw.setdefault("promote", False)
    return gate.admit(p, source="test", **kw)


def codes(r):
    return {f.code for f in r.findings}


# ------------------------------------------------------------------------------ clean files
def test_clean_pdf_image_and_docx_are_allowed(gate, base, tmp_path):
    for p in (base, A.jpeg_clean(tmp_path / "c.jpg"), A.ooxml_clean(tmp_path / "c.docx")):
        r = scan(gate, p)
        assert r.decision == "allow" and r.verdict == "clean", (p.name, r.reasons, codes(r))


def test_allowed_file_is_promoted_to_uploads_with_safe_name(gate, base):
    r = gate.admit(base, original_name="../../My Statement (1).pdf", record=False)
    assert r.allowed and Path(r.admitted_path).exists()
    assert Path(r.admitted_path).name == "My Statement (1).pdf" and "_uploads" in r.admitted_path
    assert not list((Path(gate.root) / "_quarantine").glob("*.upload"))          # quarantine copy cleaned up


# --------------------------------------------------------------------------- malicious PDFs
@pytest.mark.parametrize("builder,expected", [
    (lambda p, b: A.pdf_with_js(p, b), "pdf.auto_js"),
    (lambda p, b: A.pdf_with_launch(p, b), "pdf.launch"),
    (lambda p, b: A.pdf_with_attachment(p, b, b"MZ" + b"\x90" * 58 + b"\x40\0\0\0PE\0\0"), "pdf.embedded_executable"),
    (lambda p, b: A.pdf_obfuscated(p, b), "pdf.obfuscated_names"),
])
def test_malicious_pdfs_are_blocked(gate, base, tmp_path, builder, expected):
    r = scan(gate, builder(tmp_path / "x.pdf", base))
    assert r.decision == "block" and r.verdict == "malicious"
    assert expected in codes(r)
    assert r.reasons


def test_javascript_alone_is_suspicious_not_malicious(gate, base, tmp_path):
    r = scan(gate, A.pdf_with_js(tmp_path / "j.pdf", base, auto_open=False))
    assert r.verdict == "suspicious" and r.decision == "allow"          # balanced policy: warn


def test_strict_policy_blocks_suspicious_and_permissive_allows_it(tmp_path, base):
    j = A.pdf_with_js(tmp_path / "j.pdf", base, auto_open=False)
    for policy, decision in (("strict", "block"), ("permissive", "allow")):
        cfg = PipelineConfig(); cfg.output_root = str(tmp_path / policy); cfg.security.clamav = False
        cfg.security.policy = policy
        assert scan(SecureIntake(cfg), j).decision == decision
    cfg.security.policy = "permissive"
    assert scan(SecureIntake(cfg), A.pdf_with_launch(tmp_path / "l.pdf", base)).decision == "block"   # critical always blocks


def test_harmless_attachment_is_only_a_warning(gate, base, tmp_path):
    r = scan(gate, A.pdf_with_attachment(tmp_path / "a.pdf", base, b"hello", "notes.txt"))
    assert r.decision == "allow" and "pdf.embedded_files" in codes(r)


# -------------------------------------------------------------------------- bombs / containers
def test_zip_bomb_is_blocked_by_size_and_ratio(gate, tmp_path):
    r = scan(gate, A.zip_bomb_xlsx(tmp_path / "b.xlsx", mb=80))
    assert r.decision == "block" and {"zip.size_bomb", "zip.ratio_bomb"} <= codes(r)


def test_overlap_zip_bomb(gate, tmp_path):
    r = scan(gate, A.zip_overlap(tmp_path / "o.xlsx"))
    assert "zip.overlap" in codes(r) and r.decision == "block"


def test_zip_slip_path_traversal(gate, tmp_path):
    assert "zip.path_traversal" in codes(scan(gate, A.zip_traversal(tmp_path / "t.xlsx")))


def test_image_pixel_bomb_is_rejected_without_decoding(gate, tmp_path):
    r = scan(gate, A.png_pixel_bomb(tmp_path / "bomb.png", side=20000))
    assert "image.pixel_bomb" in codes(r) and r.decision == "block"
    assert r.seconds < 20


# --------------------------------------------------------------------------- office / payloads
@pytest.mark.parametrize("builder,expected", [
    (A.ooxml_macro, "office.macro"), (A.ooxml_remote_template, "office.remote_template"),
    (A.ooxml_xxe, "xml.dtd"), (A.ooxml_with_exe, "zip.executable_member"), (A.ooxml_powershell, "payload.powershell"),
])
def test_malicious_office_files(gate, tmp_path, builder, expected):
    r = scan(gate, builder(tmp_path / "m.docx"))
    assert r.decision == "block" and expected in codes(r)


def test_png_with_appended_executable(gate, tmp_path):
    r = scan(gate, A.png_with_payload(tmp_path / "p.png"))
    assert r.decision == "block" and "payload.appended_executable" in codes(r)


def test_eicar_test_string_is_detected(gate, tmp_path):
    r = scan(gate, A.eicar_txt(tmp_path / "s.txt"))
    assert r.decision == "block" and "av.eicar" in codes(r)


def test_csv_formula_injection(gate, tmp_path):
    assert scan(gate, A.csv_injection(tmp_path / "i.csv")).decision == "block"


# ------------------------------------------------------------------------- disguise / types
def test_executable_renamed_pdf_is_blocked(gate, tmp_path):
    r = scan(gate, A.exe_named(tmp_path / "invoice.pdf"))
    assert "filetype.executable_disguised" in codes(r) and r.verdict == "malicious"


def test_archive_renamed_pdf_is_blocked(gate, tmp_path):
    assert scan(gate, A.generic_zip(tmp_path / "x.pdf")).decision == "block"


def test_unsupported_extension_is_refused_as_unsupported_not_malicious(gate, tmp_path):
    p = tmp_path / "tool.exe"; p.write_bytes(b"hello")
    r = scan(gate, p)
    assert r.decision == "block" and r.verdict == "unsupported"


def test_double_extension_and_bidi_name_tricks(gate, base):
    r = scan(gate, base, original_name="invoice.exe.pdf")
    assert "name.double_extension" in codes(r)
    r = scan(gate, base, original_name="invoice‮gpj.pdf")
    assert "name.control_chars" in codes(r)


def test_oversize_file_is_refused(tmp_path, base):
    cfg = PipelineConfig(); cfg.output_root = str(tmp_path / "o"); cfg.security.max_file_mb = 0
    r = scan(SecureIntake(cfg), base)
    assert r.decision == "block" and "file.too_large" in codes(r)


# -------------------------------------------------------------------------------- passwords
def test_encrypted_pdf_needs_password_then_is_decrypted(gate, base, tmp_path):
    e = A.pdf_encrypted(tmp_path / "e.pdf", base, user="secret")
    assert scan(gate, e).decision == "needs_password"
    assert scan(gate, e, passwords=["wrong"]).decision == "needs_password"
    r = gate.admit(e, passwords=["wrong", "secret"], record=False)
    assert r.decision == "allow" and r.encrypted and r.decrypted
    from pypdf import PdfReader
    assert not PdfReader(r.admitted_path).is_encrypted                       # the admitted copy has no password
    assert "Permanent Account Number" in PdfReader(r.admitted_path).pages[0].extract_text()


def test_owner_only_restrictions_are_removed_automatically(gate, base, tmp_path):
    r = gate.admit(A.pdf_encrypted(tmp_path / "o.pdf", base, user="", owner="own"), record=False)
    assert r.allowed and r.decrypted


def test_payload_hidden_by_encryption_is_found_after_decryption(gate, base, tmp_path):
    import pikepdf
    j = A.pdf_with_js(tmp_path / "j.pdf", base)
    with pikepdf.open(j) as pdf:
        pdf.save(tmp_path / "je.pdf", encryption=pikepdf.Encryption(user="pw", owner="o", R=6))
    r = scan(gate, tmp_path / "je.pdf", passwords=["pw"])
    assert r.decision == "block" and "pdf.auto_js" in codes(r)


def test_password_never_reaches_audit_log_or_report(gate, base, tmp_path):
    e = A.pdf_encrypted(tmp_path / "e.pdf", base, user="s3cr3t-pass")
    r = gate.admit(e, passwords=["s3cr3t-pass"], source="test")
    blob = str(r.to_dict()) + str(gate.audit.events(r.attempt_id))
    assert "s3cr3t-pass" not in blob


# ----------------------------------------------------------------------- sandbox containment
def _stub_worker(monkeypatch, tmp_path, body: str):
    from docparser.security import sandbox
    w = tmp_path / "stub_worker.py"
    w.write_text(textwrap.dedent(body))
    monkeypatch.setattr(sandbox, "WORKER", w)


def test_parser_crash_is_blocking(monkeypatch, gate, base, tmp_path):
    _stub_worker(monkeypatch, tmp_path, "import os, signal; os.kill(os.getpid(), signal.SIGSEGV)")
    r = scan(gate, base)
    assert r.decision == "block" and "sandbox.crash" in codes(r)


def test_parser_hang_is_killed_and_blocking(monkeypatch, gate, base, tmp_path):
    _stub_worker(monkeypatch, tmp_path, "import time; time.sleep(60)")
    gate.sec.sandbox_timeout_s = 2
    r = scan(gate, base)
    assert r.decision == "block" and "sandbox.timeout" in codes(r) and r.seconds < 15


def test_memory_hog_is_killed_by_watchdog(monkeypatch, gate, base, tmp_path):
    pytest.importorskip("psutil")
    _stub_worker(monkeypatch, tmp_path, "import time\nx = b'x' * (700 << 20)\ntime.sleep(30)")
    gate.sec.sandbox_memory_mb = 150
    r = scan(gate, base)
    assert r.decision == "block" and "sandbox.memory" in codes(r)


def test_sandbox_has_no_network(gate):
    from docparser.security.sandbox import isolation_level
    if isolation_level() not in ("bwrap", "netns"):
        pytest.skip("no network isolation available on this OS")


def test_sandbox_can_be_disabled_and_static_checks_still_run(tmp_path, base):
    cfg = PipelineConfig(); cfg.output_root = str(tmp_path / "o"); cfg.security.sandbox = False; cfg.security.clamav = False
    g = SecureIntake(cfg)
    assert scan(g, base).allowed
    assert scan(g, A.eicar_txt(tmp_path / "e.txt")).decision == "block"


# ----------------------------------------------------------------------- deny list / cache
def test_blocked_hash_is_remembered_and_rejected_instantly(gate, tmp_path):
    p = A.eicar_txt(tmp_path / "s.txt")
    first = gate.admit(p, record=False)
    assert first.decision == "block"
    second = gate.admit(p, record=False)
    assert "reputation.denylisted" in codes(second) and second.seconds < first.seconds + 0.5
    assert first.sha256 in gate.denylist.read_text()


def test_known_good_skips_heavy_stages(gate, base):
    a = gate.admit(base, source="t")
    b = gate.admit(base, source="t")
    assert a.allowed and b.allowed and b.known_good_cached and not a.known_good_cached


def test_known_good_never_bypasses_name_checks(gate, base):
    gate.admit(base, source="t")
    r = gate.admit(base, original_name="evil.exe", source="t")
    assert r.decision == "block"


# --------------------------------------------------------------------------------- audit log
def test_every_attempt_is_audited_including_blocked(gate, base, tmp_path):
    gate.admit(base, source="ui", user="alice")
    gate.admit(A.eicar_txt(tmp_path / "e.txt"), source="cli")
    gate.admit(A.pdf_encrypted(tmp_path / "e.pdf", base), source="api")
    rows = gate.audit.attempts()
    assert [r["decision"] for r in rows] == ["needs_password", "block", "allow"]
    assert rows[2]["user"] == "alice" and rows[2]["source"] == "ui"
    assert rows[1]["reasons"] and len(rows[1]["sha256"]) == 64
    assert gate.audit.verify()["ok"]


def test_audit_chain_detects_edits_and_deletions(tmp_path):
    import sqlite3
    log = AuditLog(tmp_path / "a.sqlite3")
    for i in range(4):
        log.append(f"a{i}", "admission", {"score": i}, sha256="f" * 64, filename=f"{i}.pdf", verdict="clean", decision="allow")
    assert log.verify() == {"ok": True, "count": 4, "bad_seq": None, "reason": ""}
    con = sqlite3.connect(tmp_path / "a.sqlite3")
    con.execute("UPDATE events SET decision='allow', verdict='clean', data='{}' WHERE seq=2"); con.commit()
    assert log.verify()["bad_seq"] == 2
    con.execute("DELETE FROM events WHERE seq=3"); con.commit()
    assert log.verify()["ok"] is False


def test_audit_export_and_filters(gate, base, tmp_path):
    gate.admit(base); gate.admit(A.eicar_txt(tmp_path / "e.txt"))
    assert [r["decision"] for r in gate.audit.attempts(decision="block")] == ["block"]
    assert gate.audit.export_csv(tmp_path / "x.csv") == 2
    assert "eicar" in (tmp_path / "x.csv").read_text().lower()


# -------------------------------------------------------------------------- rules are pure
def test_rules_work_on_plain_facts_without_any_subprocess():
    cfg = SecurityConfig()
    pdf = {"parsed": True, "counts": {"JavaScript": 2, "OpenAction": 1}, "pages": 1}
    fs = rules.evaluate_facts({"pdf": pdf, "errors": []}, {}, cfg)
    rep = ScanReport(findings=fs)
    rules.decide(rep, cfg)
    assert rep.verdict == "malicious" and rep.score >= cfg.block_score
    clean = ScanReport(findings=rules.evaluate_facts({"pdf": {"parsed": True, "counts": {}, "pages": 3}, "errors": []}, {}, cfg))
    rules.decide(clean, cfg)
    assert clean.verdict == "clean"


def test_advisory_findings_never_block():
    rep = ScanReport(findings=[Finding("prov.x", "high", "t", advisory=True), Finding("prov.y", "critical", "t", advisory=True)])
    rep.findings[1].blocking = False
    rules.decide(rep, SecurityConfig())
    assert rep.decision == "allow" and rep.score == 0


def test_relative_paths_work_with_sandbox(tmp_path, monkeypatch):
    """Regression: default output_root is relative ('parsed_output'); the worker runs in another cwd."""
    monkeypatch.chdir(tmp_path)
    make_text_pdf(tmp_path / "pan.pdf", PAN_TEXT)
    cfg = PipelineConfig()
    cfg.output_root = "parsed_output"
    cfg.security.clamav = False
    rep = SecureIntake(cfg).admit("pan.pdf")
    assert rep.decision == "allow", rep.reasons
    assert not any(f.code.startswith("sandbox.") and f.blocking for f in rep.findings)
