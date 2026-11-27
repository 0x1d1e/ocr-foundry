"""Seeded, pointwise photometric page degradation (layout contract v4).

The effects here change pixel values only; they never move pixels, so line
labels and every annotation coordinate stay valid. They run on the final
cropped page raster, so blank margins discarded by a crop never influence
crop validation.

Randomness uses SHAKE-256 streams keyed by ``(seed, page_id, operation,
contract version)``. Python's ``hash()``, the global ``random`` module and the
numpy global generator are never touched, and each operation has its own
stream, so enabling noise cannot change mesh, font or page randomness.
"""

from __future__ import annotations

import hashlib
import math
from typing import Any

import numpy as np

from .errors import InputValidationError

STREAM_VERSION = "ocr-foundry/layout/v4"
MIN_CONTRAST = 0.75
MAX_NOISE = 8
_NOISE_BLOCK = 1 << 18  # pixels per XOF block; bounds memory for very large pages
_STRIP_PIXELS = 1 << 20


def stream_key(seed: int, page_id: str, operation: str) -> bytes:
    """Stable key naming one random stream; independent per operation and page."""
    return f"{STREAM_VERSION}/{operation}/{seed}/{page_id}".encode()


def stream_bytes(key: bytes, count: int, block: int = 0) -> bytes:
    """Deterministic bytes for ``key``; ``block`` selects an independent sub-stream."""
    return hashlib.shake_256(key + b"/block/" + str(block).encode()).digest(count)


def uniform_symmetric(seed: int, page_id: str, operation: str, count: int) -> np.ndarray:
    """``count`` float64 samples in [-1, 1], 64 bits each (platform independent)."""
    raw = np.frombuffer(stream_bytes(stream_key(seed, page_id, operation), 8 * count), "<u8")
    return raw.astype(np.float64) / float(2**64 - 1) * 2.0 - 1.0


def validate_photometric(contrast: float, noise: int) -> None:
    if isinstance(contrast, bool) or not isinstance(contrast, (int, float)):
        raise InputValidationError("page contrast must be a number")
    if not math.isfinite(contrast) or not (MIN_CONTRAST <= contrast <= 1.0):
        raise InputValidationError(f"page contrast must be finite and within [{MIN_CONTRAST}, 1]")
    if isinstance(noise, bool) or not isinstance(noise, int):
        raise InputValidationError("page noise must be an integer")
    if not (0 <= noise <= MAX_NOISE):
        raise InputValidationError(f"page noise must be an integer within [0, {MAX_NOISE}]")


def _noise_samples(seed: int, page_id: str, amplitude: int, height: int, width: int) -> np.ndarray:
    """One integer in [-amplitude, amplitude] per pixel, row-major, as int16."""
    total = height * width
    key = stream_key(seed, page_id, "photometric_noise")
    span = 2 * amplitude + 1
    out = np.empty(total, dtype=np.int16)
    for block, start in enumerate(range(0, total, _NOISE_BLOCK)):
        count = min(_NOISE_BLOCK, total - start)
        words = np.frombuffer(stream_bytes(key, 4 * count, block), "<u4").astype(np.uint64)
        # Multiply-shift range reduction: floor(u32 * span / 2**32), then recenter.
        out[start : start + count] = ((words * np.uint64(span)) >> np.uint64(32)).astype(
            np.int16
        ) - np.int16(amplitude)
    return out.reshape(height, width)


def apply_photometric(
    canvas: np.ndarray, *, contrast: float, noise: int, seed: int, page_id: str
) -> np.ndarray:
    """Return a degraded copy: contrast, then noise, round-half-up and saturate.

    ``p' = floor(255 - contrast * (255 - p) + 0.5)``; then ``p'' = clip(p' + n,
    0, 255)`` with one integer ``n`` in ``[-noise, noise]`` per pixel shared by
    all channels.
    """
    validate_photometric(contrast, noise)
    if contrast == 1.0 and noise == 0:
        return canvas
    height, width = canvas.shape[:2]
    samples = _noise_samples(seed, page_id, noise, height, width) if noise else None
    out = np.empty_like(canvas)
    rows = max(1, _STRIP_PIXELS // width)
    for y0 in range(0, height, rows):
        y1 = min(height, y0 + rows)
        values = canvas[y0:y1].astype(np.float64)
        if contrast != 1.0:
            values = np.floor(255.0 - contrast * (255.0 - values) + 0.5)
        if samples is not None:
            shift = samples[y0:y1].astype(np.float64)
            values = values + (shift if canvas.ndim == 2 else shift[..., None])
        out[y0:y1] = np.clip(values, 0, 255).astype(np.uint8)
    return out


def provenance(*, contrast: float, noise: int, seed: int, page_id: str) -> dict[str, Any]:
    """Truthful record of the effect parameters actually applied to this page."""
    effects: dict[str, Any] = {}
    if contrast != 1.0:
        effects["contrast"] = {
            "factor": contrast,
            "formula": "floor(255 - factor * (255 - pixel) + 0.5)",
        }
    if noise:
        effects["noise"] = {
            "amplitude": noise,
            "distribution": "uniform integer in [-amplitude, amplitude]",
            "samples": "one per pixel, row-major, shared by all channels",
            "range_reduction": "floor(uint32 * (2*amplitude+1) / 2**32) - amplitude",
            "stream_key": stream_key(seed, page_id, "photometric_noise").decode(),
            "stream": "shake_256(key + '/block/' + n) little-endian uint32, "
            f"{_NOISE_BLOCK} pixels per block n",
        }
    return {
        "contract_version": 1,
        "stage": "after_crop",
        "pointwise": True,
        "order": [name for name in ("contrast", "noise") if name in effects],
        "seed": seed,
        "rounding": "round half up after contrast; integer noise added; saturate to [0, 255]",
        "effects": effects,
    }
