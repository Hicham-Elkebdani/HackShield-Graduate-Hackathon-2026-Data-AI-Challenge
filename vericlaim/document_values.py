"""Normalize dates and EUR amounts shared by declaration and estimate readers."""

import math
import re
from datetime import date


ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
DAY_FIRST_DATE = re.compile(r"(\d{1,2})([/.-])(\d{1,2})\2(\d{4})")
EURO_AMOUNT = re.compile(
    r"(?:(?P<dotted>[0-9]{1,3}(?:\.[0-9]{3})+(?:,[0-9]{1,2})?)|"
    r"(?P<plain>(?:[0-9]{1,3}(?: [0-9]{3})+|[0-9]+)(?:[.,][0-9]{1,2})?)) ?(?:EUR|€)?",
    re.IGNORECASE,
)


def parse_document_date(value: str) -> date | None:
    value = value.strip()
    try:
        if ISO_DATE.fullmatch(value):
            return date.fromisoformat(value)
        if match := DAY_FIRST_DATE.fullmatch(value):
            return date(int(match[4]), int(match[3]), int(match[1]))
    except ValueError:
        return None
    return None


def parse_euro_amount(value: str) -> float | None:
    match = EURO_AMOUNT.fullmatch(" ".join(value.split()))
    if not match:
        return None
    if grouped := match["dotted"]:
        digits = grouped.replace(".", "")
    else:
        digits = match["plain"].replace(" ", "")
    amount = float(digits.replace(",", "."))
    return amount if math.isfinite(amount) else None
