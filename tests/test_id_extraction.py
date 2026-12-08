from conftest import AADHAAR_TEXT, PAN_TEXT, VALID_AADHAAR_SPACED, VOTER_TEXT
from docparser.extraction import extract_id_fields, markdown_to_text, merge_extractions


def vals(ex):
    return {k: v.value for k, v in ex.fields.items()}


def test_pan_full():
    ex = extract_id_fields("pan", "\n".join(PAN_TEXT))
    v = vals(ex)
    assert v["pan_number"] == "ABCPK1234F"
    assert v["name"] == "RAHUL KUMAR SHARMA"
    assert v["father_name"] == "SURESH SHARMA"
    assert v["dob"] == "15/08/1990"
    assert v["holder_type"] == "Individual"
    assert not ex.missing_required and not ex.missing_expected


def test_pan_repairs_ocr_confusion_with_lower_confidence():
    ex = extract_id_fields("pan", "Permanent Account Number\nABCPKI234F\nName\nRAHUL SHARMA")
    assert vals(ex)["pan_number"] == "ABCPK1234F"
    assert ex.fields["pan_number"].confidence < 0.9
    assert any("corrected" in n for n in ex.notes)


def test_pan_missing_number_is_reported():
    ex = extract_id_fields("pan", "INCOME TAX DEPARTMENT\nName\nRAHUL SHARMA")
    assert ex.missing_required == ["pan_number"]
    assert ex.needs_escalation(0.7)


def test_aadhaar_front():
    ex = extract_id_fields("aadhaar", "\n".join(AADHAAR_TEXT))
    v = vals(ex)
    assert v["aadhaar_number"] == VALID_AADHAAR_SPACED
    assert v["name"] == "Rahul Kumar Sharma"
    assert v["dob"] == "15/08/1990"
    assert v["gender"] == "Male"
    assert v["vid"] == "9123 4567 8901 2345"


def test_vid_is_never_mistaken_for_the_aadhaar_number():
    ex = extract_id_fields("aadhaar", "Government of India\nDOB: 01/01/1991\nFemale\nVID : 9123 4567 8901 2345")
    assert "aadhaar_number" not in ex.fields
    assert ex.missing_required == ["aadhaar_number"]


def test_aadhaar_bad_checksum_is_not_accepted_as_validated():
    bad = "2345 6789 0124" if VALID_AADHAAR_SPACED != "2345 6789 0124" else "2345 6789 0125"
    ex = extract_id_fields("aadhaar", f"Aadhaar No: {bad}\nDOB: 01/01/1991")
    if "aadhaar_number" in ex.fields:
        assert ex.fields["aadhaar_number"].confidence <= 0.5
        assert any("Verhoeff" in n for n in ex.notes)


def test_aadhaar_masked_number():
    ex = extract_id_fields("aadhaar", "Government of India\nRahul Sharma\nDOB: 01/01/1991\nMale\nXXXX XXXX 9012")
    assert vals(ex)["aadhaar_number"] == "XXXX XXXX 9012"
    assert any("masked" in n for n in ex.notes)


def test_aadhaar_back_side_only_needs_number():
    back = ["Address:", "S/O Suresh Sharma, 12 MG Road, Pune, Maharashtra 411001", VALID_AADHAAR_SPACED]
    ex = extract_id_fields("aadhaar", "\n".join(back))
    assert vals(ex)["pincode"] == "411001"
    assert not ex.missing_expected


def test_voter():
    ex = extract_id_fields("voter_id", "\n".join(VOTER_TEXT))
    v = vals(ex)
    assert v["epic_number"] == "ABC1234567"
    assert v["name"] == "Rahul Sharma"
    assert v["relation_name"] == "Suresh Sharma"
    assert v["dob"] == "15/08/1990"


def test_markdown_table_is_flattened_for_extraction():
    md = "| Name | RAHUL KUMAR SHARMA |\n| --- | --- |\n| PAN | ABCPK1234F |\n"
    ex = extract_id_fields("pan", markdown_to_text(md))
    assert vals(ex)["pan_number"] == "ABCPK1234F"


def test_merge_prefers_higher_confidence_and_unions_fields():
    weak = extract_id_fields("pan", "ABCPKI234F")                          # repaired, 0.80, no name
    strong = extract_id_fields("pan", "\n".join(PAN_TEXT))
    merged = merge_extractions(weak, strong)
    assert merged.fields["pan_number"].confidence == 0.97
    assert merged.fields["name"].value == "RAHUL KUMAR SHARMA"
