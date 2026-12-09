"""Select applicable clauses from the contest's synthetic policy."""

import re
from pathlib import Path

from .models import Evidence


CONTRACT_NAME = "auto-policy-synthetic.md"
CONTRACT = Path(__file__).resolve().parents[1] / "data" / "synthetic-dataset" / "contracts" / CONTRACT_NAME
CLAUSE_HEADING = re.compile(r"^## Clause (C-\d+)\b", re.MULTILINE)


def select_contract_evidence(evidences: list[Evidence]) -> list[Evidence]:
    incident = next(item for item in evidences if item.evidence_id == "ev-form-type")
    incident_type = incident.attributes["incident_type"]
    text = CONTRACT.read_text(encoding="utf-8")
    headings = list(CLAUSE_HEADING.finditer(text))
    applicable = {"C-02", "C-03"} if incident_type == "mechanical_failure" else {"C-01", "C-03", "C-04", "C-05"}
    found = []
    for index, heading in enumerate(headings):
        clause_id = heading.group(1)
        if clause_id not in applicable:
            continue
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        title, _, content = text[heading.start():end].strip().partition("\n")
        if not content.strip():
            continue
        found.append(Evidence(
            evidence_id=f"ev-contract-{clause_id.lower()}",
            source_type="contract",
            source_ref=f"{CONTRACT_NAME}#{clause_id}",
            claim=content.strip(),
            confidence=1.0,
            attributes={"clause_id": clause_id, "title": title.removeprefix("## ")},
        ))
    return found
