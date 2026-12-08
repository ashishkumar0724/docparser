from conftest import VALID_AADHAAR, make_aadhaar
from docparser.extraction.validators import (
    format_aadhaar, is_valid_aadhaar, is_valid_epic, is_valid_pan, repair_epic, repair_pan, verhoeff_valid,
)
from docparser.extraction.masking import mask_value


def test_verhoeff_accepts_valid_and_rejects_single_digit_error():
    assert verhoeff_valid(VALID_AADHAAR)
    wrong = VALID_AADHAAR[:-1] + str((int(VALID_AADHAAR[-1]) + 1) % 10)
    assert not verhoeff_valid(wrong)


def test_aadhaar_rules():
    assert is_valid_aadhaar(VALID_AADHAAR)
    assert is_valid_aadhaar(format_aadhaar(VALID_AADHAAR))          # spaces tolerated
    assert not is_valid_aadhaar("123456789012")                      # starts with 1
    assert not is_valid_aadhaar(VALID_AADHAAR[:-1])                  # 11 digits
    assert is_valid_aadhaar(make_aadhaar("98765432109"))


def test_pan_validation_and_repair():
    assert is_valid_pan("ABCPK1234F")
    assert not is_valid_pan("ABCXK1234F")                            # 4th char must be an entity code
    assert repair_pan("ABCPK123 4F".replace(" ", "")) == "ABCPK1234F"
    assert repair_pan("ABCPKI234F") == "ABCPK1234F"                  # I -> 1
    assert repair_pan("ABCPK1234") is None


def test_epic_validation_and_repair():
    assert is_valid_epic("ABC1234567")
    assert repair_epic("ABC123456O") == "ABC1234560"                 # O -> 0
    assert repair_epic("A8C1234567") == "ABC1234567"                 # 8 -> B


def test_masking_hides_ids_but_not_names():
    assert mask_value("aadhaar_number", "2345 6789 0123").endswith("0123")
    assert "2345" not in mask_value("aadhaar_number", "2345 6789 0123")
    assert mask_value("pan_number", "ABCPK1234F") == "AB******4F"
    assert mask_value("name", "Rahul") == "Rahul"
