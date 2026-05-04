"""Tests for survey-related UI helpers (keyboard link to external form)."""

from handlers.keyboards import survey_button


def test_survey_button_valid_http_url() -> None:
    kb = survey_button("https://forms.example.com/survey")
    assert kb is not None
    assert len(kb.inline_keyboard) == 1
    row = kb.inline_keyboard[0]
    assert len(row) == 1
    assert row[0].url == "https://forms.example.com/survey"


def test_survey_button_empty_returns_none() -> None:
    assert survey_button("") is None
    assert survey_button("   ") is None


def test_survey_button_non_http_returns_none() -> None:
    assert survey_button("ftp://x") is None
    assert survey_button("not-a-url") is None
