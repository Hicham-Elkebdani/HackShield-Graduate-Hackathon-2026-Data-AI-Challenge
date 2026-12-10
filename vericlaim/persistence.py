"""Persist a validated API analysis via the server-only Supabase RPC."""

import json
import os
from http.client import HTTPException, HTTPSConnection
from pathlib import Path
from urllib.parse import urlsplit

from .models import ClaimInput, ClaimResult, Policy


class PersistenceError(Exception):
    pass


def save_analysis(claim: dict, policy: dict, result: ClaimResult) -> None:
    url = os.environ.get("SUPABASE_URL", "").strip()
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if not url and not key:
        return
    endpoint = urlsplit(url)
    if not key or endpoint.scheme != "https" or not endpoint.hostname or endpoint.path.rstrip("/") or endpoint.username:
        raise PersistenceError("Configuration Supabase incomplète.")
    validated = ClaimInput.model_validate(claim).model_dump(mode="json")
    validated["attachments"] = [Path(name).name for name in validated["attachments"]]
    payload = {"p_claim": validated, "p_policy": Policy.model_validate(policy).model_dump(mode="json"),
               "p_result": result.model_dump(mode="json")}
    headers = {"apikey": key, "Content-Type": "application/json"}
    if not key.startswith("sb_secret_"):
        headers["Authorization"] = f"Bearer {key}"
    connection = HTTPSConnection(endpoint.hostname, endpoint.port, timeout=10)
    try:
        connection.request("POST", "/rest/v1/rpc/save_claim_analysis", json.dumps(payload).encode(), headers)
        response = connection.getresponse()
        if not 200 <= response.status < 300:
            raise PersistenceError(f"Supabase a refusé l’enregistrement (HTTP {response.status}).")
    except (OSError, HTTPException) as exc:
        raise PersistenceError("Supabase est injoignable.") from exc
    finally:
        connection.close()
