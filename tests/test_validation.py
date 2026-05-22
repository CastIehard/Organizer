from __future__ import annotations

from organizer_renamer.validation import (
    MAX_TITLE_LENGTH,
    normalize_filename_stem,
    validate_filename_stem,
)


def test_accepts_valid_filename_stem() -> None:
    result = validate_filename_stem("2026-01-12 - Bill Gravelbike Cube")

    assert result.ok


def test_rejects_invalid_calendar_date() -> None:
    result = validate_filename_stem("2026-02-30 - Bill Gravelbike Cube")

    assert not result.ok
    assert "calendar" in result.error


def test_rejects_umlauts_punctuation_and_extensions() -> None:
    for value in [
        "2026-01-12 - Steuer Taro.pdf",
        "2026-01-12 - Steuer Taro:",
        "2026-01-12 - Steuer für Taro",
    ]:
        assert not validate_filename_stem(value).ok


def test_normalizes_german_umlauts_before_validation() -> None:
    value = normalize_filename_stem("2026-01-12 - Steuer für Täß")

    assert value == "2026-01-12 - Steuer fuer Taess"
    assert validate_filename_stem(value).ok


def test_rejects_long_title() -> None:
    value = "2026-01-12 - " + ("A" * (MAX_TITLE_LENGTH + 1))

    assert not validate_filename_stem(value).ok


def test_rejects_extra_spaces() -> None:
    assert not validate_filename_stem("2026-01-12 - Bill  Cube").ok
    assert not validate_filename_stem(" 2026-01-12 - Bill Cube").ok
