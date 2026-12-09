from vericlaim.cli import evaluate
from vericlaim.evaluation import evaluate_holdout


def test_development_evaluation(tmp_path):
    report = evaluate(tmp_path)
    assert report["sample_size"] == 4
    assert report["metrics"]["decision_accuracy"] == 1.0
    assert report["metrics"]["route_accuracy"] == 1.0
    assert report["metrics"]["invalid_citation_rate"] == 0.0
    assert all(item["passed"] for item in report["perturbations"])
    assert (tmp_path / "example-decision.json").is_file()


def test_holdout_is_disjoint_and_reports_both_fraud_measures(tmp_path):
    report = evaluate_holdout(tmp_path)
    cases = report["cases"]
    assert report["sample_size"] == len({row["claim_id"] for row in cases}) == 24
    assert all(row["claim_id"].startswith("EVAL-") for row in cases)
    assert report["metrics"]["claims_with_invalid_citations"] == 0
    for key in ("fraud_at_0_60", "fraud_review_route"):
        assert sum(report["metrics"][key][label] for label in ("tp", "fp", "fn", "tn")) == len(cases)
    assert (tmp_path / "evaluation-holdout.json").is_file()
