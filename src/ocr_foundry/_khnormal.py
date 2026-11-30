# Copyright (c) 2021-2024, SIL Global.
# Licensed under MIT license: https://opensource.org/licenses/MIT

"""Khmer syllable normalization adapted from SIL Global's khnormal.py."""

from __future__ import annotations

import re
from enum import IntEnum


class _Category(IntEnum):
    OTHER = 0
    BASE = 1
    ROBAT = 2
    COENG = 3
    SHIFTER = 4
    ZWNJ = 5
    VOWEL_PRE = 6
    VOWEL_BELOW = 7
    VOWEL_ABOVE = 8
    VOWEL_POST = 9
    MODIFIER = 10
    FINAL_MODIFIER = 11
    FINAL_COENG = 12


_CATEGORIES = (
    (_Category.BASE,) * 35  # 1780-17A2
    + (_Category.OTHER,) * 2  # 17A3-17A4
    + (_Category.BASE,) * 15  # 17A5-17B3
    + (_Category.OTHER,) * 2  # 17B4-17B5
    + (_Category.VOWEL_POST,)  # 17B6
    + (_Category.VOWEL_ABOVE,) * 4  # 17B7-17BA
    + (_Category.VOWEL_BELOW,) * 3  # 17BB-17BD
    + (_Category.VOWEL_PRE,) * 8  # 17BE-17C5
    + (_Category.MODIFIER,)  # 17C6
    + (_Category.FINAL_MODIFIER,) * 2  # 17C7-17C8
    + (_Category.SHIFTER,) * 2  # 17C9-17CA
    + (_Category.MODIFIER,)  # 17CB
    + (_Category.ROBAT,)  # 17CC
    + (_Category.MODIFIER,) * 5  # 17CD-17D1
    + (_Category.COENG,)  # 17D2
    + (_Category.MODIFIER,)  # 17D3
    + (_Category.OTHER,) * 9  # 17D4-17DC
    + (_Category.MODIFIER,)  # 17DD
)

_BASE = r"[\u1780-\u17A2\u17A5-\u17B3\u25CC]"
_NON_RO = r"[\u1780-\u1799\u179B-\u17A2\u17A5-\u17B3]"
_NON_BA = r"[\u1780-\u1793\u1795-\u17A2\u17A5-\u17B3]"
_SERIES_1 = (
    r"[\u1780-\u1783\u1785-\u1788\u178A-\u178D\u178F-\u1792\u1795-\u1797\u179E-\u17A0\u17A2]"
)
_SERIES_2 = r"[\u1784\u1780\u178E\u1793\u1794\u1798-\u179D\u17A1\u17A3-\u17B3]"
_ABOVE_OR_SAMYOK = r"(?:[\u17B7-\u17BA\u17BE\u17BF\u17DD]|\u17B6\u17C6|\u17D0)"
_COENG = rf"(?:(?:\u17D2{_NON_RO})?\u17D2{_BASE})"
_STRONG = rf"""
    {_SERIES_1}\u17CC?(?:\u17D2{_NON_BA}(?:\u17D2{_NON_BA})?)?
    | {_NON_BA}\u17CC?(?:\u17D2{_SERIES_1}(?:\u17D2{_NON_BA})?|\u17D2{_NON_BA}\u17D2{_SERIES_1})
"""
_WEAK = rf"""
    {_SERIES_2}\u17CC?(?:\u17D2{_SERIES_2}(?:\u17D2{_SERIES_2})?)?
    | \u1794\u17CC?(?:{_COENG}(?:{_COENG})?)?
    | {_BASE}\u17CC?(?:\u17D2{_NON_RO}\u17D2\u1794|\u17D2\u1794(?:\u17D2{_BASE}))
"""

_START = re.compile(r"[\u1780-\u17A2\u17A5-\u17B3]")
_MARK_FINAL_COENG = re.compile(r"([\u17B6-\u17C5]\u17D2)")
_EXTRA_COENG_MARKS = re.compile(r"(\u200D?\u17D2)[\u17D2\u200C\u200D]+")
_COMPOUND_VOWEL_II = re.compile(r"\u17C1([\u17BB-\u17BD]?)\u17B8")
_COMPOUND_VOWEL_AA = re.compile(r"\u17C1([\u17BB-\u17BD]?)\u17B6")
_STRONG_SHIFTER = re.compile(rf"((?:{_STRONG})[\u17C1-\u17C5]?)\u17BB(?={_ABOVE_OR_SAMYOK})", re.X)
_WEAK_SHIFTER = re.compile(rf"((?:{_WEAK})[\u17C1-\u17C5]?)\u17BB(?={_ABOVE_OR_SAMYOK})", re.X)
_COENG_RO_ORDER = re.compile(r"(\u17D2\u179A)(\u17D2[\u1780-\u17B3])")


def _category(char: str) -> _Category:
    code = ord(char)
    if 0x1780 <= code <= 0x17DD:
        return _CATEGORIES[code - 0x1780]
    if char == "\u200c":
        return _Category.ZWNJ
    if char == "\u200d":
        return _Category.FINAL_COENG
    return _Category.OTHER


def normalize_khmer(text: str, lang: str = "km", *, fold_coeng_da: bool = False) -> str:
    """Normalize Khmer syllables, preserving the coeng da/ta distinction by default."""
    if lang == "xhm":
        text = _MARK_FINAL_COENG.sub("\u200d\\1", text)
    if _START.search(text) is None:
        return text
    fold_coeng_da = fold_coeng_da and lang == "km"

    categories = [_category(char) for char in text]
    for index in range(1, len(categories)):
        if text[index - 1] in "\u200d\u17d2" and categories[index] in (
            _Category.BASE,
            _Category.COENG,
        ):
            categories[index] = categories[index - 1]

    result = []
    start = 0
    while start < len(categories):
        if categories[start] != _Category.BASE:
            result.append(text[start])
            start += 1
            continue
        end = start + 1
        while end < len(categories) and categories[end] > _Category.BASE:
            end += 1
        if end == start + 1:
            result.append(text[start])
            start = end
            continue

        order = sorted(range(start + 1, end), key=categories.__getitem__)
        syllable = text[start] + "".join(text[index] for index in order)
        if "\u17d2" in syllable:
            syllable = _EXTRA_COENG_MARKS.sub(r"\1", syllable)
        syllable = syllable.replace("\u17be\u17b6", "\u17c4\u17b8")
        if "\u17c1" in syllable:
            syllable = _COMPOUND_VOWEL_II.sub("\u17be\\1", syllable)
            syllable = _COMPOUND_VOWEL_AA.sub("\u17c4\\1", syllable)
        if "\u17bb" in syllable:
            syllable = syllable.replace("\u17be\u17bb", "\u17bb\u17be")
            syllable = _STRONG_SHIFTER.sub("\\1\u17ca", syllable)
            syllable = _WEAK_SHIFTER.sub("\\1\u17c9", syllable)
        if "\u17d2\u179a" in syllable:
            syllable = _COENG_RO_ORDER.sub(r"\2\1", syllable)
        if fold_coeng_da:
            syllable = syllable.replace("\u17d2\u178a", "\u17d2\u178f")
        # The reference lunar rules run here, but lunar digits and U+17D4 end the span.
        result.append(syllable)
        start = end
    return "".join(result)
