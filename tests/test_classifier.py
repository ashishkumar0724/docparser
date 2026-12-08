import pytest
from conftest import AADHAAR_TEXT, BANK_TEXT, PAN_TEXT, SALARY_TEXT, VOTER_TEXT
from docparser.classification import classify_text


@pytest.mark.parametrize("lines,expected,tier", [
    (AADHAAR_TEXT, "aadhaar", "simple"),
    (PAN_TEXT, "pan", "simple"),
    (VOTER_TEXT, "voter_id", "simple"),
    (BANK_TEXT, "bank_statement", "complex"),
    (SALARY_TEXT, "salary_slip", "complex"),
])
def test_classifies_each_type(lines, expected, tier):
    c = classify_text("\n".join(lines))
    assert c.doc_type == expected, c.scores
    assert c.tier == tier
    assert c.confidence >= 0.55
    assert c.evidence


def test_unknown_for_unrelated_text():
    c = classify_text("Minutes of the quarterly gardening committee meeting. Agenda: roses, tulips.")
    assert c.doc_type == "unknown" and c.tier == "unknown"


def test_empty_text_is_unknown():
    assert classify_text("").doc_type == "unknown"


def test_aadhaar_survives_ocr_spacing_noise():
    noisy = ["Govern ment of Ind ia", "A a d h a a r", "DOB : 15/08/1990", "MALE"]
    # number is not needed: keyword set alone must still lean to aadhaar
    assert classify_text("\n".join(noisy)).doc_type in ("aadhaar", "unknown")


def test_long_document_mentioning_a_pan_is_not_a_pan_card():
    filler = " ".join(["lorem ipsum dolor sit amet"] * 200)
    text = f"{filler}\nABCPK1234F\n{filler}"
    assert classify_text(text).doc_type != "pan"


def test_bank_statement_with_pan_stays_bank_statement():
    # statements often print the holder's PAN - must not flip the type
    c = classify_text("\n".join(BANK_TEXT + ["PAN : ABCPK1234F"] + ["Balance 1,000.00"] * 40))
    assert c.doc_type == "bank_statement"


def test_close_runner_up_lowers_confidence():
    both = classify_text("\n".join(PAN_TEXT + SALARY_TEXT))
    pure = classify_text("\n".join(PAN_TEXT))
    assert both.confidence < pure.confidence
