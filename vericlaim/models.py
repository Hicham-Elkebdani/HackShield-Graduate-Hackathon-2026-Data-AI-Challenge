from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class Incident(BaseModel):
    date: date
    type: str
    description: str = ""


class ClaimInput(BaseModel):
    claim_id: str = Field(min_length=1)
    domain: Literal["auto"] = "auto"
    policy_id: str = Field(min_length=1)
    incident: Incident
    estimated_amount_eur: float = Field(ge=0)
    attachments: list[str] = Field(default_factory=list)
    reported_by: str = "policyholder"

    @field_validator("attachments")
    @classmethod
    def supported_attachments(cls, items: list[str]) -> list[str]:
        if any(not isinstance(item, str) or not item.strip() for item in items):
            raise ValueError("Attachment paths must be nonempty strings")
        return items


class Policy(BaseModel):
    policy_id: str
    product: str
    effective_from: date
    effective_to: date
    coverage: list[str]
    deductible_eur: float = Field(ge=0)


class Evidence(BaseModel):
    evidence_id: str = Field(pattern=r"^ev-[a-z0-9-]+$")
    source_type: Literal["form", "image", "pdf", "audio", "contract"]
    source_ref: str
    claim: str
    confidence: float = Field(ge=0, le=1)
    attributes: dict[str, Any] = Field(default_factory=dict)


class Fraud(BaseModel):
    score: float = Field(ge=0, le=1)
    signals: list[str] = Field(default_factory=list)


class Consistency(BaseModel):
    status: Literal["consistent", "ambiguous", "inconsistent"]
    issues: list[str] = Field(default_factory=list)


class EvidenceStore(BaseModel):
    claim_id: str
    domain: Literal["auto"] = "auto"
    evidences: list[Evidence]
    fraud: Fraud
    consistency: Consistency
    errors: list[str] = Field(default_factory=list)


class FraudSignal(BaseModel):
    code: str
    reason: str
    weight: float
    evidence_ids: list[str]


class Decision(BaseModel):
    claim_id: str
    decision: Literal["covered", "not_covered", "undetermined"]
    route: Literal["automatic", "human_review", "fraud_review"]
    fraud_score: float = Field(ge=0, le=1)
    fraud_signals: list[FraudSignal]
    eligible_amount_eur: float | None = None
    citations: list[str]
    confidence: float = Field(ge=0, le=1)
    needs_human_review: bool
    explanation: str
    errors: list[str] = Field(default_factory=list)


class ContractCitation(BaseModel):
    clause_id: str
    quote: str
    source_ref: str


class ContractAnalysis(BaseModel):
    status: Literal["not_configured", "generated", "unavailable", "invalid_response"]
    model: str | None = None
    summary: str | None = None
    citations: list[ContractCitation] = Field(default_factory=list)


PhotoStatus = Literal["detected", "no_detection", "model_unavailable", "low_quality", "error"]


class PhotoAssessment(BaseModel):
    attachment_index: int = Field(ge=0)
    status: PhotoStatus
    evidence_ids: list[str]


class ClaimResult(BaseModel):
    decision: Decision
    evidence_store: EvidenceStore
    contract_analysis: ContractAnalysis | None = None
    photo_assessments: list[PhotoAssessment] = Field(default_factory=list)

