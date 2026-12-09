import copy

import pytest

from vericlaim.models import EvidenceStore
from vericlaim.pipeline import arbitrate, clauses, process_claim, synthetic_cases, validate_citations


@pytest.mark.parametrize(
    "index,decision,route,required_clauses",
    [
        (0, "covered", "automatic", {"C-01", "C-05"}),
        (1, "undetermined", "human_review", {"C-03"}),
        (2, "undetermined", "fraud_review", {"C-01", "C-04"}),
        (3, "not_covered", "automatic", {"C-02"}),
    ],
)
def test_supplied_cases(index, decision, route, required_clauses):
    claim, policy = synthetic_cases()[index]
    result = process_claim(claim, policy)
    assert result.decision.decision == decision
    assert result.decision.route == route
    assert required_clauses <= set(result.decision.citations)
    validate_citations(result.decision, result.evidence_store, clauses())
    if index == 0:
        assert result.decision.eligible_amount_eur == 1550
    if index == 3:
        assert result.decision.fraud_score < 0.3


def test_missing_repair_document_routes_to_review():
    claim, policy = synthetic_cases()[0]
    claim = copy.deepcopy(claim)
    claim["attachments"] = ["../sample-claim/damage-left-side.svg"]
    result = process_claim(claim, policy)
    assert result.decision.route == "human_review"


def test_amount_and_date_contradictions_are_explained():
    claim, policy = synthetic_cases()[2]
    result = process_claim(claim, policy)
    assert {s.code for s in result.decision.fraud_signals} == {"amount_mismatch", "estimate_before_incident"}
    assert all(s.evidence_ids for s in result.decision.fraud_signals)


@pytest.mark.parametrize("totals", [(1850, 9900), (9900, 1850), (1850, 1850)])
def test_all_estimates_are_checked(totals, tmp_path, monkeypatch):
    import vericlaim.pipeline as pipeline

    claim, policy = synthetic_cases()[0]
    claim["attachments"] = ["first.txt", "second.txt"]
    documents = tmp_path / "synthetic-dataset"
    documents.mkdir()
    for filename, total in zip(claim["attachments"], totals):
        (documents / filename).write_text(f"Montant total TTC: {total} EUR\nDate du devis: 2026-11-18")
    monkeypatch.setattr(pipeline, "DATA", tmp_path)

    result = process_claim(claim, policy)
    if len(set(totals)) == 1:
        assert result.decision.decision == "covered"
        assert not result.decision.fraud_signals
    else:
        assert result.decision.route == "fraud_review"
        assert result.decision.eligible_amount_eur is None
        assert "C-04" in result.decision.citations
        conflict = next(signal for signal in result.decision.fraud_signals if signal.code == "estimate_totals_conflict")
        assert set(conflict.evidence_ids) == {"ev-doc-amount-1", "ev-doc-amount-2"}
        assert set(conflict.evidence_ids) <= set(result.decision.citations)


@pytest.mark.parametrize("description", [
    "Engine failure while parked. There was no collision.",
    "Panne du moteur. Il n’y a pas eu de collision.",
])
def test_collision_narrative_conflict_requires_review(description):
    claim, policy = synthetic_cases()[0]
    claim["incident"]["description"] = description

    result = process_claim(claim, policy)
    assert result.decision.route == "fraud_review"
    signal, = result.decision.fraud_signals
    assert signal.code == "incident_type_conflict"
    assert set(signal.evidence_ids) <= set(result.decision.citations)
    assert "ev-form-description" in signal.evidence_ids
    assert "C-04" in result.decision.citations


def test_missing_narrative_requires_review():
    claim, policy = synthetic_cases()[0]
    claim["incident"]["description"] = " "

    result = process_claim(claim, policy)
    assert result.decision.route == "human_review"
    assert {"C-03", "ev-form-description"} <= set(result.decision.citations)


def test_out_of_policy_date_is_declined():
    claim, policy = synthetic_cases()[0]
    claim = copy.deepcopy(claim)
    claim["incident"]["date"] = "2027-01-01"
    result = process_claim(claim, policy)
    assert result.decision.decision == "not_covered"
    assert "C-01" in result.decision.citations


def test_missing_attachment_is_observable_and_not_accepted():
    claim, policy = synthetic_cases()[0]
    claim = copy.deepcopy(claim)
    claim["attachments"] = ["not-found.pdf"]
    result = process_claim(claim, policy)
    assert result.decision.needs_human_review
    assert any("missing attachment" in error for error in result.decision.errors)


def test_invalid_pdf_is_reviewed(tmp_path, monkeypatch):
    import vericlaim.pipeline as pipeline

    (tmp_path / "synthetic-dataset").mkdir()
    (tmp_path / "synthetic-dataset" / "bad.pdf").write_bytes(b"not a pdf")
    monkeypatch.setattr(pipeline, "DATA", tmp_path)
    claim = {"claim_id": "BAD-PDF", "policy_id": "P", "incident": {"date": "2026-11-17", "type": "collision", "description": "test"},
             "estimated_amount_eur": 100, "attachments": ["bad.pdf"]}
    policy = {"policy_id": "P", "product": "auto", "effective_from": "2026-01-01", "effective_to": "2026-12-31",
              "coverage": ["collision_damage"], "deductible_eur": 0}
    result = process_claim(claim, policy)
    assert result.decision.route == "human_review"
    assert any("extraction_failed" in error for error in result.decision.errors)


def test_invalid_citation_is_rejected():
    claim, policy = synthetic_cases()[0]
    result = process_claim(claim, policy)
    decision = result.decision.model_copy(deep=True)
    decision.citations.append("ev-invented")
    with pytest.raises(ValueError, match="citation_invalid"):
        validate_citations(decision, result.evidence_store, clauses())


def test_invalid_evidence_schema_is_rejected():
    claim, policy = synthetic_cases()[0]
    data = process_claim(claim, policy).evidence_store.model_dump()
    data["evidences"][0]["evidence_id"] = "wrong"
    with pytest.raises(Exception):
        EvidenceStore.model_validate(data)


def test_arbiter_only_needs_evidence_store(monkeypatch):
    claim, policy = synthetic_cases()[0]
    result = process_claim(claim, policy)
    import vericlaim.pipeline as pipeline
    monkeypatch.setattr(pipeline, "resolve_attachment", lambda _: (_ for _ in ()).throw(AssertionError("raw file access")))
    decision = arbitrate(result.evidence_store, clauses())
    assert decision.decision == "covered"
