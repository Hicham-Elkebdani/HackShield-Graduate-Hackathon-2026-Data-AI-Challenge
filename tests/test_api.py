import asyncio
import json
from io import BytesIO
from tempfile import SpooledTemporaryFile

import pytest
from fastapi import HTTPException, UploadFile
from reportlab.pdfgen.canvas import Canvas

from vericlaim.api import AnalyzeRequest, analyze, case_result, cases, declaration_preview, health, upload
from vericlaim.models import Evidence
from vericlaim.pipeline import synthetic_cases


def uploaded(name: str, content: bytes) -> UploadFile:
    stream = SpooledTemporaryFile(max_size=1024 * 1024)
    stream.write(content)
    stream.seek(0)
    return UploadFile(filename=name, file=stream)


def declaration_pdf(*lines: str) -> bytes:
    buffer = BytesIO()
    pdf = Canvas(buffer)
    text = pdf.beginText(50, 750)
    for line in lines:
        text.textLine(line)
    pdf.drawText(text)
    pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def test_declaration_pdf_prefills_editable_fields():
    pdf = declaration_pdf(
        "Déclaration de sinistre",
        "Date de l’incident : 18/11/2026",
        "Type de sinistre : Panne mécanique",
        "Montant déclaré (€) : 1 850,50 €",
        "Description de l’incident : Bruit inhabituel du moteur.",
        "Le véhicule s'est immobilisé après quelques mètres.",
        "Signature : Le déclarant",
    )
    file = uploaded("declaration.pdf", pdf)
    with file.file:
        result = asyncio.run(declaration_preview(file))
    assert result.model_dump(mode="json") == {
        "incident_date": "2026-11-18",
        "incident_type": "mechanical_failure",
        "amount_eur": 1850.50,
        "description": "Bruit inhabituel du moteur.\nLe véhicule s'est immobilisé après quelques mètres.",
    }


def test_partial_declaration_leaves_invalid_and_conflicting_fields_empty():
    pdf = declaration_pdf(
        "Date du sinistre : 31/02/2026",
        "Type de sinistre : Collision",
        "Montant déclaré : 1 850 €",
        "Montant déclaré : 1 950 €",
    )
    file = uploaded("declaration.pdf", pdf)
    with file.file:
        result = asyncio.run(declaration_preview(file))
    assert result.model_dump(mode="json") == {
        "incident_date": None, "incident_type": "collision", "amount_eur": None, "description": None,
    }


@pytest.mark.parametrize(("filename", "content", "message"), [
    ("declaration.pdf", declaration_pdf(), "pas de texte extractible"),
    ("declaration.pdf", b"bad PDF", "illisible"),
    ("devis.pdf", declaration_pdf("Date du devis : 2026-11-18", "Montant total TTC : 1850 EUR"), "Aucun champ"),
    ("declaration.txt", b"text", "format PDF"),
])
def test_invalid_declaration_returns_actionable_error(filename, content, message):
    file = uploaded(filename, content)
    with file.file, pytest.raises(HTTPException) as exc:
        asyncio.run(declaration_preview(file))
    assert exc.value.status_code == 422
    assert message in exc.value.detail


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


def test_upload_associates_each_photo_with_its_own_evidence(monkeypatch):
    def detect(path, number):
        if number == 2:
            return [], "no_detection", []
        return [Evidence(
            evidence_id="ev-image-damage-1-1", source_type="image", source_ref=path.name,
            claim="Visible dent", confidence=0.8, attributes={"bbox_xyxy": [10, 20, 100, 120],
                                                             "image_width": 640, "image_height": 480},
        )], "detected", []

    monkeypatch.setattr("vericlaim.pipeline.photo_evidence", detect)
    claim, policy = synthetic_cases()[0]
    files = [
        uploaded("car.jpg", b"photo"),
        uploaded("estimate.txt", b"Montant total TTC: 1850 EUR"),
        uploaded("car.jpg", b"another photo"),
    ]
    try:
        result = asyncio.run(upload(claim_json=json.dumps(claim), policy_json=json.dumps(policy), files=files))
    finally:
        for file in files:
            file.file.close()
    assert [(photo.attachment_index, photo.status, photo.evidence_ids) for photo in result.photo_assessments] == [
        (0, "detected", ["ev-image-damage-1-1"]), (2, "no_detection", []),
    ]
    assert result.decision.decision == "covered"


def test_declaration_provenance_compares_uploaded_pdf_to_submitted_fields():
    claim, policy = synthetic_cases()[0]
    pdf = declaration_pdf(
        f"Date du sinistre : {claim['incident']['date']}",
        "Type de sinistre : Collision",
        "Montant déclaré : 1700 EUR",
    )
    file = uploaded("declaration.pdf", pdf)
    with file.file:
        result = asyncio.run(upload(claim_json=json.dumps(claim), policy_json=json.dumps(policy), declaration_file=file))
    evidence = {item.evidence_id: item for item in result.evidence_store.evidences}
    assert evidence["ev-form-date"].attributes["declaration_origin"] == "pdf_confirmed"
    assert evidence["ev-form-date"].source_ref == "declaration.pdf#incident_date"
    assert evidence["ev-form-amount"].attributes["declaration_origin"] == "pdf_corrected"
    assert evidence["ev-form-amount"].attributes["pdf_extracted_value"] == 1700
    assert evidence["ev-form-amount"].attributes["amount_eur"] == claim["estimated_amount_eur"]
    assert evidence["ev-form-description"].attributes["declaration_origin"] == "manual"
