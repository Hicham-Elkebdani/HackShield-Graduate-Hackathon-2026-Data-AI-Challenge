import io
import json
from urllib.error import HTTPError

import pytest

from vericlaim import groq_rag
from vericlaim.api import AnalyzeRequest, analyze, case_result
from vericlaim.pipeline import process_claim, synthetic_cases


QUOTE = "Material contradictions between the declared date, the damage description"


def groq_response(summary, clause_id="C-04", quote=QUOTE):
    content = json.dumps({"summary": summary, "citations": [{"clause_id": clause_id, "quote": quote}]})
    return io.BytesIO(json.dumps({
        "choices": [{"finish_reason": "stop", "message": {"content": content}}],
    }).encode("utf-8"))


def test_demo_returns_grounded_groq_summary(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.delenv("GROQ_MODEL", raising=False)
    claim, policy = synthetic_cases()[2]

    def fake_urlopen(request, timeout):
        assert request.full_url == groq_rag.ENDPOINT
        assert request.get_header("Authorization") == "Bearer test-key"
        assert request.get_header("User-agent") == "VeriClaim/0.1"
        assert timeout == 6
        payload = json.loads(request.data)
        assert payload["model"] == "openai/gpt-oss-20b"
        assert payload["response_format"]["json_schema"]["strict"] is True
        assert payload["response_format"]["json_schema"]["schema"]["properties"]["citations"]["items"]["properties"]["clause_id"]["enum"] == ["C-04", "C-01"]
        serialized_context = payload["messages"][1]["content"]
        assert claim["claim_id"] not in serialized_context
        assert policy["policy_id"] not in serialized_context
        assert claim["incident"]["description"] not in serialized_context
        assert "repair-estimate.txt" not in serialized_context
        context = json.loads(serialized_context)
        assert context["declared_amount_eur"] == 9800
        assert context["estimate_amounts_eur"] == [1850]
        assert context["route"] == "fraud_review"
        return groq_response("Les écarts du devis justifient une revue au titre de C-04.")

    monkeypatch.setattr(groq_rag, "urlopen", fake_urlopen)
    result = case_result(claim["claim_id"])
    assert result.decision == process_claim(claim, policy).decision
    assert result.contract_analysis.status == "generated"
    assert result.contract_analysis.citations[0].source_ref == "auto-policy-synthetic.md#C-04"
    assert result.contract_analysis.citations[0].quote == QUOTE


@pytest.mark.parametrize("summary,clause_id,quote", [
    ("Clause inventée.", "C-99", QUOTE),
    ("Clause hors décision.", "C-05", QUOTE),
    ("Phrase inventée.", "C-04", "Un extrait absent de la clause."),
    ("Règle conforme à C-99.", "C-04", QUOTE),
])
def test_rejects_unverified_output(monkeypatch, summary, clause_id, quote):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(groq_rag, "urlopen", lambda *args, **kwargs: groq_response(summary, clause_id, quote))
    claim, policy = synthetic_cases()[2]
    result = analyze(AnalyzeRequest(claim=claim, policy=policy, explain_contract=True))
    assert result.contract_analysis.status == "invalid_response"
    assert result.contract_analysis.summary is None
    assert result.decision == process_claim(claim, policy).decision


@pytest.mark.parametrize("failure", [
    HTTPError(groq_rag.ENDPOINT, 429, "rate limited", {}, None),
    TimeoutError("deadline exceeded"),
])
def test_provider_failure_keeps_decision(monkeypatch, failure):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    def unavailable(*args, **kwargs):
        raise failure

    monkeypatch.setattr(groq_rag, "urlopen", unavailable)
    claim, policy = synthetic_cases()[0]
    result = analyze(AnalyzeRequest(claim=claim, policy=policy, explain_contract=True))
    assert result.contract_analysis.status == "unavailable"
    assert result.decision == process_claim(claim, policy).decision


def test_user_dossier_uses_groq_only_if_requested(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")

    def forbidden(*args, **kwargs):
        pytest.fail("The user's dossier should not trigger an external request")

    monkeypatch.setattr(groq_rag, "urlopen", forbidden)
    claim, policy = synthetic_cases()[0]
    assert analyze(AnalyzeRequest(claim=claim, policy=policy)).contract_analysis is None
    monkeypatch.delenv("GROQ_API_KEY")
    assert case_result(claim["claim_id"]).contract_analysis.status == "not_configured"


@pytest.mark.parametrize("finding,quote,status", [
    ("prior_damage", "La portière était déjà enfoncée avant le choc.", "flagged"),
    ("none", "", "clear"),
    ("incident_conflict", "Une autre phrase inventée.", "invalid_response"),
    ("prior_damage", "déjà enfoncée avant le choc.", "invalid_response"),
])
def test_narrative_only_routes_with_grounded_quote(monkeypatch, finding, quote, status):
    claim, policy = synthetic_cases()[0]
    description = "La portière était déjà enfoncée avant le choc."
    claim["incident"]["description"] = description
    baseline = process_claim(claim, policy)
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    def respond(request, timeout):
        messages = json.loads(request.data)["messages"]
        assert json.loads(messages[1]["content"]) == {"description": description, "incident_type": "collision"}
        content = json.dumps({"finding": finding, "quote": quote})
        return io.BytesIO(json.dumps({"choices": [{"finish_reason": "stop", "message": {"content": content}}]}).encode())
    monkeypatch.setattr(groq_rag, "urlopen", respond)
    result = analyze(AnalyzeRequest(claim=claim, policy=policy, audit_story=True))
    narrative = next(e for e in result.evidence_store.evidences if e.evidence_id == "ev-form-description")
    assert narrative.attributes["narrative_audit"]["status"] == status
    assert result.decision.fraud_score == baseline.decision.fraud_score
    if status == "flagged":
        assert result.decision.route == "human_review"
        assert narrative.evidence_id in result.decision.citations
    else:
        assert result.decision == baseline.decision


def test_narrative_timeout_preserves_local_rules(monkeypatch):
    def timeout(*args, **kwargs):
        raise TimeoutError()

    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr(groq_rag, "urlopen", timeout)
    claim, policy = synthetic_cases()[2]
    baseline = process_claim(claim, policy)
    result = analyze(AnalyzeRequest(claim=claim, policy=policy, audit_story=True))
    narrative = next(e for e in result.evidence_store.evidences if e.evidence_id == "ev-form-description")
    assert narrative.attributes["narrative_audit"]["status"] == "unavailable"
    assert result.decision == baseline.decision
