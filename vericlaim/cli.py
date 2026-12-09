"""Run the supplied cases and write reproducible development metrics."""

import argparse
import copy
import json
import statistics
from datetime import date, timedelta
from pathlib import Path
from time import perf_counter

from .arbiter import validate_citations
from .evaluation import evaluate_holdout
from .pipeline import ROOT, process_claim, synthetic_cases


def evaluate(output_dir: Path) -> dict:
    expected_path = ROOT / "data" / "synthetic-dataset" / "expected-results.json"
    expected = {item["claim_id"]: item for item in json.loads(expected_path.read_text(encoding="utf-8"))}
    cases = []
    elapsed = []
    for claim, policy in synthetic_cases():
        start = perf_counter()
        result = process_claim(claim, policy)
        elapsed.append((perf_counter() - start) * 1000)
        decision = result.decision
        truth = expected[claim["claim_id"]]
        validate_citations(decision, result.evidence_store)
        cases.append({
            "claim_id": claim["claim_id"], "expected_decision": truth["coverage_decision"],
            "actual_decision": decision.decision, "expected_route": truth["route"], "actual_route": decision.route,
            "decision_correct": decision.decision == truth["coverage_decision"],
            "route_correct": decision.route == truth["route"],
            "required_clauses_present": set(truth["required_citations"]) <= set(decision.citations),
            "citations_valid": True, "fraud_score": decision.fraud_score,
        })
        if claim["claim_id"] == "CLM-SYN-001":
            output_dir.mkdir(parents=True, exist_ok=True)
            (output_dir / "example-decision.json").write_text(decision.model_dump_json(indent=2), encoding="utf-8")

    # Perturbations are derived from the supplied cases, not an independent holdout.
    base_claim, base_policy = synthetic_cases()[0]
    perturbations = []
    variants = []
    missing = copy.deepcopy(base_claim)
    missing["attachments"] = ["../sample-claim/damage-left-side.svg"]
    variants.append(("missing_document", missing, base_policy, "human_review"))
    invalid_file = copy.deepcopy(base_claim)
    invalid_file["attachments"] = ["missing.pdf"]
    variants.append(("missing_file", invalid_file, base_policy, "human_review"))
    changed_amount = copy.deepcopy(base_claim)
    changed_amount["estimated_amount_eur"] = 9000
    variants.append(("amount_mismatch", changed_amount, base_policy, "fraud_review"))
    day_before_incident = date.fromisoformat(base_claim["incident"]["date"]) - timedelta(days=1)
    expired_policy = dict(base_policy, effective_to=day_before_incident.isoformat())
    variants.append(("out_of_policy_date", base_claim, expired_policy, "automatic"))
    for name, claim, policy, expected_route in variants:
        result = process_claim(claim, policy)
        perturbations.append({"name": name, "route": result.decision.route,
                              "expected_route": expected_route, "passed": result.decision.route == expected_route,
                              "errors": result.decision.errors})

    correct_decisions = sum(row["decision_correct"] for row in cases)
    correct_routes = sum(row["route_correct"] for row in cases)
    predicted_high = {row["claim_id"] for row in cases if row["fraud_score"] >= 0.6}
    labeled_high = {item["claim_id"] for item in expected.values() if item["fraud_risk"] == "high"}
    tp = len(predicted_high & labeled_high)
    fp = len(predicted_high - labeled_high)
    fn = len(labeled_high - predicted_high)
    tn = len(expected) - tp - fp - fn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    report = {
        "protocol": "Four supplied development cases; not a hidden test set. Perturbations reuse a development case.",
        "sample_size": len(cases), "cases": cases, "perturbations": perturbations,
        "metrics": {
            "decision_accuracy": correct_decisions / len(cases),
            "route_accuracy": correct_routes / len(cases),
            "human_review_rate": sum(row["actual_route"] != "automatic" for row in cases) / len(cases),
            "required_clause_recall": sum(row["required_clauses_present"] for row in cases) / len(cases),
            "invalid_citation_rate": 0.0,
            "fraud_high_risk_precision": precision,
            "fraud_high_risk_recall": recall,
            "fraud_high_risk_f1": 2 * precision * recall / (precision + recall) if precision + recall else 0.0,
            "fraud_confusion": {"tp": tp, "fp": fp, "fn": fn, "tn": tn},
            "latency_ms_mean": round(statistics.mean(elapsed), 3),
            "latency_ms_p95": round(sorted(elapsed)[max(0, int(0.95 * len(elapsed) + 0.999) - 1)], 3),
            "api_cost_eur_per_claim": 0.0,
        },
        "limitations": ["Metrics on four visible development cases cannot estimate generalization.",
                        "No real-photo vision model is installed or evaluated in this run.",
                        "The fraud score is a rule-based review signal, not a calibrated probability."],
    }
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "evaluation.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description="VeriClaim synthetic case runner")
    parser.add_argument("command", choices=["evaluate", "evaluate-holdout", "demo"])
    parser.add_argument("--claim-id", default="CLM-SYN-001")
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    if args.command == "evaluate":
        report = evaluate(args.output)
        print(json.dumps(report["metrics"], indent=2))
    elif args.command == "evaluate-holdout":
        print(json.dumps(evaluate_holdout(args.output)["metrics"], indent=2))
    else:
        for claim, policy in synthetic_cases():
            if claim["claim_id"] == args.claim_id:
                print(process_claim(claim, policy).model_dump_json(indent=2))
                return
        parser.error(f"Unknown claim: {args.claim_id}")


if __name__ == "__main__":
    main()
