"""The Google Cloud Translation client, with Google faked by respx.

Not one test here reaches Google: every route is declared, so an undeclared call
fails the test rather than leaving the factory's runner to call Google for real
(`qa_notes`).
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import httpx
import pytest
import respx

from app.errors import ApiError
from app.languages import Provider
from app.logging_setup import configure_logging, set_request_id
from app.providers.google_translate import (
    API_KEY_HEADER,
    INPUT_LIMIT,
    TRANSLATE_URL,
    GoogleTranslateClient,
)
from app.settings import Settings

SIGN = "東京駅はこちらです"
ENGLISH = "Tokyo Station is this way"
GOOGLE_KEY = "test-google-key"

ENTRY = Provider(name="google-translate", kind="google_translate")


@pytest.fixture(autouse=True)
def google() -> Iterator[respx.MockRouter]:
    """Google is mocked for every test in this file; an undeclared call fails."""
    with respx.mock:
        yield respx.mock


@pytest.fixture
def translator(settings: Settings) -> GoogleTranslateClient:
    return GoogleTranslateClient.from_provider(ENTRY, settings)


def route_translate(translated: str = ENGLISH) -> respx.Route:
    return respx.post(TRANSLATE_URL).mock(
        return_value=httpx.Response(
            200, json={"data": {"translations": [{"translatedText": translated}]}}
        )
    )


def sent(route: respx.Route) -> dict[str, Any]:
    return json.loads(route.calls.last.request.content)


def lines(captured: str) -> list[dict]:
    return [json.loads(line) for line in captured.strip().splitlines() if line.strip()]


async def translate(client: GoogleTranslateClient, text: str = SIGN) -> str:
    return await client.translate(text, source_language="ja-JP", target_language="en-IN")


# --- The call --------------------------------------------------------------


async def test_the_translation_is_what_google_answered(
    translator: GoogleTranslateClient,
) -> None:
    route_translate()

    assert await translate(translator) == ENGLISH


async def test_the_text_is_sent_with_the_language_parts_as_plain_text(
    translator: GoogleTranslateClient,
) -> None:
    route = route_translate()

    await translate(translator, f"  {SIGN}\n")

    assert sent(route) == {"q": SIGN, "source": "ja", "target": "en", "format": "text"}


async def test_the_key_travels_only_in_the_header(translator: GoogleTranslateClient) -> None:
    route = route_translate()

    await translate(translator)

    request = route.calls.last.request
    assert request.headers[API_KEY_HEADER] == GOOGLE_KEY
    assert GOOGLE_KEY not in str(request.url)
    assert GOOGLE_KEY not in request.content.decode()


async def test_empty_text_is_not_sent_anywhere(translator: GoogleTranslateClient) -> None:
    route = route_translate()

    assert await translate(translator, "  \n ") == ""
    assert not route.called


async def test_text_past_the_limit_is_cut_with_one_warning(
    translator: GoogleTranslateClient, capsys: pytest.CaptureFixture[str]
) -> None:
    route = route_translate()
    configure_logging()
    capsys.readouterr()

    await translate(translator, "あ" * (INPUT_LIMIT + 50))

    assert len(sent(route)["q"]) == INPUT_LIMIT == 5000
    warnings = [line for line in lines(capsys.readouterr().out) if line["level"] == "warning"]
    (warning,) = warnings
    assert warning["event"] == "translation.truncated"
    assert warning["limit"] == INPUT_LIMIT


# --- The log ---------------------------------------------------------------


async def test_the_call_is_logged_under_the_entry_name(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    route_translate()
    translator = GoogleTranslateClient.from_provider(
        Provider(name="translate-tokyo", kind="google_translate"), settings
    )
    configure_logging()
    set_request_id("req-3")
    capsys.readouterr()

    await translate(translator)

    (line,) = lines(capsys.readouterr().out)
    assert line["event"] == "translation.call"
    assert line["provider"] == "translate-tokyo"
    assert line["characters"] == len(SIGN)
    assert line["request_id"] == "req-3"


async def test_no_log_line_carries_the_key_or_the_text(
    translator: GoogleTranslateClient, capsys: pytest.CaptureFixture[str]
) -> None:
    route_translate()
    configure_logging()
    capsys.readouterr()

    await translate(translator)

    out = capsys.readouterr().out
    assert GOOGLE_KEY not in out
    assert SIGN not in out
    assert ENGLISH not in out


# --- When it goes wrong ----------------------------------------------------


async def test_a_missing_key_is_refused_before_any_call(settings: Settings) -> None:
    route = route_translate()
    keyless = GoogleTranslateClient.from_provider(ENTRY, replace(settings, google_api_key=None))

    with pytest.raises(ApiError) as raised:
        await translate(keyless)

    assert raised.value.status_code == 502
    assert raised.value.code == "provider_error"
    assert "GOOGLE_CLOUD_API_KEY" in raised.value.message
    assert raised.value.log_fields["reason"] == "missing_api_key"
    assert not route.called


async def test_a_slow_answer_is_a_provider_error(translator: GoogleTranslateClient) -> None:
    respx.post(TRANSLATE_URL).mock(side_effect=httpx.ReadTimeout("slow"))

    with pytest.raises(ApiError) as raised:
        await translate(translator)

    assert raised.value.status_code == 502
    assert raised.value.code == "provider_error"
    assert raised.value.log_fields["reason"] == "timeout"
    assert raised.value.log_fields["timeout_seconds"] == 10.0


async def test_an_unreachable_provider_is_a_provider_error(
    translator: GoogleTranslateClient,
) -> None:
    respx.post(TRANSLATE_URL).mock(side_effect=httpx.ConnectError("down"))

    with pytest.raises(ApiError) as raised:
        await translate(translator)

    assert raised.value.log_fields["reason"] == "ConnectError"


async def test_a_refused_call_is_a_provider_error_that_never_carries_the_key(
    translator: GoogleTranslateClient,
) -> None:
    respx.post(TRANSLATE_URL).mock(
        return_value=httpx.Response(403, json={"error": {"message": "API key not valid"}})
    )

    with pytest.raises(ApiError) as raised:
        await translate(translator)

    assert raised.value.code == "provider_error"
    assert raised.value.log_fields["provider_status"] == 403
    assert GOOGLE_KEY not in raised.value.message
    assert GOOGLE_KEY not in json.dumps(raised.value.log_fields, default=str)


@pytest.mark.parametrize(
    "answer",
    [{}, {"data": {}}, {"data": {"translations": []}}, {"data": {"translations": [{}]}}],
)
async def test_an_answer_with_no_translation_is_a_provider_error(
    translator: GoogleTranslateClient, answer: Any
) -> None:
    respx.post(TRANSLATE_URL).mock(return_value=httpx.Response(200, json=answer))

    with pytest.raises(ApiError) as raised:
        await translate(translator)

    assert raised.value.log_fields["reason"] == "no_translated_text"


async def test_an_answer_that_is_not_json_is_a_provider_error(
    translator: GoogleTranslateClient,
) -> None:
    respx.post(TRANSLATE_URL).mock(return_value=httpx.Response(200, text="<html>"))

    with pytest.raises(ApiError) as raised:
        await translate(translator)

    assert raised.value.log_fields["reason"] == "unreadable_body"


# --- The provider entry ----------------------------------------------------


def test_a_provider_entry_of_another_kind_is_refused(settings: Settings) -> None:
    with pytest.raises(ApiError) as raised:
        GoogleTranslateClient.from_provider(
            Provider(name="sarvam-translate", kind="sarvam_translate", model="mayura:v1"),
            settings,
        )

    assert raised.value.code == "provider_error"
    assert "sarvam-translate" in raised.value.message
