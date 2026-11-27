"""ImageRenderer - synthetic text-to-image rendering with isolated augmentation.

Core design: each text line is rendered to a clean canvas (no augmentation),
then for each enabled augmentation method a copy of the clean canvas is produced with exactly one augmentation effect applied.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from . import _rust_accel as _ra
from .augmentation import (
    _RGB_PREFERRED_METHODS,
    _RUST_ACCEL_FUNCTIONS,
    AUG_METHODS,
    PYTHON_AUG_METHODS,
    TEXT_HEIGHT_GUARDED_METHODS,
    scale_intensity_for_script,
)
from .config import TEXT_EFFECT_NAMES
from .errors import InputValidationError
from .line_height import sample_font_scale, sample_line_height, sample_vertical_padding_ratio
from .logging import get_logger
from .text_support import (
    check_cluster_fallback_coverage,
    coverage_error,
    detect_script,
    find_fallback_fonts_for_clusters,
    invalid_control,
    needs_glyph,
    resolve_bidi_runs,
    split_grapheme_clusters,
)

if TYPE_CHECKING:
    from .config import AugMethodConfig, GenerationConfig, TextEffectConfig
    from .fonts import FontManager

HAS_PIL = True  # Import of PIL.Image above verifies this

_LOGGER = get_logger("rendering")

# Text colors guaranteed to contrast with the sampled backgrounds.
_DECO_DARK_TEXT_COLORS = [
    (192, 57, 43),  # red
    (31, 97, 141),  # blue
    (30, 132, 73),  # green
    (108, 52, 131),  # purple
    (185, 119, 14),  # orange
    (136, 78, 160),  # magenta
]
_DECO_LIGHT_TEXT_COLORS = [
    (255, 214, 100),
    (130, 224, 255),
    (180, 255, 180),
    (255, 160, 160),
    (255, 200, 255),
    (255, 245, 160),
]

# Bright, saturated colors for the "neon" text effect (RGB mode only).
_NEON_COLORS_RGB = [
    (255, 0, 180),
    (0, 255, 255),
    (57, 255, 20),
    (255, 255, 0),
    (255, 60, 0),
    (180, 0, 255),
]

# Effects that draw an offset/blurred halo behind the glyphs via a rasterized
# alpha mask (shadow, echo, glow, neon all share the same mask-composite path).
_MASK_EFFECTS: frozenset[str] = frozenset({"shadow", "echo", "glow", "neon", "glitch", "pixel"})
# Effects that resize the font instead of changing how glyphs are drawn.
_SIZE_EFFECTS: frozenset[str] = frozenset({"huge", "tiny"})


class _BoundedCache(dict):
    """Dict that evicts the oldest entries (FIFO) when maxsize is exceeded."""

    def __init__(self, maxsize: int) -> None:
        super().__init__()
        self._maxsize = maxsize
        self._keys: list[Any] = []

    def __setitem__(self, key: Any, value: Any) -> None:
        if key not in self:
            if len(self) >= self._maxsize:
                evict = max(1, self._maxsize // 10)
                for _ in range(evict):
                    if self._keys:
                        oldest = self._keys.pop(0)
                        super().pop(oldest, None)
            self._keys.append(key)
        super().__setitem__(key, value)


@dataclass
class DecorStyle:
    """Per-line decoration state sampled before rendering."""

    bold: bool = False
    italic: bool = False
    underline: bool = False
    color: bool = False  # request a single random line color (RGB mode only)
    sub_indices: list[int] = field(default_factory=list)
    super_indices: list[int] = field(default_factory=list)
    effect: str | None = None  # one of TEXT_EFFECT_NAMES, or None

    @property
    def active(self) -> bool:
        return (
            self.bold
            or self.italic
            or self.underline
            or self.color
            or bool(self.sub_indices)
            or bool(self.super_indices)
            or self.effect is not None
        )


class ImageRenderer:
    """Render text to images with isolated augmentation.

    Each enabled augmentation method receives a copy of the clean rendered canvas and applies exactly one effect;
    no stacked/combined augmentations.
    """

    def __init__(self, font_manager: FontManager, cfg: GenerationConfig) -> None:
        self._cfg = cfg
        self.font_manager = font_manager
        if cfg.font_intensity_scales:
            paths = {str(Path(entry[0]).resolve()) for entry in font_manager.all_fonts}
            for key in cfg.font_intensity_scales:
                if Path(key).name == key and sum(Path(path).name == key for path in paths) > 1:
                    raise InputValidationError(
                        f"Ambiguous font intensity key {key!r}; specify an exact font path",
                        code="ambiguous_font_scale",
                    )
        self.image_height = cfg.image_height
        self.image_width = cfg.image_width
        self.color_mode = int(cfg.color_mode)
        self.random_align_when_padded = bool(cfg.random_align_when_padded)
        self.mixed_font_prob = float(max(0.0, min(1.0, cfg.mixed_font_prob)))
        self.font_size_mode = getattr(cfg, "font_size_mode", "fixed")
        self.vertical_padding_mode = getattr(cfg, "vertical_padding_mode", "fixed")

        # Derived properties
        self._pil_mode: str = "L" if self.color_mode == 1 else "RGB"
        self._bg_color_mode: str = getattr(cfg, "bg_color_mode", "random")

        # Caches
        self._font_ref_cache: _BoundedCache = _BoundedCache(maxsize=1_000)
        self._glyph_support_cache: _BoundedCache = _BoundedCache(maxsize=50_000)
        self._text_support_cache: _BoundedCache = _BoundedCache(maxsize=10_000)
        self._measurement_draw = ImageDraw.Draw(Image.new(self._pil_mode, (1, 1)))
        self._probe_failed_fonts: set[Any] = set()
        self.last_rejection: str | None = None
        if cfg.multilingual:
            from PIL import features

            if not features.check_feature("raqm"):
                raise ValueError(
                    "multilingual mode requires Pillow with RAQM (HarfBuzz/FriBidi); install a RAQM-enabled Pillow build"
                )
        self._shaping_kwargs: dict[str, Any] = {}
        if cfg.multilingual:
            if cfg.direction != "auto":
                self._shaping_kwargs["direction"] = cfg.direction
            if cfg.shaping_language:
                self._shaping_kwargs["language"] = cfg.shaping_language

    # Font caching helpers

    @staticmethod
    def _font_cache_key(font: Any) -> Any:
        font_path = getattr(font, "path", None)
        font_size = getattr(font, "size", None)
        if font_path is not None and font_size is not None:
            return (str(font_path), int(font_size), int(getattr(font, "index", 0)))
        return id(font)

    def _get_reference_glyph_signature(self, font: Any) -> tuple[Any, Any]:
        """Get cached signature of the font's undefined (tofu) glyph."""
        font_key = self._font_cache_key(font)
        if font_key in self._font_ref_cache:
            return self._font_ref_cache[font_key]

        undefined_chars = ["￿", "\U0010ffff", "\0"]
        ref_signature = None
        for uc in undefined_chars:
            try:
                ref_mask = font.getmask(uc)
                if ref_mask:
                    bbox = ref_mask.getbbox()
                    if bbox is not None:
                        ref_signature = (bbox, bytes(ref_mask))
                        break
            except Exception:
                continue

        if ref_signature is None:
            ref_signature = (None, None)

        self._font_ref_cache[font_key] = ref_signature
        return ref_signature

    def _is_char_supported(self, font: Any, char: str, ref_bbox: Any, ref_bytes: bytes) -> bool:
        """Check if a font supports a single character."""
        font_key = self._font_cache_key(font)
        cache_key = (font_key, char)
        cached = self._glyph_support_cache.get(cache_key)
        if cached is not None:
            return cached

        try:
            char_mask = font.getmask(char)
            char_bbox = char_mask.getbbox()
            if ref_bbox is None:
                supported = char_bbox is not None
            else:
                supported = not (char_bbox == ref_bbox and bytes(char_mask) == ref_bytes)
        except Exception:
            supported = False

        self._glyph_support_cache[cache_key] = supported
        return supported

    def _is_text_supported(self, font: Any, text: str) -> bool:
        """Check if font supports all characters in text."""
        try:
            font_key = self._font_cache_key(font)
            text_cache_key = (font_key, text)
            cached = self._text_support_cache.get(text_cache_key)
            if cached is not None:
                return cached

            reason = invalid_control(text)
            if reason:
                self.last_rejection = reason
                return False
            font_path = getattr(font, "path", None)
            if font_path is not None:
                reason = coverage_error(str(font_path), text, int(getattr(font, "index", 0)))
                supported = reason is None
                self.last_rejection = reason
                self._text_support_cache[text_cache_key] = supported
                return supported

            ref_bbox, ref_bytes = self._get_reference_glyph_signature(font)
            for char in text:
                if not needs_glyph(char):
                    continue
                if not self._is_char_supported(font, char, ref_bbox, ref_bytes):
                    self._text_support_cache[text_cache_key] = False
                    return False

            self._text_support_cache[text_cache_key] = True
            return True
        except Exception as exc:
            self.last_rejection = f"font coverage inspection failed: {exc}"
            return False

    def _image_is_blank(
        self, img_array: np.ndarray, threshold: int = 150, min_ratio: float = 0.002
    ) -> bool:
        """Check if image has too few dark/text pixels."""
        if img_array is None or img_array.size == 0:
            return True
        dark_pixels = np.sum(img_array < threshold)
        return bool((dark_pixels / img_array.size) < min_ratio)

    # Background/text colour sampling

    def _sample_bg_and_text_colors(
        self, augment: bool
    ) -> tuple[int | tuple[int, int, int], int | tuple[int, int, int]]:
        """Sample (bg_color, text_color) according to ``bg_color_mode``.

        Palette catalogue
        -----------------
        default
            Off-white / light grey background (235-255) with near-black text (0-30).
            Always used when ``augment=False``.

        paper_tones
            Warm cream, aged sepia, recycled grey, or blueprint blue background
            with dark text. Works in both grayscale (L) and RGB modes.

        colored
            Soft pastel backgrounds (light green, pink, yellow, cyan) with dark text.

        dark_mode
            Dark near-black background with light near-white text.

        gradient
            Same bg/text as 'default' but a gradient overlay is applied to the
            canvas *after* rendering (handled in the render pipeline).
            Falls back to default sampling here.

        random
            Randomly selects from all palettes (excluding 'gradient') when
            ``augment=True``; falls back to 'default' when ``augment=False``.

        To disable splitting entirely (100 % train), pass
        ``--split-ratios 100 0 0`` or ``--val-percent 0 --test-percent 0``.
        """
        if not augment:
            bg: int | tuple[int, int, int]
            text: int | tuple[int, int, int]
            if self._pil_mode == "RGB":
                bg = (255, 255, 255)
                text = (0, 0, 0)
            else:
                bg = 255
                text = 0
            return bg, text

        mode = self._bg_color_mode
        if mode == "random":
            mode = random.choice(["default", "paper_tones", "colored", "dark_mode"])

        if mode == "paper_tones":
            palettes = [
                ((248, 243, 230), (20, 15, 10)),  # warm cream
                ((242, 230, 205), (30, 20, 10)),  # aged sepia
                ((225, 225, 220), (25, 25, 30)),  # recycled grey
                ((228, 238, 248), (15, 20, 40)),  # blueprint blue
            ]
            bg_rgb, text_rgb = random.choice(palettes)
            if self._pil_mode == "RGB":
                return bg_rgb, text_rgb
            # Grayscale approximation
            return (
                int(0.299 * bg_rgb[0] + 0.587 * bg_rgb[1] + 0.114 * bg_rgb[2]),
                int(0.299 * text_rgb[0] + 0.587 * text_rgb[1] + 0.114 * text_rgb[2]),
            )

        if mode == "colored":
            palettes = [
                ((230, 248, 230), (20, 40, 20)),  # pastel green
                ((248, 230, 240), (40, 15, 30)),  # pastel pink
                ((248, 248, 215), (35, 35, 10)),  # pastel yellow
                ((220, 240, 248), (15, 30, 45)),  # pastel cyan
            ]
            bg_rgb, text_rgb = random.choice(palettes)
            if self._pil_mode == "RGB":
                return bg_rgb, text_rgb
            return (
                int(0.299 * bg_rgb[0] + 0.587 * bg_rgb[1] + 0.114 * bg_rgb[2]),
                int(0.299 * text_rgb[0] + 0.587 * text_rgb[1] + 0.114 * text_rgb[2]),
            )

        if mode == "dark_mode":
            if self._pil_mode == "RGB":
                bg_rgb = (
                    random.randint(20, 45),
                    random.randint(20, 45),
                    random.randint(25, 50),
                )
                text_rgb = (
                    random.randint(210, 240),
                    random.randint(210, 240),
                    random.randint(215, 245),
                )
                return bg_rgb, text_rgb
            bg_l = random.randint(20, 45)
            text_l = random.randint(210, 240)
            return bg_l, text_l

        # mode == "default" or "gradient" (gradient uses default colors, overlay applied separately)
        if self._pil_mode == "RGB":
            v = random.randint(235, 255)
            t = random.randint(0, 30)
            return (v, v, v), (t, t, t)
        return random.randint(235, 255), random.randint(0, 30)

    # Text base rendering

    def _sample_decorations(self, text: str) -> DecorStyle:
        """Sample a per-line decoration state from ``cfg.text_deco``/``cfg.text_effect``."""
        deco = self._cfg.text_deco
        effect_cfg = self._cfg.text_effect
        style = DecorStyle()
        if not text or not (deco.enabled or effect_cfg.enabled):
            return style

        style.bold = random.random() < deco.bold_prob
        style.italic = random.random() < deco.italic_prob
        style.underline = random.random() < deco.underline_prob
        if self.color_mode == 3:
            style.color = random.random() < deco.color_prob

        candidates = [i for i, ch in enumerate(text) if ch.isascii() and ch.isalnum()]
        if candidates:
            if random.random() < deco.subscript_prob:
                style.sub_indices = random.sample(candidates, min(2, len(candidates)))
                chosen = set(style.sub_indices)
                candidates = [i for i in candidates if i not in chosen]
            if candidates and random.random() < deco.superscript_prob:
                style.super_indices = random.sample(candidates, min(2, len(candidates)))

        if effect_cfg.enabled:
            style.effect = self._sample_effect(effect_cfg)
        return style

    @staticmethod
    def _sample_effect(cfg: TextEffectConfig) -> str | None:
        """Weighted-pick at most one text effect: probabilities rolled in a fixed
        order, first hit wins (Canva-style effects panels are single-select)."""
        for name in TEXT_EFFECT_NAMES:
            prob = getattr(cfg, f"{name}_prob")
            if prob > 0.0 and random.random() < prob:
                return name
        return None

    @staticmethod
    def _sample_deco_color(bg_color: int | tuple[int, int, int]) -> tuple[int, int, int]:
        """Pick a decoration color that contrasts with *bg_color*."""
        if isinstance(bg_color, tuple):
            lum = 0.299 * bg_color[0] + 0.587 * bg_color[1] + 0.114 * bg_color[2]
        else:
            lum = float(bg_color)
        palette = _DECO_LIGHT_TEXT_COLORS if lum < 128 else _DECO_DARK_TEXT_COLORS
        return random.choice(palette)

    @staticmethod
    def _luminance(color: int | tuple[int, ...]) -> float:
        if isinstance(color, tuple):
            return 0.299 * color[0] + 0.587 * color[1] + 0.114 * color[2]
        return float(color)

    @classmethod
    def _contrast_color(cls, ref_color: int | tuple[int, int, int]) -> int | tuple[int, int, int]:
        """Pick a color that contrasts with *ref_color*'s luminance."""
        is_dark_ref = cls._luminance(ref_color) <= 128
        if isinstance(ref_color, tuple):
            palette = _DECO_LIGHT_TEXT_COLORS if is_dark_ref else _DECO_DARK_TEXT_COLORS
            return random.choice(palette)
        return 220 if is_dark_ref else 40

    @staticmethod
    def _lerp_color(
        a: int | tuple[int, ...], b: int | tuple[int, ...], t: float
    ) -> int | tuple[int, ...]:
        t = max(0.0, min(1.0, t))
        if isinstance(a, tuple) and isinstance(b, tuple):
            return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(len(a)))
        av = a if isinstance(a, (int, float)) else a[0]
        bv = b if isinstance(b, (int, float)) else b[0]
        return round(av + (bv - av) * t)

    @staticmethod
    def _scale_color(color: int | tuple[int, ...], factor: float) -> int | tuple[int, ...]:
        factor = max(0.0, factor)
        if isinstance(color, tuple):
            return tuple(max(0, min(255, round(c * factor))) for c in color)
        return max(0, min(255, round(color * factor)))

    @staticmethod
    def _deco_names(style: DecorStyle) -> list[str]:
        """Active decoration/effect names for metadata (best-effort)."""
        names: list[str] = []
        if style.bold:
            names.append("bold")
        if style.italic:
            names.append("italic")
        if style.underline:
            names.append("underline")
        if style.color:
            names.append("color")
        if style.sub_indices:
            names.append("subscript")
        if style.super_indices:
            names.append("superscript")
        if style.effect:
            names.append(style.effect)
        return names

    @staticmethod
    def _effect_margin(effect: str | None, base_size: int) -> int:
        """Extra padding (px) an effect needs so blur/offset/stroke never clips."""
        if effect in ("outline", "hollow"):
            return max(2, round(base_size * 0.09))
        if effect == "shadow":
            return max(3, round(base_size * 0.2))
        if effect in ("glow", "neon"):
            return max(4, round(base_size * 0.4))
        if effect == "echo":
            return max(4, round(base_size * 0.35))
        if effect == "glitch":
            return max(2, round(base_size * 0.08))
        if effect == "background":
            return max(3, round(base_size * 0.15))
        return 0

    def _composite_mask_effect(
        self,
        img: Image.Image,
        mask: Image.Image,
        effect: str,
        fill: int | tuple[int, int, int],
        bg_color: int | tuple[int, int, int],
        base_size: int,
    ) -> None:
        """Composite a rasterized-mask effect (shadow/echo/glow/neon/glitch/pixel)
        onto *img* in place. *mask* is an "L" image where 255 marks glyph ink."""
        if effect == "shadow":
            offset = max(2, round(base_size * 0.1))
            shadow_color = self._scale_color(bg_color, 0.3)
            shifted = Image.new("L", img.size, 0)
            shifted.paste(mask, (offset, offset))
            blur_r = max(1, round(base_size * 0.06))
            shifted = shifted.filter(ImageFilter.GaussianBlur(blur_r))
            img.paste(shadow_color, (0, 0), shifted)
            img.paste(fill, (0, 0), mask)
            return

        if effect == "echo":
            copies = random.randint(2, 3)
            step = max(2, round(base_size * 0.09))
            for i in range(copies, 0, -1):
                shifted = Image.new("L", img.size, 0)
                shifted.paste(mask, (step * i, step * i))
                alpha_scale = 0.55 * (1 - (i - 1) / copies)
                shifted = shifted.point(lambda v, s=alpha_scale: int(v * s))
                img.paste(fill, (0, 0), shifted)
            img.paste(fill, (0, 0), mask)
            return

        if effect in ("glow", "neon"):
            glow_color = fill
            if effect == "neon" and isinstance(fill, tuple):
                glow_color = random.choice(_NEON_COLORS_RGB)
            blur_r = max(3, round(base_size * (0.4 if effect == "neon" else 0.28)))
            glow_mask = mask.filter(ImageFilter.GaussianBlur(blur_r))
            glow_mask = glow_mask.point(lambda v: min(255, int(v * 2.2)))
            img.paste(glow_color, (0, 0), glow_mask)
            if effect == "neon":
                tight = mask.filter(ImageFilter.GaussianBlur(max(1, blur_r // 3)))
                tight = tight.point(lambda v: min(255, int(v * 1.6)))
                img.paste(glow_color, (0, 0), tight)
            img.paste(glow_color if effect == "neon" else fill, (0, 0), mask)
            return

        if effect == "glitch":
            offset = min(3, max(1, round(base_size * 0.035)))
            if isinstance(fill, tuple):
                color_a, color_b = (255, 60, 60), (60, 220, 255)
            else:
                color_a, color_b = self._scale_color(fill, 1.2), self._scale_color(fill, 0.6)
            left = Image.new("L", img.size, 0)
            left.paste(mask, (-offset, 0))
            right = Image.new("L", img.size, 0)
            right.paste(mask, (offset, 0))
            img.paste(color_a, (0, 0), left)
            img.paste(color_b, (0, 0), right)
            img.paste(fill, (0, 0), mask)
            return

        if effect == "pixel":
            bbox = mask.getbbox()
            if bbox is None:
                return
            x0, y0, x1, y1 = bbox
            w, h = x1 - x0, y1 - y0
            if w <= 0 or h <= 0:
                return
            factor = random.uniform(2.5, 4.5)
            small_w = max(1, round(w / factor))
            small_h = max(1, round(h / factor))
            crop = mask.crop(bbox)
            blocky = crop.resize((small_w, small_h), Image.Resampling.NEAREST).resize((w, h), Image.Resampling.NEAREST)
            mask = mask.copy()
            mask.paste(blocky, (x0, y0))
            img.paste(fill, (0, 0), mask)
            return

    def _build_deco_runs(
        self, text: str, base_font: Any, base_ascent: int, base_size: int, style: DecorStyle
    ) -> list[tuple[str, Any, float]]:
        """Split *text* into drawable runs: ``(segment, font, vertical offset dy)``.

        Sub/superscript characters become their own runs at ~0.65x size with a
        baseline offset; everything else is one contiguous run on the base font.
        """
        base_path = getattr(base_font, "path", None)
        small_font = None
        if base_path is not None:
            small_font = self.font_manager.get_font_by_path_and_size(
                base_path, max(8, round(base_size * 0.65))
            )

        sub_set = set(style.sub_indices)
        super_set = set(style.super_indices)
        # Subscript drop: spec says ~0.3 x descent; at typical metrics that is only
        # ~0.06em (1-2px) and visually invisible. 0.18em is the visually-correct
        # subscript drop and is what the spec's "~" allows.
        sub_offset = round(base_size * 0.18)
        super_offset = -round(base_ascent * 0.35)  # raise by ~0.35 x ascent (spec)

        runs: list[tuple[str, Any, float]] = []
        seg: list[str] = []
        for idx, ch in enumerate(text):
            if idx in sub_set or idx in super_set:
                if seg:
                    runs.append(("".join(seg), base_font, 0.0))
                    seg = []
                font = small_font if small_font is not None else base_font
                dy = sub_offset if idx in sub_set else super_offset
                runs.append((ch, font, float(dy)))
            else:
                seg.append(ch)
        if seg:
            runs.append(("".join(seg), base_font, 0.0))
        return runs

    def _render_decorated(
        self,
        text: str,
        style: DecorStyle,
        augment: bool,
        target_height: int,
        retry_limit: int = 10,
    ) -> tuple[np.ndarray, Any, np.ndarray] | None:
        """Render a single line with decorations on the single-font path.

        Bold/italic are applied only when a matching variant font exists; if none
        does, the flag is cleared and the line renders with a regular font (other
        decorations still apply). Returns ``(image, base_font, glyph_mask)``
        or ``None`` on failure. Never raises.
        """
        try:
            return self._render_decorated_impl(text, style, augment, target_height, retry_limit)
        except Exception as exc:
            _LOGGER.warning("text decoration rendering failed: %s", exc)
            return None

    def _render_decorated_impl(
        self,
        text: str,
        style: DecorStyle,
        augment: bool,
        target_height: int,
        retry_limit: int,
    ) -> tuple[np.ndarray, Any, np.ndarray] | None:
        # 1. Base font (variant when bold/italic requested and available).
        if style.bold or style.italic:
            desired: set[str] = set()
            if style.bold:
                desired.add("bold")
            if style.italic:
                desired.add("italic")
            path = self.font_manager.random_font_path_with_style(text, desired)
            variant = None
            if path is not None:
                if self.font_size_mode == "proportional":
                    size = max(8, round(target_height * sample_font_scale(self._cfg)))
                else:
                    size = random.choice([28, 32, 36, 40, 44, 48])
                variant = self.font_manager.get_font_by_path_and_size(path, size)
            if path is not None and variant is not None and self._is_text_supported(variant, text):
                font = variant
                # A variant may satisfy only part of the request (e.g. bold-only
                # fallback when bold+italic was requested): drop the styles the
                # chosen font does not actually carry so metadata stays truthful.
                chosen = self.font_manager._style_tags(path)
                if style.bold and "bold" not in chosen:
                    style.bold = False
                if style.italic and "italic" not in chosen:
                    style.italic = False
            else:
                style.bold = False
                style.italic = False
                font = self._select_font(text, target_height, retry_limit)
                if font is None:
                    return None
        else:
            font = self._select_font(text, target_height, retry_limit)
            if font is None:
                return None

        # 1b. "huge"/"tiny" effects resize the chosen font relative to itself,
        # regardless of which branch above picked it (variant or plain).
        if style.effect in _SIZE_EFFECTS:
            font_path = getattr(font, "path", None)
            if font_path is not None:
                cur_size = int(getattr(font, "size", 28))
                mult = (
                    random.uniform(1.6, 2.3)
                    if style.effect == "huge"
                    else random.uniform(0.35, 0.55)
                )
                new_size = max(8, min(400, round(cur_size * mult)))
                resized = self.font_manager.get_font_by_path_and_size(font_path, new_size)
                if resized is not None:
                    font = resized

        if not self._is_text_supported(font, text):
            return None
        base_size = int(getattr(font, "size", 28))
        try:
            ascent, descent = font.getmetrics()
        except Exception:
            ascent, descent = font.getbbox(text)[3], 0

        # 2. Run layout.
        runs = self._build_deco_runs(text, font, ascent, base_size, style)
        widths = [self._measurement_draw.textlength(seg, font=fnt) for seg, fnt, _ in runs]
        total_w = round(sum(widths))
        underline_th = max(1, base_size // 15)

        # 3. Vertical extent relative to the shared baseline.
        rel_top = 0
        rel_bottom = 0
        for (seg, fnt, dy), _w in zip(runs, widths, strict=True):
            bbox = fnt.getbbox(seg)
            try:
                run_ascent, _run_descent = fnt.getmetrics()
            except Exception:
                run_ascent = bbox[3]
            rel_top = min(rel_top, dy + bbox[1] - run_ascent)
            rel_bottom = max(rel_bottom, dy + bbox[3] - run_ascent)
        if style.underline:
            rel_bottom = max(rel_bottom, descent + 2 + underline_th)

        # 4. Canvas sizing (never clips); effects that draw outside the glyph
        # ink (blur halos, offset copies, strokes) get extra margin.
        effect_margin = self._effect_margin(style.effect, base_size)
        padding_x = (random.randint(10, 30) if augment else 20) + effect_margin
        padding_y = (random.randint(5, 15) if augment else 10) + effect_margin
        img_w = max(1, total_w + padding_x * 2)
        img_h = max(1, round((rel_bottom - rel_top) + padding_y * 2))

        bg_color, text_color = self._sample_bg_and_text_colors(augment)
        if style.color and self._pil_mode == "RGB":
            fill = self._sample_deco_color(bg_color)
        else:
            fill = text_color

        img = Image.new(self._pil_mode, (img_w, img_h), color=bg_color)
        draw = ImageDraw.Draw(img)
        baseline_y = padding_y - rel_top + (random.randint(-2, 2) if augment else 0)
        start_x = padding_x + (random.randint(-3, 3) if augment else 0)

        run_positions: list[tuple[str, Any, tuple[int | float, int]]] = []
        cursor_x = start_x
        for (seg, fnt, dy), w in zip(runs, widths, strict=True):
            try:
                run_ascent, _ = fnt.getmetrics()
            except Exception:
                run_ascent = fnt.getbbox(seg)[3]
            run_positions.append((seg, fnt, (cursor_x, round(baseline_y + dy - run_ascent))))
            cursor_x += w

        # 5. Draw the line, dispatching on the sampled effect (if any).
        effect = style.effect
        if effect == "background":
            box_color = self._contrast_color(fill)
            pad = max(3, round(base_size * 0.12))
            draw.rectangle(
                [
                    start_x - pad,
                    baseline_y + rel_top - pad,
                    start_x + total_w + pad,
                    baseline_y + rel_bottom + pad,
                ],
                fill=box_color,
            )
            for seg, fnt, pos in run_positions:
                draw.text(pos, seg, font=fnt, fill=fill)
        elif effect in ("outline", "hollow"):
            stroke_w = max(1, round(base_size * 0.07))
            interior = fill if effect == "outline" else bg_color
            stroke_color = self._contrast_color(fill) if effect == "outline" else fill
            for seg, fnt, pos in run_positions:
                draw.text(
                    pos,
                    seg,
                    font=fnt,
                    fill=interior,
                    stroke_width=stroke_w,
                    stroke_fill=stroke_color,
                )
        elif effect == "transparent":
            alpha = random.uniform(0.4, 0.7)
            blended = self._lerp_color(bg_color, fill, alpha)
            for seg, fnt, pos in run_positions:
                draw.text(pos, seg, font=fnt, fill=blended)
        elif effect in _MASK_EFFECTS:
            mask = Image.new("L", (img_w, img_h), 0)
            mask_draw = ImageDraw.Draw(mask)
            for seg, fnt, pos in run_positions:
                mask_draw.text(pos, seg, font=fnt, fill=255)
            self._composite_mask_effect(img, mask, effect, fill, bg_color, base_size)
        else:
            for seg, fnt, pos in run_positions:
                draw.text(pos, seg, font=fnt, fill=fill)

        # Generate glyph_mask for decorated text (ink = 255, background = 0, no underlines/background boxes)
        glyph_mask_img = Image.new("L", (img_w, img_h), 0)
        glyph_mask_draw = ImageDraw.Draw(glyph_mask_img)
        for seg, fnt, pos in run_positions:
            glyph_mask_draw.text(pos, seg, font=fnt, fill=255)
        glyph_mask = np.array(glyph_mask_img)

        if style.underline:
            y_ul = baseline_y + descent + 2
            draw.line([(start_x, y_ul), (start_x + total_w, y_ul)], fill=fill, width=underline_th)

        return np.array(img), font, glyph_mask

    def _render_clean_canvas(
        self,
        text: str,
        font: Any,
        augment: bool,
        has_khmer: bool = False,
        target_height: int | None = None,
    ) -> tuple[np.ndarray, int, np.ndarray] | None:
        """Render text on a clean canvas (no augmentation)."""
        try:
            bbox = font.getbbox(text, **self._shaping_kwargs)
            text_w = bbox[2] - bbox[0]
            text_h = bbox[3] - bbox[1]
            offset_y = -bbox[1]
        except Exception as exc:
            if self._cfg.multilingual:
                self.last_rejection = f"RAQM measurement failed: {exc}"
                return None
            text_w, text_h = font.getmask(text).size
            offset_y = 0

        padding_x = random.randint(10, 30) if augment else 20
        if self.vertical_padding_mode == "random" and target_height:
            ratio = sample_vertical_padding_ratio(self._cfg)
            padding_y = max(1, round(target_height * ratio))
        else:
            padding_y = random.randint(5, 15) if augment else 10
        img_w = max(1, text_w + padding_x * 2)
        img_h = max(1, text_h + padding_y * 2)

        bg_color, text_color = self._sample_bg_and_text_colors(augment)

        img = Image.new(self._pil_mode, (img_w, img_h), color=bg_color)
        draw = ImageDraw.Draw(img)
        mask_img = Image.new("L", (img_w, img_h), color=0)
        mask_draw = ImageDraw.Draw(mask_img)

        x = padding_x + (random.randint(-3, 3) if augment else 0)
        y = padding_y + offset_y + (random.randint(-2, 2) if augment else 0)
        if self._cfg.multilingual:
            x -= bbox[0]
        draw.text((x, y), text, font=font, fill=text_color, **self._shaping_kwargs)
        mask_draw.text((x, y), text, font=font, fill=255, **self._shaping_kwargs)

        img_array = np.array(img)
        mask_array = np.array(mask_img)
        # Return bg as a scalar for compatibility; use 0th channel for RGB
        bg_scalar = bg_color if isinstance(bg_color, int) else bg_color[0]
        return img_array, bg_scalar, mask_array

    # Mixed-font rendering

    @staticmethod
    def _split_text_into_spans(text: str) -> list[tuple[str, str]]:
        """Split text into contiguous script spans."""
        if not text:
            return []

        def _char_script(c: str) -> str:
            cp = ord(c)
            if (0x1780 <= cp <= 0x17FF) or (0x19E0 <= cp <= 0x19FF):
                return "khmer"
            if (0x41 <= cp <= 0x5A) or (0x61 <= cp <= 0x7A) or (0x30 <= cp <= 0x39):
                return "english"
            return "other"

        spans: list[tuple[str, str]] = []
        cur_script = _char_script(text[0])
        cur_buf = text[0]
        for ch in text[1:]:
            s = _char_script(ch)
            if s == "other" or s == cur_script:
                cur_buf += ch
            else:
                spans.append((cur_buf, cur_script))
                cur_script = s
                cur_buf = ch
        spans.append((cur_buf, cur_script))
        return spans

    def _render_mixed_font(
        self, text: str, augment: bool, has_khmer: bool
    ) -> tuple[np.ndarray, Any, list[str]] | None:
        """Render with per-span font selection for mixed Khmer/English text."""
        spans = (
            _ra.split_text_spans(text) if _ra.HAS_RUST_ACCEL else self._split_text_into_spans(text)
        )
        if len(spans) <= 1:
            return None

        scripts_present = {s for _, s in spans if s != "other"}
        if len(scripts_present) <= 1:
            return None

        first_script = next((s for _, s in spans if s != "other"), "khmer")
        result = self.font_manager.get_random_font_for_script(first_script)
        if result[0] is None or result[1] is None:
            return None
        base_font, base_size = result

        padding_x = random.randint(10, 30) if augment else 20
        padding_y = random.randint(5, 15) if augment else 10
        bg_color, text_color = self._sample_bg_and_text_colors(augment)

        # Measure spans
        span_texts: list[str] = []
        span_fonts: list[Any] = []
        span_bboxes: list[tuple[int, int, int, int]] = []
        span_ascents: list[int] = []
        for span_text, script in spans:
            if script == "other" or script == first_script:
                font = base_font
            else:
                alt_result = self.font_manager.get_random_font_for_script(script)
                if alt_result[0] is None:
                    return None
                alt_font, _ = alt_result
                alt_path = getattr(alt_font, "path", None)
                if alt_path:
                    sized = self.font_manager.get_font_by_path_and_size(alt_path, base_size)
                    font = sized if sized is not None else alt_font
                else:
                    font = alt_font

            if not self._is_text_supported(font, span_text):
                return None

            try:
                bbox = font.getbbox(span_text)
            except Exception:
                try:
                    w, h = font.getmask(span_text).size
                    bbox = (0, 0, w, h)
                except Exception:
                    return None

            try:
                ascent, _descent = font.getmetrics()
            except Exception:
                ascent = bbox[3]

            span_texts.append(span_text)
            span_fonts.append(font)
            span_bboxes.append(bbox)
            span_ascents.append(ascent)

        total_text_w = sum(b[2] - b[0] for b in span_bboxes)
        if total_text_w <= 0:
            return None

        # Align spans on a shared baseline using each font's ascent metric.
        # Top-aligning the raw ink bboxes (the old behaviour) breaks down
        # across scripts: Khmer's stacked diacritics push its bbox top much
        # higher than Latin's, so a shared bbox-top anchor leaves the Latin
        # span floating well above the Khmer baseline instead of sitting on it.
        above_baseline = [
            max(0, ascent - bbox[1]) for ascent, bbox in zip(span_ascents, span_bboxes, strict=True)
        ]
        below_baseline = [
            max(0, bbox[3] - ascent) for ascent, bbox in zip(span_ascents, span_bboxes, strict=True)
        ]
        max_above = max(above_baseline) if above_baseline else 0
        max_below = max(below_baseline) if below_baseline else 0
        if max_above + max_below <= 0:
            return None

        img_w = total_text_w + padding_x * 2
        img_h = max_above + max_below + padding_y * 2

        img = Image.new(self._pil_mode, (img_w, img_h), color=bg_color)
        draw = ImageDraw.Draw(img)
        x = padding_x + (random.randint(-3, 3) if augment else 0)
        baseline_y = padding_y + max_above + (random.randint(-2, 2) if augment else 0)

        for span_text, font, bbox, ascent in zip(
            span_texts, span_fonts, span_bboxes, span_ascents, strict=False
        ):
            draw.text((x, baseline_y - ascent), span_text, font=font, fill=text_color)
            x += bbox[2] - bbox[0]

        paths = list(dict.fromkeys(str(f.path) for f in span_fonts if getattr(f, "path", None)))
        return np.array(img), base_font, paths

    # Font selection

    def eligible_font_paths(self, text: str) -> list[str]:
        """All cmap-eligible whole-line faces, independent of random retries."""
        paths = sorted({entry[0] for entry in self.font_manager._pool_for(text)})
        eligible = []
        reason = "selected font pool is empty"
        for path in paths:
            error = coverage_error(path, text, 0)
            if error is None:
                eligible.append(path)
            else:
                reason = error
        self.last_rejection = None if eligible else reason
        return eligible

    def is_line_eligible(self, text: str) -> bool:
        """Check the coverage policy used by the configured rendering path."""
        if not self._cfg.cluster_font_fallback:
            return bool(self.eligible_font_paths(text))
        paths = sorted({entry[0] for entry in self.font_manager._pool_for(text)})
        self.last_rejection = check_cluster_fallback_coverage(text, paths)
        return self.last_rejection is None

    def _select_font(self, text: str, target_height: int, retry_limit: int) -> Any | None:
        """Pick a font for *text*, sized proportionally to *target_height* when configured."""
        if self._cfg.multilingual:
            paths = self.eligible_font_paths(text)
            random.shuffle(paths)
            for path in paths:
                size = (
                    max(8, round(target_height * sample_font_scale(self._cfg)))
                    if self.font_size_mode == "proportional"
                    else random.choice(self.font_manager._STANDARD_SIZES)
                )
                candidate = self.font_manager.get_font_by_path_and_size(path, size)
                if candidate is not None and self._is_text_supported(candidate, text):
                    return candidate
            self.last_rejection = self.last_rejection or "no loadable font covers the whole line"
            return None
        if self.font_size_mode == "proportional":
            pool = self.font_manager._pool_for(text)
            if not pool:
                return None
            for _ in range(retry_limit):
                scale = sample_font_scale(self._cfg)
                desired_size = max(8, round(target_height * scale))
                font_path, _, _ = random.choice(pool)
                candidate = self.font_manager.get_font_by_path_and_size(font_path, desired_size)
                if candidate is not None and self._is_text_supported(candidate, text):
                    return candidate
            return None

        for _ in range(retry_limit):
            candidate = self.font_manager.get_random_font(text)
            if candidate and self._is_text_supported(candidate, text):
                return candidate
        return None

    def _sample_target_height(self) -> int:
        return sample_line_height(self._cfg)

    # Main render entrypoint

    def render(
        self,
        text: str,
        augment: bool = True,
        specific_font: Any = None,
        retry_limit: int = 10,
    ) -> np.ndarray | None:
        """Render text to an image.

        Returns a grayscale HxW uint8 array, or None if rendering fails.
        """
        clean = self._render_clean(text, augment, specific_font, retry_limit)
        return clean[0] if clean is not None else None

    def render_clean_with_meta(
        self,
        text: str,
        specific_font: Any = None,
        retry_limit: int = 10,
    ) -> tuple[np.ndarray, int, dict[str, Any]] | None:
        """Render *text* on a clean canvas (no augmentation) plus metadata.

        The image is the same clean canvas used by the generation pipeline
        before augmentation; layout composition uses it so annotations stay
        line-level and untransformed. Returns ``(image, target_height, meta)``
        or ``None`` when no font can render the line.
        """
        return self._render_clean(text, False, specific_font, retry_limit)

    def _render_clean(
        self,
        text: str,
        augment: bool,
        specific_font: Any,
        retry_limit: int,
    ) -> tuple[np.ndarray, int, dict[str, Any]] | None:
        """Render text on a clean canvas at a sampled target height.

        Returns `(image, target_height, metadata)` where *metadata* carries
        best-effort font info for the optional metadata sidecar, or `None` if
        rendering fails.
        """
        target_height = self._sample_target_height()

        if specific_font:
            font = self.font_manager.get_font_by_ref(specific_font)
            if font is None or not self._is_text_supported(font, text):
                return None
        else:
            style = self._sample_decorations(text)
            if style.active:
                dec_res = self._render_decorated(text, style, augment, target_height, retry_limit)
                if dec_res is not None:
                    deco_img, deco_font, deco_mask = dec_res
                    img, mask = self._resize_image_and_mask(deco_img, deco_mask, target_height)
                    meta = {
                        "font": getattr(deco_font, "path", None),
                        "font_size": getattr(deco_font, "size", None),
                        "decorations": self._deco_names(style),
                        "glyph_mask": mask,
                    }
                    meta["fonts"] = [meta["font"]] if meta["font"] else []
                    return img, target_height, meta
            # Cluster-aware font fallback
            if self._cfg.cluster_font_fallback:
                clusters = split_grapheme_clusters(text)
                size = (
                    max(8, round(target_height * sample_font_scale(self._cfg)))
                    if self.font_size_mode == "proportional"
                    else random.choice(self.font_manager._STANDARD_SIZES)
                )
                pool_paths = sorted({entry[0] for entry in self.font_manager._pool_for(text)})
                random.shuffle(pool_paths)
                primary_font = None
                fallback_fonts = []
                for p in pool_paths:
                    f = self.font_manager.get_font_by_path_and_size(p, size)
                    if f is not None:
                        if primary_font is None:
                            primary_font = f
                        else:
                            fallback_fonts.append(f)
                if primary_font is not None:
                    cluster_runs = find_fallback_fonts_for_clusters(clusters, primary_font, fallback_fonts)
                    if not cluster_runs:
                        self.last_rejection = "font pool cannot cover every grapheme cluster"
                        return None
                    if len(cluster_runs) == 1:
                        font = cluster_runs[0][1]
                    else:
                        visual_runs = resolve_bidi_runs(text, cluster_runs, self._cfg.direction)
                        run_bboxes: list[tuple[int, int, int, int]] = []
                        run_ascents: list[int] = []
                        for run_text, run_font, run_direction in visual_runs:
                            try:
                                bbox = run_font.getbbox(run_text, **{**self._shaping_kwargs, "direction": run_direction})
                            except Exception:
                                bbox = (0, 0, run_font.getmask(run_text).size[0], run_font.getmask(run_text).size[1])
                            try:
                                ascent, _ = run_font.getmetrics()
                            except Exception:
                                ascent = bbox[3]
                            run_bboxes.append(bbox)
                            run_ascents.append(ascent)

                        above = [ascent - bbox[1] for ascent, bbox in zip(run_ascents, run_bboxes, strict=True)]
                        below = [bbox[3] - ascent for ascent, bbox in zip(run_ascents, run_bboxes, strict=True)]
                        max_above = max(above) if above else 0
                        max_below = max(below) if below else 0
                        total_text_w = sum(bbox[2] - bbox[0] for bbox in run_bboxes)
                        if total_text_w <= 0:
                            self.last_rejection = "font runs have no visible width"
                            return None
                        if total_text_w > 0:
                            padding_x = random.randint(10, 30) if augment else 20
                            if self.vertical_padding_mode == "random" and target_height:
                                ratio = sample_vertical_padding_ratio(self._cfg)
                                padding_y = max(1, round(target_height * ratio))
                            else:
                                padding_y = random.randint(5, 15) if augment else 10

                            img_w = max(1, total_text_w + padding_x * 2)
                            img_h = max(1, max_above + max_below + padding_y * 2)

                            bg_color, text_color = self._sample_bg_and_text_colors(augment)
                            img_pil = Image.new(self._pil_mode, (img_w, img_h), color=bg_color)
                            draw_pil = ImageDraw.Draw(img_pil)
                            mask_pil = Image.new("L", (img_w, img_h), color=0)
                            mask_draw_pil = ImageDraw.Draw(mask_pil)

                            cur_x = padding_x + (random.randint(-3, 3) if augment else 0)
                            baseline_y = padding_y + max_above + (random.randint(-2, 2) if augment else 0)

                            for (run_text, run_font, run_direction), bbox, ascent in zip(
                                visual_runs, run_bboxes, run_ascents, strict=True
                            ):
                                pos = (cur_x - bbox[0], baseline_y - ascent)
                                kwargs: dict[str, Any] = {**self._shaping_kwargs, "direction": run_direction}
                                draw_pil.text(pos, run_text, font=run_font, fill=text_color, **kwargs)
                                mask_draw_pil.text(pos, run_text, font=run_font, fill=255, **kwargs)
                                cur_x += bbox[2] - bbox[0]

                            img, mask = self._resize_image_and_mask(
                                np.array(img_pil), np.array(mask_pil), target_height
                            )
                            meta = {
                                "font": getattr(primary_font, "path", None),
                                "font_size": getattr(primary_font, "size", None),
                                "fonts": list(dict.fromkeys(getattr(f, "path", None) for _, f in cluster_runs)),
                                "glyph_mask": mask,
                            }
                            return img, target_height, meta

                else:
                    self.last_rejection = "selected font pool has no loadable fonts"
                    return None
            else:
                font = self._select_font(text, target_height, retry_limit)
        if font is None:
            return None

        has_khmer = any("ក" <= c <= "៿" for c in text)

        # Try mixed-font rendering
        if (
            not specific_font
            and self.mixed_font_prob > 0.0
            and random.random() < self.mixed_font_prob
        ):
            mixed_result = self._render_mixed_font(text, augment, has_khmer)
            if mixed_result is not None:
                mixed_img, mixed_font, mixed_paths = mixed_result
                img = self._resize_to_target(mixed_img, target_height)
                meta = {
                    "font": getattr(mixed_font, "path", None),
                    "font_size": getattr(mixed_font, "size", None),
                    "fonts": mixed_paths,
                }
                return img, target_height, meta

        result = self._render_clean_canvas(text, font, augment, has_khmer, target_height)
        if result is None:
            return None
        img_array, _, mask_array = result

        img, mask = self._resize_image_and_mask(img_array, mask_array, target_height)
        meta = {
            "font": getattr(font, "path", None),
            "font_size": getattr(font, "size", None),
            "glyph_mask": mask,
        }
        meta["fonts"] = [meta["font"]] if meta["font"] else []
        return img, target_height, meta

    @staticmethod
    def _measure_line_ink_height(img: np.ndarray) -> int:
        """Visible line-ink extent on a known white, undecorated render.

        Count the inclusive row span of pixels darker than 128 after output
        resizing. This excludes faint interpolation fringes and padding. It is
        a line extent, not the height of the smallest glyph or a font size.
        Never use this estimator on arbitrary backgrounds or decorated text.
        """
        ink = np.any(img < 128, axis=2) if img.ndim == 3 else img < 128
        rows = np.flatnonzero(np.any(ink, axis=1))
        return int(rows[-1] - rows[0] + 1) if rows.size else 0

    def _augmentation_allowed(self, method_name: str, text_height: int | None) -> bool:
        minimum = max(
            self._cfg.min_text_height_for_augmentation,
            self._cfg.min_glyph_height_for_augmentation,
        )
        return (
            minimum == 0
            or method_name not in TEXT_HEIGHT_GUARDED_METHODS
            or (text_height is not None and text_height >= minimum)
        )

    def _augmentation_text_height(self, clean: np.ndarray, meta: dict[str, Any]) -> int | None:
        min_guard = max(
            self._cfg.min_text_height_for_augmentation,
            self._cfg.min_glyph_height_for_augmentation,
        )
        if min_guard == 0:
            return None

        glyph_mask = meta.get("glyph_mask")
        if glyph_mask is not None and isinstance(glyph_mask, np.ndarray):
            active_rows = np.flatnonzero(np.any(glyph_mask > 0, axis=1))
            return int(active_rows[-1] - active_rows[0] + 1) if active_rows.size else 0

        # Effects/underlines can inflate image ink independently of glyph size.
        # Until those paths carry a glyph mask, conservatively treat as unknown.
        if "decorations" in meta:
            return None
        return self._measure_line_ink_height(clean)
    def render_with_one_augmentation(
        self,
        text: str,
        enabled_methods: list[tuple[str, AugMethodConfig]],
        specific_font: Any = None,
        retry_limit: int = 10,
    ) -> tuple[str, np.ndarray, dict[str, Any]] | None:
        """Render text to a clean canvas, then apply exactly one augmentation.

        The augmentation method is chosen probabilistically from *enabled_methods* weighted by each method's `prob` field.
        Returns `(method_name, image, metadata)` or `None` if rendering fails or no method is selected.
        """
        clean_result = self._render_clean(text, False, specific_font, retry_limit)
        if clean_result is None:
            return None
        clean, target_height, meta = clean_result

        text_height = self._augmentation_text_height(clean, meta)
        if self._cfg.clean_prob > 0 and random.random() < self._cfg.clean_prob:
            return (
                "clean",
                clean,
                {
                    **meta,
                    "width": int(clean.shape[1]),
                    "height": int(clean.shape[0]),
                    "augmentation": "clean",
                    "augmentation_intensity": None,
                    "text_height": text_height,
                    "augmentation_reason": "clean_probability",
                },
            )
        # Filter before sampling either the method or its intensity.
        methods = [
            (n, c)
            for n, c in enabled_methods
            if c.enabled and self._augmentation_allowed(n, text_height)
        ]
        if not methods:
            if (
                self._cfg.min_text_height_for_augmentation > 0
                or self._cfg.min_glyph_height_for_augmentation > 0
                or self._cfg.multilingual
            ):
                meta = {
                    **meta,
                    "width": int(clean.shape[1]),
                    "height": int(clean.shape[0]),
                    "augmentation": "clean",
                    "augmentation_intensity": None,
                    "text_height": text_height,
                    "augmentation_reason": "no_eligible_method",
                }
                return "clean", clean, meta
            return None

        names = [n for n, _ in methods]
        weights = [c.prob for _, c in methods]
        total_weight = sum(weights)
        if total_weight <= 0.0:
            return None

        # Normalize and pick one
        r = random.random() * total_weight
        cumulative = 0.0
        chosen_name = names[0]
        chosen_cfg = methods[0][1]
        for name, cfg in methods:
            cumulative += cfg.prob
            if r <= cumulative:
                chosen_name = name
                chosen_cfg = cfg
                break

        intensity = chosen_cfg.sample_intensity()
        detected_script = detect_script(text)
        intensity = scale_intensity_for_script(
            intensity, detected_script, self._cfg.script_intensity_scales, chosen_name,
            font=meta.get("font"), font_scales=self._cfg.font_intensity_scales,
        )
        aug_img = self._apply_augmentation(
            clean,
            chosen_name,
            intensity,
            target_height,
            text_height=text_height,
            method_cfg=chosen_cfg,
        )
        if aug_img is None:
            return None

        meta = {
            **meta,
            "width": int(aug_img.shape[1]),
            "height": int(aug_img.shape[0]),
            "augmentation": chosen_name,
            "augmentation_intensity": intensity,
            "text_height": text_height,
            "augmentation_reason": "weighted_selection",
        }
        return chosen_name, aug_img, meta

    def render_with_augmentations(
        self,
        text: str,
        enabled_methods: list[tuple[str, AugMethodConfig]],
        retry_limit: int = 10,
    ) -> list[tuple[str, np.ndarray, dict[str, Any]]]:
        """Render text to a clean canvas, then produce one image per enabled method.

        Returns a list of `(method_name, image_array, metadata)` tuples.
        Each image has exactly one augmentation applied.
        """
        clean_result = self._render_clean(text, False, None, retry_limit)
        if clean_result is None:
            return []
        clean, target_height, meta = clean_result

        text_height = self._augmentation_text_height(clean, meta)
        results: list[tuple[str, np.ndarray, dict[str, Any]]] = []
        for method_name, method_cfg in enabled_methods:
            if not method_cfg.enabled or not self._augmentation_allowed(method_name, text_height):
                continue

            intensity = method_cfg.sample_intensity()
            detected_script = detect_script(text)
            intensity = scale_intensity_for_script(
                intensity, detected_script, self._cfg.script_intensity_scales, method_name,
                font=meta.get("font"), font_scales=self._cfg.font_intensity_scales,
            )
            aug_img = self._apply_augmentation(
                clean,
                method_name,
                intensity,
                target_height,
                text_height=text_height,
                method_cfg=method_cfg,
            )
            if aug_img is not None:
                sample_meta = {
                    **meta,
                    "width": int(aug_img.shape[1]),
                    "height": int(aug_img.shape[0]),
                }
                results.append((method_name, aug_img, sample_meta))

        if (
            not results
            and self._cfg.min_text_height_for_augmentation > 0
            and not any(
                c.enabled and self._augmentation_allowed(n, text_height) for n, c in enabled_methods
            )
        ):
            sample_meta = {**meta, "width": int(clean.shape[1]), "height": int(clean.shape[0])}
            results.append(("clean", clean, sample_meta))
        return results

    def _apply_augmentation(
        self,
        img: np.ndarray,
        method_name: str,
        intensity: float,
        target_height: int | None = None,
        *,
        text_height: int | None = None,
        method_cfg: AugMethodConfig | None = None,
    ) -> np.ndarray | None:
        """Apply one method, enforcing the guard before optional native dispatch.

        Any method-specific fields on *method_cfg* beyond ``prob``/``min``/
        ``max`` are forwarded to the augmentation function as keyword
        arguments. Base ``AugMethodConfig`` instances carry no extra fields,
        so every pre-existing method is called exactly as before.
        """
        if not self._augmentation_allowed(method_name, text_height):
            return None
        aug_fn = AUG_METHODS.get(method_name)
        if aug_fn is None:
            return None
        if self._cfg.seed is not None and aug_fn in _RUST_ACCEL_FUNCTIONS:
            aug_fn = PYTHON_AUG_METHODS.get(method_name, aug_fn)

        method_kwargs: dict[str, Any] = {}
        # Duck-typed config objects (the public `augment_image` API accepts
        # plain objects with `enabled`/`sample_intensity`) carry no dataclass
        # fields; they get no knobs instead of aborting generation.
        if method_cfg is not None and is_dataclass(method_cfg):
            method_kwargs = {
                f.name: getattr(method_cfg, f.name)
                for f in fields(method_cfg)
                if f.name not in ("prob", "min", "max")
            }

        try:
            if method_name in _RGB_PREFERRED_METHODS and img.ndim == 2:
                # Grayscale image + RGB-requiring method: convert, augment, convert back
                rgb = cv2.cvtColor(img, cv2.COLOR_GRAY2RGB)
                result = aug_fn(rgb, intensity, **method_kwargs)
                if result is not None and result.ndim == 3:
                    result = cv2.cvtColor(result, cv2.COLOR_RGB2GRAY)
            else:
                # RGB image or method works on any channel count. AUG_METHODS
                # entries never mutate their input in place -- native Rust
                # bindings take it as an immutable slice, and the pure-Python
                # fallbacks that need scratch space copy internally (e.g.
                # apply_salt_pepper) -- so no defensive copy is needed here.
                result = aug_fn(img, intensity, **method_kwargs)

            return self._resize_to_target(result, target_height)
        except Exception as exc:
            _LOGGER.warning("augmentation %r failed: %s", method_name, exc)
            return None

    # Augment existing image (image-dir mode)

    def augment_image(
        self,
        img_array: np.ndarray,
        enabled_methods: list[tuple[str, AugMethodConfig]],
        mask: np.ndarray | None = None,
        script: str | None = None,
        font: str | None = None,
    ) -> list[tuple[str, np.ndarray]]:
        """Apply isolated augmentations to an existing image.

        Existing images have unknown glyph height unless an explicit binary *mask*
        is provided. If *mask* is supplied, glyph height is computed from the mask.
        Returns one image per eligible method, or clean when none are eligible.
        """
        text_height: int | None = None
        if mask is not None and isinstance(mask, np.ndarray):
            active_rows = np.flatnonzero(np.any(mask > 0, axis=1))
            text_height = int(active_rows[-1] - active_rows[0] + 1) if active_rows.size else 0

        min_guard = max(
            self._cfg.min_text_height_for_augmentation,
            self._cfg.min_glyph_height_for_augmentation,
        )

        results: list[tuple[str, np.ndarray]] = []
        for method_name, method_cfg in enabled_methods:
            if not method_cfg.enabled or not self._augmentation_allowed(method_name, text_height):
                continue

            intensity = method_cfg.sample_intensity()
            intensity = scale_intensity_for_script(
                intensity, script, self._cfg.script_intensity_scales, method_name,
                font=font, font_scales=self._cfg.font_intensity_scales,
            )
            aug_img = self._apply_augmentation(
                img_array,
                method_name,
                intensity,
                text_height=text_height,
                method_cfg=method_cfg,
            )
            if aug_img is not None:
                results.append((method_name, aug_img))

        if (
            not results
            and min_guard > 0
            and not any(
                c.enabled and self._augmentation_allowed(n, text_height) for n, c in enabled_methods
            )
        ):
            results.append(("clean", img_array.copy()))
        return results

    # Resize to target dimensions

    def _resize_to_target(self, img: np.ndarray, target_height: int | None = None) -> np.ndarray:
        """Resize image to target height, optionally to fixed width.

        *target_height* defaults to `self.image_height` (the fixed-mode canvas
        height); callers on the variable-height path pass the per-sample
        sampled height instead. Scaling (never cropping) the whole canvas to
        this height is what keeps glyphs from ever being clipped: the drawn
        text always fits inside its clean canvas by construction, and a
        uniform resize preserves that.
        """
        return self._resize_image_and_mask(img, None, target_height)[0]

    def _resize_image_and_mask(
        self, img: np.ndarray, mask: np.ndarray | None, target_height: int | None = None
    ) -> tuple[np.ndarray, np.ndarray | None]:
        """Apply the same resize and sampled placement to pixels and glyph coverage."""
        h, w = img.shape[:2]
        if h <= 0:
            return img, mask

        th = target_height if target_height is not None else self.image_height
        scale = th / h
        new_w = max(1, round(w * scale))
        img = cv2.resize(img, (new_w, th), interpolation=cv2.INTER_LINEAR)
        if mask is not None:
            mask = cv2.resize(mask, (new_w, th), interpolation=cv2.INTER_NEAREST)

        if self.image_width is None:
            return img, mask

        if new_w < self.image_width:
            bg_val = self._estimate_bg(img)
            border_val: tuple[float, ...] = (
                (float(bg_val),) if img.ndim == 2 else (float(bg_val),) * img.shape[2]
            )
            x_offset = 0
            if self.random_align_when_padded:
                remaining = self.image_width - new_w
                x_offset = random.choice([0, remaining // 2, remaining])
            left_pad = int(max(0, x_offset))
            right_pad = int(max(0, self.image_width - (x_offset + new_w)))
            img = cv2.copyMakeBorder(
                img,
                top=0,
                bottom=0,
                left=left_pad,
                right=right_pad,
                borderType=cv2.BORDER_CONSTANT,
                value=border_val,
            )
            if mask is not None:
                mask = cv2.copyMakeBorder(
                    mask, 0, 0, left_pad, right_pad, cv2.BORDER_CONSTANT, value=0
                )
        elif new_w > self.image_width:
            img = cv2.resize(img, (self.image_width, th))
            if mask is not None:
                mask = cv2.resize(mask, (self.image_width, th), interpolation=cv2.INTER_NEAREST)

        return img, mask

    @staticmethod
    def _estimate_bg(img: np.ndarray) -> int:
        """Estimate background color from border."""
        gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
        border = np.concatenate((gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]))
        return int(np.median(border))
