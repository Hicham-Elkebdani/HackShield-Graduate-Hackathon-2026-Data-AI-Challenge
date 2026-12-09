"""Deterministic orchestration. The arbiter accepts only validated evidence."""

from __future__ import annotations

import re
from pathlib import Path

from pydantic import ValidationError

from .models import ClaimInput, ClaimResult, Consistency, Decision, Evidence, EvidenceStore, Fraud, FraudSignal, Policy
from .vision import photo_evidence


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
CONTRACT = DATA / "synthetic-dataset" / "contracts" / "auto-policy-synthetic.md"
AMOUNT = re.compile(r"Montant\s+total\s+TTC\s*:\s*([\d\s.,]+)\s*EUR", re.IGNORECASE)
DATE = re.compile(r"Date\s+du\s+devis\s*:\s*(\d{4}-\d{2}-\d{2})", re.IGNORECASE)
ZONE = re.compile(r"Zone\s*:\s*(.+)", re.IGNORECASE)


def clauses() -> dict[str, str]:
    text = CONTRACT.read_text(encoding="utf-8")
    parts = re.split(r"(?=^## Clause C-\d+)", text, flags=re.MULTILINE)
    return {match.group(1): part.strip() for part in parts if (match := re.search(r"^## Clause (C-\d+)", part))}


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
        result.append(evidence(f"ev-doc-date-{number}", "pdf", f"{source}#date", f"Devis daté du {match.group(1)}.", estimate_date=match.group(1)))
    if match := ZONE.search(text):
        result.append(evidence(f"ev-doc-zone-{number}", "pdf", f"{source}#zone", f"Réparations : {match.group(1).strip()}.", zone=match.group(1).strip()))
    if not result:
        errors.append(f"extraction_failed: no supported fields in {source}")
    return result, errors


def validate_citations(decision: Decision, store: EvidenceStore, contract_clauses: dict[str, str]) -> None:
    allowed = {ev.evidence_id for ev in store.evidences} | set(contract_clauses)
    missing = set(decision.citations) - allowed
    if missing:
        raise ValueError(f"citation_invalid: {sorted(missing)}")
    for signal in decision.fraud_signals:
        missing_signal = set(signal.evidence_ids) - {ev.evidence_id for ev in store.evidences}
        if missing_signal:
            raise ValueError(f"citation_invalid: fraud signal {sorted(missing_signal)}")


def arbitrate(store: EvidenceStore, contract_clauses: dict[str, str]) -> Decision:
    """Blind arbiter: no raw claim, document, image, or filesystem access."""
    values = {ev.evidence_id: ev.attributes for ev in store.evidences}
    claim_id = store.claim_id
    date = values.get("ev-form-date", {}).get("incident_date")
    incident_type = values.get("ev-form-type", {}).get("incident_type")
    declared = values.get("ev-form-amount", {}).get("amount_eur")
    coverage = values.get("ev-policy-coverage", {}).get("coverage", [])
    start = values.get("ev-policy-dates", {}).get("effective_from")
    end = values.get("ev-policy-dates", {}).get("effective_to")
    deductible = values.get("ev-policy-deductible", {}).get("deductible_eur", 0)
    estimate_ev = next((ev for ev in store.evidences if "amount_eur" in ev.attributes and ev.evidence_id.startswith("ev-doc-")), None)
    common = ["ev-form-date", "ev-form-type", "ev-policy-coverage", "ev-policy-dates"]
    if incident_type == "mechanical_failure":
        d = Decision(claim_id=claim_id, decision="not_covered", route="automatic", fraud_score=store.fraud.score,
                     fraud_signals=[], citations=["ev-form-type", "ev-policy-coverage", "C-02"], confidence=0.95,
                     needs_human_review=False, explanation="Panne mécanique sans collision : exclusion C-02.")
    elif date and start and end and not start <= date <= end:
        d = Decision(claim_id=claim_id, decision="not_covered", route="automatic", fraud_score=store.fraud.score,
                     fraud_signals=[], citations=["ev-form-date", "ev-policy-dates", "C-01"], confidence=0.95,
                     needs_human_review=False, explanation="Incident hors période de validité de la police (C-01).")
    elif incident_type != "collision" or "collision_damage" not in coverage:
        d = Decision(claim_id=claim_id, decision="undetermined", route="human_review", fraud_score=store.fraud.score,
                     fraud_signals=[], citations=["ev-form-type", "ev-policy-coverage", "C-01"], confidence=0.45,
                     needs_human_review=True, explanation="Garantie ou type d'incident à vérifier manuellement.")
    elif store.fraud.score >= 0.6 or store.consistency.status == "inconsistent":
        signals = [FraudSignal.model_validate(x) for x in values.get("ev-risk-summary", {}).get("signals", [])]
        cited = common + ["C-01", "C-04"] + [eid for s in signals for eid in s.evidence_ids]
        d = Decision(claim_id=claim_id, decision="undetermined", route="fraud_review", fraud_score=store.fraud.score,
                     fraud_signals=signals, citations=list(dict.fromkeys(cited)), confidence=0.6,
                     needs_human_review=True, explanation="Contradictions matérielles relevées ; revue fraude requise, sans conclusion de fraude.")
    elif estimate_ev is None or store.consistency.status == "ambiguous":
        d = Decision(claim_id=claim_id, decision="undetermined", route="human_review", fraud_score=store.fraud.score,
                     fraud_signals=[], citations=["ev-form-type", "C-03"], confidence=0.5,
                     needs_human_review=True, explanation="Preuve de réparation insuffisante ; revue humaine requise (C-03).")
    else:
        amount = max(0.0, round(float(estimate_ev.attributes["amount_eur"]) - float(deductible), 2))
        d = Decision(claim_id=claim_id, decision="covered", route="automatic", fraud_score=store.fraud.score,
                     fraud_signals=[], eligible_amount_eur=amount,
                     citations=["ev-form-date", "ev-form-type", estimate_ev.evidence_id, "ev-policy-deductible", "C-01", "C-05"],
                     confidence=0.95, needs_human_review=False,
                     explanation=f"Collision couverte (C-01). Devis {estimate_ev.attributes['amount_eur']:.2f} EUR moins franchise {deductible:.2f} EUR (C-05).")
    validate_citations(d, store, contract_clauses)
    return d


def process_claim(claim_data: dict, policy_data: dict) -> ClaimResult:
    claim = ClaimInput.model_validate(claim_data)
    policy = Policy.model_validate(policy_data)
    if claim.policy_id != policy.policy_id:
        raise ValueError("invalid_input: policy_id does not match claim")
    evidences = [
        evidence("ev-form-date", "form", "claim.json#/incident/date", f"Date déclarée : {claim.incident.date}.", incident_date=claim.incident.date.isoformat()),
        evidence("ev-form-type", "form", "claim.json#/incident/type", f"Type déclaré : {claim.incident.type}.", incident_type=claim.incident.type),
        evidence("ev-form-amount", "form", "claim.json#/estimated_amount_eur", f"Montant déclaré : {claim.estimated_amount_eur:.2f} EUR.", amount_eur=claim.estimated_amount_eur),
        evidence("ev-policy-coverage", "contract", "policies.json#/coverage", "Garanties de la police : " + ", ".join(policy.coverage), coverage=policy.coverage),
        evidence("ev-policy-dates", "contract", "policies.json#/effective_dates", "Validité de la police : " + str(policy.effective_from) + " au " + str(policy.effective_to), effective_from=policy.effective_from.isoformat(), effective_to=policy.effective_to.isoformat()),
        evidence("ev-policy-deductible", "contract", "policies.json#/deductible_eur", f"Franchise : {policy.deductible_eur:.2f} EUR.", deductible_eur=policy.deductible_eur),
    ]
    errors: list[str] = []
    document_number = 0
    image_number = 0
    for name in claim.attachments:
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
            extracted, image_errors = photo_evidence(path, image_number)
            evidences.extend(extracted)
            errors.extend(image_errors)
        # SVG illustrations contain textual labels and are never used as visual predictions.

    estimate_ev = next((ev for ev in evidences if ev.evidence_id.startswith("ev-doc-amount-")), None)
    estimate_date_ev = next((ev for ev in evidences if ev.evidence_id.startswith("ev-doc-date-")), None)
    signals: list[FraudSignal] = []
    if claim.incident.type == "collision" and estimate_ev and claim.estimated_amount_eur > 0:
        delta = abs(claim.estimated_amount_eur - estimate_ev.attributes["amount_eur"]) / claim.estimated_amount_eur
        if delta > 0.25:
            signals.append(FraudSignal(code="amount_mismatch", reason=f"Écart de {delta:.0%} entre montant déclaré et devis.", weight=0.45,
                                       evidence_ids=["ev-form-amount", estimate_ev.evidence_id]))
    if claim.incident.type == "collision" and estimate_date_ev and estimate_date_ev.attributes["estimate_date"] < claim.incident.date.isoformat():
        signals.append(FraudSignal(code="estimate_before_incident", reason="Devis daté avant l'incident déclaré.", weight=0.35,
                                   evidence_ids=["ev-form-date", estimate_date_ev.evidence_id]))
    score = round(min(1.0, 0.05 + sum(s.weight for s in signals)), 2)
    issues = [s.reason for s in signals] + errors
    if errors and not signals:
        status = "ambiguous"
    elif signals:
        status = "inconsistent"
    elif claim.incident.type == "collision" and not estimate_ev:
        status = "ambiguous"
        issues.append("Devis de réparation manquant.")
    else:
        status = "consistent"
    evidences.append(evidence("ev-risk-summary", "form", "derived#fraud-rules-v1", "Signaux calculés à partir des preuves citées.", signals=[s.model_dump() for s in signals]))
    store = EvidenceStore(claim_id=claim.claim_id, evidences=evidences,
                          fraud=Fraud(score=score, signals=[s.reason for s in signals]),
                          consistency=Consistency(status=status, issues=issues))
    decision = arbitrate(store, clauses())
    decision.errors.extend(errors)
    if errors and decision.route == "automatic":
        decision = Decision(claim_id=claim.claim_id, decision="undetermined", route="human_review", fraud_score=score,
                            fraud_signals=signals, citations=["ev-form-type", "C-03"], confidence=0.4,
                            needs_human_review=True, explanation="Pièce invalide ou extraction incomplète ; revue humaine requise.", errors=errors)
        validate_citations(decision, store, clauses())
    return ClaimResult(decision=decision, evidence_store=store)


def synthetic_cases() -> list[tuple[dict, dict]]:
    import json

    claims = json.loads((DATA / "synthetic-dataset" / "claims.json").read_text(encoding="utf-8"))
    policies = json.loads((DATA / "synthetic-dataset" / "policies.json").read_text(encoding="utf-8"))
    by_id = {p["policy_id"]: p for p in policies}
    return [(claim, by_id[claim["policy_id"]]) for claim in claims]
