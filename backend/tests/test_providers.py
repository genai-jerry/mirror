from __future__ import annotations

from app.providers import (
    PROVIDER_KINDS,
    ProviderRole,
    provider_kind,
    sarvam_parse,
    sarvam_translate,
)


def test_the_registry_knows_both_sarvam_kinds_by_the_names_their_clients_speak() -> None:
    assert provider_kind(sarvam_parse.PROVIDER_KIND) is not None
    assert provider_kind(sarvam_translate.PROVIDER_KIND) is not None


def test_sarvam_reading_draws_on_the_recognition_allowance_and_needs_a_language() -> None:
    row = PROVIDER_KINDS["sarvam_parse"]

    assert row.role is ProviderRole.READING
    assert row.allowance == "recognition_per_minute"
    assert row.reads_without_language is False


def test_sarvam_translation_translates_and_draws_on_no_recognition_allowance() -> None:
    row = PROVIDER_KINDS["sarvam_translate"]

    assert row.role is ProviderRole.TRANSLATION
    assert row.allowance is None


def test_a_kind_the_backend_does_not_know_has_no_row() -> None:
    assert provider_kind("no_such_kind") is None
