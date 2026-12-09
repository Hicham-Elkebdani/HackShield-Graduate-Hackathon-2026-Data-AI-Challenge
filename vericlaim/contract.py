"""Retrieve versioned contract passages with local BM25 relevance scoring."""

import re
import unicodedata
from collections import Counter
from functools import lru_cache
from math import log1p
from pathlib import Path

from .models import Consistency, Evidence, FraudSignal


CONTRACT_NAME = "auto-policy-synthetic.md"
CONTRACT = Path(__file__).resolve().parents[1] / "data" / "synthetic-dataset" / "contracts" / CONTRACT_NAME
CLAUSE_HEADING = re.compile(r"^## Clause (C-\d+)\b", re.MULTILINE)
MECHANICAL_CLAUSES = {"C-02", "C-03"}
COLLISION_CLAUSES = {"C-01", "C-03", "C-04", "C-05"}


def _tokens(text: str) -> list[str]:
    folded = unicodedata.normalize("NFKD", text.casefold())
    folded = "".join(character for character in folded if not unicodedata.combining(character))
    return re.findall(r"[a-z]{2,}", folded)


@lru_cache(maxsize=4)
def _index(text: str) -> list[tuple[str, str, str, Counter[str]]]:
    headings = list(CLAUSE_HEADING.finditer(text))
    sections = []
    seen = set()
    for index, heading in enumerate(headings):
        clause_id = heading.group(1)
        if clause_id in seen:
            raise ValueError(f"invalid_contract: duplicate clause {clause_id}")
        seen.add(clause_id)
        end = headings[index + 1].start() if index + 1 < len(headings) else len(text)
        title, _, content = text[heading.start():end].strip().partition("\n")
        if content.strip():
            title = title.removeprefix("## ")
            sections.append((clause_id, title, content.strip(), Counter(_tokens(f"{title} {content}"))))
    return sections


def select_contract_evidence(
    evidences: list[Evidence], signals: list[FraudSignal], consistency: Consistency,
) -> list[Evidence]:
    """Rank relevant passages and retain clauses required by the coverage rules."""
    facts = {item.evidence_id: item for item in evidences}
    incident_type = facts["ev-form-type"].attributes["incident_type"]
    if incident_type == "mechanical_failure":
        required = MECHANICAL_CLAUSES
        terms = "mechanical failure excluded garantie panne mecanique"
    else:
        required = COLLISION_CLAUSES
        terms = "collision damage coverage date policy effective garantie franchise deductible"
    if signals:
        required = required | {"C-04"}
        terms += " material contradictions declared date damage description repair estimate fraud review"
    excluded = (MECHANICAL_CLAUSES | COLLISION_CLAUSES) - required
    if consistency.status == "ambiguous":
        terms += " evidence requirement missing evidence description human review"
    narrative = facts.get("ev-form-description")
    query = set(_tokens(terms))
    if narrative:
        query.update(_tokens(narrative.claim[:1200]))

    sections = _index(CONTRACT.read_text(encoding="utf-8"))
    if not sections:
        raise ValueError("invalid_contract: no clause passages found")
    average_length = sum(sum(freq.values()) for _, _, _, freq in sections) / len(sections)
    idf = {}
    for term in sorted(query):
        document_frequency = sum(term in freq for _, _, _, freq in sections)
        idf[term] = log1p((len(sections) - document_frequency + 0.5) / (document_frequency + 0.5))
    ranked = []
    for clause_id, title, content, frequencies in sections:
        if clause_id in excluded:
            continue
        normalization = 1.2 * (0.25 + 0.75 * sum(frequencies.values()) / average_length)
        score = sum(
            weight * 2.2 * frequencies[term] / (frequencies[term] + normalization)
            for term, weight in idf.items() if frequencies[term]
        )
        if score > 0 or clause_id in required:
            ranked.append((score, clause_id, title, content))
    ranked.sort(key=lambda item: (-item[0], item[1]))

    return [
        Evidence(
            evidence_id=f"ev-contract-{clause_id.lower()}",
            source_type="contract",
            source_ref=f"{CONTRACT_NAME}#{clause_id}",
            claim=content,
            confidence=1.0,
            attributes={"clause_id": clause_id, "title": title, "retrieval_score": round(score, 4)},
        )
        for rank, (score, clause_id, title, content) in enumerate(ranked)
        if rank < 6 or clause_id in required
    ]
