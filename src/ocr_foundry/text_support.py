"""Shared, fail-closed Unicode coverage policy, independent of Rust dispatch.

Coverage establishes glyph availability, not linguistic correctness. Collections
use face zero, matching Pillow's explicit index=0 in FontManager.
"""

from __future__ import annotations

import unicodedata
from functools import lru_cache
from typing import Any

import regex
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


def split_grapheme_clusters(text: str) -> list[str]:
    """Segment *text* into grapheme clusters per UAX #29.

    Ensures combining marks, virama sequences (Indic conjuncts), Khmer coeng
    sequences, and joiners (ZWJ/ZWNJ) remain bound to their consonant/base
    grapheme and are never severed across fallback font boundaries.
    """
    if not text:
        return []
    raw_clusters = regex.findall(r"\X", text)

    merged: list[str] = []
    for c in raw_clusters:
        if not merged:
            merged.append(c)
            continue
        prev = merged[-1]
        prev_tail = prev.rstrip("\u200c\u200d")
        ends_with_virama = bool(prev_tail and unicodedata.combining(prev_tail[-1]) == 9)
        ends_with_zwj = prev.endswith("\u200d")
        if (ends_with_virama and unicodedata.category(c[0]).startswith("L")) or (
            ends_with_zwj and not c[0].isspace()
        ):
            merged[-1] += c
        else:
            merged.append(c)
    return merged


def _joining_spans(clusters: list[str]) -> list[str]:
    """Keep connected cursive letters in one shaping call and one font."""
    spans: list[str] = []
    for cluster in clusters:
        if spans:
            left = regex.sub(r"\p{Joining_Type=Transparent}+$", "", spans[-1])
            right = regex.sub(r"^\p{Joining_Type=Transparent}+", "", cluster)
            joins_next = left and regex.fullmatch(
                r"[\p{Joining_Type=Dual_Joining}\p{Joining_Type=Left_Joining}\p{Joining_Type=Join_Causing}]",
                left[-1],
            )
            joins_previous = right and regex.fullmatch(
                r"[\p{Joining_Type=Dual_Joining}\p{Joining_Type=Right_Joining}\p{Joining_Type=Join_Causing}]",
                right[0],
            )
            if joins_next and joins_previous:
                spans[-1] += cluster
                continue
        spans.append(cluster)
    return spans


def _cluster_needs_glyph(cluster: str) -> bool:
    return any(needs_glyph(c) for c in cluster)


def _cluster_supported_by_font(font: Any, cluster: str) -> bool:
    if not _cluster_needs_glyph(cluster):
        return True
    font_path = getattr(font, "path", None)
    if font_path is not None:
        try:
            face_index = int(getattr(font, "index", 0))
            points = font_codepoints(str(font_path), face_index)
            return all(ord(c) in points for c in cluster if needs_glyph(c))
        except Exception:
            return False
    # Fallback to getmask inspection
    try:
        mask = font.getmask(cluster)
        return mask is not None and mask.getbbox() is not None
    except Exception:
        return False


def find_fallback_fonts_for_clusters(
    clusters: list[str],
    primary_font: Any,
    fallback_fonts: list[Any],
) -> list[tuple[str, Any]]:
    """Group contiguous clusters that share a font into runs.

    Primary font is used wherever glyphs are supported; fallback font from
    available pool is used for unsupported clusters. If any visible cluster
    lacks coverage across both primary and all fallback fonts, or contains
    an invalid control, the entire line fails closed (returns an empty list).
    """
    if not clusters:
        return []

    full_text = "".join(clusters)
    if invalid_control(full_text) is not None:
        return []

    cluster_font_assignments: list[tuple[str, Any]] = []
    for cluster in _joining_spans(clusters):
        if not _cluster_needs_glyph(cluster):
            # Whitespace / formatting controls inherit preceding font or primary font
            assigned = (
                cluster_font_assignments[-1][1]
                if cluster_font_assignments
                else primary_font
            )
            cluster_font_assignments.append((cluster, assigned))
            continue

        if _cluster_supported_by_font(primary_font, cluster):
            cluster_font_assignments.append((cluster, primary_font))
            continue

        # Find first matching font in fallback_fonts
        chosen_fallback = None
        for fb_font in fallback_fonts:
            if _cluster_supported_by_font(fb_font, cluster):
                chosen_fallback = fb_font
                break

        if chosen_fallback is not None:
            cluster_font_assignments.append((cluster, chosen_fallback))
        else:
            # Cluster unsupported across whole pool: fail closed
            return []

    # Group contiguous clusters that share the same font into runs
    runs: list[tuple[str, Any]] = []
    for cluster, font in cluster_font_assignments:
        if runs and runs[-1][1] == font:
            runs[-1] = (runs[-1][0] + cluster, font)
        else:
            runs.append((cluster, font))

    return runs


def check_cluster_fallback_coverage(
    text: str, pool_paths: list[str] | tuple[str, ...] | set[str]
) -> str | None:
    """Verify that every visible grapheme cluster in *text* is covered by at least
    one font in *pool_paths*, and that text has no invalid controls or separators.

    Returns None if fully covered, or an error reason string if unsupported.
    """
    if not pool_paths:
        return "selected font pool is empty"
    ctrl_err = invalid_control(text)
    if ctrl_err is not None:
        return ctrl_err
    clusters = _joining_spans(split_grapheme_clusters(text))
    has_visible = False

    font_points_list: list[frozenset[int]] = []
    for p in pool_paths:
        try:
            pts = font_codepoints(p, 0)
            font_points_list.append(pts)
        except Exception as exc:
            return f"cannot inspect font cmap for {p}: {exc}"

    for c in clusters:
        if not _cluster_needs_glyph(c):
            continue
        has_visible = True
        needed_cps = [ord(ch) for ch in c if needs_glyph(ch)]
        covered = any(all(cp in pts for cp in needed_cps) for pts in font_points_list)
        if not covered:
            missing_hex = ", ".join(f"U+{cp:04X}" for cp in needed_cps)
            return f"missing glyphs for cluster {c!r} ({missing_hex}) in font pool"
    if not has_visible:
        return "line has no visible glyphs"
    return None


@lru_cache(maxsize=1)
def _bidi_library() -> Any:
    """Load the same bidi engine used by RAQM, with explicit ctypes signatures."""
    import ctypes
    import ctypes.util

    lib = ctypes.CDLL(ctypes.util.find_library("fribidi") or "libfribidi.so.0")
    lib.fribidi_get_bidi_type.argtypes = [ctypes.c_uint32]
    lib.fribidi_get_bidi_type.restype = ctypes.c_uint32
    lib.fribidi_log2vis.argtypes = [
        ctypes.POINTER(ctypes.c_uint32), ctypes.c_int,
        ctypes.POINTER(ctypes.c_uint32), ctypes.POINTER(ctypes.c_uint32),
        ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int),
        ctypes.POINTER(ctypes.c_uint8),
    ]
    lib.fribidi_log2vis.restype = ctypes.c_uint8
    return lib


def get_bidi_levels(text: str, base_dir: str = "auto") -> list[int]:
    """Resolve full-line UAX #9 levels; never substitute heuristic bidi ordering."""
    error = invalid_control(text)
    if error is not None:
        raise ValueError(error)
    if not text:
        return []
    # Plain LTR text needs no external bidi resolution.
    if base_dir != "rtl" and all(
        unicodedata.bidirectional(c) in {"L", "EN", "ES", "ET", "CS", "NSM", "BN", "WS", "ON"}
        for c in text
    ):
        return [0] * len(text)

    import ctypes

    try:
        lib = _bidi_library()
    except OSError as exc:
        raise RuntimeError("mixed-font RTL rendering requires the FriBidi shared library") from exc
    n = len(text)
    chars = (ctypes.c_uint32 * n)(*[ord(c) for c in text])
    # FriBidi paragraph types are bitmasks, not the numbers 0/1/2.
    base_char = "א" if base_dir == "rtl" else ("A" if base_dir == "ltr" else " ")
    paragraph = ctypes.c_uint32(lib.fribidi_get_bidi_type(ord(base_char)))
    levels = (ctypes.c_uint8 * n)()
    if not lib.fribidi_log2vis(chars, n, ctypes.byref(paragraph), None, None, None, levels):
        raise RuntimeError("FriBidi could not resolve the logical line")
    return list(levels)


def resolve_bidi_runs(
    text: str,
    runs: list[tuple[str, Any]],
    direction: str = "auto",
) -> list[tuple[str, Any, str]]:
    """Reorder logical font runs into visual left-to-right order per UAX #9 rule L2.

    Returns a list of `(run_text, font, run_direction)` tuples where `run_direction`
    is `"rtl"` for odd embedding levels and `"ltr"` for even embedding levels.
    """
    if not runs:
        return []

    levels = get_bidi_levels(text, base_dir=direction)
    if not levels or len(levels) != len(text):
        default_dir = "rtl" if direction == "rtl" else "ltr"
        return [(t, f, default_dir) for t, f in runs]

    slices: list[tuple[str, Any, int, str]] = []
    idx = 0
    for run_text, font in runs:
        run_len = len(run_text)
        run_levels = levels[idx : idx + run_len]
        idx += run_len
        seg_start = 0
        for i in range(1, run_len + 1):
            if i == run_len or run_levels[i] != run_levels[seg_start]:
                seg_text = run_text[seg_start:i]
                seg_lvl = run_levels[seg_start]
                seg_dir = "rtl" if seg_lvl % 2 != 0 else "ltr"
                slices.append((seg_text, font, seg_lvl, seg_dir))
                seg_start = i

    max_level = max((lvl for _, _, lvl, _ in slices), default=0)
    min_odd_level = min((lvl for _, _, lvl, _ in slices if lvl % 2 != 0), default=None)
    if min_odd_level is not None:
        current = list(slices)
        for lvl in range(max_level, min_odd_level - 1, -1):
            new_list = []
            i = 0
            while i < len(current):
                if current[i][2] >= lvl:
                    j = i
                    while j < len(current) and current[j][2] >= lvl:
                        j += 1
                    new_list.extend(reversed(current[i:j]))
                    i = j
                else:
                    new_list.append(current[i])
                    i += 1
            current = new_list
        slices = current

    return [(t, f, d) for t, f, _, d in slices]

def detect_script(text: str) -> str:
    """Detect dominant script tag (ISO 15924 or alias: Khmr, Latn, Arab, Deva, etc.)."""
    if not text:
        return "Zyyy"
    counts: dict[str, int] = {}
    for ch in text:
        if ch.isspace() or unicodedata.category(ch).startswith("P"):
            continue
        cp = ord(ch)
        if (0x1780 <= cp <= 0x17FF) or (0x19E0 <= cp <= 0x19FF):
            s = "Khmr"
        elif (0x0041 <= cp <= 0x005A) or (0x0061 <= cp <= 0x007A) or (0x00C0 <= cp <= 0x024F):
            s = "Latn"
        elif 0x0600 <= cp <= 0x06FF:
            s = "Arab"
        elif 0x0900 <= cp <= 0x097F:
            s = "Deva"
        elif 0x0980 <= cp <= 0x09FF:
            s = "Beng"
        elif 0x0B80 <= cp <= 0x0BFF:
            s = "Taml"
        elif (0x4E00 <= cp <= 0x9FFF) or (0x3400 <= cp <= 0x4DBF):
            s = "Hani"
        else:
            name = unicodedata.name(ch, "")
            if "KHMER" in name:
                s = "Khmr"
            elif "LATIN" in name:
                s = "Latn"
            elif "ARABIC" in name:
                s = "Arab"
            elif "DEVANAGARI" in name:
                s = "Deva"
            elif "BENGALI" in name:
                s = "Beng"
            elif "TAMIL" in name:
                s = "Taml"
            elif "HANGUL" in name:
                s = "Hang"
            elif "HIRAGANA" in name or "KATAKANA" in name:
                s = "Jpan"
            elif "CYRILLIC" in name:
                s = "Cyrl"
            elif "GREEK" in name:
                s = "Grek"
            elif "THAI" in name:
                s = "Thai"
            elif "LAO" in name:
                s = "Laoo"
            elif "MYANMAR" in name:
                s = "Mymr"
            else:
                s = "Zyyy"
        counts[s] = counts.get(s, 0) + 1
    non_common = {k: v for k, v in counts.items() if k != "Zyyy"}
    if non_common:
        return max(non_common, key=lambda k: non_common[k])
    return "Zyyy"
