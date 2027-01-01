"""Which recognition client answers for a language, as configuration says now."""

from __future__ import annotations

from typing import Any

import pytest

from app.config import write_override
from app.errors import ApiError
from app.languages import Provider
from app.providers.google_vision import GoogleVisionClient
from app.providers.sarvam_parse import (
    DEFAULT_POLL_INTERVAL_SECONDS,
    DEFAULT_TIMEOUT_SECONDS,
    SarvamParseClient,
)
from app.recognition import recognition_client_for, recognition_client_for_entry
from app.settings import Settings


def languages_file(settings: Settings, **providers: Any) -> None:
    """A whole languages file in which Malayalam names its recognition entry."""
    entries: dict[str, Any] = {
        "sarvam-translate": {"kind": "sarvam_translate", "model": "mayura:v1"},
        **(providers or {"sarvam-parse": {"kind": "sarvam_parse"}}),
    }
    recognition = next(name for name in entries if name != "sarvam-translate")
    write_override(
        "languages",
        {
            "sources": [
                {
                    "code": "ml-IN",
                    "name": "Malayalam",
                    "recognition_provider": recognition,
                    "translation_provider": "sarvam-translate",
                }
            ],
            "targets": [{"code": "en-IN", "name": "English"}],
            "providers": entries,
        },
        settings,
    )


def test_the_client_is_the_entry_the_configuration_names(settings: Settings) -> None:
    client = recognition_client_for("ml-IN", settings).client

    assert client.provider_name == "sarvam-parse"
    assert client.timeout_seconds == DEFAULT_TIMEOUT_SECONDS
    assert client.poll_interval_seconds == DEFAULT_POLL_INTERVAL_SECONDS


def test_the_language_code_is_matched_without_regard_to_case(settings: Settings) -> None:
    assert recognition_client_for("ML-in", settings).client.provider_name == "sarvam-parse"


def test_the_entrys_own_timings_come_with_it(settings: Settings) -> None:
    """The design's 12 seconds and 1 second are configuration, not code."""
    patient = {"kind": "sarvam_parse", "timeout_seconds": 30, "poll_interval_seconds": 2}
    languages_file(settings, **{"sarvam-parse-patient": patient})

    client = recognition_client_for("ml-IN", settings).client

    assert client.provider_name == "sarvam-parse-patient"
    assert client.timeout_seconds == 30.0
    assert client.poll_interval_seconds == 2.0


def test_a_remapped_language_is_read_by_the_next_call(settings: Settings) -> None:
    assert recognition_client_for("ml-IN", settings).client.provider_name == "sarvam-parse"

    languages_file(settings, **{"sarvam-parse-alt": {"kind": "sarvam_parse"}})

    assert recognition_client_for("ml-IN", settings).client.provider_name == "sarvam-parse-alt"


def test_a_language_the_configuration_does_not_offer_is_refused(settings: Settings) -> None:
    with pytest.raises(ApiError) as raised:
        recognition_client_for("fr-FR", settings)

    assert raised.value.status_code == 400
    assert raised.value.code == "unsupported_language"
    assert raised.value.message == "source language fr-FR is not configured"


def test_an_entry_of_the_wrong_kind_is_refused_as_configuration(settings: Settings) -> None:
    """Recognition pointed at a translation entry is a file the parser refuses.

    The kind registry knows which kinds read, so the mistake is caught where the
    file is read rather than when a client is built — and no provider is called.
    """
    languages_file(settings, **{"sarvam-translate-alt": {"kind": "sarvam_translate"}})

    with pytest.raises(ApiError) as raised:
        recognition_client_for("ml-IN", settings)

    assert raised.value.status_code == 500
    assert raised.value.code == "invalid_configuration"


def test_a_configuration_that_cannot_be_read_is_refused(settings: Settings) -> None:
    settings.config_dir.mkdir(parents=True, exist_ok=True)
    (settings.config_dir / "languages.json").write_text("{not json", encoding="utf-8")

    with pytest.raises(ApiError) as raised:
        recognition_client_for("ml-IN", settings)

    assert raised.value.status_code == 500
    assert raised.value.code == "invalid_configuration"
    assert "languages.json" not in raised.value.message, "the caller is not told about our files"


def test_malayalam_is_read_by_sarvam_and_draws_on_the_recognition_allowance(
    settings: Settings,
) -> None:
    reader = recognition_client_for("ml-IN", settings)

    assert isinstance(reader.client, SarvamParseClient)
    assert reader.allowance == "recognition_per_minute"


def test_japanese_is_read_by_google_vision_and_draws_on_googles_allowance(
    settings: Settings,
) -> None:
    """The shipped file maps Japanese to the google-vision entry (D1, D4)."""
    reader = recognition_client_for("ja-JP", settings)

    assert isinstance(reader.client, GoogleVisionClient)
    assert reader.client.provider_name == "google-vision"
    assert reader.allowance == "google_vision_per_minute"


def test_a_language_remapped_to_the_new_kind_is_read_by_it_on_the_next_call(
    settings: Settings,
) -> None:
    assert isinstance(recognition_client_for("ml-IN", settings).client, SarvamParseClient)

    languages_file(settings, **{"vision-for-malayalam": {"kind": "google_vision"}})

    reader = recognition_client_for("ml-IN", settings)
    assert isinstance(reader.client, GoogleVisionClient)
    assert reader.client.provider_name == "vision-for-malayalam"
    assert reader.allowance == "google_vision_per_minute"


def test_a_reader_is_built_for_an_entry_with_the_entrys_own_timeout(settings: Settings) -> None:
    """What the detection reader needs: a reader for an entry, not for a language."""
    entry = Provider(
        name="google-vision-slow",
        kind="google_vision",
        entry={"kind": "google_vision", "timeout_seconds": 20},
    )

    reader = recognition_client_for_entry(entry, settings)

    assert isinstance(reader.client, GoogleVisionClient)
    assert reader.client.timeout_seconds == 20.0
    assert reader.allowance == "google_vision_per_minute"


def test_an_entry_that_cannot_read_gets_no_reader(settings: Settings) -> None:
    entry = Provider(name="google-translate", kind="google_translate")

    with pytest.raises(ApiError) as raised:
        recognition_client_for_entry(entry, settings)

    assert raised.value.code == "invalid_configuration"
