"""Which client reads a source language, as configuration says right now.

`app.translation` is the matching module on the translation side: it answers
"what does this text say in English", and this one answers "who reads this
language". Both resolve the provider entry from configuration on every call
(design decision D6), so an operator who maps a language to another entry is
read by the next request, with no restart — and every `recognition.call` line
is logged against the entry's name, which is what an operator compares with
the file they edited.

The entry comes with the client: the recognition timeout and the poll interval
are optional fields of the provider entry, so the design's 12 seconds and 1
second are configuration too.

Which class reads is the entry's *kind*, looked up in the kind registry
(`app.providers`), and so is the per-minute allowance its calls draw on: a
Sarvam reader draws on `recognition_per_minute`, Google Vision on
`google_vision_per_minute` (design decision D4). Nothing here names a provider.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .config import ConfigError
from .errors import ApiError
from .languages import Provider, load_language_config_or_refuse, require_configured_source
from .providers import ProviderRole, client_class, provider_kind
from .providers.recognition_result import Recognition
from .settings import Settings


class RecognitionClient(Protocol):
    """What every reading client offers: one call that reads a cropped frame."""

    provider_name: str

    async def recognize(
        self,
        image: bytes,
        *,
        language: str | None,
        filename: str = ...,
        content_type: str = ...,
    ) -> Recognition: ...


@dataclass(frozen=True)
class Reader:
    """A reading client, and the budget field of the allowance its calls draw on."""

    client: RecognitionClient
    allowance: str


def recognition_client_for(source_language: str, settings: Settings) -> Reader:
    """The reader configuration says reads `source_language` right now.

    Raises `ApiError` with `unsupported_language` (400) when the language is
    not configured — the frame endpoint checks the pair before this, so that
    means configuration changed in between — and with `invalid_configuration`
    (500) when the file cannot be read.
    """
    config = load_language_config_or_refuse(settings)
    require_configured_source(config, source_language)
    try:
        provider = config.recognition_provider_for(source_language)
    except ConfigError as exc:  # pragma: no cover - parsing rejects this configuration
        raise ApiError(500, "invalid_configuration", str(exc)) from exc
    return recognition_client_for_entry(provider, settings)


def recognition_client_for_entry(provider: Provider, settings: Settings) -> Reader:
    """The reader for one provider entry, built from its kind's registry row.

    The detection reader (the `detection` object of the languages file) is an
    entry rather than a language, which is why this half stands on its own.
    """
    kind = provider_kind(provider.kind)
    if kind is None or kind.role is not ProviderRole.READING or kind.allowance is None:
        # pragma: no cover - parsing rejects this configuration
        raise ApiError(
            500,
            "invalid_configuration",
            f"Provider {provider.name} of kind {provider.kind} cannot read a frame.",
        )
    client = client_class(kind).from_provider_entry(provider.name, provider.entry, settings)
    return Reader(client=client, allowance=kind.allowance)
