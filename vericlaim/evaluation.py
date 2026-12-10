"""Evaluate frozen synthetic scenarios on the local decision pipeline."""

import json
from collections import Counter
from datetime import date, timedelta
from math import ceil
from pathlib import Path
from statistics import mean
from tempfile import NamedTemporaryFile, TemporaryDirectory
from time import perf_counter

from reportlab.pdfgen.canvas import Canvas

from .arbiter import validate_citations
from .checks import FRAUD_REVIEW_THRESHOLD
from .pipeline import DATA, process_claim


def write_report(path: Path, report: dict) -> None:
    """Readers of the dashboard always see one complete evaluation run."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temporary_path = Path(temp.name)
    try:
        temporary_path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        temporary_path.replace(path)
    finally:
        temporary_path.unlink(missing_ok=True)


def _fixtures(folder: Path, case: dict) -> tuple[dict, dict, dict]:
    inputs = case["input"]
    claim_id = case["id"]
    incident_date = date.fromisoformat(inputs.get("incident_date", "2026-08-17"))
    policy = dict(
        policy_id=f"POL-{claim_id}", product="auto-premium",
        effective_from=inputs.get("effective_from", "2026-01-01"),
        effective_to=inputs.get("effective_to", "2026-12-31"),
        coverage=inputs.get("coverage", ["collision_damage"]),
        deductible_eur=inputs.get("deductible_eur", 300),
    )
    claim = dict(
        claim_id=claim_id, policy_id=policy["policy_id"], estimated_amount_eur=inputs["amount"],
        incident=dict(date=incident_date.isoformat(), type=inputs["type"], description=inputs["description"]),
        attachments=[],
    )
    expected_fields = {}
    for index, (amount, offset, *formats) in enumerate(inputs["estimates"], start=1):
        kind = formats[0] if formats else "txt"
        path = folder / f"{claim_id}-{index}.{'txt' if kind == 'txt' else 'pdf'}"
        claim["attachments"].append(f"../raw/{folder.name}/{path.name}")
        if kind == "invalid_pdf":
            path.write_bytes(b"Unreadable synthetic fixture")
            continue
        estimate_date = (incident_date + timedelta(days=offset)).isoformat()
        lines = [f"Montant total TTC: {amount} EUR", f"Date du devis: {estimate_date}", "Zone: carrosserie"]
        if kind == "pdf":
            pdf = Canvas(str(path))
            for line_number, line in enumerate(lines):
                pdf.drawString(50, 780 - 20 * line_number, line)
            pdf.save()
        else:
            path.write_text("\n".join(lines), encoding="utf-8")
        expected_fields[f"ev-doc-amount-{index}"] = ("amount_eur", amount)
        expected_fields[f"ev-doc-date-{index}"] = ("estimate_date", estimate_date)
        expected_fields[f"ev-doc-zone-{index}"] = ("zone", "carrosserie")
    return claim, policy, expected_fields


def _score(case: dict, folder: Path) -> dict:
    claim, policy, fields = _fixtures(folder, case)
    started = perf_counter()
    result = process_claim(claim, policy)
    result.model_dump_json()
    elapsed = (perf_counter() - started) * 1000
    decision = result.decision
    truth = case["expected"]
    validate_citations(decision, result.evidence_store)
    evidence = {item.evidence_id: item.attributes for item in result.evidence_store.evidences}
    high_risk = decision.fraud_score >= FRAUD_REVIEW_THRESHOLD
    confusion = {
        (True, True): "tp", (True, False): "fp", (False, True): "fn", (False, False): "tn",
    }
    return {
        "claim_id": case["id"], "scenario": case["scenario"],
        "expected_decision": truth["decision"], "actual_decision": decision.decision,
        "expected_route": truth["route"], "actual_route": decision.route,
        "expected_eligible_eur": truth["eligible"], "actual_eligible_eur": decision.eligible_amount_eur,
        "decision_correct": decision.decision == truth["decision"],
        "route_correct": decision.route == truth["route"],
        "eligible_amount_correct": decision.eligible_amount_eur == truth["eligible"],
        "citations_valid": bool(decision.citations),
        "required_clauses": truth["clauses"], "citations": decision.citations,
        "required_clauses_present": set(truth["clauses"]) <= set(decision.citations),
        "expected_extracted_fields": len(fields),
        "correct_extracted_fields": sum(evidence.get(key, {}).get(attr) == value for key, (attr, value) in fields.items()),
        "fraud_score": decision.fraud_score,
        "fraud_at_0_60": confusion[high_risk, truth["high_risk"]],
        "fraud_review_route": confusion[decision.route == "fraud_review", truth["high_risk"]],
        "latency_ms": round(elapsed, 3), "errors": decision.errors,
    }


def _classification(cases: list[dict], field: str) -> dict:
    counts = Counter(row[field] for row in cases)
    tp, fp, fn, tn = (counts[key] for key in ("tp", "fp", "fn", "tn"))
    return {
        "tp": tp, "fp": fp, "fn": fn, "tn": tn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None,
    }


def evaluate_holdout(output_dir: Path) -> dict:
    fixtures = json.loads((DATA / "evaluation" / "cases.json").read_text(encoding="utf-8"))
    raw = DATA / "raw"
    raw.mkdir(exist_ok=True)
    with TemporaryDirectory(prefix="eval-", dir=raw) as directory:
        cases = [_score(case, Path(directory)) for case in fixtures]
    count = len(cases)
    latency = sorted(row["latency_ms"] for row in cases)
    total_fields = sum(row["expected_extracted_fields"] for row in cases)
    report = {
        "protocol": "24 labeled synthetic regression cases, separate from the four starter cases. EVAL-023 and EVAL-024 informed the revised estimate rules.",
        "scope": "One local pass from claim validation through extraction, arbitration and JSON serialization. No HTTP, browser, OCR, Groq or vision.",
        "sample_size": count,
        "metrics": {
            "decision_accuracy": mean(row["decision_correct"] for row in cases),
            "route_accuracy": mean(row["route_correct"] for row in cases),
            "eligible_amount_accuracy": mean(row["eligible_amount_correct"] for row in cases),
            "human_review_rate": mean(row["actual_route"] != "automatic" for row in cases),
            "claims_with_invalid_citations": sum(not row["citations_valid"] for row in cases),
            "required_clauses_recall": mean(row["required_clauses_present"] for row in cases),
            "estimate_field_exact_match": sum(row["correct_extracted_fields"] for row in cases) / total_fields,
            "estimate_fields_measured": total_fields,
            "fraud_at_0_60": _classification(cases, "fraud_at_0_60"),
            "fraud_review_route": _classification(cases, "fraud_review_route"),
            "latency_ms_mean": round(mean(latency), 3),
            "latency_ms_p95": latency[ceil(0.95 * count) - 1],
            "api_cost_eur_per_claim": 0.0,
        },
        "cases": cases,
    }
    write_report(output_dir / "evaluation-holdout.json", report)
    return report
