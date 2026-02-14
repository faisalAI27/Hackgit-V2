from __future__ import annotations

from pathlib import Path
from typing import Any

from agents import Agent

from aidbridge.models import ApplicationCase, Document, DocumentData
from aidbridge.tools.ocr import OCRTool, enrich_document


class DocumentExtractorAgent:
    def __init__(self, ocr_tool: OCRTool | None = None) -> None:
        self.ocr_tool = ocr_tool or OCRTool()
        self.sdk_agent = Agent(
            name="doc_extractor_agent",
            instructions=(
                "Role: Extract text and structured fields from uploaded documents. "
                "Always rely on OCR and field extraction tools, and return structured output."
            ),
        )

    def run(self, case: ApplicationCase) -> dict[str, Any]:
        extracted_docs: list[dict[str, Any]] = []
        for document in case.documents:
            enrich_document(document)
            extracted_docs.append(
                {
                    "doc_id": document.doc_id,
                    "doc_type": document.doc_type.value,
                    "text_length": len(document.extracted_text or ""),
                    "field_keys": sorted(document.extracted_fields.keys()),
                }
            )

        return {
            "agent": self.sdk_agent.name,
            "documents_processed": len(case.documents),
            "documents": extracted_docs,
        }

    # Backward compatibility with old pipeline path.
    def extract(self, doc_paths: list[str | Path]) -> list[DocumentData]:
        return [self.ocr_tool.extract(path) for path in doc_paths]

    def extract_documents(self, documents: list[Document]) -> list[Document]:
        for doc in documents:
            enrich_document(doc)
        return documents
