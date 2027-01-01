"""Google Cloud Translation: what the recognized text says in the target language.

One synchronous call (the design's "Contract with Google Cloud"):

    POST https://translation.googleapis.com/language/translate/v2
    {"q": ..., "source": "ja", "target": "en", "format": "text"}

The answer carries `data.translations[0].translatedText`. Google names
languages by their language part only, so the configured BCP-47 codes are cut
down to it (`ja-JP` → `ja`, `en-IN` → `en`). Input is cut at 5,000 characters
with one warning line, as the Sarvam client does at its own cap.

The API key comes from `app.settings` — from GOOGLE_CLOUD_API_KEY in the
environment — and travels only in the `X-Goog-Api-Key` header, never in the
URL. It is in no log line, no error message and no response body.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Mapping, Sequence
from typing import Any

import httpx

from ..errors import ApiError
from ..languages import Provider
from ..logging_setup import log_event
from ..settings import Settings
from .google_vision import API_KEY_HEADER, language_part

PROVIDER_KIND = "google_translate"
TRANSLATE_URL = "https://translation.googleapis.com/language/translate/v2"

#: How long one translate call may take.
DEFAULT_TIMEOUT_SECONDS = 10.0

#: The most text one call sends. Google accepts more, but a sign is a few dozen
#: characters, and anything near this is a page the camera should not have
#: been pointed at.
INPUT_LIMIT = 5000

_BODY_SNIPPET = 300

__all__ = [
    "API_KEY_HEADER",
    "DEFAULT_TIMEOUT_SECONDS",
    "INPUT_LIMIT",
    "GoogleTranslateClient",
    "TRANSLATE_URL",
]


class GoogleTranslateClient:
    """Translation through Google Cloud Translation (the v2 endpoint).

    One client per provider entry in the languages configuration; the entry's
    name is what every `translation.call` line is logged against.
    """

    def __init__(
        self,
        settings: Settings,
        *,
        provider_name: str = "google-translate",
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        url: str = TRANSLATE_URL,
        client_factory: Callable[[], httpx.AsyncClient] | None = None,
    ) -> None:
        self.settings = settings
        self.provider_name = provider_name
        self.timeout_seconds = timeout_seconds
        self.url = url
        self._client_factory = client_factory or httpx.AsyncClient

    @classmethod
    def from_provider(
        cls,
        provider: Provider,
        settings: Settings,
        **overrides: Any,
    ) -> GoogleTranslateClient:
        """Build the client the configuration's provider entry describes.

        The entry's `kind` has to be `google_translate`; anything else is an
        operator's configuration mistake, so it is named plainly.
        """
        if provider.kind != PROVIDER_KIND:
            raise ApiError(
                502,
                "provider_error",
                f"Translation provider {provider.name} is configured as "
                f"{provider.kind!r}, but this client only speaks {PROVIDER_KIND!r}.",
                log_fields={"provider": provider.name, "provider_kind": provider.kind},
            )
        return cls(settings, provider_name=provider.name, **overrides)

    @property
    def input_limit(self) -> int:
        """How many characters one call sends."""
        return INPUT_LIMIT

    async def translate(self, text: str, *, source_language: str, target_language: str) -> str:
        """Translate `text`, or raise `ApiError` with `provider_error` (502).

        Everything Google can do wrong — unreachable, slow, a failure status, a
        body this client cannot read — is one answer to the app, as for Sarvam.
        Text with nothing in it is not sent anywhere: the answer is empty too.
        """
        prepared = text.strip()
        if not prepared:
            return ""
        prepared = self._within_limit(prepared)

        api_key = self.settings.google_api_key
        if not api_key:
            raise self._provider_error(
                "The translation provider is not configured: GOOGLE_CLOUD_API_KEY is "
                "not set in the backend's environment.",
                reason="missing_api_key",
            )

        payload = {
            "q": prepared,
            "source": language_part(source_language),
            "target": language_part(target_language),
            "format": "text",
        }
        log_event("translation.call", provider=self.provider_name, characters=len(prepared))
        body = self._json_body(await self._post(payload, headers={API_KEY_HEADER: api_key}))
        translated = _translated_text(body)
        if translated is None:
            raise self._provider_error(
                "The translation provider answered without a translation.",
                reason="no_translated_text",
            )
        return translated

    def _within_limit(self, text: str) -> str:
        if len(text) <= INPUT_LIMIT:
            return text
        log_event(
            "translation.truncated",
            level=logging.WARNING,
            provider=self.provider_name,
            characters=len(text),
            limit=INPUT_LIMIT,
        )
        return text[:INPUT_LIMIT]

    async def _post(self, payload: dict[str, Any], *, headers: dict[str, str]) -> httpx.Response:
        try:
            async with self._client_factory() as client:
                response = await client.post(
                    self.url, json=payload, headers=headers, timeout=self.timeout_seconds
                )
        except httpx.TimeoutException as exc:
            raise self._provider_error(
                "The translation provider did not answer in time.",
                reason="timeout",
                timeout_seconds=self.timeout_seconds,
            ) from exc
        except httpx.HTTPError as exc:
            raise self._provider_error(
                "The translation provider could not be reached.",
                reason=type(exc).__name__,
            ) from exc
        if response.status_code >= 400:
            raise self._provider_error(
                f"The translation provider answered with HTTP {response.status_code}.",
                reason="http_error",
                provider_status=response.status_code,
                provider_body=response.text[:_BODY_SNIPPET],
            )
        return response

    def _json_body(self, response: httpx.Response) -> Mapping[str, Any]:
        try:
            body = response.json()
        except ValueError as exc:
            raise self._provider_error(
                "The translation provider answered with something that is not JSON.",
                reason="unreadable_body",
            ) from exc
        if not isinstance(body, Mapping):
            raise self._provider_error(
                "The translation provider answered with something that is not JSON.",
                reason="unreadable_body",
            )
        return body

    def _provider_error(self, message: str, **log_fields: Any) -> ApiError:
        return ApiError(
            502,
            "provider_error",
            message,
            log_fields={"provider": self.provider_name, **log_fields},
        )


def _translated_text(body: Mapping[str, Any]) -> str | None:
    data = body.get("data")
    if not isinstance(data, Mapping):
        return None
    translations = data.get("translations")
    if not isinstance(translations, Sequence) or isinstance(translations, str) or not translations:
        return None
    first = translations[0]
    if not isinstance(first, Mapping):
        return None
    translated = first.get("translatedText")
    return translated if isinstance(translated, str) else None
