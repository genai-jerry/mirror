"""The Google Cloud Vision recognition client, with Google faked by respx.

Not one test here reaches Google: every route is declared, so an undeclared call
fails the test rather than leaving the factory's runner to call Google for real
(`qa_notes`).
"""

from __future__ import annotations

import base64
import json
from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import httpx
import pytest
import respx

from app.errors import ApiError
from app.logging_setup import configure_logging, set_request_id
from app.providers import sarvam_parse
from app.providers.google_vision import (
    ANNOTATE_URL,
    API_KEY_HEADER,
    DEFAULT_TIMEOUT_SECONDS,
    GoogleVisionClient,
    language_part,
    read_blocks,
)
from app.providers.recognition_result import Recognition, Region, TextBlock, region_hint
from app.settings import Settings
from tests.test_images import png

SIGN = "東京駅はこちらです"
GOOGLE_KEY = "test-google-key"


@pytest.fixture(autouse=True)
def google() -> Iterator[respx.MockRouter]:
    """Google is mocked for every test in this file; an undeclared call fails."""
    with respx.mock:
        yield respx.mock


@pytest.fixture
def reader(settings: Settings) -> GoogleVisionClient:
    return GoogleVisionClient.from_provider_entry(
        "google-vision", {"kind": "google_vision"}, settings
    )


def symbols(text: str, last_break: str | None = None) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = [{"text": character} for character in text]
    if last_break:
        out[-1]["property"] = {"detectedBreak": {"type": last_break}}
    return out


def block(text: str, vertices: list[dict[str, int]]) -> dict[str, Any]:
    return {
        "boundingBox": {"vertices": vertices},
        "paragraphs": [{"words": [{"symbols": symbols(text, "LINE_BREAK")}]}],
    }


def annotate_answer(
    text: str = SIGN,
    *,
    locale: str | None = "ja",
    blocks: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    whole: dict[str, Any] = {
        "description": text + "\n",
        "boundingPoly": {"vertices": [{"x": 80, "y": 205}, {"x": 920, "y": 290}]},
    }
    if locale:
        whole["locale"] = locale
    return {
        "responses": [
            {
                "textAnnotations": [whole],
                "fullTextAnnotation": {
                    "text": text + "\n",
                    "pages": [
                        {
                            "blocks": blocks
                            if blocks is not None
                            else [
                                block(
                                    text,
                                    [
                                        {"x": 80, "y": 205},
                                        {"x": 920, "y": 205},
                                        {"x": 920, "y": 290},
                                        {"x": 80, "y": 290},
                                    ],
                                )
                            ]
                        }
                    ],
                },
            }
        ]
    }


def route_annotate(answer: Any | None = None, status: int = 200) -> respx.Route:
    body = answer if answer is not None else annotate_answer()
    return respx.post(ANNOTATE_URL).mock(return_value=httpx.Response(status, json=body))


def sent(route: respx.Route) -> dict[str, Any]:
    return json.loads(route.calls.last.request.content)


def lines(captured: str) -> list[dict]:
    return [json.loads(line) for line in captured.strip().splitlines() if line.strip()]


# --- The call --------------------------------------------------------------


async def test_a_japanese_sign_comes_back_with_its_text_region_and_locale(
    reader: GoogleVisionClient,
) -> None:
    route_annotate()

    recognized = await reader.recognize(png(1000, 500), language="ja-JP")

    assert recognized.text == SIGN
    assert recognized.locale == "ja"
    assert recognized.job_id is None
    assert recognized.blocks == (TextBlock(text=SIGN, box=(80.0, 205.0, 920.0, 290.0)),)
    assert recognized.region_hint == Region(x=0.08, y=0.41, width=0.84, height=0.17)


async def test_the_crop_is_sent_as_base64_with_the_language_part_as_a_hint(
    reader: GoogleVisionClient,
) -> None:
    route = route_annotate()
    image = png(1000, 500)

    await reader.recognize(image, language="ja-JP")

    (request,) = sent(route)["requests"]
    assert base64.b64decode(request["image"]["content"]) == image
    assert request["features"] == [{"type": "TEXT_DETECTION"}]
    assert request["imageContext"] == {"languageHints": ["ja"]}


async def test_reading_without_a_language_sends_no_hint(reader: GoogleVisionClient) -> None:
    """Detection (design D2) has Vision read whatever script it sees."""
    route = route_annotate()

    await reader.recognize(png(1000, 500), language=None)

    (request,) = sent(route)["requests"]
    assert "imageContext" not in request


async def test_the_key_travels_only_in_the_header(reader: GoogleVisionClient) -> None:
    route = route_annotate()

    await reader.recognize(png(1000, 500), language="ja-JP")

    request = route.calls.last.request
    assert request.headers[API_KEY_HEADER] == GOOGLE_KEY
    assert GOOGLE_KEY not in str(request.url)
    assert GOOGLE_KEY not in request.content.decode()


async def test_a_vertex_vision_left_at_zero_is_read_as_zero(reader: GoogleVisionClient) -> None:
    """Vision leaves a coordinate out of the answer when it is zero."""
    answer = annotate_answer(
        blocks=[block(SIGN, [{}, {"x": 500}, {"x": 500, "y": 250}, {"y": 250}])]
    )
    route_annotate(answer)

    recognized = await reader.recognize(png(1000, 500), language="ja-JP")

    assert recognized.blocks[0].box == (0.0, 0.0, 500.0, 250.0)
    assert recognized.region_hint == Region(x=0.0, y=0.0, width=0.5, height=0.5)


async def test_the_region_is_the_union_of_every_block(reader: GoogleVisionClient) -> None:
    answer = annotate_answer(
        "東京駅\nこちら",
        blocks=[
            block("東京駅", [{"x": 100, "y": 100}, {"x": 400, "y": 200}]),
            block("こちら", [{"x": 300, "y": 250}, {"x": 900, "y": 400}]),
        ],
    )
    route_annotate(answer)

    recognized = await reader.recognize(png(1000, 500), language="ja-JP")

    assert [b.text for b in recognized.blocks] == ["東京駅", "こちら"]
    assert recognized.region_hint == Region(x=0.1, y=0.2, width=0.8, height=0.6)


def test_a_block_keeps_the_spaces_and_line_breaks_vision_detected() -> None:
    full = {
        "pages": [
            {
                "blocks": [
                    {
                        "paragraphs": [
                            {
                                "words": [
                                    {"symbols": symbols("JR", "SPACE")},
                                    {"symbols": symbols("東京", "LINE_BREAK")},
                                    {"symbols": symbols("駅")},
                                ]
                            }
                        ]
                    }
                ]
            }
        ]
    }

    (only,) = read_blocks(full)

    assert only.text == "JR 東京\n駅"
    assert only.box is None


async def test_text_with_no_blocks_still_gets_the_whole_texts_box(
    reader: GoogleVisionClient,
) -> None:
    answer = annotate_answer()
    del answer["responses"][0]["fullTextAnnotation"]
    route_annotate(answer)

    recognized = await reader.recognize(png(1000, 500), language="ja-JP")

    assert recognized.text == SIGN
    assert recognized.region_hint == Region(x=0.08, y=0.41, width=0.84, height=0.17)


async def test_a_blank_wall_recognizes_nothing_and_fails_nothing(
    reader: GoogleVisionClient,
) -> None:
    route_annotate({"responses": [{}]})

    recognized = await reader.recognize(png(1000, 500), language=None)

    assert recognized == Recognition(text="", region_hint=None, blocks=())


# --- The log ---------------------------------------------------------------


async def test_a_reading_call_is_logged_under_the_entry_name(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    route_annotate()
    reader = GoogleVisionClient.from_provider_entry(
        "vision-tokyo", {"kind": "google_vision"}, settings
    )
    configure_logging()
    set_request_id("req-7")
    capsys.readouterr()

    await reader.recognize(png(1000, 500), language="ja-JP")

    (line,) = lines(capsys.readouterr().out)
    assert line["event"] == "recognition.call"
    assert line["provider"] == "vision-tokyo"
    assert line["purpose"] == "reading"
    assert line["request_id"] == "req-7"


async def test_a_detection_call_is_logged_as_detection(
    reader: GoogleVisionClient, capsys: pytest.CaptureFixture[str]
) -> None:
    route_annotate()
    configure_logging()
    capsys.readouterr()

    await reader.recognize(png(1000, 500), language=None)

    (line,) = lines(capsys.readouterr().out)
    assert line["purpose"] == "detection"


async def test_no_log_line_carries_the_key_the_image_or_the_text(
    reader: GoogleVisionClient, capsys: pytest.CaptureFixture[str]
) -> None:
    route_annotate()
    configure_logging()
    capsys.readouterr()
    image = png(1000, 500)

    await reader.recognize(image, language="ja-JP")

    out = capsys.readouterr().out
    assert GOOGLE_KEY not in out
    assert SIGN not in out
    assert base64.b64encode(image).decode() not in out


# --- When it goes wrong ----------------------------------------------------


async def test_a_missing_key_is_refused_before_any_call(settings: Settings) -> None:
    route = route_annotate()
    keyless = GoogleVisionClient(replace(settings, google_api_key=None))

    with pytest.raises(ApiError) as raised:
        await keyless.recognize(png(1000, 500), language="ja-JP")

    assert raised.value.status_code == 502
    assert raised.value.code == "provider_error"
    assert "GOOGLE_CLOUD_API_KEY" in raised.value.message
    assert raised.value.log_fields["reason"] == "missing_api_key"
    assert not route.called


async def test_a_slow_answer_is_a_recognition_timeout(reader: GoogleVisionClient) -> None:
    respx.post(ANNOTATE_URL).mock(side_effect=httpx.ReadTimeout("slow"))

    with pytest.raises(ApiError) as raised:
        await reader.recognize(png(1000, 500), language="ja-JP")

    assert raised.value.status_code == 504
    assert raised.value.code == "recognition_timeout"
    assert raised.value.log_fields["timeout_seconds"] == DEFAULT_TIMEOUT_SECONDS


async def test_an_unreachable_provider_is_a_provider_error(reader: GoogleVisionClient) -> None:
    respx.post(ANNOTATE_URL).mock(side_effect=httpx.ConnectError("down"))

    with pytest.raises(ApiError) as raised:
        await reader.recognize(png(1000, 500), language="ja-JP")

    assert raised.value.code == "provider_error"
    assert raised.value.log_fields["reason"] == "ConnectError"


async def test_a_refused_call_is_a_provider_error(reader: GoogleVisionClient) -> None:
    route_annotate({"error": {"code": 403, "message": "API key not valid"}}, status=403)

    with pytest.raises(ApiError) as raised:
        await reader.recognize(png(1000, 500), language="ja-JP")

    assert raised.value.status_code == 502
    assert raised.value.code == "provider_error"
    assert raised.value.log_fields["provider_status"] == 403


async def test_an_error_inside_the_answer_is_a_provider_error(
    reader: GoogleVisionClient,
) -> None:
    route_annotate({"responses": [{"error": {"code": 3, "message": "Bad image data."}}]})

    with pytest.raises(ApiError) as raised:
        await reader.recognize(png(1000, 500), language="ja-JP")

    assert raised.value.code == "provider_error"
    assert raised.value.log_fields["reason"] == "annotate_error"


@pytest.mark.parametrize("answer", [{}, {"responses": []}, {"responses": "nope"}, []])
async def test_an_answer_with_no_response_is_a_provider_error(
    reader: GoogleVisionClient, answer: Any
) -> None:
    route_annotate(answer)

    with pytest.raises(ApiError) as raised:
        await reader.recognize(png(1000, 500), language="ja-JP")

    assert raised.value.log_fields["reason"] == "unreadable_body"


async def test_an_answer_that_is_not_json_is_a_provider_error(
    reader: GoogleVisionClient,
) -> None:
    respx.post(ANNOTATE_URL).mock(return_value=httpx.Response(200, text="<html>"))

    with pytest.raises(ApiError) as raised:
        await reader.recognize(png(1000, 500), language="ja-JP")

    assert raised.value.log_fields["reason"] == "unreadable_body"


async def test_no_error_carries_the_key(settings: Settings) -> None:
    respx.post(ANNOTATE_URL).mock(
        return_value=httpx.Response(400, json={"error": {"message": "bad"}})
    )
    reader = GoogleVisionClient(settings)

    with pytest.raises(ApiError) as raised:
        await reader.recognize(png(1000, 500), language="ja-JP")

    assert GOOGLE_KEY not in raised.value.message
    assert GOOGLE_KEY not in json.dumps(raised.value.log_fields, default=str)


# --- The provider entry ----------------------------------------------------


def test_a_provider_entry_names_the_client_and_may_retune_it(settings: Settings) -> None:
    reader = GoogleVisionClient.from_provider_entry(
        "google-vision", {"kind": "google_vision", "timeout_seconds": 3}, settings
    )

    assert reader.provider_name == "google-vision"
    assert reader.timeout_seconds == 3.0


def test_a_provider_entry_keeps_the_designed_timeout(reader: GoogleVisionClient) -> None:
    assert reader.timeout_seconds == DEFAULT_TIMEOUT_SECONDS == 8.0


def test_a_provider_entry_of_another_kind_is_refused(settings: Settings) -> None:
    with pytest.raises(ApiError) as raised:
        GoogleVisionClient.from_provider_entry("sarvam-parse", {"kind": "sarvam_parse"}, settings)

    assert raised.value.code == "provider_error"
    assert "sarvam-parse" in raised.value.message


@pytest.mark.parametrize("value", ["8", 0, -1, True])
def test_a_provider_entry_with_a_mistyped_timeout_is_refused(
    settings: Settings, value: Any
) -> None:
    with pytest.raises(ApiError) as raised:
        GoogleVisionClient.from_provider_entry(
            "google-vision", {"kind": "google_vision", "timeout_seconds": value}, settings
        )

    assert "timeout_seconds" in raised.value.message


# --- The shared result type ------------------------------------------------


def test_sarvam_still_exports_the_shared_result_types() -> None:
    """Existing imports from sarvam_parse keep working after the move."""
    assert sarvam_parse.Recognition is Recognition
    assert sarvam_parse.Region is Region
    assert sarvam_parse.TextBlock is TextBlock
    assert sarvam_parse.region_hint is region_hint


@pytest.mark.parametrize(("code", "part"), [("ja-JP", "ja"), ("en-IN", "en"), ("ml", "ml")])
def test_the_language_part_is_what_google_names(code: str, part: str) -> None:
    assert language_part(code) == part
