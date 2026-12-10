"""HTTP API for synthetic fixtures and a user-supplied claim bundle."""

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Annotated, Literal

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ValidationError
from starlette.concurrency import run_in_threadpool

from .declaration import DeclarationPdfError, DeclarationPreview, parse_declaration_pdf
from .models import ClaimResult
from .pipeline import DATA, ROOT, process_claim, synthetic_cases
from .persistence import PersistenceError, save_analysis


app = FastAPI(title="VeriClaim", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_credentials=False, allow_methods=["GET", "POST"], allow_headers=["*"])
MAX_FILE_BYTES = 10_000_000
REPORTS = {"holdout": "evaluation-holdout.json", "development": "evaluation.json", "vision": "vision.json"}


class AnalyzeRequest(BaseModel):
    claim: dict
    policy: dict
    explain_contract: bool = False
    audit_story: bool = False


def analyze_and_save(claim: dict, policy: dict, **options) -> ClaimResult:
    result = process_claim(claim, policy, **options)
    try:
        save_analysis(claim, policy, result)
    except PersistenceError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return result


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/api/cases")
def cases():
    return [{"claim_id": claim["claim_id"], "incident_type": claim["incident"]["type"]} for claim, _ in synthetic_cases()]


@app.get("/api/evaluations/{dataset}")
def evaluation_report(dataset: Literal["holdout", "development", "vision"]):
    path = ROOT / "results" / REPORTS[dataset]
    try:
        report = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Rapport d’évaluation absent.") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=503, detail="Rapport d’évaluation illisible.") from exc
    return JSONResponse(report, headers={"Cache-Control": "no-store"})


@app.get("/api/cases/{claim_id}", response_model=ClaimResult)
def case_result(claim_id: str):
    for claim, policy in synthetic_cases():
        if claim["claim_id"] == claim_id:
            return analyze_and_save(claim, policy, explain_contract=True)
    raise HTTPException(status_code=404, detail="Unknown synthetic claim")


@app.post("/api/claims/analyze", response_model=ClaimResult)
def analyze(payload: AnalyzeRequest):
    try:
        return analyze_and_save(payload.claim, payload.policy, explain_contract=payload.explain_contract, audit_story=payload.audit_story)
    except (ValidationError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/claims/declaration-preview", response_model=DeclarationPreview)
async def declaration_preview(file: Annotated[UploadFile, File()]) -> DeclarationPreview:
    if Path(file.filename or "").suffix.lower() != ".pdf":
        raise HTTPException(status_code=422, detail="Sélectionnez une déclaration au format PDF.")
    content = await file.read(MAX_FILE_BYTES + 1)
    if len(content) > MAX_FILE_BYTES:
        raise HTTPException(status_code=413, detail="La déclaration PDF dépasse la limite de 10 Mo.")
    try:
        return await run_in_threadpool(parse_declaration_pdf, content)
    except DeclarationPdfError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/claims/upload", response_model=ClaimResult)
async def upload(
    claim_json: str = Form(...),
    policy_json: str = Form(...),
    files: Annotated[list[UploadFile] | None, File()] = None,
    explain_contract: Annotated[bool, Form()] = False,
    declaration_file: Annotated[UploadFile | None, File()] = None,
    audit_story: Annotated[bool, Form()] = False,
):
    try:
        claim = json.loads(claim_json)
        policy = json.loads(policy_json)
        if not isinstance(claim, dict) or not isinstance(policy, dict):
            raise ValueError("Claim and policy must be JSON objects")
    except (json.JSONDecodeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail=f"invalid_input: {exc}") from exc
    declaration = await declaration_preview(declaration_file) if declaration_file is not None else None
    raw = DATA / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="upload-", dir=raw) as temp:
        temp_path = Path(temp)
        names = []
        for index, file in enumerate(files or [], start=1):
            suffix = Path(file.filename or "").suffix.lower()
            if suffix not in {".txt", ".pdf", ".png", ".jpg", ".jpeg"}:
                raise HTTPException(status_code=422, detail="invalid_input: unsupported file type")
            safe_name = re.sub(r"[^a-zA-Z0-9_.-]", "_", Path(file.filename or "file").name)
            target = temp_path / f"{index}-{safe_name}"
            content = file.file.read(MAX_FILE_BYTES + 1)
            if len(content) > MAX_FILE_BYTES:
                raise HTTPException(status_code=413, detail="File exceeds 10 MB")
            target.write_bytes(content)
            names.append("../raw/" + temp_path.name + "/" + target.name)
        claim["attachments"] = names
        try:
            return await run_in_threadpool(analyze_and_save, claim, policy,
                                           explain_contract=explain_contract, declaration=declaration,
                                           form_submission=True, audit_story=audit_story)
        except (ValidationError, ValueError) as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
