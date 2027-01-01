"""Which source language a frame is written in, when the app does not say.

Design decision D2: the detection reader (the languages file's `detection`
object — Google Cloud Vision as shipped) reads the frame without being told a
language, and the backend names the language from the characters it read. The
letters are counted by script; the detectable language whose scripts cover the
most of them wins, if it covers at least 60%. A detectable language the script
table below does not know is placed by the reader's own language guess instead,
when that guess matches the language part of its code (`ko-KR` → `ko`), so a
new language can be switched on by configuration alone.

Only the source languages the configuration marks `detectable` are ever
considered (design D6): the detector never answers with a language detection is
switched off for. With none detectable it refuses before any provider is
called.

Two halves:

- `detect_source(recognition, config)` is the rule, a pure function with no
  calls, so every case of it is tested without a provider.
- `detect_frame(upload, config, settings, budgets)` is the work: it takes a slot
  in the detection reader's allowance (D4), reads the frame, and applies the
  rule. It writes exactly one of `detection.detected`, `detection.failed` and
  `detection.no_text` — none of which carries the image, the text read or a key.

A frame the detector cannot place is answered with 422 `language_not_detected`
(design D5), raised through `language_not_detected(reason)`. Nothing calls
`detect_frame` yet; the frame translation endpoint does in the next task.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum

from .budget import RateBudget
from .errors import ApiError
from .languages import LanguageConfig, Provider, SourceLanguage
from .logging_setup import log_event
from .providers.recognition_result import Recognition
from .recognition import recognition_client_for_entry
from .settings import Settings
from .uploads import FrameUpload

#: The least share of a frame's letters a language's scripts must cover (D2).
MIN_SHARE = 0.6

HIRAGANA = "Hiragana"
KATAKANA = "Katakana"
HAN = "Han"
MALAYALAM = "Malayalam"
HANGUL = "Hangul"
LATIN = "Latin"
OTHER = "Other"

#: Unicode ranges of the scripts the detector names, inclusive. Hangul and
#: Latin belong to no shipped language: they are here so a failure line can say
#: what it saw (`scripts: ["Hangul"]`).
SCRIPT_RANGES: tuple[tuple[str, int, int], ...] = (
    (HIRAGANA, 0x3040, 0x309F),
    (KATAKANA, 0x30A0, 0x30FF),
    (KATAKANA, 0x31F0, 0x31FF),
    (HAN, 0x4E00, 0x9FFF),
    (HAN, 0x3400, 0x4DBF),
    (MALAYALAM, 0x0D00, 0x0D7F),
    (HANGUL, 0xAC00, 0xD7AF),
    (HANGUL, 0x1100, 0x11FF),
    (LATIN, 0x0041, 0x005A),
    (LATIN, 0x0061, 0x007A),
    (LATIN, 0x00C0, 0x024F),
)

#: The scripts each language is written in, by the language part of its code.
#: A detectable language missing from here is placed by the reader's own guess.
LANGUAGE_SCRIPTS: Mapping[str, frozenset[str]] = {
    "ja": frozenset({HIRAGANA, KATAKANA, HAN}),
    "ml": frozenset({MALAYALAM}),
}


class FailureReason(Enum):
    """Why a frame could not be placed — the `reason` of a `detection.failed` line."""

    NO_DETECTABLE_LANGUAGE = "no_detectable_language"
    NO_MATCH = "no_match"


#: The operator's sentence for each reason, in the 422's message.
_MESSAGES: Mapping[FailureReason, str] = {
    FailureReason.NO_DETECTABLE_LANGUAGE: "No source language is marked detectable.",
    FailureReason.NO_MATCH: "The text matches none of the detectable languages.",
}


@dataclass(frozen=True)
class Detection:
    """What the rule decided about one reading: a language, or why not.

    Exactly one of `language` and `reason` is set. `letters` is how many letters
    were counted; `share` the part of them the winning language covers (0 on a
    failure, and `None` when the reader's own guess placed it, because no script
    count was the reason); `scripts` every script the letters were written in, sorted.
    """

    language: SourceLanguage | None
    reason: FailureReason | None
    letters: int
    share: float | None
    scripts: tuple[str, ...]


@dataclass(frozen=True)
class DetectedFrame:
    """What `detect_frame` found: the reading, and the language it was placed in.

    `source` is `None` for a frame with no text in it, which is not a failure:
    the endpoint answers it with the blank answer. `reader` is the entry that
    read the frame, so the endpoint can tell whether the detected language's
    own reader is the same entry and the reading can be used as it is (D3).
    """

    source: SourceLanguage | None
    recognition: Recognition
    reader: Provider


def script_of(character: str) -> str:
    """The script the detector files `character` under."""
    point = ord(character)
    for name, first, last in SCRIPT_RANGES:
        if first <= point <= last:
            return name
    return OTHER


def language_part(code: str) -> str:
    """The language subtag of a BCP-47 code, folded: `ja-JP` → `ja`."""
    return code.strip().split("-", 1)[0].casefold()


def detect_source(recognition: Recognition, config: LanguageConfig) -> Detection:
    """Place a reading in one of the configuration's detectable languages (D2).

    Letters are `str.isalpha()` characters, so digits, punctuation and spaces do
    not count: a Japanese sign with "JR" on it is still Japanese. The language
    whose scripts cover the most letters wins when it covers at least 60%; a
    tie goes to the one the file lists first. When no language in the script
    table qualifies, a detectable language the table does not know is chosen if
    the reader's own guess names its language part.
    """
    per_script = Counter(script_of(ch) for ch in recognition.text if ch.isalpha())
    letters = sum(per_script.values())
    scripts = tuple(sorted(per_script))
    candidates = config.detectable_sources()
    if not candidates:
        return Detection(None, FailureReason.NO_DETECTABLE_LANGUAGE, letters, 0.0, scripts)

    best: SourceLanguage | None = None
    best_covered = 0
    for source in candidates:
        table = LANGUAGE_SCRIPTS.get(language_part(source.code))
        if table is None:
            continue
        covered = sum(count for script, count in per_script.items() if script in table)
        if covered > best_covered:
            best, best_covered = source, covered
    if best is not None and letters and best_covered / letters >= MIN_SHARE:
        return Detection(best, None, letters, round(best_covered / letters, 3), scripts)

    if recognition.locale:
        guessed = language_part(recognition.locale)
        for source in candidates:
            part = language_part(source.code)
            if part not in LANGUAGE_SCRIPTS and part == guessed:
                return Detection(source, None, letters, None, scripts)

    return Detection(None, FailureReason.NO_MATCH, letters, 0.0, scripts)


def language_not_detected(reason: FailureReason) -> ApiError:
    """The 422 of design D5, with the operator's sentence for `reason`."""
    return ApiError(
        422,
        "language_not_detected",
        _MESSAGES[reason],
        log_fields={"reason": reason.value},
    )


async def detect_frame(
    upload: FrameUpload,
    config: LanguageConfig,
    settings: Settings,
    budgets: Mapping[str, RateBudget],
) -> DetectedFrame:
    """Read one frame with the detection reader and place it in a language.

    Returns the frame's reading and the detected language, or — for a frame
    with no text in it — the reading with no language. Raises `ApiError` 422
    `language_not_detected` when no language is detectable (before any call,
    and before any allowance is spent) or when the text matches none of them.
    A provider failure or a spent allowance raises as the reader and the budget
    do, and writes no `detection.*` line: nothing was detected either way.
    """
    reader_entry = config.detection_provider
    if reader_entry is None or not config.detectable_sources():
        # A file with no detection reader has no detectable source either: the
        # parser refuses that pair. Either way nothing can be named.
        log_event(
            "detection.failed",
            reason=FailureReason.NO_DETECTABLE_LANGUAGE.value,
            scripts=[],
        )
        raise language_not_detected(FailureReason.NO_DETECTABLE_LANGUAGE)

    reader = recognition_client_for_entry(reader_entry, settings)
    budget = budgets.get(reader.allowance)
    if budget is None:  # pragma: no cover - every registry allowance has a budget
        raise ApiError(
            500,
            "invalid_configuration",
            f"The backend holds no allowance named {reader.allowance}.",
        )
    await budget.acquire()
    recognition = await reader.client.recognize(
        upload.image,
        language=None,
        filename=upload.filename,
        content_type=upload.media_type,
    )
    if not recognition.text.strip():
        log_event("detection.no_text", provider=reader_entry.name)
        return DetectedFrame(source=None, recognition=recognition, reader=reader_entry)

    detection = detect_source(recognition, config)
    if detection.language is None:
        reason = detection.reason or FailureReason.NO_MATCH
        log_event(
            "detection.failed",
            level=logging.INFO,
            reason=reason.value,
            provider=reader_entry.name,
            scripts=list(detection.scripts),
        )
        raise language_not_detected(reason)

    log_event(
        "detection.detected",
        language=detection.language.code,
        provider=reader_entry.name,
        letters=detection.letters,
        share=detection.share,
    )
    return DetectedFrame(source=detection.language, recognition=recognition, reader=reader_entry)
