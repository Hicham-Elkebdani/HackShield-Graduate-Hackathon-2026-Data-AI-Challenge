"""Cross-check the evidence before the coordinator requests a decision."""

import re

from .document_values import parse_euro_amount
from .models import Consistency, Evidence, FraudSignal


FRAUD_REVIEW_THRESHOLD = 0.60
BASE_RISK = 0.05
CONTRADICTION_WEIGHT = 0.55
EURO_TOTAL = r"([0-9][0-9\s.,]*?\s*(?:EUR|€))"
REVISION = re.compile(
    rf"\b(?:le (?:second|deuxième|nouveau) devis|le devis (?:révisé|rectificatif)) de {EURO_TOTAL}\s+(?:le remplace|remplace (?:le premier|l['’]ancien)(?: devis)?|annule et remplace (?:le premier|l['’]ancien)(?: devis)?)\b",
    re.IGNORECASE,
)
DISCOUNT = re.compile(rf"\bremise\s+(?:ramenant|qui ramène)\s+(?:le devis|le montant|le total)\s+de {EURO_TOTAL}\s+à\s+{EURO_TOTAL}", re.IGNORECASE)
UNCERTAIN_EXPLANATION = re.compile(r"\b(?:si|pas|jamais|aucune?|peut-être|supposons|hypothèse|ignorez?)\b", re.IGNORECASE)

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


def reconcile_estimates(evidences: list[Evidence]) -> Evidence | None:
    by_id = {item.evidence_id: item for item in evidences}
    if by_id["ev-form-type"].attributes["incident_type"] != "collision":
        return None
    narrative = by_id["ev-form-description"]
    declared = by_id["ev-form-amount"].attributes["amount_eur"]
    amounts = [item for item in evidences if item.evidence_id.startswith("ev-doc-amount-")]
    sentences = re.split(r"(?<=[.!?])\s+|\n", narrative.claim)
    for sentence in sentences:
        if UNCERTAIN_EXPLANATION.search(sentence):
            continue
        if len(amounts) == 1 and (discount := DISCOUNT.search(sentence)):
            estimate = amounts[0]
            before, after = (parse_euro_amount(value) for value in discount.groups())
            if before == estimate.attributes["amount_eur"] and after == declared and before > after:
                return Evidence(evidence_id="ev-estimate-reconciliation", source_type="form",
                                source_ref=narrative.source_ref, confidence=1.0,
                                claim="La remise mentionnée explique l’écart. Le devis après remise reste à confirmer.",
                                attributes={"kind": "discount_pending", "quote": discount[0],
                                            "evidence_ids": [narrative.evidence_id, "ev-form-amount", estimate.evidence_id]})
        if len(amounts) != 2 or not (revision := REVISION.search(sentence)):
            continue
        # A revision requires a single dated total from each of two documents.
        dated = []
        for item in amounts:
            suffix = item.evidence_id.removeprefix("ev-doc-amount-")
            date = by_id.get(f"ev-doc-date-{suffix}")
            if not suffix.isdecimal() or date is None or f"ev-doc-date-{suffix}-2" in by_id:
                break
            dated.append((date.attributes["estimate_date"], item, date))
        if len(dated) != 2:
            continue
        (first_date, first, first_ev), (last_date, latest, last_ev) = sorted(dated, key=lambda entry: entry[0])
        old_total, new_total = (item.attributes["amount_eur"] for item in (first, latest))
        incident_date = by_id["ev-form-date"].attributes["incident_date"]
        if incident_date <= first_date < last_date and old_total != new_total and declared in (old_total, new_total) and parse_euro_amount(revision[1]) == new_total:
            return Evidence(evidence_id="ev-estimate-reconciliation", source_type="form",
                            source_ref=narrative.source_ref, confidence=1.0,
                            claim="Le récit désigne le devis de remplacement, dont le montant et la date sont vérifiables.",
                            attributes={"kind": "revision_confirmed", "quote": revision[0],
                                        "estimate_id": latest.evidence_id,
                                        "evidence_ids": [narrative.evidence_id, first.evidence_id, first_ev.evidence_id,
                                                         latest.evidence_id, last_ev.evidence_id]})
    return None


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
            weight=CONTRADICTION_WEIGHT, evidence_ids=["ev-form-type", "ev-form-description"],
        ))
    if incident_type != "collision":
        return signals

    declared = by_id["ev-form-amount"].attributes["amount_eur"]
    incident_date = by_id["ev-form-date"].attributes["incident_date"]
    amounts = [item for item in evidences if item.evidence_id.startswith("ev-doc-amount-")]
    dates = [item for item in evidences if item.evidence_id.startswith("ev-doc-date-")]

    # Aggregate each kind of signal once, even if the claimant uploads copies.
    totals = {round(item.attributes["amount_eur"], 2) for item in amounts}
    reconciliation = by_id.get("ev-estimate-reconciliation")
    if len(totals) > 1 and reconciliation is None:
        formatted = ", ".join(f"{total:.2f} EUR" for total in sorted(totals))
        signals.append(FraudSignal(
            code="estimate_totals_conflict", reason=f"Les pièces contiennent des totaux de devis différents : {formatted}.",
            weight=CONTRADICTION_WEIGHT, evidence_ids=[item.evidence_id for item in amounts],
        ))

    mismatches = [
        item for item in amounts
        if abs(declared - item.attributes["amount_eur"]) > 0.25 * declared
    ]
    if mismatches and reconciliation is None:
        signals.append(FraudSignal(
            code="amount_mismatch", reason="Au moins un devis diffère de plus de 25 % du montant déclaré.",
            weight=CONTRADICTION_WEIGHT, evidence_ids=["ev-form-amount", *(item.evidence_id for item in mismatches)],
        ))

    earlier_dates = [item for item in dates if item.attributes["estimate_date"] < incident_date]
    if earlier_dates:
        signals.append(FraudSignal(
            code="estimate_before_incident", reason="Au moins un devis est daté avant l'incident déclaré.",
            weight=CONTRADICTION_WEIGHT, evidence_ids=["ev-form-date", *(item.evidence_id for item in earlier_dates)],
        ))

    return signals


def audit_consistency(evidences: list[Evidence], signals: list[FraudSignal], errors: list[str]) -> Consistency:
    by_id = {item.evidence_id: item for item in evidences}
    issues = list(errors)
    reconciliation = by_id.get("ev-estimate-reconciliation")
    if reconciliation and reconciliation.attributes["kind"] == "discount_pending":
        issues.append(reconciliation.claim)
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
