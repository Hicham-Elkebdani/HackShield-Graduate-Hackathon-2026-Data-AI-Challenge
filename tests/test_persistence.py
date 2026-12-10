import json
from unittest.mock import patch

import pytest
from fastapi import HTTPException

from vericlaim.api import AnalyzeRequest, analyze
from vericlaim.pipeline import synthetic_cases


def test_api_sends_one_transaction_with_matching_ids(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://example.invalid")
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", "sb_secret_test")
    claim, policy = synthetic_cases()[0]
    with patch("vericlaim.persistence.HTTPSConnection") as connect:
        client = connect.return_value
        client.getresponse.return_value.status = 204
        result = analyze(AnalyzeRequest(claim=claim, policy=policy))
        method, path, body, headers = client.request.call_args.args
        assert (method, path) == ("POST", "/rest/v1/rpc/save_claim_analysis")
        assert headers["apikey"] == "sb_secret_test"
        payload = json.loads(body)
        assert payload["p_claim"]["claim_id"] == result.decision.claim_id
        assert payload["p_policy"]["policy_id"] == policy["policy_id"]
        assert payload["p_result"] == result.model_dump(mode="json")
        client.request.assert_called_once()
        client.getresponse.return_value.status = 403
        with pytest.raises(HTTPException) as error:
            analyze(AnalyzeRequest(claim=claim, policy=policy))
        assert error.value.status_code == 503
