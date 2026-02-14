from aidbridge.models import Document, DocumentType
from aidbridge.tools.ocr import extract_fields, extract_text


def test_extract_text_from_txt_file(tmp_path) -> None:
    doc_path = tmp_path / "note.txt"
    doc_path.write_text("Name: Sara Khan\nCNIC: 12345-1234567-1\n", encoding="utf-8")

    doc = Document(doc_id="D1", doc_type=DocumentType.CNIC_FRONT, file_path=str(doc_path))
    text = extract_text(doc)

    assert "Sara Khan" in text
    assert doc.extracted_text == text


def test_extract_text_from_json_stub(tmp_path) -> None:
    doc_path = tmp_path / "ocr.json"
    doc_path.write_text('{"extracted_text":"Hospital Name: City Care"}', encoding="utf-8")

    doc = Document(doc_id="D2", doc_type=DocumentType.MEDICAL_DOC, file_path=str(doc_path))
    text = extract_text(doc)

    assert "Hospital Name" in text


def test_extract_fields_regex() -> None:
    text = (
        "Name: Omar Ali\n"
        "CNIC: 12345-1234567-1\n"
        "Address: Model Town, Lahore\n"
        "Salary: Rs. 85,000\n"
        "Employer: AidBridge Pvt Ltd\n"
        "Date: 2026-02-14\n"
    )

    fields = extract_fields(DocumentType.INCOME_PROOF, text)

    assert fields.get("name") == "Omar Ali"
    assert fields.get("cnic") == "12345-1234567-1"
    assert fields.get("salary_amount") == 85000.0
    assert fields.get("employer") == "AidBridge Pvt Ltd"
    assert fields.get("date") == "2026-02-14"
