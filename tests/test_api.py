import asyncio
import json
from tempfile import SpooledTemporaryFile

import pytest
from fastapi import HTTPException, UploadFile

from vericlaim.api import AnalyzeRequest, analyze, case_result, cases, health, upload
from vericlaim.pipeline import synthetic_cases


def uploaded(name: str, content: bytes) -> UploadFile:
    stream = SpooledTemporaryFile(max_size=1024 * 1024)
    stream.write(content)
    stream.seek(0)
    return UploadFile(filename=name, file=stream)


def test_health_and_fixture():
    assert health() == {"status": "ok"}
    assert len(cases()) == 4
    assert case_result("CLM-SYN-001").decision.eligible_amount_eur == 1550


def test_unknown_fixture():
    with pytest.raises(HTTPException) as exc:
        case_result("UNKNOWN")
    assert exc.value.status_code == 404


def test_json_claim_endpoint():
    claim, policy = synthetic_cases()[3]
    assert analyze(AnalyzeRequest(claim=claim, policy=policy)).decision.decision == "not_covered"


def test_upload_repair_estimate():
    claim, policy = synthetic_cases()[0]
    claim = dict(claim, attachments=[])
    file = uploaded("estimate.txt", b"Montant total TTC: 1850 EUR\nDate du devis: 2026-11-18")
    result = asyncio.run(upload(claim_json=json.dumps(claim), policy_json=json.dumps(policy), files=[file]))
    assert result.decision.decision == "covered"


def test_invalid_upload_is_rejected():
    claim, policy = synthetic_cases()[0]
    file = uploaded("bad.exe", b"x")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(upload(claim_json=json.dumps(claim), policy_json=json.dumps(policy), files=[file]))
    assert exc.value.status_code == 422
