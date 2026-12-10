"""Cross-check the evidence before the coordinator requests a decision."""

import re

from .models import Consistency, Evidence, FraudSignal


# Explicit denials in the supported French and English narratives.
NO_COLLISION = re.compile(
    r"\b(?:no collision(?: (?:occurred|happened))?|without (?:a |any )?collision|"
    r"aucune collision(?: n['’]a eu lieu)?|pas (?:eu )?de collision|sans collision)\s*(?:[.!?;,]|$)",
    re.IGNORECASE,
)
COLLISION_EVENT = re.compile(
    r"\b(?:apr[eè]s|suite [aà])\s+(?:(?:une?|le|la)\s+)?(?:collision|choc|impact)\b"
    r"|\b(?:collision|choc|impact)\s+(?:avec|contre|entre)\b"
    r"|\b(?:a|ai|ont|avons|avoir)\s+(?:heurt[ée]|percut[ée])\b"
    r"|\bafter (?:a |the )?(?:collision|impact|crash)\b",
    re.IGNORECASE,
)
COLLISION_QUALIFIER = re.compile(
    r"\b(?:aucun(?:e)?|pas|sans|ni|jamais|si|possible|ancienne?|"
    r"no|not|without|might|if|prior|previous)\b",
    re.IGNORECASE,
)


def detect_fraud_signals(evidences: list[Evidence]) -> list[FraudSignal]:
    by_id = {item.evidence_id: item for item in evidences}
    incident_type = by_id["ev-form-type"].attributes["incident_type"]
    description = by_id["ev-form-description"].attributes["description"]
    signals: list[FraudSignal] = []
    type_conflict = None
    if incident_type == "collision" and NO_COLLISION.search(description):
        type_conflict = "Le récit indique une absence de collision malgré le type déclaré."
    elif incident_type == "mechanical_failure":
        for sentence in re.split(r"[.!?;,\n]+", description):
            match = COLLISION_EVENT.search(sentence)
            if match and not COLLISION_QUALIFIER.search(sentence[:match.end()]):
                type_conflict = "Le récit rapporte une collision malgré la panne mécanique déclarée."
                break
    if type_conflict:
        signals.append(FraudSignal(
            code="incident_type_conflict", reason=type_conflict,
            weight=0.35, evidence_ids=["ev-form-type", "ev-form-description"],
        ))
    if incident_type != "collision":
        return signals

    declared = by_id["ev-form-amount"].attributes["amount_eur"]
    incident_date = by_id["ev-form-date"].attributes["incident_date"]
    amounts = [item for item in evidences if item.evidence_id.startswith("ev-doc-amount-")]
    dates = [item for item in evidences if item.evidence_id.startswith("ev-doc-date-")]

    # Aggregate each kind of signal once, even if the claimant uploads copies.
    totals = {round(item.attributes["amount_eur"], 2) for item in amounts}
    if len(totals) > 1:
        formatted = ", ".join(f"{total:.2f} EUR" for total in sorted(totals))
        signals.append(FraudSignal(
            code="estimate_totals_conflict", reason=f"Les pièces contiennent des totaux de devis différents : {formatted}.",
            weight=0.35, evidence_ids=[item.evidence_id for item in amounts],
        ))

    mismatches = [
        item for item in amounts
        if abs(declared - item.attributes["amount_eur"]) > 0.25 * declared
    ]
    if mismatches:
        signals.append(FraudSignal(
            code="amount_mismatch", reason="Au moins un devis diffère de plus de 25 % du montant déclaré.",
            weight=0.45, evidence_ids=["ev-form-amount", *(item.evidence_id for item in mismatches)],
        ))

    earlier_dates = [item for item in dates if item.attributes["estimate_date"] < incident_date]
    if earlier_dates:
        signals.append(FraudSignal(
            code="estimate_before_incident", reason="Au moins un devis est daté avant l'incident déclaré.",
            weight=0.35, evidence_ids=["ev-form-date", *(item.evidence_id for item in earlier_dates)],
        ))

    return signals


def audit_consistency(evidences: list[Evidence], signals: list[FraudSignal], errors: list[str]) -> Consistency:
    by_id = {item.evidence_id: item for item in evidences}
    issues = list(errors)
    audit = by_id["ev-form-description"].attributes.get("narrative_audit", {})
    if audit.get("status") == "flagged":
        issues.append(f"Passage du récit à vérifier : « {audit['quote']} »")
    if not by_id["ev-form-description"].attributes["description"]:
        issues.append("Récit de l'incident manquant.")
    if (by_id["ev-form-type"].attributes["incident_type"] == "collision"
            and not any(item.evidence_id.startswith("ev-doc-amount-") for item in evidences)):
        issues.append("Montant du devis de réparation manquant.")
    if signals:
        return Consistency(status="inconsistent", issues=[*(signal.reason for signal in signals), *issues])
    return Consistency(status="ambiguous" if issues else "consistent", issues=issues)
