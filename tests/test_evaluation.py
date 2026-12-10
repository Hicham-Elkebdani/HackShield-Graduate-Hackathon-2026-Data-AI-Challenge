import json

import pytest
from fastapi import HTTPException

from vericlaim import api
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
    assert all(row["decision_correct"] and row["route_correct"] for row in cases)


def test_dashboard_serves_each_published_report():
    for dataset, filename in api.REPORTS.items():
        response = api.evaluation_report(dataset)
        expected = json.loads((api.ROOT / "results" / filename).read_text(encoding="utf-8"))
        assert json.loads(response.body) == expected
        assert response.headers["cache-control"] == "no-store"


def test_dashboard_reads_new_runs_and_reports_unavailable_files(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "ROOT", tmp_path)
    with pytest.raises(HTTPException, match="404"):
        api.evaluation_report("holdout")
    folder = tmp_path / "results"
    folder.mkdir()
    path = folder / "evaluation-holdout.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(HTTPException, match="503"):
        api.evaluation_report("holdout")
    path.write_text('{"sample_size": 24}', encoding="utf-8")
    assert json.loads(api.evaluation_report("holdout").body)["sample_size"] == 24
