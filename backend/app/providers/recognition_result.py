"""What a reader knows about one frame, whichever provider read it.

Sarvam's parse jobs and Google Cloud Vision both answer with the same thing:
the text, the blocks it sits in, and one region hint for the overlay. This
module is that shared shape, so the frame endpoint and the detector never need
to know which provider read a frame.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from ..images import image_dimensions


@dataclass(frozen=True)
class Region:
    """A rectangle in the uploaded image, as fractions of its width and height."""

    x: float
    y: float
    width: float
    height: float

    def as_dict(self) -> dict[str, float]:
        """The `region_hint` object of the API contract."""
        return {"x": self.x, "y": self.y, "width": self.width, "height": self.height}


@dataclass(frozen=True)
class TextBlock:
    """One recognized block: what it says, and the box it sits in."""

    text: str
    box: tuple[float, float, float, float] | None


@dataclass(frozen=True)
class Recognition:
    """Everything recognition knows about one frame.

    `job_id` is Sarvam's parse job; a provider that answers in one call (Google
    Cloud Vision) has none. `locale` is the provider's own guess at the
    language, when it makes one — Vision does, and the detector falls back on it
    for a detectable language the script table does not know.
    """

    text: str
    region_hint: Region | None
    blocks: tuple[TextBlock, ...]
    job_id: str | None = None
    locale: str | None = None


def region_hint(blocks: Sequence[TextBlock], image: bytes) -> Region | None:
    """The union of the blocks' boxes, as fractions of the uploaded image.

    A provider may not say whether its coordinates are pixels or fractions, so
    the numbers decide, and they decide before the image is measured: a box
    whose every coordinate already sits inside 0-1 is taken as fractions and
    used as it is. Read as pixels the same box could only describe text inside
    the image's top-left single pixel, which is never what a reader is looking
    at, so there is nothing to lose by reading it the other way — and dividing
    it by the pixel size would put the overlay in that corner, tiny.

    None when nothing was recognized, when no block carried a box, or when the
    boxes are pixels of an image this backend cannot measure — the contract
    would rather say nothing than anchor the overlay wrongly.
    """
    boxes = [block.box for block in blocks if block.box is not None]
    if not boxes:
        return None
    x0 = min(box[0] for box in boxes)
    y0 = min(box[1] for box in boxes)
    x1 = max(box[2] for box in boxes)
    y1 = max(box[3] for box in boxes)

    if min(x0, y0) >= 0.0 and max(x1, y1) <= 1.0:
        return _region(x0, y0, x1, y1)
    size = image_dimensions(image)
    if size is None:
        return None
    width, height = size
    return _region(x0 / width, y0 / height, x1 / width, y1 / height)


def _region(x0: float, y0: float, x1: float, y1: float) -> Region:
    left = _clamped(x0)
    top = _clamped(y0)
    return Region(
        x=round(left, 4),
        y=round(top, 4),
        width=round(_clamped(x1) - left, 4),
        height=round(_clamped(y1) - top, 4),
    )


def _clamped(value: float) -> float:
    return min(1.0, max(0.0, value))
