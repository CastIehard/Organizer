from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import re


MANUAL_REQUIRED = "MANUAL_REQUIRED"
STEM_PATTERN = re.compile(r"^(\d{4})-(\d{2})-(\d{2}) - (.+)$")
TITLE_PATTERN = re.compile(r"^[A-Za-z0-9]+(?: [A-Za-z0-9]+)*$")
MAX_TITLE_LENGTH = 100
GERMAN_ASCII_REPLACEMENTS = str.maketrans(
    {
        "ä": "ae",
        "ö": "oe",
        "ü": "ue",
        "Ä": "Ae",
        "Ö": "Oe",
        "Ü": "Ue",
        "ß": "ss",
        "ẞ": "SS",
    }
)


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    error: str | None = None


def validate_filename_stem(stem: str) -> ValidationResult:
    if stem != stem.strip():
        return ValidationResult(False, "Name has leading or trailing whitespace.")

    if "\n" in stem or "\r" in stem or "\t" in stem:
        return ValidationResult(False, "Name must be a single line without tabs.")

    match = STEM_PATTERN.fullmatch(stem)
    if not match:
        return ValidationResult(False, "Name must match 'YYYY-MM-DD - Title'.")

    year, month, day, title = match.groups()
    try:
        date(int(year), int(month), int(day))
    except ValueError:
        return ValidationResult(False, "Date is not a real calendar date.")

    if not 1 <= len(title) <= MAX_TITLE_LENGTH:
        return ValidationResult(
            False, f"Title must be 1-{MAX_TITLE_LENGTH} characters long."
        )

    if not title.isascii():
        return ValidationResult(False, "Title must contain ASCII characters only.")

    if not TITLE_PATTERN.fullmatch(title):
        return ValidationResult(
            False,
            "Title may contain only ASCII letters, digits, and single spaces.",
        )

    return ValidationResult(True)


def normalize_filename_stem(stem: str) -> str:
    return stem.translate(GERMAN_ASCII_REPLACEMENTS)


def normalize_model_output(output: object) -> str:
    text = str(output).strip()
    if len(text) >= 2 and text[0] == text[-1] and text[0] in {"'", '"', "`"}:
        text = text[1:-1].strip()
    return normalize_filename_stem(text)
