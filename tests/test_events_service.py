"""Unit tests for event-related text normalization (used by db/events deduplication)."""

from texts import (
    event_dedupe_fingerprint,
    normalize_time_for_dedupe,
    normalize_title_for_dedupe,
)


def test_normalize_time_colon_dots() -> None:
    assert normalize_time_for_dedupe("12.30") == "12:30"
    assert normalize_time_for_dedupe("9:05") == "9:05"


def test_normalize_title_strips_duplicate_date_prefix_and_age_suffix() -> None:
    raw = '21 марта в 15:00 «Выставка красок» В ПРОКРЕПОСТЬЮ  (12+). "Зелёная лекция"'
    out = normalize_title_for_dedupe(raw)
    assert "«выставка" in out or "выставка" in out
    assert "12+" not in out
    assert out == out.lower()


def test_event_dedupe_fingerprint_same_after_normalization() -> None:
    a = event_dedupe_fingerprint("Лекция про горное дело", "14.00")
    b = event_dedupe_fingerprint("Лекция про горное дело", "14:00")
    assert a == b


def test_event_dedupe_fingerprint_different_times() -> None:
    a = event_dedupe_fingerprint("Концерт", "18:00")
    b = event_dedupe_fingerprint("Концерт", "19:00")
    assert a != b
