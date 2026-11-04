"""Shared, fail-closed Unicode coverage policy, independent of Rust dispatch.

Coverage establishes glyph availability, not linguistic correctness. Collections
use face zero, matching Pillow's explicit index=0 in FontManager.
"""

from __future__ import annotations

import unicodedata
from functools import lru_cache

from fontTools.ttLib import TTFont

# Shaping/bidi controls remain in logical text sent to RAQM and in OCR labels.
# They need no standalone cmap glyph. Other format/control characters fail closed.
_SHAPING_CONTROLS = frozenset(
    [
        0x00AD,
        0x061C,
        0x200B,
        0x200C,
        0x200D,
        0x200E,
        0x200F,
        0x2060,
        0xFEFF,
        *range(0x202A, 0x202F),
        *range(0x2066, 0x206A),
    ]
)


def needs_glyph(char: str) -> bool:
    cp = ord(char)
    # Zl/Zp are Unicode whitespace, but they are line boundaries, not ignorable spaces.
    if unicodedata.category(char) in {"Zl", "Zp"}:
        return True
    return not (
        char.isspace()
        or cp in _SHAPING_CONTROLS
        or 0xFE00 <= cp <= 0xFE0F
        or 0xE0100 <= cp <= 0xE01EF
    )


def line_separator_error(text: str) -> str | None:
    """Reject Unicode line/paragraph separators (categories Zl and Zp).

    ``str.strip()`` treats them as whitespace. A trailing separator would
    otherwise disappear before glyph coverage, and an internal one would be
    copied into labels that ``str.splitlines()`` later splits.
    """
    for char in text:
        if unicodedata.category(char) in {"Zl", "Zp"}:
            return f"unsupported line separator U+{ord(char):04X}"
    return None


def invalid_control(text: str) -> str | None:
    separator = line_separator_error(text)
    if separator:
        return separator
    for char in text:
        if unicodedata.category(char) in {"Cc", "Cf", "Cs"} and ord(char) not in _SHAPING_CONTROLS:
            return f"unsupported control U+{ord(char):04X}"
    return None


@lru_cache(maxsize=256)
def font_codepoints(path: str, face_index: int = 0) -> frozenset[int]:
    with TTFont(path, fontNumber=face_index, lazy=True) as font:
        cmap = font.getBestCmap()
        if cmap is None:
            raise ValueError(f"Font has no Unicode cmap: {path} (face {face_index})")
        return frozenset(cp for cp, glyph in cmap.items() if glyph != ".notdef")


def coverage_error(path: str, text: str, face_index: int = 0) -> str | None:
    reason = invalid_control(text)
    if reason:
        return reason
    try:
        points = font_codepoints(path, face_index)
    except Exception as exc:
        return f"cannot inspect font cmap: {exc}"
    missing = sorted({ord(c) for c in text if needs_glyph(c) and ord(c) not in points})
    if missing:
        return "missing glyphs " + ", ".join(f"U+{cp:04X}" for cp in missing[:8])
    if not any(needs_glyph(c) for c in text):
        return "line has no visible glyphs"
    return None
