"""Extract editable declaration fields from native or scanned PDF pages."""

import re
import unicodedata
from datetime import date
from typing import Literal

from pydantic import BaseModel, PrivateAttr

from .document_values import parse_document_date, parse_euro_amount
from .pdf_text import read_pdf_pages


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


class DeclarationPreview(BaseModel):
    incident_date: date | None = None
    incident_type: IncidentType | None = None
    amount_eur: float | None = None
    description: str | None = None
    _field_sources: dict[str, list[dict]] = PrivateAttr(default_factory=dict)

    def sources_for(self, field: str) -> list[dict]:
        return self._field_sources.get(field, [])


class DeclarationPdfError(ValueError):
    """An import failure that can be shown to the user."""


def normalize(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.casefold().replace("’", "'"))
    return " ".join("".join(char for char in decomposed if not unicodedata.combining(char)).split())


def parse_field(field: str, value: str) -> date | str | float | None:
    if field == "incident_date":
        return parse_document_date(value)
    if field == "incident_type":
        return INCIDENT_TYPES.get(normalize(value))
    if field == "amount_eur":
        return parse_euro_amount(value)
    return value or None


def parse_declaration_pdf(content: bytes) -> DeclarationPreview:
    try:
        pages = read_pdf_pages(content, max_pages=MAX_PAGES)
    except ValueError as exc:
        raise DeclarationPdfError(str(exc)) from exc
    except Exception as exc:
        raise DeclarationPdfError("Le fichier PDF est illisible. Essayez un autre fichier.") from exc

    for number, page in enumerate(pages, 1):
        if page.error:
            raise DeclarationPdfError(f"Page {number} : {page.error} Vérifiez le scan ou saisissez les champs manuellement.")
    if not any(page.text.strip() for page in pages):
        raise DeclarationPdfError("Ce PDF ne contient pas de texte extractible. Saisissez les champs manuellement.")

    values: dict[str, list[list[str]]] = {}
    sources: dict[str, list[dict]] = {}
    for number, page in enumerate(pages, 1):
        field = None
        for line in page.text.splitlines():
            line = line.strip()
            if match := LABEL.match(line):
                label = normalize(match[1]).removesuffix(" (€)").removesuffix(" (eur)")
                field = LABELS.get(label)
                if field:
                    values.setdefault(field, []).append([match[2]] if match[2] else [])
                    source = {"page": number, "extraction_method": page.method}
                    if source not in sources.setdefault(field, []):
                        sources[field].append(source)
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
    preview = DeclarationPreview.model_validate(parsed)
    preview._field_sources = {field: sources[field] for field in parsed}
    return preview
