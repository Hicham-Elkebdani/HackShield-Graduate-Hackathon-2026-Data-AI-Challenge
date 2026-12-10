import copy
import json
from pathlib import Path
from threading import Event

import pytest
from jsonschema import Draft202012Validator

from vericlaim.arbiter import arbitrate, validate_citations
from vericlaim.models import EvidenceStore
from vericlaim.pipeline import ROOT, process_claim, synthetic_cases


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
    clause_ids = {
        item.attributes.get("clause_id") for item in result.evidence_store.evidences
        if item.source_type == "contract"
    }
    assert required_clauses <= clause_ids
    validate_citations(result.decision, result.evidence_store)
    schema = json.loads((ROOT / "contracts" / "evidence-store.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator(schema).validate(result.evidence_store.model_dump(mode="json"))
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


@pytest.mark.parametrize("index,first_clause", [
    (0, "C-01"), (1, "C-03"), (2, "C-04"), (3, "C-02"),
])
def test_contract_retrieval_ranks_the_relevant_clause(index, first_clause):
    result = process_claim(*synthetic_cases()[index])
    ranked = [
        item for item in result.evidence_store.evidences if "clause_id" in item.attributes
    ]

    assert ranked[0].attributes["clause_id"] == first_clause
    assert ranked[0].source_ref == f"auto-policy-synthetic.md#{first_clause}"
    scores = [item.attributes["retrieval_score"] for item in ranked]
    assert scores == sorted(scores, reverse=True)
    if index == 3:
        assert "C-01" not in {item.attributes["clause_id"] for item in ranked}


def test_amount_and_date_contradictions_are_explained():
    claim, policy = synthetic_cases()[2]
    result = process_claim(claim, policy)
    assert {s.code for s in result.decision.fraud_signals} == {"amount_mismatch", "estimate_before_incident"}
    assert all(s.evidence_ids for s in result.decision.fraud_signals)


@pytest.mark.parametrize(("narrative", "estimates", "route", "eligible"), [
    ("Le devis rectificatif de 2 700 EUR remplace l’ancien devis.", [(2700, 20), (1850, 18)], "automatic", 2400),
    ("Le devis rectificatif de 2 700 EUR remplace l’ancien devis.", [(2700, 18), (1850, 20)], "fraud_review", None),
    ("Le devis rectificatif de 2 600 EUR remplace l’ancien devis.", [(2700, 20), (1850, 18)], "fraud_review", None),
    ("Le garage a accordé une remise qui ramène le total de 2 700 EUR à 1 850 EUR.", [(2700, 20)], "human_review", None),
    ("Une remise qui ramène le total de 2 700 EUR à 1 750 EUR.", [(2700, 20)], "fraud_review", None),
])
def test_explained_estimate_differences_require_matching_amounts_and_dates(narrative, estimates, route, eligible, tmp_path, monkeypatch):
    import vericlaim.pipeline as pipeline
    from vericlaim.checks import FRAUD_REVIEW_THRESHOLD

    claim, policy = synthetic_cases()[0]
    claim["incident"]["description"] = "Choc au stationnement. " + narrative
    documents = tmp_path / "synthetic-dataset"
    documents.mkdir()
    claim["attachments"] = []
    for number, (amount, day) in enumerate(estimates):
        path = documents / f"devis-{number}.txt"
        path.write_text(f"Montant total TTC : {amount} EUR\nDate du devis : 2026-11-{day}", encoding="utf-8")
        claim["attachments"].append(path.name)
    monkeypatch.setattr(pipeline, "DATA", tmp_path)

    decision = process_claim(claim, policy).decision
    assert decision.route == route
    assert decision.eligible_amount_eur == eligible
    assert (decision.fraud_score >= FRAUD_REVIEW_THRESHOLD) == (route == "fraud_review")
    if route != "fraud_review":
        assert "ev-estimate-reconciliation" in decision.citations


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


@pytest.mark.parametrize(("description", "zones", "route"), [
    ("Choc à l’avant, pare-chocs avant déformé.", ["Hayon et feu arrière"], "human_review"),
    ("Le capot a été enfoncé.", ["Aile avant"], "automatic"),
    ("Choc à l’avant puis impact à l’arrière.", ["Hayon"], "automatic"),
    ("Le hayon était déjà abîmé. Choc à l’avant.", ["Capot"], "automatic"),
    ("Il n’y a pas de dommage à l’avant.", ["Hayon"], "automatic"),
    ("Choc avant de quitter le parking.", ["Hayon"], "automatic"),
    ("Choc à l’avant.", ["Hayon", "Pare-chocs avant"], "automatic"),
])
def test_narrative_estimate_zone_reconciliation(description, zones, route, tmp_path, monkeypatch):
    import vericlaim.pipeline as pipeline

    claim, policy = synthetic_cases()[0]
    claim["incident"]["description"] = description
    claim["attachments"] = ["devis.txt"]
    folder = tmp_path / "synthetic-dataset"
    folder.mkdir()
    content = "Montant total TTC : 1850 EUR\n" + "\n".join(f"Zone : {zone}" for zone in zones)
    (folder / "devis.txt").write_text(content, encoding="utf-8")
    monkeypatch.setattr(pipeline, "DATA", tmp_path)

    result = pipeline.process_claim(claim, policy)
    assert result.decision.route == route
    assert not result.decision.fraud_signals
    if route == "human_review":
        assert {"ev-form-description", "ev-doc-zone-1", "C-03"} <= set(result.decision.citations)


def test_out_of_policy_date_is_declined():
    claim, policy = synthetic_cases()[0]
    policy = dict(policy, effective_to="2026-11-16")
    result = process_claim(claim, policy)
    assert result.decision.decision == "not_covered"
    assert "C-01" in result.decision.citations


def test_out_of_policy_date_with_contradiction_is_reviewed_first():
    claim, policy = synthetic_cases()[0]
    claim["incident"]["date"] = "2027-01-01"
    result = process_claim(claim, policy)
    assert result.decision.route == "fraud_review"
    assert "estimate_before_incident" in {signal.code for signal in result.decision.fraud_signals}


@pytest.mark.parametrize(("description", "decision", "route"), [
    ("Après une collision avec un poteau, le moteur a calé.", "undetermined", "fraud_review"),
    ("Le véhicule a percuté une borne et le moteur ne démarre plus.", "undetermined", "fraud_review"),
    ("Il n’y a pas eu de collision avec un poteau. Le moteur a calé.", "not_covered", "automatic"),
])
def test_mechanical_failure_checks_collision_in_narrative(description, decision, route):
    claim, policy = synthetic_cases()[3]
    claim["incident"]["description"] = description
    result = process_claim(claim, policy)
    assert result.decision.decision == decision
    assert result.decision.route == route
    if route == "fraud_review":
        signal, = result.decision.fraud_signals
        assert signal.code == "incident_type_conflict"
        assert {"C-04", "ev-form-type", "ev-form-description"} <= set(result.decision.citations)


def test_missing_attachment_is_observable_and_not_accepted():
    claim, policy = synthetic_cases()[0]
    claim = copy.deepcopy(claim)
    claim["attachments"] = ["not-found.pdf"]
    result = process_claim(claim, policy)
    assert result.decision.needs_human_review
    assert any("missing attachment" in error for error in result.decision.errors)


def test_parallel_extractors_merge_in_submission_order_and_isolate_failure(tmp_path, monkeypatch):
    import vericlaim.pipeline as pipeline

    claim, policy = synthetic_cases()[0]
    claim["attachments"] = ["estimate.txt", "car.jpg", "missing.pdf", "faulty.pdf", "second.jpg"]
    folder = tmp_path / "synthetic-dataset"
    folder.mkdir()
    for filename in ("estimate.txt", "car.jpg", "faulty.pdf", "second.jpg"):
        (folder / filename).touch()
    monkeypatch.setattr(pipeline, "DATA", tmp_path)
    doc_started, photo_finished = Event(), Event()

    def document(path, number):
        if number == 2:
            raise RuntimeError("extractor failed")
        doc_started.set()
        if not photo_finished.wait(timeout=5):
            raise TimeoutError("document and photo did not overlap")
        return [pipeline.evidence("ev-doc-amount-1", "pdf", path.name, "Devis", amount_eur=1850)], []

    def photo(path, number):
        if number == 2:
            raise ValueError("unreadable photo")
        if not doc_started.wait(timeout=5):
            raise TimeoutError("document never started")
        photo_finished.set()
        return [pipeline.evidence("ev-image-damage-1-1", "image", path.name, "Dommage")], "detected", []

    monkeypatch.setattr(pipeline, "document_evidence", document)
    monkeypatch.setattr(pipeline, "photo_evidence", photo)
    result = process_claim(claim, policy)
    assert [e.evidence_id for e in result.evidence_store.evidences if e.source_type in {"pdf", "image"}] == [
        "ev-doc-amount-1", "ev-image-damage-1-1",
    ]
    assert result.evidence_store.errors == [
        "invalid_input: missing attachment missing.pdf",
        "extraction_failed: faulty.pdf (RuntimeError)",
        "extraction_failed: second.jpg (ValueError)",
    ]
    assert [(p.attachment_index, p.status) for p in result.photo_assessments] == [(1, "detected"), (4, "error")]
    assert result.decision.route != "automatic"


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
        validate_citations(decision, result.evidence_store)


def test_arbiter_rejects_clause_missing_from_evidence_store():
    claim, policy = synthetic_cases()[0]
    store = process_claim(claim, policy).evidence_store
    store.evidences = [item for item in store.evidences if item.evidence_id != "ev-contract-c-01"]

    with pytest.raises(ValueError, match="citation_invalid: .*C-01"):
        arbitrate(store)


def test_invalid_evidence_schema_is_rejected():
    claim, policy = synthetic_cases()[0]
    data = process_claim(claim, policy).evidence_store.model_dump()
    data["evidences"][0]["evidence_id"] = "wrong"
    with pytest.raises(Exception):
        EvidenceStore.model_validate(data)


def test_arbiter_only_needs_evidence_store(tmp_path, monkeypatch):
    import vericlaim.pipeline as pipeline

    claim, policy = synthetic_cases()[0]
    claim["attachments"] = ["estimate.txt"]
    documents = tmp_path / "synthetic-dataset"
    documents.mkdir()
    receipt = documents / "estimate.txt"
    receipt.write_text("Montant total TTC: 1850 EUR\nDate du devis: 2026-11-18")
    monkeypatch.setattr(pipeline, "DATA", tmp_path)
    result = process_claim(claim, policy)
    snapshot = EvidenceStore.model_validate_json(result.evidence_store.model_dump_json())
    receipt.unlink()

    def reject_file_access(*args, **kwargs):
        raise AssertionError("arbitration must not open the contract or raw documents")

    monkeypatch.setattr(Path, "open", reject_file_access)
    assert arbitrate(snapshot) == result.decision
