"""Make decisions from validated evidence and verify their citations."""

from .checks import FRAUD_REVIEW_THRESHOLD
from .models import Decision, EvidenceStore, FraudSignal


def validate_citations(decision: Decision, store: EvidenceStore) -> None:
    evidence_ids = {item.evidence_id for item in store.evidences}
    # Preserve the contest's C-XX identifiers in the output and resolve them to
    # their corresponding contract evidence in this claim's snapshot.
    clause_ids = {
        clause_id
        for item in store.evidences
        if item.source_type == "contract"
        and isinstance(clause_id := item.attributes.get("clause_id"), str)
        and item.evidence_id == f"ev-contract-{clause_id.lower()}"
    }
    missing = set(decision.citations) - (evidence_ids | clause_ids)
    if missing:
        raise ValueError(f"citation_invalid: {sorted(missing)}")
    for signal in decision.fraud_signals:
        missing_signal = set(signal.evidence_ids) - evidence_ids
        if missing_signal:
            raise ValueError(f"citation_invalid: fraud signal {sorted(missing_signal)}")


def arbitrate(store: EvidenceStore) -> Decision:
    """Read only the evidence snapshot, including the clauses and audit results."""
    values = {ev.evidence_id: ev.attributes for ev in store.evidences}
    claim_id = store.claim_id
    date = values.get("ev-form-date", {}).get("incident_date")
    incident_type = values.get("ev-form-type", {}).get("incident_type")
    coverage = values.get("ev-policy-coverage", {}).get("coverage", [])
    start = values.get("ev-policy-dates", {}).get("effective_from")
    end = values.get("ev-policy-dates", {}).get("effective_to")
    deductible = values.get("ev-policy-deductible", {}).get("deductible_eur", 0)
    estimate_ev = next((ev for ev in store.evidences if "amount_eur" in ev.attributes and ev.evidence_id.startswith("ev-doc-")), None)
    reconciliation = values.get("ev-estimate-reconciliation", {})
    if reconciliation.get("kind") == "revision_confirmed":
        estimate_ev = next((ev for ev in store.evidences if ev.evidence_id == reconciliation["estimate_id"]), None)
    common = ["ev-form-date", "ev-form-type", "ev-policy-coverage", "ev-policy-dates"]
    if store.consistency.status == "ambiguous" or (
        store.consistency.status == "inconsistent" and store.fraud.score < FRAUD_REVIEW_THRESHOLD
    ):
        d = Decision(claim_id=claim_id, decision="undetermined", route="human_review", fraud_score=store.fraud.score,
                     fraud_signals=[], citations=["ev-form-type", "ev-form-description", "C-03"], confidence=0.5,
                     needs_human_review=True, explanation="Éléments du dossier insuffisants ou illisibles ; revue humaine requise (C-03).")
        if values.get("ev-form-description", {}).get("narrative_audit", {}).get("status") == "flagged":
            d.explanation = "Le récit contient un passage à vérifier avant de statuer sur la couverture (C-03)."
        if reconciliation.get("kind") == "discount_pending":
            d.explanation = "Une remise explique l’écart déclaré. Faites confirmer le montant final du devis (C-03)."
            d.citations = list(dict.fromkeys([*d.citations, "ev-estimate-reconciliation", *reconciliation["evidence_ids"]]))
        if photo_review := values.get("ev-photo-review"):
            d.explanation += " Les photos jointes sont à vérifier."
            d.citations.extend(["ev-photo-review", *photo_review["evidence_ids"]])
        if zone_review := values.get("ev-repair-zone-review"):
            d.explanation += " La zone de réparation diffère de la zone décrite dans le récit."
            d.citations = list(dict.fromkeys([*d.citations, "ev-repair-zone-review", *zone_review["evidence_ids"]]))
    elif store.fraud.score >= FRAUD_REVIEW_THRESHOLD:
        signals = [FraudSignal.model_validate(x) for x in values.get("ev-risk-summary", {}).get("signals", [])]
        contract_clauses = ["C-01", "C-04"] if incident_type == "collision" else ["C-04"]
        cited = common + contract_clauses + [eid for signal in signals for eid in signal.evidence_ids]
        d = Decision(claim_id=claim_id, decision="undetermined", route="fraud_review", fraud_score=store.fraud.score,
                     fraud_signals=signals, citations=list(dict.fromkeys(cited)), confidence=0.6,
                     needs_human_review=True, explanation="Contradictions matérielles relevées ; revue fraude requise, sans conclusion de fraude.")
    elif incident_type == "mechanical_failure":
        d = Decision(claim_id=claim_id, decision="not_covered", route="automatic", fraud_score=store.fraud.score,
                     fraud_signals=[], citations=["ev-form-type", "ev-policy-coverage", "C-02"], confidence=0.95,
                     needs_human_review=False, explanation="Panne mécanique sans collision : exclusion C-02.")
    elif date and start and end and not start <= date <= end and not store.errors:
        d = Decision(claim_id=claim_id, decision="not_covered", route="automatic", fraud_score=store.fraud.score,
                     fraud_signals=[], citations=["ev-form-date", "ev-policy-dates", "C-01"], confidence=0.95,
                     needs_human_review=False, explanation="Incident hors période de validité de la police (C-01).")
    elif incident_type != "collision" or "collision_damage" not in coverage:
        d = Decision(claim_id=claim_id, decision="undetermined", route="human_review", fraud_score=store.fraud.score,
                     fraud_signals=[], citations=["ev-form-type", "ev-policy-coverage", "C-01"], confidence=0.45,
                     needs_human_review=True, explanation="Garantie ou type d'incident à vérifier manuellement.")
    elif estimate_ev is None:
        d = Decision(claim_id=claim_id, decision="undetermined", route="human_review", fraud_score=store.fraud.score,
                     fraud_signals=[], citations=["ev-form-type", "C-03"], confidence=0.5,
                     needs_human_review=True, explanation="Preuve de réparation insuffisante ; revue humaine requise (C-03).")
    else:
        amount = max(0.0, round(float(estimate_ev.attributes["amount_eur"]) - float(deductible), 2))
        d = Decision(claim_id=claim_id, decision="covered", route="automatic", fraud_score=store.fraud.score,
                     fraud_signals=[], eligible_amount_eur=amount,
                     citations=common + ["ev-form-description", estimate_ev.evidence_id, "ev-policy-deductible", "C-01", "C-05"],
                     confidence=0.95, needs_human_review=False,
                     explanation=f"Collision couverte (C-01). Devis {estimate_ev.attributes['amount_eur']:.2f} EUR moins franchise {deductible:.2f} EUR (C-05).")
        if reconciliation.get("kind") == "revision_confirmed":
            d.explanation += " Le calcul utilise le devis révisé."
            d.citations = list(dict.fromkeys([*d.citations, "ev-estimate-reconciliation", *reconciliation["evidence_ids"]]))
    d.errors = list(store.errors)
    validate_citations(d, store)
    return d
