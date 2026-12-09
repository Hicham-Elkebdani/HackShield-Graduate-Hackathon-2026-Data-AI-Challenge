"""Extract editable declaration fields from a text-based PDF."""

import math
import re
import unicodedata
from datetime import date
from io import BytesIO
from typing import Literal

from pydantic import BaseModel
from pypdf import PdfReader


IncidentType = Literal["collision", "mechanical_failure", "other"]
MAX_PAGES = 20
LABELS = {
    "date": "incident_date",
    "date de l'incident": "incident_date",
    "date du sinistre": "incident_date",
    "type": "incident_type",
    "type de sinistre": "incident_type",
    "type d'incident": "incident_type",
    "nature du sinistre": "incident_type",
    "montant declare": "amount_eur",
    "montant estime": "amount_eur",
    "description": "description",
    "description de l'incident": "description",
    "description du sinistre": "description",
    "recit du sinistre": "description",
    "circonstances du sinistre": "description",
}
INCIDENT_TYPES: dict[str, IncidentType] = {
    "collision": "collision",
    "choc": "collision",
    "panne mecanique": "mechanical_failure",
    "mechanical_failure": "mechanical_failure",
    "autre": "other",
    "autre incident": "other",
    "other": "other",
}
LABEL = re.compile(r"^([^:\d][^:]{0,50}):\s*(.*)$")
AMOUNT = re.compile(r"((?:\d{1,3}(?: \d{3})+|\d+)(?:[.,]\d{1,2})?)\s*(?:EUR|€)?", re.IGNORECASE)
EUROPEAN_DATE = re.compile(r"(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{4})")


class DeclarationPreview(BaseModel):
    incident_date: date | None = None
    incident_type: IncidentType | None = None
    amount_eur: float | None = None
    description: str | None = None


class DeclarationPdfError(ValueError):
    """An import failure that can be shown to the user."""


def normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold().replace("’", "'"))
    return " ".join("".join(char for char in decomposed if not unicodedata.combining(char)).split())


def parse_field(field: str, value: str) -> date | str | float | None:
    if field == "incident_date":
        try:
            if match := EUROPEAN_DATE.fullmatch(value):
                day, month, year = map(int, match.groups())
                return date(year, month, day)
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                return date.fromisoformat(value)
        except ValueError:
            return None
    elif field == "incident_type":
        return INCIDENT_TYPES.get(normalize(value))
    elif field == "amount_eur":
        if match := AMOUNT.fullmatch(" ".join(value.split())):
            amount = float(match[1].replace(" ", "").replace(",", "."))
            return amount if math.isfinite(amount) else None
    else:
        return value or None
    return None


def parse_declaration_pdf(content: bytes) -> DeclarationPreview:
    try:
        reader = PdfReader(BytesIO(content))
        if reader.is_encrypted:
            raise DeclarationPdfError("Le PDF est protégé. Utilisez une copie sans mot de passe.")
        if len(reader.pages) > MAX_PAGES:
            raise DeclarationPdfError(f"La déclaration PDF est limitée à {MAX_PAGES} pages.")
        text = "\n\n".join(page.extract_text() or "" for page in reader.pages)
    except DeclarationPdfError:
        raise
    except Exception as exc:
        raise DeclarationPdfError("Le fichier PDF est illisible. Essayez un autre fichier.") from exc

    if not text.strip():
        raise DeclarationPdfError("Ce PDF ne contient pas de texte extractible. Saisissez les champs manuellement.")

    values: dict[str, list[list[str]]] = {}
    field = None
    for line in text.splitlines():
        line = line.strip()
        if match := LABEL.match(line):
            label = normalize(match[1]).removesuffix(" (€)").removesuffix(" (eur)")
            field = LABELS.get(label)
            if field:
                values.setdefault(field, []).append([match[2]] if match[2] else [])
        elif field and line and (field == "description" or not values[field][-1]):
            values[field][-1].append(line)
        else:
            field = None

    parsed = {}
    for field, occurrences in values.items():
        candidates = {parse_field(field, "\n".join(lines)) for lines in occurrences}
        if len(candidates) == 1 and None not in candidates:
            parsed[field] = candidates.pop()
    if not parsed:
        raise DeclarationPdfError("Aucun champ de déclaration reconnu. Vérifiez le document ou saisissez les champs manuellement.")
    return DeclarationPreview.model_validate(parsed)
