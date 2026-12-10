"""Deterministic orchestration. The arbiter accepts only validated evidence."""

from __future__ import annotations

import re
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from .arbiter import arbitrate
from .checks import BASE_RISK, audit_consistency, check_photos, check_repair_zone, detect_fraud_signals, reconcile_estimates
from .contract import select_contract_evidence
from .declaration import DeclarationPreview
from .document_values import parse_document_date, parse_euro_amount
from .groq_rag import audit_narrative, generate_contract_analysis
from .models import ClaimInput, ClaimResult, Evidence, EvidenceStore, Fraud, PhotoAssessment, Policy
from .pdf_text import DocumentPage, read_pdf_pages
from .vision import photo_evidence


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
AMOUNT = re.compile(r"\b(?:Montant\s+)?total\s+TTC\b[^\S\n]*:?[^\S\n]*([^\r\n]*)", re.IGNORECASE)
DATE = re.compile(r"\bDate\s+du\s+devis\b[^\S\n]*:?[^\S\n]*([^\r\n]*)", re.IGNORECASE)
ZONE = re.compile(r"^[^\S\r\n]*Zone[^\S\r\n]*:[^\S\r\n]*([^\r\n]+)", re.IGNORECASE | re.MULTILINE)
# Shared by all requests in this process. Workers only return per-attachment data.
_attachment_pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="vericlaim-piece")


@dataclass
class AttachmentResult:
    evidences: list[Evidence] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    photo: PhotoAssessment | None = None


def evidence(eid: str, kind: str, ref: str, statement: str, **attrs) -> Evidence:
    return Evidence(evidence_id=eid, source_type=kind, source_ref=ref, claim=statement, confidence=1.0, attributes=attrs)


def resolve_attachment(name: str) -> Path:
    path = (DATA / "synthetic-dataset" / name).resolve()
    if not path.is_relative_to(DATA.resolve()) or path.suffix.lower() not in {".txt", ".pdf", ".png", ".jpg", ".jpeg", ".svg"}:
        raise ValueError(f"invalid_input: unsupported attachment {name}")
    return path


def document_evidence(path: Path, number: int) -> tuple[list[Evidence], list[str]]:
    is_pdf = path.suffix.lower() == ".pdf"
    try:
        if is_pdf:
            pages = read_pdf_pages(path.read_bytes())
        else:
            pages = [DocumentPage(path.read_text(encoding="utf-8"), "text")]
    except Exception:
        return [], [f"extraction_failed: cannot read {path.name}"]
    errors = [f"low_quality: {path.name}#page={number} : {page.error}"
              for number, page in enumerate(pages, 1) if page.error]
    if not any(page.text.strip() for page in pages):
        return [], errors or [f"low_quality: no extractable text in {path.name}"]

    result: list[Evidence] = []
    amount_count = 0
    date_count = 0
    seen_dates: set[str] = set()
    zone_count = 0
    for page_number, document_page in enumerate(pages, start=1):
        page = document_page.text
        origin = {"extraction_method": document_page.method} if is_pdf else {}
        source = f"{path.name}#page={page_number}" if is_pdf else path.name
        fragment = "&" if is_pdf else "#"
        for match in AMOUNT.finditer(page):
            amount = parse_euro_amount(match[1])
            if amount is None:
                errors.append(f"extraction_failed: invalid estimate amount in {source}")
                continue
            amount_count += 1
            suffix = f"-{amount_count}" if amount_count > 1 else ""
            result.append(evidence(f"ev-doc-amount-{number}{suffix}", "pdf", f"{source}{fragment}amount={amount_count}",
                                   f"Devis : {amount:.2f} EUR TTC.", amount_eur=amount, **origin))
        for match in DATE.finditer(page):
            date = parse_document_date(match[1])
            if date is None:
                errors.append(f"extraction_failed: invalid estimate date in {source}")
                continue
            date_count += 1
            date_value = date.isoformat()
            seen_dates.add(date_value)
            suffix = f"-{date_count}" if date_count > 1 else ""
            result.append(evidence(f"ev-doc-date-{number}{suffix}", "pdf", f"{source}{fragment}date={date_count}",
                                   f"Devis daté du {date_value}.", estimate_date=date_value, **origin))
        for match in ZONE.finditer(page):
            zone = match[1].strip()
            if not zone:
                continue
            zone_count += 1
            suffix = f"-{zone_count}" if zone_count > 1 else ""
            result.append(evidence(f"ev-doc-zone-{number}{suffix}", "pdf", f"{source}{fragment}zone{suffix}",
                                   f"Réparations : {zone}.", zone=zone, **origin))
    if len(seen_dates) > 1:
        errors.append(f"extraction_failed: conflicting estimate dates in {path.name}")
    if not result and not errors:
        errors.append(f"extraction_failed: no supported fields in {path.name}")
    return result, errors


def _extract_attachment(path: Path, number: int, photo_index: int | None) -> AttachmentResult:
    try:
        if photo_index is None:
            items, errors = document_evidence(path, number)
            return AttachmentResult(items, errors)
        items, status, errors = photo_evidence(path, number)
        photo = PhotoAssessment(attachment_index=photo_index, status=status,
                                evidence_ids=[item.evidence_id for item in items])
        if status in {"low_quality", "model_unavailable", "no_detection"}:
            detail = {
                "low_quality": "Qualité insuffisante pour l’analyse de la photo.",
                "model_unavailable": "Photo reçue. Le modèle de détection est indisponible.",
                "no_detection": "Photo analysée. Aucune zone de dommage détectée.",
            }
            items = [*items, evidence(f"ev-image-status-{number}", "image", path.name, detail[status], status=status)]
        return AttachmentResult(items, errors, photo)
    except Exception as exc:
        # An individual extractor failure must leave sibling evidence available to the audit.
        error = f"extraction_failed: {path.name} ({type(exc).__name__})"
        photo = None if photo_index is None else PhotoAssessment(attachment_index=photo_index, status="error", evidence_ids=[])
        return AttachmentResult(errors=[error], photo=photo)


def _extract_attachments(names: list[str]) -> list[AttachmentResult]:
    pending: list[Future[AttachmentResult] | AttachmentResult] = []
    document_number = image_number = 0
    for index, name in enumerate(names):
        try:
            path = resolve_attachment(name)
        except ValueError as exc:
            pending.append(AttachmentResult(errors=[str(exc)]))
            continue
        if not path.is_file():
            pending.append(AttachmentResult(errors=[f"invalid_input: missing attachment {name}"]))
        elif path.suffix.lower() in {".txt", ".pdf"}:
            document_number += 1
            pending.append(_attachment_pool.submit(_extract_attachment, path, document_number, None))
        elif path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
            image_number += 1
            pending.append(_attachment_pool.submit(_extract_attachment, path, image_number, index))
        # SVG fixtures are illustrations, not visual predictions.
    return [item.result() if isinstance(item, Future) else item for item in pending]


def process_claim(claim_data: dict, policy_data: dict, *, explain_contract: bool = False, audit_story: bool = False,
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
            if declaration and (sources := declaration.sources_for(field)):
                item.attributes["pdf_sources"] = sources
            if original is None:
                item.attributes["declaration_origin"] = "manual"
            elif original == item.attributes[field]:
                item.attributes["declaration_origin"] = "pdf_confirmed"
                item.source_ref = f"declaration.pdf#{field}"
            else:
                item.attributes.update(declaration_origin="pdf_corrected", pdf_extracted_value=original)
    errors: list[str] = []
    photos: list[PhotoAssessment] = []
    for attachment in _extract_attachments(claim.attachments):
        evidences.extend(attachment.evidences)
        errors.extend(attachment.errors)
        if attachment.photo is not None:
            photos.append(attachment.photo)

    if audit_story:
        narrative = next(item for item in evidences if item.evidence_id == "ev-form-description")
        narrative.attributes["narrative_audit"] = audit_narrative(description, claim.incident.type)
    if reconciliation := reconcile_estimates(evidences):
        evidences.append(reconciliation)
    if photo_review := check_photos(evidences):
        evidences.append(photo_review)
    if zone_review := check_repair_zone(evidences):
        evidences.append(zone_review)
    signals = detect_fraud_signals(evidences)
    score = round(min(1.0, BASE_RISK + sum(s.weight for s in signals)), 2)
    consistency = audit_consistency(evidences, signals, errors)
    evidences.extend(select_contract_evidence(evidences, signals, consistency))
    evidences.append(evidence("ev-risk-summary", "form", "derived#fraud-rules-v2", "Signaux calculés à partir des preuves citées.", signals=[s.model_dump() for s in signals]))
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
