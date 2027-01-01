from __future__ import annotations

import pytest

from app.providers import (
    PROVIDER_KINDS,
    ProviderRole,
    client_class,
    google_translate,
    google_vision,
    provider_kind,
    sarvam_parse,
    sarvam_translate,
)
from app.providers.google_translate import GoogleTranslateClient
from app.providers.google_vision import GoogleVisionClient
from app.providers.sarvam_parse import SarvamParseClient
from app.providers.sarvam_translate import SarvamTranslateClient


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


def test_the_registry_knows_both_google_kinds_by_the_names_their_clients_speak() -> None:
    assert provider_kind(google_vision.PROVIDER_KIND) is not None
    assert provider_kind(google_translate.PROVIDER_KIND) is not None


def test_google_vision_draws_on_its_own_allowance_and_reads_without_a_language() -> None:
    row = PROVIDER_KINDS["google_vision"]

    assert row.role is ProviderRole.READING
    assert row.allowance == "google_vision_per_minute"
    assert row.reads_without_language is True


def test_google_translation_translates_and_draws_on_no_recognition_allowance() -> None:
    row = PROVIDER_KINDS["google_translate"]

    assert row.role is ProviderRole.TRANSLATION
    assert row.allowance is None


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("sarvam_parse", SarvamParseClient),
        ("sarvam_translate", SarvamTranslateClient),
        ("google_vision", GoogleVisionClient),
        ("google_translate", GoogleTranslateClient),
    ],
)
def test_every_kind_names_the_client_class_that_serves_it(kind: str, expected: type) -> None:
    assert client_class(PROVIDER_KINDS[kind]) is expected
