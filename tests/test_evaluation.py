from vericlaim.cli import evaluate


def test_development_evaluation(tmp_path):
    report = evaluate(tmp_path)
    assert report["sample_size"] == 4
    assert report["metrics"]["decision_accuracy"] == 1.0
    assert report["metrics"]["route_accuracy"] == 1.0
    assert report["metrics"]["invalid_citation_rate"] == 0.0
    assert all(item["passed"] for item in report["perturbations"])
    assert (tmp_path / "example-decision.json").is_file()
