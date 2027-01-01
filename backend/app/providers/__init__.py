"""Outgoing providers. One module per provider the backend calls.

This package's `__init__` also holds the **kind registry**: the one table that
lists every provider kind the backend knows. A languages file naming a kind
that is not in it is refused (`app.languages`), so an operator's typo is told
to them when they send the file, not found out on the next frame.

A row says what the kind does (`role`), which per-minute allowance in the
budget file its calls draw on (`allowance`, reading kinds only), and whether
it can read a frame without being told the language (`reads_without_language`,
what the detection reader needs), and which client class serves it (`client`,
as `module:Class` inside this package). `app.recognition` and `app.translation`
build their clients from that column, so neither names a provider.

The table imports nothing from the provider modules — the client column is a
name, resolved by `client_class` on first use — so any module may read it
without an import cycle (the translation clients import `app.languages`, which
reads this table).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from importlib import import_module
from types import MappingProxyType
from typing import Any


class ProviderRole(Enum):
    """What a provider kind does with a cropped frame's text."""

    READING = "reading"
    TRANSLATION = "translation"


@dataclass(frozen=True)
class ProviderKind:
    """One row of the kind registry."""

    name: str
    role: ProviderRole
    #: The budget file's field for this kind's per-minute allowance; `None` for
    #: a kind whose calls draw on no recognition allowance.
    allowance: str | None = None
    reads_without_language: bool = False
    #: The class that serves this kind, as `module:Class` within this package.
    client: str = ""


def _registry(*kinds: ProviderKind) -> Mapping[str, ProviderKind]:
    return MappingProxyType({kind.name: kind for kind in kinds})


#: Every provider kind this backend knows, by name.
PROVIDER_KINDS: Mapping[str, ProviderKind] = _registry(
    ProviderKind(
        name="sarvam_parse",
        role=ProviderRole.READING,
        allowance="recognition_per_minute",
        reads_without_language=False,
        client="sarvam_parse:SarvamParseClient",
    ),
    ProviderKind(
        name="sarvam_translate",
        role=ProviderRole.TRANSLATION,
        client="sarvam_translate:SarvamTranslateClient",
    ),
    ProviderKind(
        name="google_vision",
        role=ProviderRole.READING,
        allowance="google_vision_per_minute",
        reads_without_language=True,
        client="google_vision:GoogleVisionClient",
    ),
    ProviderKind(
        name="google_translate",
        role=ProviderRole.TRANSLATION,
        client="google_translate:GoogleTranslateClient",
    ),
)


def provider_kind(name: str) -> ProviderKind | None:
    """The registry row for `name`, or `None` when this backend does not know it."""
    return PROVIDER_KINDS.get(name)


def client_class(kind: ProviderKind) -> Any:
    """The class that serves `kind`, imported the first time it is asked for."""
    module_name, _, class_name = kind.client.partition(":")
    module = import_module(f"{__name__}.{module_name}")
    return getattr(module, class_name)
