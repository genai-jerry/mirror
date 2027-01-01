"""The source language detector, with Google Cloud Vision faked by respx.

`detect_source` is the rule (design D2) and is tested on readings directly;
`detect_frame` is the work — the allowance, the reader, the one log line — and
is tested against a faked Vision. Not one test reaches Google: every route is
declared, so an undeclared call fails the test (`qa_notes`).
"""

from __future__ import annotations

import base64
import json
from collections.abc import Iterator
from typing import Any

import pytest
import respx

from app.budget import reading_budgets
from app.config import write_override
from app.detection import (
    MIN_SHARE,
    FailureReason,
    detect_frame,
    detect_source,
    language_not_detected,
    script_of,
)
from app.errors import ApiError
from app.languages import LanguageConfig, load_language_config, parse_language_config
from app.logging_setup import configure_logging, set_request_id
from app.providers.recognition_result import Recognition
from app.settings import Settings
from app.uploads import FrameUpload
from tests.test_google_vision import ANNOTATE_URL, GOOGLE_KEY, annotate_answer, route_annotate
from tests.test_images import png

KANA_SIGN = "東京駅はこちらです"
KANJI_ONLY = "東京駅"
WITH_LATIN = "JR東日本 のりば"
MALAYALAM_SIGN = "തിരുവനന്തപുരത്ത് ഇന്ന് അവധി"
KOREAN_SIGN = "서울역 출구"
CROP = png(1000, 500)

READER = {"google-vision": {"kind": "google_vision"}}
PROVIDERS = {
    "sarvam-parse": {"kind": "sarvam_parse"},
    "sarvam-translate": {"kind": "sarvam_translate", "model": "mayura:v1"},
    "google-vision": {"kind": "google_vision"},
    "google-translate": {"kind": "google_translate"},
}


@pytest.fixture(autouse=True)
def google() -> Iterator[respx.MockRouter]:
    """Google is mocked for every test in this file; an undeclared call fails."""
    with respx.mock:
        yield respx.mock


def reading(text: str, locale: str | None = None) -> Recognition:
    return Recognition(text=text, region_hint=None, blocks=(), locale=locale)


def source(code: str, name: str, *, detectable: bool, reader: str = "sarvam-parse") -> dict:
    return {
        "code": code,
        "name": name,
        "detectable": detectable,
        "recognition_provider": reader,
        "translation_provider": "sarvam-translate",
    }


def languages(*sources: dict[str, Any], detection: bool = True) -> dict[str, Any]:
    raw: dict[str, Any] = {
        "sources": list(sources),
        "targets": [{"code": "en-IN", "name": "English"}],
        "providers": PROVIDERS,
    }
    if detection:
        raw["detection"] = {"recognition_provider": "google-vision"}
    return raw


def config_of(*sources: dict[str, Any]) -> LanguageConfig:
    return parse_language_config(languages(*sources))


JAPANESE = source("ja-JP", "Japanese", detectable=True, reader="google-vision")
MALAYALAM = source("ml-IN", "Malayalam", detectable=True)


def upload() -> FrameUpload:
    return FrameUpload(
        image=CROP,
        filename="frame.png",
        media_type="image/png",
        source_language="",
        target_language="en-IN",
    )


def lines(captured: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in captured.strip().splitlines() if line.strip()]


def detection_lines(captured: str) -> list[dict[str, Any]]:
    return [line for line in lines(captured) if line["event"].startswith("detection.")]


# --- The rule --------------------------------------------------------------


def test_each_script_is_named_from_its_unicode_range() -> None:
    assert [script_of(ch) for ch in "はカ東ആ서a"] == [
        "Hiragana",
        "Katakana",
        "Han",
        "Malayalam",
        "Hangul",
        "Latin",
    ]


def test_a_sign_in_kana_and_kanji_is_japanese() -> None:
    detection = detect_source(reading(KANA_SIGN), config_of(MALAYALAM, JAPANESE))

    assert detection.language is not None
    assert detection.language.code == "ja-JP"
    assert detection.share == 1.0
    assert detection.letters == len(KANA_SIGN)


def test_a_sign_only_in_kanji_is_japanese_even_when_vision_guesses_chinese() -> None:
    """D2: Japanese is the only shipped language written in Han."""
    detection = detect_source(reading(KANJI_ONLY, locale="zh"), config_of(MALAYALAM, JAPANESE))

    assert detection.language is not None
    assert detection.language.code == "ja-JP"


def test_a_japanese_sign_with_latin_letters_on_it_is_still_japanese() -> None:
    detection = detect_source(reading(WITH_LATIN), config_of(MALAYALAM, JAPANESE))

    assert detection.language is not None
    assert detection.language.code == "ja-JP"
    assert detection.share is not None and MIN_SHARE <= detection.share < 1.0
    assert detection.scripts == ("Han", "Hiragana", "Latin")


def test_digits_punctuation_and_spaces_do_not_count_as_letters() -> None:
    detection = detect_source(reading("出口 3 → 123!"), config_of(JAPANESE))

    assert detection.letters == 2
    assert detection.share == 1.0


def test_a_malayalam_sign_is_malayalam() -> None:
    detection = detect_source(reading(MALAYALAM_SIGN), config_of(MALAYALAM, JAPANESE))

    assert detection.language is not None
    assert detection.language.code == "ml-IN"


def test_a_korean_sign_is_placed_nowhere_and_says_it_saw_hangul() -> None:
    detection = detect_source(reading(KOREAN_SIGN, locale="ko"), config_of(MALAYALAM, JAPANESE))

    assert detection.language is None
    assert detection.reason is FailureReason.NO_MATCH
    assert detection.scripts == ("Hangul",)


def test_a_frame_no_language_covers_sixty_percent_of_is_placed_nowhere() -> None:
    """Mixed-script frame: the winner must cover at least 60% of the letters."""
    half_and_half = "東京" + "AB" + "서울"

    detection = detect_source(reading(half_and_half), config_of(JAPANESE))

    assert detection.language is None
    assert detection.reason is FailureReason.NO_MATCH


def test_the_language_covering_most_letters_wins_a_mixed_frame() -> None:
    mostly_malayalam = MALAYALAM_SIGN + " 東"

    detection = detect_source(reading(mostly_malayalam), config_of(JAPANESE, MALAYALAM))

    assert detection.language is not None
    assert detection.language.code == "ml-IN"


def test_a_language_not_detectable_is_never_the_answer() -> None:
    """Only detectable languages are considered: Japanese off, its sign matches nothing."""
    japanese_off = source("ja-JP", "Japanese", detectable=False, reader="google-vision")

    detection = detect_source(reading(KANA_SIGN, locale="ja"), config_of(MALAYALAM, japanese_off))

    assert detection.language is None
    assert detection.reason is FailureReason.NO_MATCH


def test_a_detectable_language_the_table_does_not_know_is_placed_by_visions_guess() -> None:
    """A new language switched on by configuration alone (D2's fallback)."""
    korean = source("ko-KR", "Korean", detectable=True, reader="google-vision")

    detection = detect_source(reading(KOREAN_SIGN, locale="ko"), config_of(JAPANESE, korean))

    assert detection.language is not None
    assert detection.language.code == "ko-KR"
    assert detection.share is None


def test_visions_guess_never_names_a_language_the_table_placed_nowhere() -> None:
    """The guess is a fallback for unknown languages, not a second opinion on known ones."""
    detection = detect_source(reading(KOREAN_SIGN, locale="ja"), config_of(JAPANESE))

    assert detection.language is None


def test_with_nothing_detectable_the_rule_says_so() -> None:
    nothing = parse_language_config(
        languages(source("ml-IN", "Malayalam", detectable=False), detection=False)
    )

    detection = detect_source(reading(KANA_SIGN), nothing)

    assert detection.reason is FailureReason.NO_DETECTABLE_LANGUAGE


def test_the_could_not_detect_error_is_a_422_with_its_own_code() -> None:
    error = language_not_detected(FailureReason.NO_MATCH)

    assert error.status_code == 422
    assert error.code == "language_not_detected"
    assert error.message == "The text matches none of the detectable languages."
    assert language_not_detected(FailureReason.NO_DETECTABLE_LANGUAGE).message == (
        "No source language is marked detectable."
    )


# --- The work --------------------------------------------------------------


async def detect(settings: Settings, config: LanguageConfig | None = None) -> Any:
    configure_logging()
    set_request_id("req-detect")
    resolved = config if config is not None else load_language_config(settings)
    return await detect_frame(upload(), resolved, settings, reading_budgets(settings))


async def test_a_japanese_frame_is_read_once_without_a_language_and_detected(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    route = route_annotate(annotate_answer(KANA_SIGN))

    found = await detect(settings)

    assert found.source is not None and found.source.code == "ja-JP"
    assert found.recognition.text == KANA_SIGN
    assert found.reader.name == "google-vision"
    assert route.call_count == 1
    sent = json.loads(route.calls.last.request.content)
    assert "imageContext" not in sent["requests"][0], "detection sends no language hint"


async def test_operator_reads_one_line_naming_japanese_and_nothing_of_the_frame(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    """Source language detection / Operator reads a detection."""
    route_annotate(annotate_answer(KANA_SIGN))

    await detect(settings)

    out = capsys.readouterr().out
    found = detection_lines(out)
    assert [line["event"] for line in found] == ["detection.detected"]
    assert found[0]["language"] == "ja-JP"
    assert found[0]["provider"] == "google-vision"
    assert found[0]["letters"] == len(KANA_SIGN)
    assert found[0]["share"] == 1.0
    call = [line for line in lines(out) if line["event"] == "recognition.call"]
    assert call[0]["purpose"] == "detection"
    assert KANA_SIGN not in out
    assert GOOGLE_KEY not in out
    assert base64.b64encode(CROP).decode("ascii") not in out


async def test_a_malayalam_frame_is_detected_as_malayalam(settings: Settings) -> None:
    route_annotate(annotate_answer(MALAYALAM_SIGN, locale="ml"))

    found = await detect(settings)

    assert found.source is not None and found.source.code == "ml-IN"
    assert found.reader.name == "google-vision"


async def test_an_unreadable_script_is_refused_and_logged_with_what_it_saw(
    settings: Settings, google: respx.MockRouter, capsys: pytest.CaptureFixture[str]
) -> None:
    """Source language detection / Unreadable script: the detector reports the failure."""
    route = route_annotate(annotate_answer(KOREAN_SIGN, locale="ko"))

    with pytest.raises(ApiError) as raised:
        await detect(settings)

    assert route.call_count == 1
    assert len(google.calls) == 1, "the detector reads the frame once and translates nothing"
    assert raised.value.status_code == 422
    assert raised.value.code == "language_not_detected"
    out = capsys.readouterr().out
    found = detection_lines(out)
    assert len(found) == 1
    assert found[0]["event"] == "detection.failed"
    assert found[0]["reason"] == "no_match"
    assert found[0]["provider"] == "google-vision"
    assert found[0]["scripts"] == ["Hangul"]
    assert KOREAN_SIGN not in out
    assert GOOGLE_KEY not in out


async def test_a_language_switched_off_is_not_the_answer_for_its_own_sign(
    settings: Settings,
) -> None:
    """Only detectable languages are considered, with Vision actually reading the frame."""
    write_override(
        "languages",
        languages(
            MALAYALAM,
            source("ja-JP", "Japanese", detectable=False, reader="google-vision"),
        ),
        settings,
    )
    route_annotate(annotate_answer(KANA_SIGN))

    with pytest.raises(ApiError) as raised:
        await detect(settings)

    assert raised.value.code == "language_not_detected"


async def test_with_nothing_detectable_no_provider_is_called(
    settings: Settings, google: respx.MockRouter, capsys: pytest.CaptureFixture[str]
) -> None:
    """Source language detection / No detectable language configured."""
    route = route_annotate()
    write_override(
        "languages",
        languages(source("ml-IN", "Malayalam", detectable=False), detection=False),
        settings,
    )

    with pytest.raises(ApiError) as raised:
        await detect(settings)

    assert raised.value.status_code == 422
    assert raised.value.code == "language_not_detected"
    assert route.call_count == 0
    assert all(not route.called for route in google.routes)
    found = detection_lines(capsys.readouterr().out)
    assert len(found) == 1
    assert found[0]["event"] == "detection.failed"
    assert found[0]["reason"] == "no_detectable_language"
    assert "provider" not in found[0]


async def test_with_nothing_detectable_no_allowance_is_spent(settings: Settings) -> None:
    write_override(
        "languages",
        languages(source("ml-IN", "Malayalam", detectable=False), detection=False),
        settings,
    )
    budgets = reading_budgets(settings)

    with pytest.raises(ApiError):
        await detect_frame(upload(), load_language_config(settings), settings, budgets)

    assert all(budget.granted_in_window() == 0 for budget in budgets.values())


async def test_a_frame_with_no_text_is_not_a_failure(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    respx.post(ANNOTATE_URL).respond(200, json={"responses": [{}]})

    found = await detect(settings)

    assert found.source is None
    assert found.recognition.text == ""
    found_lines = detection_lines(capsys.readouterr().out)
    assert [line["event"] for line in found_lines] == ["detection.no_text"]
    assert found_lines[0]["provider"] == "google-vision"


async def test_detection_draws_on_googles_allowance_not_sarvams(settings: Settings) -> None:
    """D4: a detection call draws on `google_vision_per_minute`."""
    route_annotate(annotate_answer(KANA_SIGN))
    budgets = reading_budgets(settings)

    await detect_frame(upload(), load_language_config(settings), settings, budgets)

    assert budgets["google_vision_per_minute"].granted_in_window() == 1
    assert budgets["recognition_per_minute"].granted_in_window() == 0


async def test_a_provider_failure_writes_no_detection_line(
    settings: Settings, capsys: pytest.CaptureFixture[str]
) -> None:
    route_annotate({"error": "down"}, status=503)

    with pytest.raises(ApiError) as raised:
        await detect(settings)

    assert raised.value.code == "provider_error"
    assert detection_lines(capsys.readouterr().out) == []
