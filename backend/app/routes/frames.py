"""`POST /v1/frames/translate` — the one endpoint the app calls.

A cropped frame goes in; the text in it, that text's translation, where the
text sits and the source language used go out. Every piece of the work is
already built — reading the upload (`app.uploads`), what languages are offered
(`app.languages`), the reading allowances (`app.budget`), recognition
(`app.recognition`), detection (`app.detection`) and translation through the
cache (`app.translation`). This module is the order they run in, and nothing
else (the detect-the-source-language design, API contract):

1. the app token, where an operator has switched one on (overlay design D10);
2. the upload — a multipart form, under the size cap, a PNG or a JPEG — and one
   `frame.received` line;
3. the languages, against configuration: the target always, the source when
   one is sent. Refused here, before any provider is called at all (ST-9);
4. **with a source:** a slot in the allowance the source's reader draws on —
   Sarvam's or Google Vision's, as the kind registry says — then recognition.
   No detection, and no `detection.*` line;
5. **without a source:** the detector (`app.detection.detect_frame`) reads the
   frame with the detection reader and names the language, or answers 422
   `language_not_detected` with no translation call. When the detected
   language's own reader is a different entry (Malayalam → Sarvam), that entry
   reads the frame again in the detected language, after a slot in its own
   allowance (design D3); when it is the same entry, the detection reading is
   used as it is;
6. a frame with no text in it: an answer with nothing in it, and no
   translation call (ST-10). Without a source this is never the
   could-not-detect error;
7. translation, answered from the cache when this text has been seen lately
   (ST-5).

The answer names the source language used: the one sent, or the one detected.
A blank frame sent without a source names none (`null`).

The image is in the request's memory and is discarded with the response.
Nothing of the frame is stored: the only thing kept is the translation cache's
entry, which holds text and no image.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request

from ..auth import require_app_token, settings_of
from ..budget import budget_for
from ..detection import detect_frame
from ..languages import (
    load_language_config_or_refuse,
    require_configured_source,
    require_configured_target,
)
from ..logging_setup import log_event
from ..providers.recognition_result import Recognition, Region
from ..recognition import recognition_client_for
from ..translation import translator_of
from ..uploads import FrameUpload, read_frame_upload

router = APIRouter(prefix="/v1", tags=["frames"])


@router.post("/frames/translate", dependencies=[Depends(require_app_token)])
async def translate_frame(request: Request) -> dict[str, Any]:
    """Recognize the text in one cropped frame and answer with its translation."""
    settings = settings_of(request)
    upload = await read_frame_upload(request)
    log_event(
        "frame.received",
        source_language=upload.source_language,
        target_language=upload.target_language,
        image_bytes=len(upload.image),
    )
    config = load_language_config_or_refuse(settings)
    require_configured_target(config, upload.target_language)
    if upload.source_language is not None:
        require_configured_source(config, upload.source_language)
        source_language: str | None = upload.source_language
        recognized = await _read(request, upload, upload.source_language)
    else:
        detected = await detect_frame(upload, config, settings, request.app.state.budgets)
        if detected.source is None:
            # The detection reader read nothing: a blank wall, not a failure.
            return _answer("", "", None, cached=False, source_language=None)
        source_language = detected.source.code
        if detected.source.recognition_provider == detected.reader.name:
            recognized = detected.recognition
        else:
            recognized = await _read(request, upload, source_language)

    if not recognized.text.strip():
        # A blank wall. The app draws nothing for it, so there is nothing to
        # translate and no region to point at.
        return _answer("", "", None, cached=False, source_language=source_language)

    translation = await translator_of(request).translate(
        recognized.text,
        source_language=source_language,
        target_language=upload.target_language,
    )
    return _answer(
        recognized.text,
        translation.text,
        recognized.region_hint,
        cached=translation.cached,
        source_language=source_language,
    )


async def _read(request: Request, upload: FrameUpload, source_language: str) -> Recognition:
    """Read the frame with the reader configuration names for `source_language`.

    The reader is resolved before the slot is taken, because resolving it is
    reading configuration rather than calling anybody: a provider entry an
    operator has mistyped should not spend an allowance nothing used.
    """
    reader = recognition_client_for(source_language, settings_of(request))
    await budget_for(request, reader.allowance).acquire()
    return await reader.client.recognize(
        upload.image,
        language=source_language,
        filename=upload.filename,
        content_type=upload.media_type,
    )


def _answer(
    recognized_text: str,
    translated_text: str,
    region: Region | None,
    *,
    cached: bool,
    source_language: str | None,
) -> dict[str, Any]:
    """The 200 body of the API contract: the four fields of old, and the source used."""
    return {
        "recognized_text": recognized_text,
        "translated_text": translated_text,
        "region_hint": region.as_dict() if region is not None else None,
        "cached": cached,
        "source_language": source_language,
    }
