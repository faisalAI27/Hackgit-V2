from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sqlite3
import threading
from typing import Any
from uuid import uuid4

from aidbridge.config import StorageConfig
from aidbridge.models import ApplicationCase


CaseSummary = dict[str, Any]


class Storage:
    """Lightweight persistence for hackathon use.

    Uses SQLite by default and supports an in-memory fallback.
    """

    def __init__(self, config: StorageConfig | None = None) -> None:
        self.config = config or StorageConfig.from_env()
        self._lock = threading.Lock()

        self._conn: sqlite3.Connection | None = None
        self._cases_mem: dict[str, ApplicationCase] = {}
        self._summaries_by_cnic_mem: dict[str, list[CaseSummary]] = {}
        self._summaries_by_phone_mem: dict[str, list[CaseSummary]] = {}
        self._doc_hashes_mem: dict[str, dict[str, str]] = {}

        if self.config.backend == "sqlite":
            self._conn = sqlite3.connect(self.config.sqlite_path)
            self._conn.row_factory = sqlite3.Row
            self._init_schema()

    def _init_schema(self) -> None:
        assert self._conn is not None
        with self._conn:
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS cases (
                    case_id TEXT PRIMARY KEY,
                    applicant_id TEXT NOT NULL,
                    cnic TEXT NOT NULL,
                    phone TEXT NOT NULL,
                    submitted_at TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cases_cnic ON cases(cnic)"
            )
            self._conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_cases_phone ON cases(phone)"
            )
            self._conn.execute(
                """
                CREATE TABLE IF NOT EXISTS doc_hashes (
                    hash TEXT PRIMARY KEY,
                    doc_id TEXT NOT NULL,
                    applicant_id TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def _build_summary(self, case_id: str, case: ApplicationCase) -> CaseSummary:
        return {
            "case_id": case_id,
            "applicant_id": case.form.applicant_id,
            "cnic": case.form.cnic,
            "phone": case.form.phone,
            "submitted_at": case.form.submitted_at.isoformat(),
            "fraud_score": case.fraud_score,
            "need_score": case.need_score,
            "allocation": case.allocation,
            "documents_count": len(case.documents),
        }

    def save_case(self, case: ApplicationCase) -> str:
        case_id = str(uuid4())
        summary = self._build_summary(case_id, case)

        with self._lock:
            if self.config.backend == "sqlite":
                assert self._conn is not None
                payload_json = case.model_dump_json()
                with self._conn:
                    self._conn.execute(
                        """
                        INSERT INTO cases (
                            case_id,
                            applicant_id,
                            cnic,
                            phone,
                            submitted_at,
                            payload_json
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            case_id,
                            case.form.applicant_id,
                            case.form.cnic,
                            case.form.phone,
                            case.form.submitted_at.isoformat(),
                            payload_json,
                        ),
                    )
            else:
                self._cases_mem[case_id] = case
                cnic = case.form.cnic
                phone = case.form.phone
                self._summaries_by_cnic_mem.setdefault(cnic, []).append(summary)
                self._summaries_by_phone_mem.setdefault(phone, []).append(summary)

        return case_id

    def find_by_cnic(self, cnic: str) -> list[CaseSummary]:
        target = cnic.strip()
        if not target:
            return []

        with self._lock:
            if self.config.backend == "sqlite":
                assert self._conn is not None
                rows = self._conn.execute(
                    """
                    SELECT case_id, payload_json
                    FROM cases
                    WHERE cnic = ?
                    ORDER BY created_at DESC
                    """,
                    (target,),
                ).fetchall()

                summaries: list[CaseSummary] = []
                for row in rows:
                    payload = json.loads(row["payload_json"])
                    summaries.append(
                        {
                            "case_id": row["case_id"],
                            "applicant_id": payload.get("form", {}).get("applicant_id"),
                            "cnic": payload.get("form", {}).get("cnic"),
                            "phone": payload.get("form", {}).get("phone"),
                            "submitted_at": payload.get("form", {}).get("submitted_at"),
                            "fraud_score": payload.get("fraud_score"),
                            "need_score": payload.get("need_score"),
                            "allocation": payload.get("allocation"),
                            "documents_count": len(payload.get("documents", [])),
                        }
                    )
                return summaries

            return list(self._summaries_by_cnic_mem.get(target, []))

    def is_duplicate_cnic(self, cnic: str) -> bool:
        return len(self.find_by_cnic(cnic)) > 0

    def find_by_phone(self, phone: str) -> list[CaseSummary]:
        target = phone.strip()
        if not target:
            return []

        with self._lock:
            if self.config.backend == "sqlite":
                assert self._conn is not None
                rows = self._conn.execute(
                    """
                    SELECT case_id, payload_json
                    FROM cases
                    WHERE phone = ?
                    ORDER BY created_at DESC
                    """,
                    (target,),
                ).fetchall()

                summaries: list[CaseSummary] = []
                for row in rows:
                    payload = json.loads(row["payload_json"])
                    summaries.append(
                        {
                            "case_id": row["case_id"],
                            "applicant_id": payload.get("form", {}).get("applicant_id"),
                            "cnic": payload.get("form", {}).get("cnic"),
                            "phone": payload.get("form", {}).get("phone"),
                            "submitted_at": payload.get("form", {}).get("submitted_at"),
                            "fraud_score": payload.get("fraud_score"),
                            "need_score": payload.get("need_score"),
                            "allocation": payload.get("allocation"),
                            "documents_count": len(payload.get("documents", [])),
                        }
                    )
                return summaries

            return list(self._summaries_by_phone_mem.get(target, []))

    def is_duplicate_phone(self, phone: str) -> bool:
        return len(self.find_by_phone(phone)) > 0

    def store_doc_hash(self, hash: str, doc_id: str, applicant_id: str) -> None:
        digest = hash.strip()
        if not digest:
            return

        with self._lock:
            if self.config.backend == "sqlite":
                assert self._conn is not None
                with self._conn:
                    self._conn.execute(
                        """
                        INSERT OR IGNORE INTO doc_hashes (hash, doc_id, applicant_id)
                        VALUES (?, ?, ?)
                        """,
                        (digest, doc_id, applicant_id),
                    )
            else:
                self._doc_hashes_mem.setdefault(
                    digest, {"doc_id": doc_id, "applicant_id": applicant_id}
                )

    def is_doc_hash_seen(self, hash: str) -> bool:
        digest = hash.strip()
        if not digest:
            return False

        with self._lock:
            if self.config.backend == "sqlite":
                assert self._conn is not None
                row = self._conn.execute(
                    "SELECT 1 FROM doc_hashes WHERE hash = ? LIMIT 1", (digest,)
                ).fetchone()
                return row is not None

            return digest in self._doc_hashes_mem


def compute_file_hash(file_path: str | Path, chunk_size: int = 65536) -> str | None:
    """Compute sha256 digest for a file, returning None on file access errors."""
    hasher = hashlib.sha256()
    path = Path(file_path)

    try:
        with path.open("rb") as file_obj:
            while True:
                chunk = file_obj.read(chunk_size)
                if not chunk:
                    break
                hasher.update(chunk)
    except (FileNotFoundError, PermissionError, IsADirectoryError, OSError):
        return None

    return hasher.hexdigest()


def load_json(path: str | Path) -> Any:
    with Path(path).open("r", encoding="utf-8") as f:
        return json.load(f)


def load_applicants(path: str | Path) -> list[dict[str, Any]]:
    data = load_json(path)
    if not isinstance(data, list):
        raise ValueError("Applicants file must contain a list of applicant objects.")
    return data
