from __future__ import annotations

from datetime import datetime
from enum import Enum
import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


CNIC_PATTERN = re.compile(r"^(?:\d{13}|\d{5}-\d{7}-\d)$")


class AidCategory(str, Enum):
    FOOD = "food"
    MEDICAL = "medical"
    EDUCATION = "education"
    RENT = "rent"
    EMERGENCY = "emergency"
    OTHER = "other"


class IncomeSource(str, Enum):
    UNEMPLOYED = "unemployed"
    DAILY_WAGE = "daily_wage"
    PRIVATE_JOB = "private_job"
    GOVT_JOB = "govt_job"
    BUSINESS = "business"
    OTHER = "other"


class ApplicantForm(BaseModel):
    applicant_id: str
    name: str
    cnic: str
    phone: str
    address: str
    city: str
    household_size: int | None = Field(default=None, gt=0)
    family_members_count: int | None = Field(default=None, gt=0)
    dependents_count: int = Field(default=0, ge=0)
    # Backward compatibility with older payloads that used `dependents`.
    dependents: int | None = Field(default=None, ge=0)
    monthly_income_claimed: float = Field(ge=0)
    income_source: IncomeSource | str = IncomeSource.OTHER
    housing_status: Literal["rent", "own", "temporary"]
    monthly_rent_amount: float | None = Field(default=None, ge=0)
    aid_category: AidCategory | str = AidCategory.OTHER
    medical_flag: bool = False
    requested_amount: float = Field(ge=0)
    reason_text: str = ""
    data_processing_consent: bool = False
    verification_consent: bool = False
    submitted_at: datetime

    @field_validator("cnic")
    @classmethod
    def validate_cnic(cls, value: str) -> str:
        normalized = value.strip()
        if not CNIC_PATTERN.match(normalized):
            raise ValueError("cnic must match 13 digits or 12345-1234567-1 format")
        return normalized

    @model_validator(mode="after")
    def normalize_household_and_dependents(self) -> "ApplicantForm":
        if self.household_size is None and self.family_members_count is not None:
            self.household_size = self.family_members_count
        if self.family_members_count is None and self.household_size is not None:
            self.family_members_count = self.household_size

        if self.dependents is None:
            self.dependents = self.dependents_count
        if self.dependents_count == 0 and self.dependents:
            self.dependents_count = self.dependents

        return self


class DocumentType(str, Enum):
    CNIC_FRONT = "CNIC_FRONT"
    CNIC_BACK = "CNIC_BACK"
    UTILITY_BILL = "UTILITY_BILL"
    INCOME_PROOF = "INCOME_PROOF"
    MEDICAL_DOC = "MEDICAL_DOC"
    RENT_AGREEMENT = "RENT_AGREEMENT"
    SCHOOL_FEE_SLIP = "SCHOOL_FEE_SLIP"
    OTHER = "OTHER"


class Document(BaseModel):
    doc_id: str
    doc_type: DocumentType
    file_path: str
    extracted_text: str | None = None
    extracted_fields: dict[str, Any] = Field(default_factory=dict)
    hash: str | None = None


class ApplicationCase(BaseModel):
    form: ApplicantForm
    documents: list[Document] = Field(default_factory=list)
    derived_profile: dict[str, Any] = Field(default_factory=dict)
    risk_signals: list[str] = Field(default_factory=list)
    fraud_score: float = Field(default=0.0, ge=0, le=100)
    need_score: float = Field(default=0.0, ge=0, le=100)
    allocation: float | None = Field(default=None, ge=0)


class DecisionStatus(str, Enum):
    AUTO_APPROVE = "AUTO_APPROVE"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    REQUEST_MORE_INFO = "REQUEST_MORE_INFO"
    REJECT = "REJECT"


# Backward-compatible models used by the existing pipeline tools.
class DocumentData(BaseModel):
    doc_type: str
    fields: dict[str, Any] = Field(default_factory=dict)
    source_path: str


class ValidationFinding(BaseModel):
    code: str
    severity: str
    message: str


class NeedScoreResult(BaseModel):
    score: float = Field(ge=0, le=100)
    category: str
    factors: dict[str, float] = Field(default_factory=dict)


class AllocationResult(BaseModel):
    amount: float = Field(ge=0)
    priority: str
    reason_codes: list[str] = Field(default_factory=list)


class DecisionReport(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    status: DecisionStatus = DecisionStatus.NEEDS_REVIEW
    fraud_score: float = Field(ge=0, le=100)
    need_score: float = Field(ge=0, le=100)
    recommended_amount: float = Field(default=0.0, ge=0)
    reasons: list[str] = Field(default_factory=list)
    next_steps: list[str] = Field(default_factory=list)

    # Optional fields for compatibility with existing pipeline output.
    applicant_id: str | None = None
    findings: list[ValidationFinding] = Field(default_factory=list)
    allocation: AllocationResult | None = None
    explanation: str | None = None
    extracted_documents: list[DocumentData] = Field(default_factory=list)

    @field_validator("need_score", mode="before")
    @classmethod
    def coerce_need_score(cls, value: Any) -> float:
        if isinstance(value, NeedScoreResult):
            return value.score
        return float(value)

    @model_validator(mode="after")
    def populate_defaults(self) -> "DecisionReport":
        if self.recommended_amount == 0 and self.allocation is not None:
            self.recommended_amount = self.allocation.amount

        if not self.reasons:
            self.reasons = [f.code for f in self.findings] or ["NO_MAJOR_ISSUES"]

        status_explicitly_set = "status" in self.model_fields_set
        if not status_explicitly_set and self.status == DecisionStatus.NEEDS_REVIEW:
            if any(f.code == "MISSING_FIELD" for f in self.findings):
                self.status = DecisionStatus.REQUEST_MORE_INFO
            elif self.fraud_score >= 70:
                self.status = DecisionStatus.REJECT
            elif self.fraud_score < 40:
                self.status = DecisionStatus.AUTO_APPROVE

        if not self.next_steps:
            if self.status == DecisionStatus.AUTO_APPROVE:
                self.next_steps = ["Disburse recommended amount"]
            elif self.status == DecisionStatus.NEEDS_REVIEW:
                self.next_steps = ["Escalate to manual reviewer"]
            elif self.status == DecisionStatus.REQUEST_MORE_INFO:
                self.next_steps = ["Request missing or corrected documents"]
            else:
                self.next_steps = ["Notify applicant with rejection rationale"]

        return self

    def to_dict(self) -> dict[str, Any]:
        return self.model_dump(mode="json")
