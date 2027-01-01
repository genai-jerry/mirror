"""Google Cloud Vision recognition: what the text in a cropped frame says, and where.

One synchronous call (the design's "Contract with Google Cloud"):

    POST https://vision.googleapis.com/v1/images:annotate
    {"requests": [{"image": {"content": "<base64 crop>"},
                   "features": [{"type": "TEXT_DETECTION"}],
                   "imageContext": {"languageHints": ["ja"]}}]}

`languageHints` carries the language part of the source code when the source
is known, and is left out when it is not — that is how the detector (design
D2) has Vision read a frame in any script. The answer's `responses[0]` holds:

- `textAnnotations[0].description`, the whole text, and `.locale`, Vision's
  own guess at the language;
- `fullTextAnnotation.pages[].blocks[]`, each with its `boundingBox.vertices`
  in pixels of the uploaded image. Vision leaves a coordinate out when it is
  zero, so a missing `x` or `y` is read as 0.

An empty `responses[0]` is a frame with no text: the blank wall of the
contract, not a failure. A `responses[0].error` is a `provider_error`.

The API key comes from `app.settings` — from GOOGLE_CLOUD_API_KEY in the
environment — and travels only in the `X-Goog-Api-Key` header, never in the
URL, so it cannot turn up in a logged address. It is in no log line, no error
message and no response body.
"""

from __future__ import annotations

import base64
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import httpx

from ..errors import ApiError
from ..logging_setup import log_event
from ..settings import Settings
from .recognition_result import Recognition, TextBlock, region_hint

PROVIDER_KIND = "google_vision"
ANNOTATE_URL = "https://vision.googleapis.com/v1/images:annotate"
API_KEY_HEADER = "X-Goog-Api-Key"
FEATURE = "TEXT_DETECTION"

#: How long one annotate call may take. The entry's `timeout_seconds`
#: overrides it.
DEFAULT_TIMEOUT_SECONDS = 8.0

# What a provider body may contribute to a log line, so a page of HTML cannot
# turn one event into a screenful.
_BODY_SNIPPET = 300

# How Vision marks the break after a symbol, and what it stands for in text.
_SPACE_BREAKS = frozenset({"SPACE", "SURE_SPACE"})
_LINE_BREAKS = frozenset({"EOL_SURE_SPACE", "LINE_BREAK"})


class GoogleVisionClient:
    """Recognition through Google Cloud Vision's text detection.

    One client per provider entry in the languages configuration; the entry's
    name is what every `recognition.call` line is logged against, because that
    name is what a reader of the log compares with the configuration.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        provider_name: str = "google-vision",
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        url: str = ANNOTATE_URL,
        client_factory: Callable[[], httpx.AsyncClient] | None = None,
    ) -> None:
        self.settings = settings
        self.provider_name = provider_name
        self.timeout_seconds = timeout_seconds
        self.url = url
        self._client_factory = client_factory or httpx.AsyncClient

    @classmethod
    def from_provider_entry(
        cls,
        name: str,
        entry: Mapping[str, Any],
        settings: Settings,
        **overrides: Any,
    ) -> GoogleVisionClient:
        """Build the client the configuration's provider entry `name` describes.

        The entry's `kind` has to be `google_vision`. `timeout_seconds` is
        optional in the entry, which makes the design's 8 seconds configurable
        without a restart; a mistyped value is refused here, naming the key.
        """
        kind = entry.get("kind")
        if kind != PROVIDER_KIND:
            raise ApiError(
                502,
                "provider_error",
                f"Recognition provider {name} is configured as {kind!r}, "
                f"but this client only speaks {PROVIDER_KIND!r}.",
                log_fields={"provider": name, "provider_kind": kind},
            )
        from_entry: dict[str, Any] = {}
        if "timeout_seconds" in entry:
            from_entry["timeout_seconds"] = _seconds(
                name, "timeout_seconds", entry["timeout_seconds"]
            )
        return cls(settings, provider_name=name, **{**from_entry, **overrides})

    async def recognize(
        self,
        image: bytes,
        *,
        language: str | None,
        filename: str = "frame.jpg",
        content_type: str = "image/jpeg",
    ) -> Recognition:
        """Recognize the text in one cropped frame.

        `language` is the configured source code (`ja-JP`), or None when the
        language is not known and Vision is to read whatever script it sees.
        `filename` and `content_type` are accepted so this client is called the
        way the Sarvam one is; Vision reads the format from the bytes.

        Raises `ApiError` with `recognition_timeout` (504) when Vision does not
        answer inside the deadline, and with `provider_error` (502) when the key
        is missing, Vision fails or is unreachable, or it answers something this
        client cannot read. An image with no text in it is not a failure.
        """
        del filename, content_type
        api_key = self.settings.google_api_key
        if not api_key:
            raise self._provider_error(
                "The recognition provider is not configured: GOOGLE_CLOUD_API_KEY is "
                "not set in the backend's environment.",
                reason="missing_api_key",
            )

        request: dict[str, Any] = {
            "image": {"content": base64.b64encode(image).decode("ascii")},
            "features": [{"type": FEATURE}],
        }
        if language:
            request["imageContext"] = {"languageHints": [language_part(language)]}

        log_event(
            "recognition.call",
            provider=self.provider_name,
            purpose="reading" if language else "detection",
        )
        response = await self._post({"requests": [request]}, headers={API_KEY_HEADER: api_key})
        return self._read(self._first_response(response), image)

    async def _post(self, payload: dict[str, Any], *, headers: dict[str, str]) -> httpx.Response:
        try:
            async with self._client_factory() as client:
                response = await client.post(
                    self.url, json=payload, headers=headers, timeout=self.timeout_seconds
                )
        except httpx.TimeoutException as exc:
            raise ApiError(
                504,
                "recognition_timeout",
                "The recognition provider did not finish reading this image in time.",
                log_fields={
                    "provider": self.provider_name,
                    "timeout_seconds": self.timeout_seconds,
                },
            ) from exc
        except httpx.HTTPError as exc:
            raise self._provider_error(
                "The recognition provider could not be reached.",
                reason=type(exc).__name__,
            ) from exc
        if response.status_code >= 400:
            raise self._provider_error(
                f"The recognition provider answered with HTTP {response.status_code}.",
                reason="http_error",
                provider_status=response.status_code,
                provider_body=response.text[:_BODY_SNIPPET],
            )
        return response

    def _first_response(self, response: httpx.Response) -> Mapping[str, Any]:
        try:
            body = response.json()
        except ValueError as exc:
            raise self._unreadable() from exc
        if not isinstance(body, Mapping):
            raise self._unreadable()
        responses = body.get("responses")
        if not isinstance(responses, Sequence) or isinstance(responses, str) or not responses:
            raise self._unreadable()
        first = responses[0]
        if not isinstance(first, Mapping):
            raise self._unreadable()
        error = first.get("error")
        if error:
            message = error.get("message") if isinstance(error, Mapping) else None
            code = error.get("code") if isinstance(error, Mapping) else None
            raise self._provider_error(
                "The recognition provider could not read this image.",
                reason="annotate_error",
                provider_status=code,
                provider_body=str(message)[:_BODY_SNIPPET] if message else None,
            )
        return first

    def _read(self, first: Mapping[str, Any], image: bytes) -> Recognition:
        annotations = first.get("textAnnotations")
        whole: Mapping[str, Any] = {}
        if (
            isinstance(annotations, Sequence)
            and annotations
            and isinstance(annotations[0], Mapping)
        ):
            whole = annotations[0]
        blocks = read_blocks(first.get("fullTextAnnotation"))
        description = whole.get("description")
        text = description.strip() if isinstance(description, str) else ""
        if not text:
            text = "\n".join(block.text for block in blocks)
        if not text:
            return Recognition(text="", region_hint=None, blocks=())
        if not blocks:
            box = _box(whole.get("boundingPoly"))
            blocks = (TextBlock(text=text, box=box),)
        locale = whole.get("locale")
        return Recognition(
            text=text,
            region_hint=region_hint(blocks, image),
            blocks=blocks,
            locale=locale.strip() if isinstance(locale, str) and locale.strip() else None,
        )

    def _unreadable(self) -> ApiError:
        return self._provider_error(
            "The recognition provider answered with something this backend cannot read.",
            reason="unreadable_body",
        )

    def _provider_error(self, message: str, **log_fields: Any) -> ApiError:
        return ApiError(
            502,
            "provider_error",
            message,
            log_fields={
                "provider": self.provider_name,
                **{key: value for key, value in log_fields.items() if value is not None},
            },
        )


def language_part(code: str) -> str:
    """The language part of a BCP-47 code, as Google names languages (`ja-JP` → `ja`)."""
    return code.split("-", 1)[0].strip().lower()


def read_blocks(full_text: Any) -> tuple[TextBlock, ...]:
    """The blocks of Vision's `fullTextAnnotation`, each with its text and its box."""
    if not isinstance(full_text, Mapping):
        return ()
    blocks: list[TextBlock] = []
    for page in _items(full_text.get("pages")):
        for block in _items(page.get("blocks")):
            text = _block_text(block)
            if text:
                blocks.append(TextBlock(text=text, box=_box(block.get("boundingBox"))))
    return tuple(blocks)


def _block_text(block: Mapping[str, Any]) -> str:
    """A block's text, rebuilt from its symbols and the breaks Vision detected."""
    parts: list[str] = []
    for paragraph in _items(block.get("paragraphs")):
        for word in _items(paragraph.get("words")):
            for symbol in _items(word.get("symbols")):
                text = symbol.get("text")
                if isinstance(text, str):
                    parts.append(text)
                parts.append(_break_after(symbol))
        if parts and not parts[-1].endswith("\n"):
            parts.append("\n")
    return "".join(parts).strip()


def _break_after(symbol: Mapping[str, Any]) -> str:
    prop = symbol.get("property")
    if not isinstance(prop, Mapping):
        return ""
    detected = prop.get("detectedBreak")
    kind = detected.get("type") if isinstance(detected, Mapping) else None
    if kind in _SPACE_BREAKS:
        return " "
    if kind in _LINE_BREAKS:
        return "\n"
    return ""


def _box(poly: Any) -> tuple[float, float, float, float] | None:
    """The box around a `boundingBox`/`boundingPoly`'s vertices, in pixels."""
    if not isinstance(poly, Mapping):
        return None
    xs: list[float] = []
    ys: list[float] = []
    for vertex in _items(poly.get("vertices")):
        xs.append(_coordinate(vertex.get("x")))
        ys.append(_coordinate(vertex.get("y")))
    if len(xs) < 2:
        return None
    return min(xs), min(ys), max(xs), max(ys)


def _coordinate(value: Any) -> float:
    """A vertex coordinate; Vision leaves out the ones that are zero."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return 0.0
    return float(value)


def _items(value: Any) -> list[Mapping[str, Any]]:
    if not isinstance(value, Sequence) or isinstance(value, str | bytes):
        return []
    return [item for item in value if isinstance(item, Mapping)]


def _seconds(provider: str, key: str, value: Any) -> float:
    """A number of seconds an operator wrote in configuration, or a refusal."""
    if isinstance(value, bool) or not isinstance(value, int | float) or value <= 0:
        raise ApiError(
            502,
            "provider_error",
            f"Recognition provider {provider} has {key} set to {value!r}, "
            "which is not a number of seconds above zero.",
            log_fields={"provider": provider, "setting": key},
        )
    return float(value)
