"""Rust acceleration backend for ocr-foundry.

This module wraps the native `_rust_accel` extension (built via maturin/PyO3).
If the native extension is unavailable, Python augmentation and text splitting fallbacks are used.

Usage::

    from ocr_foundry._rust_accel import (
        apply_sauvola, apply_blur,
        split_text_spans,
        estimate_bg,
        HAS_RUST_ACCEL,
    )
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import numpy as np

from ._khnormal import normalize_khmer as _normalize_khmer_python

if TYPE_CHECKING:
    from collections.abc import Callable

_LOGGER = logging.getLogger("ocr_foundry._rust_accel")

# Try to load the native Rust extension

_native: Any = None

try:
    import _rust_accel as _native

    HAS_RUST_ACCEL = True
except ImportError:
    HAS_RUST_ACCEL = False
    _LOGGER.info("Rust extension not available, using pure-Python fallbacks.")


def _log_available() -> None:
    if HAS_RUST_ACCEL:
        try:
            ver: str = getattr(_native, "__version__", "unknown")
        except Exception:
            ver = "unknown"
        _LOGGER.info("Rust acceleration enabled (native _rust_accel v%s)", ver)
    else:
        _LOGGER.info("Rust acceleration NOT available.")


# Augmentation functions

# Each entry: (function_name, has_rgb_variant)
_AUG_FUNCTIONS: list[tuple[str, bool]] = [
    ("apply_sauvola", False),
    ("apply_geo_warp", False),
    ("apply_vertical_crop", False),
    ("apply_blur", False),
    ("apply_salt_pepper", False),
    ("apply_background_texture", False),
    ("apply_jpeg_compression", False),
    ("apply_rotation", True),
    ("apply_lowdpi", False),
    ("apply_oversample", False),
    ("apply_perspective", False),
    ("apply_elastic", False),
    ("apply_random_crop", False),
    ("apply_online_blur", False),
    ("apply_online_noise", False),
    ("apply_reverse", True),
    ("apply_brightness_contrast", True),
    ("apply_pixelation", False),
    ("apply_gradient_illumination", False),
    ("apply_morphological", False),
    ("apply_anisotropic_dilation", False),
    ("apply_hsv", True),  # RGB-only in Rust
]


def _get_rust_aug_fn(name: str) -> Callable[..., Any] | None:
    """Return the native Rust augmentation function by name, or None."""
    if not HAS_RUST_ACCEL:
        return None
    assert _native is not None
    return getattr(_native, f"{name}_rust", None)


def _make_aug_fallback(name: str) -> Callable[..., Any]:
    """Create a fallback that delegates to the Python augmentation module."""

    def _fallback(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
        from ocr_foundry.augmentation import AUG_METHODS

        fn = AUG_METHODS.get(name)
        if fn is None:
            return img
        return fn(img, intensity, **kwargs)

    _fallback.__name__ = name
    _fallback.__qualname__ = name
    return _fallback


def _export_aug_functions() -> None:
    """Populate the module globals with augmentation functions.

    For each augmentation method, the Rust variant is preferred when available;
    otherwise the pure-Python fallback is used.

    Grayscale-only methods dispatch directly.
    Methods with an RGB variant (`brightness_contrast`, `hsv`) are wrapped to handle both grayscale and RGB input arrays.
    """
    g = globals()

    for name, has_rgb in _AUG_FUNCTIONS:
        rust_fn = _get_rust_aug_fn(name)
        rust_rgb_fn: Callable[..., Any] | None = (
            _get_rust_aug_fn(f"{name}_rgb") if has_rgb else None
        )

        if has_rgb and HAS_RUST_ACCEL and (rust_fn is not None or rust_rgb_fn is not None):
            # Wrap to auto-detect channel count and dispatch.
            # Rust RGB functions return flat (h, w*3) 2D arrays; reshape to (h, w, 3).
            _gray_fn = rust_fn
            _rgb_fn = rust_rgb_fn

            # Capture the fallback factory by value so we can safely delete it later
            _fallback_factory = _make_aug_fallback

            def _make_rgb_wrapper(
                gray_fn: Callable[..., Any] | None,
                rgb_fn: Callable[..., Any] | None,
                fallback_name: str,
                fallback_factory: Callable[..., Any],
            ) -> Callable[..., Any]:
                def _wrapper(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
                    if img.ndim == 3 and img.shape[2] == 3:
                        if rgb_fn is not None:
                            h, w = img.shape[:2]
                            result = rgb_fn(img, intensity)
                            # Rust RGB fns return flat (h, w*3); reshape to (h, w, 3)
                            if result.ndim == 2 and result.shape[1] == w * 3:
                                return result.reshape(h, w, 3)
                            return result
                        if gray_fn is not None:
                            channels = [
                                gray_fn(np.ascontiguousarray(img[:, :, c]), intensity)
                                for c in range(3)
                            ]
                            return np.stack(channels, axis=-1)
                        return fallback_factory(fallback_name)(img, intensity)
                    if gray_fn is not None:
                        return gray_fn(img, intensity)
                    return fallback_factory(fallback_name)(img, intensity)

                return _wrapper

            g[name] = _make_rgb_wrapper(_gray_fn, _rgb_fn, name, _fallback_factory)
        elif rust_fn is not None:
            g[name] = rust_fn
        else:
            g[name] = _make_aug_fallback(name)


_export_aug_functions()

# Clean up the helpers so they don't pollute the module namespace.
# _make_aug_fallback and _AUG_FUNCTIONS are retained for closures referencing them.
del _export_aug_functions


# Text span splitting

if HAS_RUST_ACCEL:
    assert _native is not None
    split_text_spans = _native.split_text_spans  # type: ignore[assignment]
else:

    def split_text_spans(text: str) -> list[tuple[str, str]]:  # type: ignore[no-redef]
        """Split text into contiguous script spans (pure-Python fallback)."""
        from ocr_foundry.rendering import ImageRenderer

        return ImageRenderer._split_text_into_spans(text)


# Khmer syllable normalization

_normalize_khmer_native = getattr(_native, "normalize_khmer_rust", None)


def normalize_khmer(text: str, lang: str, fold_coeng_da: bool) -> str:
    if _normalize_khmer_native is not None:
        try:
            return _normalize_khmer_native(text, lang, fold_coeng_da)
        except UnicodeEncodeError:
            # Python str can contain lone surrogates, which Rust str cannot encode.
            pass
    return _normalize_khmer_python(text, lang, fold_coeng_da=fold_coeng_da)


# Utilities

if HAS_RUST_ACCEL:
    assert _native is not None
    estimate_bg = _native.estimate_bg_rust  # type: ignore[assignment]
else:

    def estimate_bg(img: np.ndarray) -> int:  # type: ignore[no-redef]
        """Estimate background colour from image border (pure-Python fallback)."""
        from ocr_foundry.augmentation import _estimate_bg

        return int(_estimate_bg(img))


# Module-level init

_log_available()
del _log_available
