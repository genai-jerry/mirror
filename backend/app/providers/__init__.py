"""Outgoing providers. One module per provider the backend calls.

This package's `__init__` also holds the **kind registry**: the one table that
lists every provider kind the backend knows. A languages file naming a kind
that is not in it is refused (`app.languages`), so an operator's typo is told
to them when they send the file, not found out on the next frame.

A row says what the kind does (`role`), which per-minute allowance in the
budget file its calls draw on (`allowance`, reading kinds only), and whether
it can read a frame without being told the language (`reads_without_language`,
what the detection reader needs). The client class that serves each kind joins
the table when recognition and translation build their clients from it.

The table imports nothing from the provider modules, so any module may read it
without an import cycle.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import Enum
from types import MappingProxyType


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


def _registry(*kinds: ProviderKind) -> Mapping[str, ProviderKind]:
    return MappingProxyType({kind.name: kind for kind in kinds})


#: Every provider kind this backend knows, by name.
PROVIDER_KINDS: Mapping[str, ProviderKind] = _registry(
    ProviderKind(
        name="sarvam_parse",
        role=ProviderRole.READING,
        allowance="recognition_per_minute",
        reads_without_language=False,
    ),
    ProviderKind(name="sarvam_translate", role=ProviderRole.TRANSLATION),
)


def provider_kind(name: str) -> ProviderKind | None:
    """The registry row for `name`, or `None` when this backend does not know it."""
    return PROVIDER_KINDS.get(name)
