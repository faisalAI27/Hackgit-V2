from __future__ import annotations

import json
import logging
from pathlib import Path
import re
from typing import Any

from aidbridge.models import Document, DocumentData, DocumentType

logger = logging.getLogger(__name__)

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
SUPPORTED_DOC_TYPES = {doc_type.value for doc_type in DocumentType}


def _safe_read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="latin-1", errors="ignore")


def _json_to_text(payload: dict[str, Any]) -> str:
    for key in ("extracted_text", "text", "ocr_text", "raw_text"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value

    fields = payload.get("fields")
    if isinstance(fields, dict) and fields:
        return "\n".join(f"{k}: {v}" for k, v in fields.items())

    return ""


def _load_sidecar_text(path: Path) -> str:
    sidecar = path.with_suffix(".txt")
    if sidecar.exists() and sidecar.is_file():
        return _safe_read_text(sidecar)
    return ""


def _run_optional_ocr(path: Path) -> str:
    try:
        import pytesseract  # type: ignore
    except Exception:
        logger.warning("Optional OCR unavailable (pytesseract not installed): %s", path)
        return ""

    suffix = path.suffix.lower()

    if suffix in IMAGE_SUFFIXES:
        try:
            from PIL import Image  # type: ignore

            with Image.open(path) as img:
                return pytesseract.image_to_string(img)
        except Exception as exc:
            logger.warning("Image OCR failed for %s: %s", path, exc)
            return ""

    if suffix == ".pdf":
        try:
            from pdf2image import convert_from_path  # type: ignore

            pages = convert_from_path(str(path), dpi=200)
            extracted = [pytesseract.image_to_string(page) for page in pages]
            return "\n".join(part.strip() for part in extracted if part.strip())
        except Exception as exc:
            logger.warning(
                "PDF OCR fallback unavailable/failed for %s (install pdf2image + poppler): %s",
                path,
                exc,
            )
            return ""

    logger.warning("No OCR strategy for extension %s (%s)", suffix, path)
    return ""


def extract_text(document: Document) -> str:
    """Extract text from a document via stub mode or optional OCR."""
    path = Path(document.file_path)

    if not path.exists() or not path.is_file():
        logger.warning("Document file not found: %s", path)
        document.extracted_text = ""
        return ""

    suffix = path.suffix.lower()
    text = ""

    if suffix == ".txt":
        text = _safe_read_text(path)
    elif suffix == ".json":
        try:
            payload = json.loads(_safe_read_text(path))
            if isinstance(payload, dict):
                text = _json_to_text(payload)
            else:
                logger.warning("JSON document is not an object: %s", path)
        except json.JSONDecodeError as exc:
            logger.warning("Invalid JSON in %s: %s", path, exc)
    else:
        # MVP stub mode: prefer sidecar extracted text before live OCR.
        text = _load_sidecar_text(path)
        if not text:
            text = _run_optional_ocr(path)

    document.extracted_text = text
    return text


def _first_match(pattern: str, text: str, flags: int = re.IGNORECASE) -> str | None:
    match = re.search(pattern, text, flags)
    if not match:
        return None
    value = match.group(1).strip()
    return value if value else None


def extract_fields(doc_type: DocumentType | str, text: str) -> dict[str, Any]:
    """Regex-based field extraction for hackathon MVP use."""
    doc_type_str = doc_type.value if isinstance(doc_type, DocumentType) else str(doc_type).strip()
    try:
        normalized_doc_type = DocumentType(doc_type_str)
    except ValueError:
        logger.warning("Unsupported doc_type for extraction: %s", doc_type_str)
        return {}

    if not text or not text.strip():
        return {}

    common_fields: dict[str, Any] = {}

    name = _first_match(r"\b(?:name|full\s*name|applicant\s*name)\s*[:\-]\s*([^\n]+)", text)
    cnic = _first_match(r"\b(?:cnic|national\s*id|nic)\s*[:\-]?\s*(\d{5}-?\d{7}-?\d|\d{13})", text)
    address = _first_match(r"\b(?:address|residential\s*address)\s*[:\-]\s*([^\n]+)", text)
    bill_name = _first_match(r"\b(?:bill\s*name|consumer\s*name)\s*[:\-]\s*([^\n]+)", text)
    bill_address = _first_match(r"\b(?:bill\s*address|service\s*address)\s*[:\-]\s*([^\n]+)", text)
    salary_raw = _first_match(r"\b(?:salary|monthly\s*salary|income)\s*[:\-]?\s*(?:rs\.?\s*)?([\d,]+(?:\.\d{1,2})?)", text)
    employer = _first_match(r"\b(?:employer|company|organization)\s*[:\-]\s*([^\n]+)", text)
    hospital_name = _first_match(r"\b(?:hospital\s*name|hospital|clinic)\s*[:\-]\s*([^\n]+)", text)
    date = _first_match(
        r"\b(?:date|issued\s*on|issue\s*date)\s*[:\-]\s*"
        r"(\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|[A-Za-z]{3,9}\s+\d{1,2},\s*\d{4})",
        text,
    )

    if name:
        common_fields["name"] = name
    if cnic:
        common_fields["cnic"] = cnic
    if address:
        common_fields["address"] = address
    if bill_name:
        common_fields["bill_name"] = bill_name
    if bill_address:
        common_fields["bill_address"] = bill_address
    if salary_raw:
        common_fields["salary_amount"] = float(salary_raw.replace(",", ""))
    if employer:
        common_fields["employer"] = employer
    if hospital_name:
        common_fields["hospital_name"] = hospital_name
    if date:
        common_fields["date"] = date

    if normalized_doc_type in {DocumentType.CNIC_FRONT, DocumentType.CNIC_BACK}:
        fields = {k: common_fields[k] for k in ("name", "cnic", "address") if k in common_fields}
    elif normalized_doc_type == DocumentType.UTILITY_BILL:
        fields = {
            k: common_fields[k]
            for k in ("bill_name", "bill_address", "date", "name", "address")
            if k in common_fields
        }
    elif normalized_doc_type == DocumentType.INCOME_PROOF:
        fields = {
            k: common_fields[k]
            for k in ("salary_amount", "employer", "name", "cnic", "date")
            if k in common_fields
        }
    elif normalized_doc_type == DocumentType.MEDICAL_DOC:
        fields = {
            k: common_fields[k] for k in ("hospital_name", "name", "cnic", "date") if k in common_fields
        }
    elif normalized_doc_type == DocumentType.RENT_AGREEMENT:
        fields = {
            k: common_fields[k] for k in ("name", "address", "date") if k in common_fields
        }
    elif normalized_doc_type == DocumentType.SCHOOL_FEE_SLIP:
        fee_amount_raw = _first_match(
            r"\b(?:fee|tuition|amount)\s*[:\-]?\s*(?:rs\.?\s*)?([\d,]+(?:\.\d{1,2})?)",
            text,
        )
        school_name = _first_match(r"\b(?:school|institute|college)\s*[:\-]\s*([^\n]+)", text)
        fields = {k: common_fields[k] for k in ("name", "date") if k in common_fields}
        if fee_amount_raw:
            fields["fee_amount"] = float(fee_amount_raw.replace(",", ""))
        if school_name:
            fields["school_name"] = school_name
    else:
        # OTHER documents are accepted but may not have a fixed extraction schema.
        fields = common_fields

    fields["doc_type_detected"] = normalized_doc_type.value
    return fields


def enrich_document(document: Document) -> Document:
    text = extract_text(document)
    document.extracted_fields = extract_fields(document.doc_type, text)
    return document


class OCRTool:
    """OCR wrapper with backward-compatible legacy path extraction."""

    def extract_document(self, document: Document) -> Document:
        return enrich_document(document)

    def extract(self, path: str | Path) -> DocumentData:
        doc_path = Path(path)
        if not doc_path.exists():
            raise FileNotFoundError(f"Document not found: {doc_path}")

        # Keep compatibility with structured sample JSON docs.
        if doc_path.suffix.lower() == ".json":
            with doc_path.open("r", encoding="utf-8") as f:
                data: dict[str, Any] = json.load(f)
            doc_type = str(data.get("doc_type", "unknown"))
            fields = data.get("fields", {})
            if not isinstance(fields, dict):
                raise ValueError(f"Invalid fields format in {doc_path}")
            return DocumentData(doc_type=doc_type, fields=fields, source_path=str(doc_path))

        legacy_doc = Document(
            doc_id=doc_path.stem,
            doc_type=DocumentType.OTHER,
            file_path=str(doc_path),
        )
        enrich_document(legacy_doc)

        return DocumentData(
            doc_type=legacy_doc.doc_type.value,
            fields=legacy_doc.extracted_fields,
            source_path=str(doc_path),
        )
