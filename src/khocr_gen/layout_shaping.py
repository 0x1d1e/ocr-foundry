"""Opt-in layout rasterization from RAQM glyph positions and logical clusters.

The shared RAQM library shapes one paragraph, including font ranges, before any
rasterization. FreeType draws those exact glyph indices; words never get shaped
in isolation. UTF-32 input makes cluster indices Python Unicode offsets.
"""
from __future__ import annotations

import ctypes as ct
import ctypes.util
import math
import random
import re
from functools import lru_cache
from itertools import pairwise
from typing import TYPE_CHECKING, Any

import cv2
import numpy as np
from PIL import features

from .errors import InputValidationError
from .layout_transform import _size
from .text_support import find_fallback_fonts_for_clusters, split_grapheme_clusters

if TYPE_CHECKING:
    from .rendering import ImageRenderer


# Public ABI prefixes from freetype.h/ftimage.h. FT_Long/FT_Pos/FT_Fixed are
# C long (including Windows LLP64); enum and FT_Int are C int. Only trailing,
# unread fields are omitted. Faces and glyph slots are owned by the linked FT.
class _FTBitmap(ct.Structure):
    _fields_ = [("rows", ct.c_uint), ("width", ct.c_uint), ("pitch", ct.c_int),
                ("buffer", ct.POINTER(ct.c_ubyte)), ("num_grays", ct.c_ushort),
                ("pixel_mode", ct.c_ubyte), ("palette_mode", ct.c_ubyte), ("palette", ct.c_void_p)]


class _FTSlot(ct.Structure):
    _fields_ = [("library", ct.c_void_p), ("face", ct.c_void_p), ("next", ct.c_void_p),
                ("glyph_index", ct.c_uint), ("generic", ct.c_void_p * 2),
                ("metrics", ct.c_long * 8), ("linearHoriAdvance", ct.c_long),
                ("linearVertAdvance", ct.c_long), ("advance", ct.c_long * 2),
                ("format", ct.c_uint), ("bitmap", _FTBitmap),
                ("bitmap_left", ct.c_int), ("bitmap_top", ct.c_int)]


class _FTFace(ct.Structure):
    _fields_ = [("num_faces", ct.c_long), ("face_index", ct.c_long), ("face_flags", ct.c_long),
                ("style_flags", ct.c_long), ("num_glyphs", ct.c_long),
                ("family_name", ct.c_char_p), ("style_name", ct.c_char_p),
                ("num_fixed_sizes", ct.c_int), ("available_sizes", ct.c_void_p),
                ("num_charmaps", ct.c_int), ("charmaps", ct.c_void_p),
                ("generic", ct.c_void_p * 2), ("bbox", ct.c_long * 4),
                ("units_per_EM", ct.c_ushort), ("ascender", ct.c_short), ("descender", ct.c_short),
                ("height", ct.c_short), ("max_advance_width", ct.c_short),
                ("max_advance_height", ct.c_short), ("underline_position", ct.c_short),
                ("underline_thickness", ct.c_short), ("glyph", ct.POINTER(_FTSlot))]


class _Glyph(ct.Structure):
    _fields_ = [("index", ct.c_uint), ("x_advance", ct.c_int), ("y_advance", ct.c_int),
                ("x_offset", ct.c_int), ("y_offset", ct.c_int), ("cluster", ct.c_uint32),
                ("ftface", ct.c_void_p)]


@lru_cache(maxsize=1)
def _raqm() -> Any:
    path = ctypes.util.find_library("raqm")
    if not path or not features.check_feature("raqm"):
        raise InputValidationError(
            "word annotations and vertical writing require a shared libraqm and RAQM-enabled Pillow; "
            "install your OS libraqm package (for example lib will be named libraqm.so) and RAQM-enabled Pillow"
        )
    try:
        lib = ct.CDLL(path)
        signatures = {
            "raqm_create": ([], ct.c_void_p),
            "raqm_destroy": ([ct.c_void_p], None),
            "raqm_set_text": ([ct.c_void_p, ct.POINTER(ct.c_uint32), ct.c_size_t], ct.c_bool),
            "raqm_set_par_direction": ([ct.c_void_p, ct.c_int], ct.c_bool),
            "raqm_set_language": ([ct.c_void_p, ct.c_char_p, ct.c_size_t, ct.c_size_t], ct.c_bool),
            "raqm_set_freetype_face_range": ([ct.c_void_p, ct.c_void_p, ct.c_size_t, ct.c_size_t], ct.c_bool),
            "raqm_layout": ([ct.c_void_p], ct.c_bool),
            # Faces must belong to RAQM's linked FreeType, not a wheel's bundled
            # FreeType: mixing their HarfBuzz callbacks corrupts glyph metrics.
            "FT_Init_FreeType": ([ct.POINTER(ct.c_void_p)], ct.c_int),
            "FT_New_Face": ([ct.c_void_p, ct.c_char_p, ct.c_long, ct.POINTER(ct.POINTER(_FTFace))], ct.c_int),
            "FT_Set_Pixel_Sizes": ([ct.c_void_p, ct.c_uint, ct.c_uint], ct.c_int),
            "FT_Load_Glyph": ([ct.c_void_p, ct.c_uint, ct.c_int32], ct.c_int),
            "FT_Done_Face": ([ct.c_void_p], ct.c_int),
            "FT_Done_FreeType": ([ct.c_void_p], ct.c_int),
            "raqm_get_glyphs": ([ct.c_void_p, ct.POINTER(ct.c_size_t)], ct.POINTER(_Glyph)),
        }
        for name, (args, result) in signatures.items():
            function = getattr(lib, name)
            function.argtypes, function.restype = args, result
        return lib
    except (OSError, AttributeError) as exc:
        raise InputValidationError(f"cannot load shared RAQM glyph API: {exc}") from exc


def require_layout_shaper() -> None:
    _raqm()


def _polygon(bounds: tuple[float, float, float, float]) -> list[list[float]]:
    x0, y0, x1, y1 = bounds
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def render_positioned(renderer: ImageRenderer, text: str, writing_mode: str,
                      include_words: bool, retry_limit: int) -> tuple[np.ndarray, int, dict[str, Any]] | None:
    """Shape and draw once, returning word geometry in the returned canvas space."""
    lib = _raqm()
    vertical = writing_mode != "horizontal-tb"
    target = renderer._sample_target_height()
    cfg = renderer._cfg
    if cfg.cluster_font_fallback:
        paths = sorted({entry[0] for entry in renderer.font_manager._pool_for(text)})
        random.shuffle(paths)
        fonts = [renderer.font_manager.get_font_by_path_and_size(p, target) for p in paths]
        fonts = [font for font in fonts if font is not None]
        if not fonts:
            return None
        runs = find_fallback_fonts_for_clusters(split_grapheme_clusters(text), fonts[0], fonts[1:])
        if not runs:
            return None
    else:
        font = renderer._select_font(text, target, retry_limit)
        if font is None:
            return None
        runs = [(text, font)]
    ft_library = ct.c_void_p()
    if lib.FT_Init_FreeType(ct.byref(ft_library)):
        raise InputValidationError("RAQM's linked FreeType could not initialize")
    faces = {}
    font_sizes = {}
    rq = lib.raqm_create()
    if not rq:
        lib.FT_Done_FreeType(ft_library)
        raise InputValidationError("RAQM could not allocate a paragraph")
    try:
        source = (ct.c_uint32 * len(text))(*(ord(ch) for ch in text))
        if not lib.raqm_set_text(rq, source, len(text)):
            raise InputValidationError("RAQM rejected Unicode paragraph")
        direction = 3 if vertical else {"auto": 0, "rtl": 1, "ltr": 2}[cfg.direction]
        if not lib.raqm_set_par_direction(rq, direction):
            raise InputValidationError("RAQM rejected writing direction")
        if cfg.shaping_language and not lib.raqm_set_language(rq, cfg.shaping_language.encode(), 0, len(text)):
            raise InputValidationError("RAQM rejected shaping language")
        offset = 0
        for run, font in runs:
            key = (str(font.path), font.size, getattr(font, "index", 0))
            face = ct.POINTER(_FTFace)()
            if lib.FT_New_Face(ft_library, key[0].encode(), key[2], ct.byref(face)):
                raise InputValidationError(f"FreeType cannot open font {key[0]}")
            address = ct.cast(face, ct.c_void_p).value
            faces[address] = face
            font_sizes[address] = key[1]
            if lib.FT_Set_Pixel_Sizes(face, 0, key[1]):
                raise InputValidationError("FreeType rejected font size")
            if not lib.raqm_set_freetype_face_range(rq, face, offset, len(run)):
                raise InputValidationError("RAQM rejected a font range")
            offset += len(run)
        if not lib.raqm_layout(rq):
            raise InputValidationError("RAQM could not shape the paragraph")
        length = ct.c_size_t()
        glyphs = lib.raqm_get_glyphs(rq, ct.byref(length))
        tokens = list(re.finditer(r"\S+", text)) if include_words else []
        word_bounds: list[list[tuple[int, int, int, int]]] = [[] for _ in tokens]
        clusters = sorted({glyphs[i].cluster for i in range(length.value)} | {len(text)})
        cluster_ends = dict(pairwise(clusters))
        pieces = []
        pen_x = pen_y = 0
        style = renderer._sample_decorations(text)
        if style.effect is not None:
            raise InputValidationError("positioned layout does not support text effects; disable text_effect")
        for i in range(length.value):
            glyph = glyphs[i]
            face = faces[glyph.ftface]
            if lib.FT_Load_Glyph(face, glyph.index, 4):  # FT_LOAD_RENDER, normal grayscale target
                raise InputValidationError("FreeType could not rasterize a positioned glyph")
            slot = face.contents.glyph.contents
            bitmap = slot.bitmap
            x = round((pen_x + glyph.x_offset) / 64) + slot.bitmap_left
            y = -round((pen_y + glyph.y_offset) / 64) - slot.bitmap_top
            pen_x += glyph.x_advance
            pen_y += glyph.y_advance
            if not bitmap.width or not bitmap.rows:
                continue
            raw = np.ctypeslib.as_array(bitmap.buffer, shape=(bitmap.rows * abs(bitmap.pitch),))
            alpha = raw.reshape(bitmap.rows, abs(bitmap.pitch))
            if bitmap.pixel_mode == 1:  # FT_PIXEL_MODE_MONO
                alpha = np.unpackbits(alpha, axis=1)[:, :bitmap.width] * 255
            elif bitmap.pixel_mode == 2:  # FT_PIXEL_MODE_GRAY
                alpha = alpha[:, :bitmap.width].copy()
            else:
                raise InputValidationError(f"unsupported FreeType bitmap pixel mode {bitmap.pixel_mode}")
            if bitmap.pitch < 0:
                alpha = alpha[::-1].copy()
            if glyph.cluster in style.sub_indices or glyph.cluster in style.super_indices:
                alpha = cv2.resize(alpha, None, fx=0.7, fy=0.7, interpolation=cv2.INTER_AREA)
                y += round(font_sizes[glyph.ftface] * (0.2 if glyph.cluster in style.sub_indices else -0.3))
            if style.bold:
                alpha = cv2.dilate(np.pad(alpha, ((1, 1), (1, 1))), np.ones((3, 3), np.uint8))
                x -= 1
                y -= 1
            if style.italic:
                shift = math.ceil(alpha.shape[0] * 0.2)
                alpha = cv2.warpAffine(alpha, np.array([[1, -0.2, shift], [0, 1, 0]], dtype=np.float32),
                                       (alpha.shape[1] + shift, alpha.shape[0]))
            bounds = (x, y, x + alpha.shape[1], y + alpha.shape[0])
            pieces.append((x, y, alpha))
            for j, token in enumerate(tokens):
                if glyph.cluster < token.end() and cluster_ends.get(glyph.cluster, len(text)) > token.start():
                    word_bounds[j].append(bounds)
        if not pieces:
            return None
        x0 = min(x for x, _, _ in pieces) - 10
        y0 = min(y for _, y, _ in pieces) - 10
        x1 = max(x + a.shape[1] for x, _, a in pieces) + 10
        y1 = max(y + a.shape[0] for _, y, a in pieces) + 10
        _size(x1-x0, y1-y0)
        mask = np.zeros((y1-y0, x1-x0), dtype=np.uint8)
        for x, y, alpha in pieces:
            region = mask[y-y0:y-y0+alpha.shape[0], x-x0:x-x0+alpha.shape[1]]
            np.maximum(region, alpha, out=region)
        if style.underline:
            if vertical:
                mask[10:-10, -7:-5] = 255
            else:
                mask[-7:-5, 10:-10] = 255
        scale = target / (mask.shape[1] if vertical else mask.shape[0])
        width, height = max(1, round(mask.shape[1]*scale)), max(1, round(mask.shape[0]*scale))
        if not vertical and cfg.image_width is not None:
            width = min(width, cfg.image_width)
        # The same rounded resize factors map every glyph/word and the raster.
        sx, sy = width / mask.shape[1], height / mask.shape[0]
        mask = cv2.resize(mask, (width, height), interpolation=cv2.INTER_AREA)
        pad_left = 0
        if not vertical and cfg.image_width is not None and cfg.image_width > width:
            total_padding = cfg.image_width - width
            pad_left = random.randint(0, total_padding) if renderer.random_align_when_padded else total_padding // 2
            mask = np.pad(mask, ((0, 0), (pad_left, total_padding-pad_left)))
        color = renderer._sample_deco_color(255) if style.color else (0, 0, 0)
        if renderer.color_mode == 3:
            image = np.rint(255 - mask[..., None].astype(float) * (1-np.asarray(color)/255)).astype(np.uint8)
        else:
            image = 255 - mask
        words = []
        for token, bounds in zip(tokens, word_bounds, strict=True):
            if not bounds:
                raise InputValidationError(f"word at Unicode offset {token.start()} has no rendered glyph geometry")
            box = ((min(b[0] for b in bounds)-x0)*sx + pad_left, (min(b[1] for b in bounds)-y0)*sy,
                   (max(b[2] for b in bounds)-x0)*sx + pad_left, (max(b[3] for b in bounds)-y0)*sy)
            words.append({"text": token.group(), "start": token.start(), "end": token.end(), "polygon": _polygon(box)})
        return image, target, {"font": str(runs[0][1].path), "font_size": runs[0][1].size,
                               "fonts": list(dict.fromkeys(str(f.path) for _, f in runs)), "words": words}
    finally:
        lib.raqm_destroy(rq)
        for face in faces.values():
            lib.FT_Done_Face(face)
        lib.FT_Done_FreeType(ft_library)
