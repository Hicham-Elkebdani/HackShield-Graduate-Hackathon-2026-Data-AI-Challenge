"""Deterministic orchestration. The arbiter accepts only validated evidence."""

from __future__ import annotations

import re
from datetime import date as calendar_date
from pathlib import Path

from .arbiter import arbitrate
from .checks import audit_consistency, detect_fraud_signals
from .contract import select_contract_evidence
from .declaration import DeclarationPreview
from .groq_rag import generate_contract_analysis
from .models import ClaimInput, ClaimResult, Evidence, EvidenceStore, Fraud, PhotoAssessment, Policy
from .vision import photo_evidence


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
AMOUNT = re.compile(r"Montant\s+total\s+TTC\s*:\s*([\d\s.,]+)\s*EUR", re.IGNORECASE)
DATE = re.compile(r"Date\s+du\s+devis\s*:\s*(\d{4}-\d{2}-\d{2})", re.IGNORECASE)
ZONE = re.compile(r"Zone\s*:\s*(.+)", re.IGNORECASE)


def evidence(eid: str, kind: str, ref: str, statement: str, **attrs) -> Evidence:
    return Evidence(evidence_id=eid, source_type=kind, source_ref=ref, claim=statement, confidence=1.0, attributes=attrs)


def resolve_attachment(name: str) -> Path:
    path = (DATA / "synthetic-dataset" / name).resolve()
    if not path.is_relative_to(DATA.resolve()) or path.suffix.lower() not in {".txt", ".pdf", ".png", ".jpg", ".jpeg", ".svg"}:
        raise ValueError(f"invalid_input: unsupported attachment {name}")
    return path


def document_evidence(path: Path, number: int) -> tuple[list[Evidence], list[str]]:
    errors: list[str] = []
    try:
        if path.suffix.lower() == ".txt":
            text = path.read_text(encoding="utf-8")
        else:
            from pypdf import PdfReader

            text = "\n".join(page.extract_text() or "" for page in PdfReader(str(path)).pages)
    except Exception:
        return [], [f"extraction_failed: cannot read {path.name}"]
    if not text.strip():
        return [], [f"low_quality: no extractable text in {path.name}"]
    result: list[Evidence] = []
    source = path.name
    if match := AMOUNT.search(text):
        raw = match.group(1).strip().replace(" ", "").replace(",", ".")
        try:
            value = float(raw)
            result.append(evidence(f"ev-doc-amount-{number}", "pdf", f"{source}#amount", f"Devis : {value:.2f} EUR TTC.", amount_eur=value))
        except ValueError:
            errors.append(f"extraction_failed: invalid amount in {source}")
    if match := DATE.search(text):
        try:
            estimate_date = calendar_date.fromisoformat(match.group(1)).isoformat()
        except ValueError:
            errors.append(f"extraction_failed: invalid date in {source}")
        else:
            result.append(evidence(f"ev-doc-date-{number}", "pdf", f"{source}#date", f"Devis daté du {estimate_date}.", estimate_date=estimate_date))
    if match := ZONE.search(text):
        result.append(evidence(f"ev-doc-zone-{number}", "pdf", f"{source}#zone", f"Réparations : {match.group(1).strip()}.", zone=match.group(1).strip()))
    if not result:
        errors.append(f"extraction_failed: no supported fields in {source}")
    return result, errors


def process_claim(claim_data: dict, policy_data: dict, *, explain_contract: bool = False,
                  declaration: DeclarationPreview | None = None, form_submission: bool = False) -> ClaimResult:
    claim = ClaimInput.model_validate(claim_data)
    policy = Policy.model_validate(policy_data)
    if claim.policy_id != policy.policy_id:
        raise ValueError("invalid_input: policy_id does not match claim")
    description = claim.incident.description.strip()
    evidences = [
        evidence("ev-form-date", "form", "claim.json#/incident/date", f"Date déclarée : {claim.incident.date}.", incident_date=claim.incident.date.isoformat()),
        evidence("ev-form-type", "form", "claim.json#/incident/type", f"Type déclaré : {claim.incident.type}.", incident_type=claim.incident.type),
        evidence("ev-form-description", "form", "claim.json#/incident/description", description or "Aucun récit fourni.", description=description),
        evidence("ev-form-amount", "form", "claim.json#/estimated_amount_eur", f"Montant déclaré : {claim.estimated_amount_eur:.2f} EUR.", amount_eur=claim.estimated_amount_eur),
        evidence("ev-policy-coverage", "contract", "policies.json#/coverage", "Garanties de la police : " + ", ".join(policy.coverage), coverage=policy.coverage),
        evidence("ev-policy-dates", "contract", "policies.json#/effective_dates", "Validité de la police : " + str(policy.effective_from) + " au " + str(policy.effective_to), effective_from=policy.effective_from.isoformat(), effective_to=policy.effective_to.isoformat()),
        evidence("ev-policy-deductible", "contract", "policies.json#/deductible_eur", f"Franchise : {policy.deductible_eur:.2f} EUR.", deductible_eur=policy.deductible_eur),
    ]
    fields = {
        "ev-form-date": "incident_date", "ev-form-type": "incident_type",
        "ev-form-description": "description", "ev-form-amount": "amount_eur",
    }
    extracted_fields = declaration.model_dump(mode="json") if declaration else {}
    for item in evidences:
        if form_submission and (field := fields.get(item.evidence_id)):
            original = extracted_fields.get(field)
            if original is None:
                item.attributes["declaration_origin"] = "manual"
            elif original == item.attributes[field]:
                item.attributes["declaration_origin"] = "pdf_confirmed"
                item.source_ref = f"declaration.pdf#{field}"
            else:
                item.attributes.update(declaration_origin="pdf_corrected", pdf_extracted_value=original)
    errors: list[str] = []
    document_number = 0
    image_number = 0
    photos: list[PhotoAssessment] = []
    for attachment_index, name in enumerate(claim.attachments):
        try:
            path = resolve_attachment(name)
        except ValueError as exc:
            errors.append(str(exc))
            continue
        if not path.is_file():
            errors.append(f"invalid_input: missing attachment {name}")
        elif path.suffix.lower() in {".txt", ".pdf"}:
            document_number += 1
            extracted, doc_errors = document_evidence(path, document_number)
            evidences.extend(extracted)
            errors.extend(doc_errors)
        elif path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
            image_number += 1
            extracted, status, image_errors = photo_evidence(path, image_number)
            photos.append(PhotoAssessment(attachment_index=attachment_index, status=status,
                                          evidence_ids=[item.evidence_id for item in extracted]))
            evidences.extend(extracted)
            errors.extend(image_errors)
        # SVG illustrations contain textual labels and are never used as visual predictions.

    signals = detect_fraud_signals(evidences)
    score = round(min(1.0, 0.05 + sum(s.weight for s in signals)), 2)
    consistency = audit_consistency(evidences, signals, errors)
    evidences.extend(select_contract_evidence(evidences, signals, consistency))
    evidences.append(evidence("ev-risk-summary", "form", "derived#fraud-rules-v1", "Signaux calculés à partir des preuves citées.", signals=[s.model_dump() for s in signals]))
    store = EvidenceStore(
        claim_id=claim.claim_id,
        evidences=evidences,
        fraud=Fraud(score=score, signals=[signal.reason for signal in signals]),
        consistency=consistency,
        errors=errors,
    )
    decision = arbitrate(store)
    analysis = generate_contract_analysis(store, decision) if explain_contract else None
    return ClaimResult(decision=decision, evidence_store=store, contract_analysis=analysis, photo_assessments=photos)


def synthetic_cases() -> list[tuple[dict, dict]]:
    import json

    claims = json.loads((DATA / "synthetic-dataset" / "claims.json").read_text(encoding="utf-8"))
    policies = json.loads((DATA / "synthetic-dataset" / "policies.json").read_text(encoding="utf-8"))
    by_id = {p["policy_id"]: p for p in policies}
    return [(claim, by_id[claim["policy_id"]]) for claim in claims]
