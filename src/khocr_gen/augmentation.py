"""Augmentation methods (unified registry).

Every augmentation method receives a clean canvas (no prior augmentation applied)
and applies exactly one effect based on its sampled intensity.

All methods follow the signature:

    apply_<name>(img: np.ndarray, intensity: float, **kwargs) -> np.ndarray

where *img* is a HxW or HxWxC uint8 numpy array and *intensity* is in [0, 1].
"""
from __future__ import annotations

import contextlib
import os
import random
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from .logging import get_logger

_LOGGER = get_logger("augmentation")

try:
    os.environ.setdefault("NO_ALBUMENTATIONS_UPDATE", "1")
    import albumentations as A

    HAS_ALBUMENTATIONS = True
except ImportError:
    HAS_ALBUMENTATIONS = False

# Constants

_AUTO_PARALLEL_MIN_SAMPLES = 2_048
_DEFAULT_RENDER_CHUNK_SIZE = 64
_MAX_RENDER_CHUNK_SIZE = 256
_MAX_ERROR_MESSAGES = 10


# Helper


def _normalize_odd_kernel_limit(value: int, minimum: int = 3) -> int:
    limit = max(int(minimum), int(value))
    if limit % 2 == 0:
        limit += 1
    return limit


def match_font_scale(font: str | Path | None, font_scales: dict[str, float] | None) -> float:
    """Resolve an exact font path first, then a unique filename (validated at renderer setup)."""
    if not font or not font_scales:
        return 1.0
    font_path = Path(font)
    if str(font) in font_scales:
        return font_scales[str(font)]
    for key, factor in font_scales.items():
        if Path(key).name != key and Path(key).resolve() == font_path.resolve():
            return factor
    return font_scales.get(font_path.name, 1.0)


def scale_intensity_for_script(
    intensity: float,
    script: str | None,
    script_scales: dict[str, float] | None,
    method_name: str | None = None,
    is_pixel_height: bool = False,
    font: str | Path | None = None,
    font_scales: dict[str, float] | None = None,
) -> float:
    """Scale sampled augmentation intensity by script and font multipliers.

    Script and font factors combine multiplicatively (total_scale = script_scale * font_scale).
    When multiple fonts appear in a mixed or cluster run, the primary font factor determines
    the line-level font multiplier.
    For normalized methods (0-1 intensity), clamps to [0.0, 1.0].
    For pixel-height methods (e.g. extreme_resize), scales absolute pixels
    without clamping to 1.0 (clamping only to minimum 1.0 px).
    """
    script_scale = 1.0
    if script and script_scales:
        s = script_scales.get(script)
        if s is None:
            for k, v in script_scales.items():
                if k.lower() == script.lower():
                    s = v
                    break
        if s is not None:
            script_scale = float(s)

    font_scale = match_font_scale(font, font_scales)
    total_scale = script_scale * font_scale

    if total_scale == 1.0:
        return intensity

    if is_pixel_height or method_name == "extreme_resize":
        return float(max(1.0, intensity * total_scale))
    return float(max(0.0, min(1.0, intensity * total_scale)))

# Output helpers


def write_output_image(
    path: Path,
    img: np.ndarray,
    fmt: str = "jpg",
    jpeg_quality: int = 90,
) -> bool:
    """Write a numpy image to disk with format-aware encoding.

    Handles RGB->BGR conversion for OpenCV and sets appropriate params for JPEG quality, PNG compression, and TIFF output.
    """
    output = img
    if img.ndim == 3 and img.shape[2] == 3:
        output = cv2.cvtColor(img, cv2.COLOR_RGB2BGR)

    params: list[int] = []
    if fmt in ("jpg", "jpeg"):
        params = [cv2.IMWRITE_JPEG_QUALITY, max(0, min(100, jpeg_quality))]
    elif fmt == "png":
        params = [cv2.IMWRITE_PNG_COMPRESSION, 3]
    elif fmt in ("tiff", "tif"):
        params = [cv2.IMWRITE_TIFF_XDPI, 300, cv2.IMWRITE_TIFF_YDPI, 300]

    ext = f".{fmt}" if not fmt.startswith(".") else fmt
    out_path = path if path.suffix else path.with_suffix(ext)
    return cv2.imwrite(str(out_path), output, params)


# Methods that remove or resample glyph detail. The renderer filters these before
# method/intensity sampling when the opt-in minimum text-height guard is enabled.
# This policy also precedes optional Rust dispatch; the low-level functions remain
# usable independently without a text-height contract.
TEXT_HEIGHT_GUARDED_METHODS = frozenset(
    {
        "geo_warp",
        "vertical_crop",
        "blur",
        "distortion",
        "rotation",
        "lowdpi",
        "extreme_resize",
        "low_contrast_caption",
        "perspective",
        "elastic",
        "random_crop",
        "online_blur",
        "pixelation",
        "morphological",
        "anisotropic_dilation",
        "luminous_halo",
        "extrusion",
    }
)


# Augmentation method implementations


def _estimate_bg(img: np.ndarray) -> int:
    """Estimate background color from image border."""
    gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY) if img.ndim == 3 else img
    border = np.concatenate((gray[0, :], gray[-1, :], gray[:, 0], gray[:, -1]))
    return int(np.median(border))


def _estimate_bg_per_channel(img: np.ndarray) -> tuple[float, ...]:
    """Estimate background color from image border, preserving channel tint.

    Unlike ``_estimate_bg`` (which collapses to a single grayscale value),
    this keeps color information so fill regions blend into tinted
    backgrounds (e.g. paper-tone or colored palettes) instead of showing up
    as a flat gray patch.
    """
    if img.ndim == 2:
        return (float(_estimate_bg(img)),)
    border = np.concatenate((img[0, :, :], img[-1, :, :], img[:, 0, :], img[:, -1, :]))
    return tuple(float(v) for v in np.median(border, axis=0))


# Deviation below this is paper noise, not a glyph. A lower cut would invent ink.
_HALO_INK_DEV = 28.0


# Sauvola


def apply_sauvola(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Sauvola local-threshold degradation.

    intensity -> k value in [0.05, 0.50]
    """
    h, w = img.shape[:2]
    if h < 3 or w < 3:
        return img

    window = 25
    max_window = min(h, w)
    if max_window % 2 == 0:
        max_window -= 1
    window = min(window, max_window)
    if window % 2 == 0:
        window -= 1
    window = max(3, window)

    k = 0.05 + intensity * 0.45  # [0.05, 0.50]

    img_f = img.astype(np.float32)
    mean = cv2.boxFilter(img_f, ddepth=-1, ksize=(window, window))
    sq_mean = cv2.boxFilter(img_f * img_f, ddepth=-1, ksize=(window, window))
    var = np.maximum(sq_mean - mean * mean, 0.0)
    std = np.sqrt(var)

    r = 128.0
    threshold = mean * (1.0 + k * ((std / r) - 1.0))
    binary = np.where(img_f > threshold, 255.0, 0.0).astype(np.uint8)

    alpha = 0.45 + intensity * 0.35
    degraded = cv2.addWeighted(img, 1.0 - alpha, binary, alpha, 0.0)
    return degraded


# Geometric warp


def apply_geo_warp(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """4-point perspective warp. intensity -> radius [0.5, 12] pixels."""
    h, w = img.shape[:2]
    if h < 8 or w < 8:
        return img

    radius = 0.5 + intensity * 11.5
    bg = _estimate_bg(img)

    src = np.array(
        [[0.0, 0.0], [float(w - 1), 0.0], [0.0, float(h - 1)], [float(w - 1), float(h - 1)]],
        dtype=np.float32,
    )
    dst = src.copy()
    for i in range(4):
        dx = random.uniform(-radius, radius)
        dy = random.uniform(-radius, radius)
        dst[i] = [
            float(np.clip(dst[i, 0] + dx, 0, w - 1)),
            float(np.clip(dst[i, 1] + dy, 0, h - 1)),
        ]

    mat = cv2.getPerspectiveTransform(src, dst)
    border_value = (float(bg),)
    warped = cv2.warpPerspective(
        img,
        mat,
        (w, h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=border_value,
    )
    return warped


# Vertical crop


def apply_vertical_crop(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Crop top/bottom edge and pad back. intensity -> crop [1, 8] px."""
    h, w = img.shape[:2]
    if h < 4:
        return img

    crop_px = max(1, int(1 + intensity * 7))
    crop_px = min(crop_px, h - 1)
    bg = _estimate_bg(img)

    fg_threshold = max(0, int(bg) - 20)
    if img.ndim == 3:
        fg_rows = np.where(np.any(img < fg_threshold, axis=(1, 2)))[0]
    else:
        fg_rows = np.where(np.any(img < fg_threshold, axis=1))[0]

    crop_top = random.random() < 0.5
    if crop_top:
        shift_px = min(h - 1, crop_px + int(fg_rows[0]) if fg_rows.size > 0 else crop_px)
        cropped = img[shift_px:, ...]
    else:
        bottom_margin = int((h - 1) - fg_rows[-1]) if fg_rows.size > 0 else 0
        shift_px = min(h - 1, crop_px + bottom_margin)
        cropped = img[:-shift_px, ...]

    if img.ndim == 3:
        bg_channels = np.round(_estimate_bg_per_channel(img)).astype(img.dtype)
        pad = np.full((shift_px, w, img.shape[2]), bg_channels, dtype=img.dtype)
    else:
        pad = np.full((shift_px, w), int(bg), dtype=img.dtype)

    return np.vstack((cropped, pad)) if crop_top else np.vstack((pad, cropped))


def _seed_albumentations(target: Any) -> None:
    """Synchronize an Albumentations transform/pipeline with Python and NumPy random state."""
    if hasattr(target, "set_random_state"):
        s = random.getrandbits(31)
        with contextlib.suppress(Exception):
            target.set_random_state(np.random.default_rng(s), random.Random(s))


# Blur


def apply_blur(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Blur via Albumentations OneOf(MotionBlur|MedianBlur|GaussianBlur).
    intensity -> kernel size [3, 15].
    """
    if not HAS_ALBUMENTATIONS:
        # Pure OpenCV fallback
        kernel = _normalize_odd_kernel_limit(int(3 + intensity * 12))
        return cv2.GaussianBlur(img, (kernel, kernel), 0)

    limit = _normalize_odd_kernel_limit(int(3 + intensity * 12))
    try:
        pipeline = A.OneOf(
            [
                A.MotionBlur(blur_limit=limit, p=1.0),
                A.MedianBlur(blur_limit=limit, p=1.0),
                A.Blur(blur_limit=limit, p=1.0),
            ],
            p=1.0,
        )
        _seed_albumentations(pipeline)
        return pipeline(image=img)["image"]
    except Exception:
        _LOGGER.debug("apply_blur: albumentations pipeline failed", exc_info=True)
        return img


# Distortion


def apply_distortion(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Distortion via Albumentations OneOf(Optical|Grid|Elastic).
    intensity -> distort_limit [0.05, 0.30].
    """
    if not HAS_ALBUMENTATIONS:
        return img

    limit = 0.05 + intensity * 0.25
    try:
        pipeline = A.OneOf(
            [
                A.OpticalDistortion(distort_limit=limit, p=1.0),
                A.GridDistortion(num_steps=5, distort_limit=limit, p=1.0),
                A.ElasticTransform(alpha=float(1 + intensity * 3), sigma=20, p=1.0),
            ],
            p=1.0,
        )
        _seed_albumentations(pipeline)
        return pipeline(image=img)["image"]
    except Exception:
        _LOGGER.debug("apply_distortion: albumentations pipeline failed", exc_info=True)
        return img


# Noise


def apply_albu_noise(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Noise via Albumentations.
    intensity -> std [0.005, 0.20] in [0,1] units.
    """
    if not HAS_ALBUMENTATIONS:
        sigma = 3 + intensity * 22
        noise = np.random.normal(0, sigma, img.shape).astype(np.float32)
        return np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8)

    std_hi = 0.005 + intensity * 0.195
    std_lo = std_hi * 0.15
    try:
        pipeline = A.OneOf(
            [
                A.GaussNoise(std_range=(std_lo, std_hi), p=1.0),
                A.MultiplicativeNoise(
                    multiplier=(1.0 - intensity * 0.2, 1.0 + intensity * 0.2),
                    elementwise=True,
                    p=1.0,
                ),
            ],
            p=1.0,
        )
        _seed_albumentations(pipeline)
        return pipeline(image=img)["image"]
    except Exception:
        _LOGGER.debug("apply_albu_noise: albumentations pipeline failed", exc_info=True)
        return img


# JPEG compression


def apply_jpeg_compression(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """JPEG compression artifacts.
    intensity -> quality [95, 25] (inverted).
    """
    quality = max(5, int(95 - intensity * 70))
    encode_arr = img if img.ndim == 2 else cv2.cvtColor(img, cv2.COLOR_RGB2BGR)
    ok, buf = cv2.imencode(".jpg", encode_arr, [cv2.IMWRITE_JPEG_QUALITY, quality])
    if not ok:
        return img
    flag = cv2.IMREAD_GRAYSCALE if img.ndim == 2 else cv2.IMREAD_COLOR
    decoded = cv2.imdecode(buf, flag)
    if decoded is None:
        return img
    if img.ndim == 3:
        decoded = cv2.cvtColor(decoded, cv2.COLOR_BGR2RGB)
    return decoded


# Rotation


def apply_rotation(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Random rotation.
    intensity -> max degrees [0.5, 8.0].
    """
    angle = random.uniform(-(0.5 + intensity * 7.5), 0.5 + intensity * 7.5)
    if abs(angle) < 0.01:
        return img

    h, w = img.shape[:2]
    cx, cy = w / 2.0, h / 2.0
    M = cv2.getRotationMatrix2D((cx, cy), angle, 1.0)

    # Expand the canvas to fully contain the rotated content (otherwise corners
    # get clipped), then resize back to the original size so callers get the
    # same output dimensions.
    cos = abs(M[0, 0])
    sin = abs(M[0, 1])
    new_w = round(h * sin + w * cos)
    new_h = round(h * cos + w * sin)
    M[0, 2] += (new_w / 2.0) - cx
    M[1, 2] += (new_h / 2.0) - cy

    border_val = _estimate_bg_per_channel(img)
    rotated = cv2.warpAffine(
        img,
        M,
        (new_w, new_h),
        flags=cv2.INTER_LINEAR,
        borderMode=cv2.BORDER_CONSTANT,
        borderValue=border_val,
    )
    if (new_w, new_h) != (w, h):
        rotated = cv2.resize(rotated, (w, h), interpolation=cv2.INTER_LINEAR)
    return rotated


# Salt-and-pepper noise


def apply_salt_pepper(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Salt-and-pepper noise.
    intensity -> density [0.001, 0.04].
    """
    density = 0.001 + intensity * 0.039
    out = img.copy()
    total = img.size
    n_noise = max(1, int(total * density))

    if img.ndim == 2:
        # Salt (white)
        rows = np.random.randint(0, img.shape[0], n_noise // 2)
        cols = np.random.randint(0, img.shape[1], n_noise // 2)
        out[rows, cols] = 255
        # Pepper (black)
        rows = np.random.randint(0, img.shape[0], n_noise // 2)
        cols = np.random.randint(0, img.shape[1], n_noise // 2)
        out[rows, cols] = 0
    else:
        h, w = img.shape[:2]
        rows = np.random.randint(0, h, n_noise // 2)
        cols = np.random.randint(0, w, n_noise // 2)
        out[rows, cols] = 255
        rows = np.random.randint(0, h, n_noise // 2)
        cols = np.random.randint(0, w, n_noise // 2)
        out[rows, cols] = 0
    return out


# Background texture


def apply_background_texture(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Procedural paper/document texture overlay.

    Eight texture modes are sampled uniformly at random:

    - Mode 0: Fine grain noise (intensity -> alpha [0.05, 0.30]).
    - Mode 1: Coarse Gaussian low-frequency noise.
    - Mode 2: Horizontal paper-fiber streaks (grayscale only).
    - Mode 3: Document crease/fold line with shadow & highlight edge.
    - Mode 4: Watermark / coffee-stain elliptical blotch.
    - Mode 5: Antique parchment (multi-scale octave frequency noise).
    - Mode 6: Lined / grid notebook-paper ruling.
    - Mode 7: Scanner dust & speckle artefacts.

    In all modes, texture is suppressed over dark ink pixels to avoid obscuring text.
    intensity is in [0, 1].
    """
    h, w = img.shape[:2]
    bg = _estimate_bg(img)
    out = img.astype(np.float32)

    mode = random.randint(0, 7)

    if mode == 0:
        # Fine Gaussian grain
        sigma = 1.0 + intensity * 10.0
        grain = np.random.normal(0.0, sigma, (h, w)).astype(np.float32)
        if out.ndim == 3:
            grain = grain[..., None]
        alpha = 0.05 + intensity * 0.25
        out = out + grain * alpha

    elif mode == 1:
        # Coarse low-frequency noise
        coarse = np.random.normal(0.0, 20.0, (max(1, h // 4), max(1, w // 4))).astype(np.float32)
        coarse = cv2.resize(coarse, (w, h), interpolation=cv2.INTER_LINEAR)
        coarse = cv2.GaussianBlur(coarse, (0, 0), sigmaX=max(1.0, w * 0.05))
        if out.ndim == 3:
            coarse = coarse[..., None]
        alpha = 0.03 + intensity * 0.20
        out = out + coarse * alpha

    elif mode == 2:
        # Paper-fiber horizontal streaks (grayscale only)
        if out.ndim == 2:
            streak_count = random.randint(3, 12)
            for _ in range(streak_count):
                y = random.randint(0, h - 1)
                intensity_streak = random.uniform(-12.0, 12.0)
                angle = random.uniform(-0.05, 0.05)
                for dy in range(random.randint(1, 2)):
                    row = y + dy
                    if row >= h:
                        break
                    xs = np.arange(w, dtype=np.float32)
                    ys = np.clip((row + xs * angle).astype(np.int32), 0, h - 1)
                    out[ys, np.arange(w)] += intensity_streak

    elif mode == 3:
        # Document crease / fold line with shadow + highlight edge
        direction = random.choice(["horizontal", "vertical"])
        alpha_shadow = 0.06 + intensity * 0.20
        alpha_highlight = 0.04 + intensity * 0.12
        half_w = max(1, int(2 + intensity * 4))
        if direction == "horizontal":
            cy = random.randint(h // 6, 5 * h // 6)
            for dy in range(-half_w, half_w + 1):
                row = cy + dy
                if not (0 <= row < h):
                    continue
                # shadow side
                blend = alpha_shadow * (1.0 - abs(dy) / (half_w + 1))
                out[row] = out[row] - 255.0 * blend
            highlight_row = min(h - 1, cy + half_w + 1)
            out[highlight_row] = out[highlight_row] + 255.0 * alpha_highlight
        else:
            cx = random.randint(w // 6, 5 * w // 6)
            for dx in range(-half_w, half_w + 1):
                col = cx + dx
                if not (0 <= col < w):
                    continue
                blend = alpha_shadow * (1.0 - abs(dx) / (half_w + 1))
                out[:, col] = out[:, col] - 255.0 * blend
            highlight_col = min(w - 1, cx + half_w + 1)
            out[:, highlight_col] = out[:, highlight_col] + 255.0 * alpha_highlight

    elif mode == 4:
        # Watermark / coffee-stain elliptical blotch
        cx = random.randint(w // 4, 3 * w // 4)
        cy = random.randint(h // 4, 3 * h // 4)
        rx = max(4, int(w * (0.05 + intensity * 0.25)))
        ry = max(4, int(h * (0.10 + intensity * 0.30)))
        # Build a soft elliptical mask
        yy, xx = np.ogrid[:h, :w]
        dist = ((xx - cx) / rx) ** 2 + ((yy - cy) / ry) ** 2
        mask = np.clip(1.0 - dist, 0.0, 1.0).astype(np.float32)
        if out.ndim == 3:
            mask = mask[..., None]
        # Randomise tone: warm yellow-brown tint for grayscale, slight darkening
        tint = random.uniform(-18.0, -6.0) * intensity  # slightly darken background
        out = out + mask * tint

    elif mode == 5:
        # Antique parchment: multi-scale octave frequency noise
        parchment = np.zeros((h, w), dtype=np.float32)
        amplitude = 1.0
        scale_h, scale_w = h, w
        for _ in range(4):
            scale_h = max(1, scale_h // 2)
            scale_w = max(1, scale_w // 2)
            octave = np.random.normal(0.0, 1.0, (scale_h, scale_w)).astype(np.float32)
            octave = cv2.resize(octave, (w, h), interpolation=cv2.INTER_LINEAR)
            parchment += octave * amplitude
            amplitude *= 0.5
        # Normalise and scale
        parchment = (parchment - parchment.min()) / (parchment.max() - parchment.min() + 1e-6)
        parchment = (parchment - 0.5) * (10.0 + intensity * 25.0)
        if out.ndim == 3:
            parchment = parchment[..., None]
        out = out + parchment

    elif mode == 6:
        # Lined / grid notebook paper ruling
        rule_alpha = 0.04 + intensity * 0.18
        line_style = random.choice(["horizontal", "grid"])
        line_spacing = random.randint(max(2, h // 12), max(3, h // 5))
        line_color = float(bg) * (1.0 - rule_alpha) + (180.0 if bg > 128 else 200.0) * rule_alpha
        # Horizontal lines
        for y in range(0, h, line_spacing):
            thickness = 1
            out[y : y + thickness] = (
                out[y : y + thickness] * (1.0 - rule_alpha) + line_color * rule_alpha
            )
        if line_style == "grid":
            col_spacing = random.randint(max(4, w // 20), max(8, w // 8))
            for x in range(0, w, col_spacing):
                thickness = 1
                out[:, x : x + thickness] = (
                    out[:, x : x + thickness] * (1.0 - rule_alpha) + line_color * rule_alpha
                )

    else:
        # mode 7: Scanner dust & speckle artefacts
        speckle_count = int(5 + intensity * 40)
        for _ in range(speckle_count):
            sx = random.randint(0, w - 1)
            sy = random.randint(0, h - 1)
            r = random.randint(1, max(1, int(1 + intensity * 3)))
            # Alternate between dark dust and bright scratch
            val = random.choice([-40.0, -20.0, 30.0, 50.0]) * intensity
            y1, y2 = max(0, sy - r), min(h, sy + r + 1)
            x1, x2 = max(0, sx - r), min(w, sx + r + 1)
            out[y1:y2, x1:x2] = out[y1:y2, x1:x2] + val

    # Suppress texture over dark ink pixels (all modes, grayscale only)
    if img.ndim == 2:
        bg_f = float(bg)
        ink_strength = np.clip((bg_f - img.astype(np.float32)) / max(1.0, bg_f), 0.0, 1.0)
        out = out * (1.0 - ink_strength) + img.astype(np.float32) * ink_strength

    return np.clip(out, 0.0, 255.0).astype(np.uint8)


# Low-contrast small caption text


def apply_low_contrast_caption(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Simulate faded, small-point caption/footnote text.

    Combines two effects that co-occur when small caption text is scanned or
    photocopied: the dynamic range collapses toward a mid-tone (poor contrast)
    and fine stroke detail softens as if the glyphs were rendered at a small
    point size and then rescaled.

    intensity -> contrast compression [0.15, 0.65] and downscale ratio [0.85, 0.45].
    """
    h, w = img.shape[:2]
    if h < 4 or w < 4:
        return img

    bg = _estimate_bg(img)

    # Compress dynamic range toward a blend of background tone and neutral gray.
    compression = 0.15 + intensity * 0.50
    mid = float(bg) * 0.6 + 128.0 * 0.4
    faded = img.astype(np.float32)
    faded = faded + (mid - faded) * compression
    faded = np.clip(faded, 0.0, 255.0).astype(np.uint8)

    # Soften fine detail via a downscale/upscale pass, mimicking a small font
    # rendered at low effective resolution.
    ratio = 0.85 - intensity * 0.40  # [0.45, 0.85]
    small_h = max(2, int(h * ratio))
    small_w = max(2, int(w * ratio))
    small = cv2.resize(faded, (small_w, small_h), interpolation=cv2.INTER_AREA)
    softened = cv2.resize(small, (w, h), interpolation=cv2.INTER_LINEAR)

    return softened


# Low DPI


def apply_lowdpi(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Simulate low-DPI rendering via downscale-then-upscale.
    intensity -> downsample ratio [0.15, 0.80].
    """
    h, w = img.shape[:2]
    ratio = 0.80 - intensity * 0.65  # [0.15, 0.80]
    small_h = max(2, int(h * ratio))
    small_w = max(2, int(w * ratio))
    small = cv2.resize(img, (small_w, small_h), interpolation=cv2.INTER_NEAREST)
    return cv2.resize(small, (w, h), interpolation=cv2.INTER_LANCZOS4)


# Oversample


def apply_oversample(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Oversample rendering.
    intensity -> scale factor [1.5, 4.0] then downscale.
    Requires *font* kwarg for rendering hint; this is a rendering-mode augmentation.
    """
    # Oversample is handled differently — it's a rendering mode, not post-hoc.
    # When called post-hoc, just do a mild sharpen.
    alpha = 1.0 + intensity * 0.5
    kernel = np.array([[-0.5, -0.5, -0.5], [-0.5, 5.0 * alpha, -0.5], [-0.5, -0.5, -0.5]])
    return cv2.filter2D(img, -1, kernel)


# Extreme resize


def apply_extreme_resize(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Simulate an extreme source resolution before normalisation.

    Unlike other methods, *intensity* is not a [0, 1] fraction: it's an
    absolute target height in pixels, sampled directly from the method's
    configured (unbounded) min/max height range -- e.g. 8..1920. The clean
    canvas is isotropically resized to that height (width scales with it),
    simulating a very small source (later upscaled back to line height by
    the pipeline, producing blockiness) or a very large one (softened by the
    down/up interpolation). The pipeline's post-augmentation resize-to-target
    step restores the final output size.
    """
    h, w = img.shape[:2]
    if h <= 0:
        return img
    target_h = max(1, round(intensity))
    scale = target_h / h
    target_w = max(1, round(w * scale))
    interp = cv2.INTER_AREA if target_h < h else cv2.INTER_LINEAR
    return cv2.resize(img, (target_w, target_h), interpolation=interp)


# Perspective warp (online)


def apply_perspective(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Mild perspective warp.
    intensity -> max displacement fraction [0.02, 0.12].
    """
    h, w = img.shape[:2]
    if h < 10 or w < 10:
        return img

    d = min(h, w) * (0.02 + intensity * 0.10)
    src = np.array([[0, 0], [w, 0], [w, h], [0, h]], dtype=np.float32)
    dst = np.array(
        [
            [random.uniform(0, d), random.uniform(0, d)],
            [w - random.uniform(0, d), random.uniform(0, d)],
            [w - random.uniform(0, d), h - random.uniform(0, d)],
            [random.uniform(0, d), h - random.uniform(0, d)],
        ],
        dtype=np.float32,
    )
    m = cv2.getPerspectiveTransform(src, dst)
    border_val: tuple[int, int, int] | tuple[int] = (128, 128, 128) if img.ndim == 3 else (128,)
    return cv2.warpPerspective(img, m, (w, h), borderValue=border_val)


# Elastic distortion


def apply_elastic(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Elastic distortion via displacement field.
    intensity -> sigma [0.02*size, 0.12*size].
    """
    h, w = img.shape[:2]
    if h < 10 or w < 10:
        return img

    sigma = min(h, w) * (0.02 + intensity * 0.10)
    scale = 8
    ch, cw = max(2, h // scale), max(2, w // scale)
    dx = (np.random.rand(ch, cw).astype(np.float32) * 2 - 1) * sigma
    dy = (np.random.rand(ch, cw).astype(np.float32) * 2 - 1) * sigma
    dx = cv2.resize(dx, (w, h), interpolation=cv2.INTER_LINEAR)
    dy = cv2.resize(dy, (w, h), interpolation=cv2.INTER_LINEAR)
    x_coords, y_coords = np.meshgrid(np.arange(w), np.arange(h))
    map_x = np.clip(x_coords + dx, 0, w - 1).astype(np.float32)
    map_y = np.clip(y_coords + dy, 0, h - 1).astype(np.float32)
    return cv2.remap(img, map_x, map_y, cv2.INTER_LINEAR)


# Random height crop


def apply_random_crop(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Crop up to a fraction of height from top/bottom, resize back.
    intensity -> crop fraction [0.01, 0.08].
    """
    h, w = img.shape[:2]
    if h < 8:
        return img

    max_cut = max(1, int(h * (0.01 + intensity * 0.07)))
    cut = random.randint(1, max_cut)
    cropped = img[cut:, :] if random.random() < 0.5 else img[: h - cut, :]
    return cv2.resize(cropped, (w, h), interpolation=cv2.INTER_LINEAR)


# Online blur


def apply_online_blur(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Gaussian or Motion blur.
    intensity -> kernel size [3, 7].
    """
    kernel = _normalize_odd_kernel_limit(int(3 + intensity * 4))

    if HAS_ALBUMENTATIONS and random.random() < 0.5:
        try:
            op = A.MotionBlur(blur_limit=kernel, p=1.0)
            _seed_albumentations(op)
            return op(image=img)["image"]
        except Exception:
            _LOGGER.debug("apply_online_blur: MotionBlur failed", exc_info=True)

    return cv2.GaussianBlur(img, (kernel, kernel), 0)


# Online noise


def apply_online_noise(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Additive Gaussian noise.
    intensity -> sigma [3, 30].
    """
    sigma = 3.0 + intensity * 27.0
    noise = np.random.normal(0, sigma, img.shape).astype(np.float32)
    return np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8)


# HSV color jitter


def apply_hsv(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """HSV saturation/value jitter.
    intensity -> shift factor [0.05, 0.40].
    Grayscale images pass through unchanged.
    """
    if img.ndim != 3:
        return img

    hsv = cv2.cvtColor(img, cv2.COLOR_RGB2HSV).astype(np.float32)
    factor = 1.0 - intensity * 0.40  # [0.60, 0.95]
    hsv[:, :, 1] = np.clip(hsv[:, :, 1] * random.uniform(factor, 2.0 - factor), 0, 255)
    hsv[:, :, 2] = np.clip(hsv[:, :, 2] * random.uniform(factor, 2.0 - factor), 0, 255)
    return cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2RGB)


# Color reversal


def apply_reverse(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Color reversal (dark <-> light).
    intensity is ignored (binary on/off effect).
    """
    return (255 - img).astype(np.uint8)


# Brightness/contrast


def apply_brightness_contrast(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Brightness/contrast jitter.
    intensity -> adjustment range [0.02, 0.25].
    """
    spread = 0.02 + intensity * 0.23
    alpha = random.uniform(1.0 - spread, 1.0 + spread)  # Contrast
    beta = int(random.uniform(-30 * intensity, 30 * intensity))  # Brightness
    return cv2.convertScaleAbs(img, alpha=alpha, beta=beta)


# Pixelation


def apply_pixelation(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Downscale-then-upscale pixelation.
    intensity -> scale fraction [0.2, 0.9].
    """
    h, w = img.shape[:2]
    scale = 0.9 - intensity * 0.7  # [0.2, 0.9]
    small_w = max(1, int(w * scale))
    small_h = max(1, int(h * scale))
    interp = random.choice([cv2.INTER_NEAREST, cv2.INTER_LINEAR])
    small = cv2.resize(img, (small_w, small_h), interpolation=interp)
    return cv2.resize(small, (w, h), interpolation=interp)


# Gradient illumination


def apply_gradient_illumination(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Gradient illumination overlay.
    intensity -> gradient strength [0.1, 0.6].
    """
    h, w = img.shape[:2]
    strength = 0.1 + intensity * 0.5

    if random.random() < 0.5:
        gradient = np.linspace(1.0 - strength, 1.0, w)
        if random.random() < 0.5:
            gradient = gradient[::-1]
        gradient = gradient[np.newaxis, :]
    else:
        gradient = np.linspace(1.0 - strength, 1.0, h)
        if random.random() < 0.5:
            gradient = gradient[::-1]
        gradient = gradient[:, np.newaxis]

    if img.ndim == 3:
        # Add a trailing channel axis so the gradient broadcasts against
        # (h, w, c) instead of colliding with the channel dimension.
        gradient = gradient[..., np.newaxis]

    return np.clip(img.astype(np.float32) * gradient, 0, 255).astype(np.uint8)


# Morphological


def apply_morphological(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Morphological erode/dilate.
    intensity -> kernel size [2, 3].
    """
    has_khmer = kwargs.get("has_khmer", False)
    kernel_size = 2 if intensity < 0.5 else 3

    if has_khmer:
        if random.random() < 0.7:
            kernel = np.ones((kernel_size, kernel_size), np.uint8)
            return cv2.erode(img, kernel, iterations=1)
        else:
            kernel = np.ones((1, kernel_size), np.uint8)
            return cv2.dilate(img, kernel, iterations=1)
    else:
        kernel = np.ones((kernel_size, kernel_size), np.uint8)
        if random.random() < 0.5:
            return cv2.erode(img, kernel, iterations=1)
        else:
            return cv2.dilate(img, kernel, iterations=1)


# Anisotropic dilation


def apply_anisotropic_dilation(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Anisotropic dilation (dot-matrix spread).
    intensity -> kernel size [2, 4].
    """
    kernel_size = 2 if intensity < 0.5 else random.choice([3, 4])
    if random.random() < 0.5:
        kernel = np.ones((1, kernel_size), np.uint8)
    else:
        kernel = np.ones((kernel_size, 1), np.uint8)
    return cv2.dilate(img, kernel, iterations=1)


# Luminous halo


def apply_luminous_halo(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray:
    """Soft outer bloom. RGB also gets a near-white glyph fill.

    RGB input (color-mode 3) gets a near-white core and a mostly-green bloom,
    sometimes cyan or magenta. Grayscale keeps the dark core; a light fringe
    sits outside it and does not lift the ink. Colored bloom needs color-mode 3.
    Not in ``_RGB_PREFERRED_METHODS``: that path converts the result back to
    gray and would drop the hue.

    intensity -> blur sigma and halo opacity. Sigma is also capped so the
    bloom fades before the canvas edge instead of clipping into a hard rim.
    """
    if img.ndim == 2:
        channels = 1
    elif img.ndim == 3 and img.shape[2] == 3:
        channels = 3
    else:
        return img

    h, w = img.shape[:2]
    if h < 3 or w < 3:
        return img

    bg = _estimate_bg_per_channel(img)
    img_f = img.astype(np.float32)
    if channels == 1:
        deviation = np.abs(img_f - bg[0])
        bg_lum = bg[0]
    else:
        bg_arr = np.asarray(bg, dtype=np.float32)
        deviation = np.max(np.abs(img_f - bg_arr), axis=2)
        bg_lum = 0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]

    ink = deviation > _HALO_INK_DEV
    ink_count = int(np.count_nonzero(ink))
    # A page that is mostly ink would be painted blank. Leave the label alone.
    if ink_count == 0 or ink_count > 0.90 * h * w:
        return img

    sigma = 0.5 + float(intensity) * 0.10 * float(min(h, w))
    ys, xs = np.nonzero(ink)
    y0, y1 = int(ys.min()), int(ys.max())
    x0, x1 = int(xs.min()), int(xs.max())
    gap = min(y0, x0, (h - 1) - y1, (w - 1) - x1)
    sigma = min(sigma, max(0.5, 0.40 * float(gap)))

    halo_alpha = float(np.clip(0.25 + 0.55 * float(intensity), 0.0, 1.0))

    # One draw from ``random`` so a worker seed fixes the hue. Drawn on
    # grayscale too, so the seed sequence does not depend on channel count.
    roll = random.random()
    if roll < 0.72:
        hue = 60  # green
    elif roll < 0.86:
        hue = 90  # cyan
    else:
        hue = 150  # magenta

    blurred = cv2.GaussianBlur(
        ink.astype(np.float32),
        (0, 0),
        sigmaX=float(sigma),
        sigmaY=float(sigma),
        borderType=cv2.BORDER_CONSTANT,
    )
    blurred[ink] = 0.0
    alpha = blurred * halo_alpha

    if channels == 1:
        # Near-white fill on a 1-channel light page erases the glyph. Keep the ink.
        out = img_f * (1.0 - alpha) + 255.0 * alpha
    else:
        hsv_pixel = np.array([[[hue, 140, 255]]], dtype=np.uint8)
        color = cv2.cvtColor(hsv_pixel, cv2.COLOR_HSV2RGB)[0, 0]
        alpha3 = alpha[..., np.newaxis]
        out = img_f * (1.0 - alpha3) + color.astype(np.float32) * alpha3
        if bg_lum >= 128.0:
            out[ink] = 250.0

    return np.clip(out, 0, 255).astype(np.uint8)


# Raised (extruded) lettering


# Largest projected plate height, as a multiple of the line height, that a
# damped pose may produce before the projection is normalised. Keeping this
# near 1 means the final zoom is close to 1:1, so glyphs are not resampled
# down; in `damp` mode a wider aspect is damped (see `apply_extrusion`)
# because the plate's bounding box grows with the line, not with the pose.
_EXTRUSION_MAX_PROJECTED_SPAN = 1.10

# Minimum post-pipeline glyph scale the `damp` loop protects. The plate is
# normalised to the height inside the border, so a *frontal* pose already
# gives (h - 2 * margin) / h; any tilt that makes the projected bounding box
# grow faster than the glyphs at the page centre spends that budget. The loop
# keeps halving the sampled pose until the centre glyph scale clears this
# fraction, so the caller's fit-to-height resize never shrinks the line as a
# whole. On a 48 px canvas the frontal ceiling is 0.875, leaving ~3% of budget
# for the pose.
_EXTRUSION_MIN_GLYPH_SCALE = 0.85

# Longest line, as a width/height aspect, that `apply_extrusion` will pose.
# At or beyond it the plate cannot be certified for the whole line -- the
# fixed eight-step damping cannot protect the glyph budget -- so the input is
# returned untouched instead of a plate the pipeline would shrink. The bound
# is shared by both pose-fit modes so one geometry contract covers them.
# Realistic OCR crops are far below this.
_EXTRUSION_MAX_ASPECT = 4096.0

# Largest wall depth, as a fraction of the narrowest ink-free column gap on the
# line, that keeps neighbouring glyphs apart. A wall moves the silhouette by
# about the depth on the page, so a wall deeper than half a gap meets the
# neighbour's wall halfway and the two glyphs fuse into one blob. Dense scripts
# (Khmer stacks, diacritics) have gaps of 1-2 px, where the configured depth
# would bridge them; this cap keeps the line separable without touching the
# pose, the RNG draw order or the label.
_EXTRUSION_GAP_DEPTH_RATIO = 0.5


def _extrusion_min_column_gap(ink: np.ndarray) -> int | None:
    """Narrowest run of ink-free columns flanked by ink, or ``None``.

    Leading and trailing page margins are not gaps: they are not bounded by
    ink on both sides, so a wall cannot bridge them into a neighbour. A line
    whose ink columns are contiguous (one touching blob) has no measurable
    gap and returns ``None``.
    """
    occupied = np.flatnonzero(ink.any(axis=0))
    if occupied.size < 2:
        return None
    gaps = np.diff(occupied) - 1
    interior = gaps[gaps > 0]
    return int(interior.min()) if interior.size else None


def _extrusion_depth_px(depth: float, ink_height: int, ink: np.ndarray) -> float:
    """Effective wall height in page pixels.

    The configured *depth* (with the 2 px floor) is the upper bound. Walls may
    not reach further than half the line's narrowest interior gap, or they meet
    the neighbouring glyph's wall and fuse the pair; when no interior gap is
    measurable -- a single touching blob -- there is nothing to fuse and the
    configured depth is used unchanged.
    """
    configured = max(2.0, depth * ink_height)
    gap_px = _extrusion_min_column_gap(ink)
    if gap_px is None:
        return configured
    return min(configured, _EXTRUSION_GAP_DEPTH_RATIO * gap_px)


def _extrusion_rotation(yaw_rad: float, pitch_rad: float, roll_rad: float) -> np.ndarray:
    """Page-to-camera rotation: yaw about the vertical, then pitch, then roll.

    Camera space is x right, y up, z forward; the page's local frame is x
    right, y up, z into the page, so extruding toward the viewer is -z.
    """
    cy, sy = np.cos(yaw_rad), np.sin(yaw_rad)
    cp, sp = np.cos(pitch_rad), np.sin(pitch_rad)
    cr, sr = np.cos(roll_rad), np.sin(roll_rad)
    rot_y = np.array([[cy, 0.0, sy], [0.0, 1.0, 0.0], [-sy, 0.0, cy]], dtype=np.float64)
    rot_x = np.array([[1.0, 0.0, 0.0], [0.0, cp, -sp], [0.0, sp, cp]], dtype=np.float64)
    rot_z = np.array([[cr, -sr, 0.0], [sr, cr, 0.0], [0.0, 0.0, 1.0]], dtype=np.float64)
    return rot_z @ rot_x @ rot_y


def apply_extrusion(
    img: np.ndarray,
    intensity: float,
    *,
    depth: float = 0.12,
    yaw: float = 26.0,
    pitch: float = 18.0,
    shadow: float = 0.55,
    face_color: str = "auto",
    pose_fit: str = "damp",
    **_: Any,
) -> np.ndarray:
    """Raised (extruded) lettering on a page tilted in 3D.

    Geometry only: the clean page is projected through a pinhole camera after
    a yaw/pitch/roll pose, the ink silhouette is extruded toward the camera in
    height slices, and a cast shadow is dropped on the page. Character marks
    are never added, removed, reordered or blurred -- only warped, shaded and
    given walls.

    Knobs (sampled pose strengths scale with *intensity*):

    * ``depth`` -- extrusion depth as a fraction of ink height, (0, 0.5];
      an upper bound, not an exact wall height: the effective wall depth in
      pixels is additionally capped at half the line's narrowest interior
      ink-free column gap, because deeper walls meet the neighbouring glyph's
      walls and fuse the pair (see below)
    * ``yaw`` / ``pitch`` -- maximum absolute tilt in degrees, [0, 60); the
      sign of each is drawn independently, so the page can fall away in any
      of four directions
    * ``shadow`` -- cast-shadow opacity in [0, 1]
    * ``face_color`` -- ``"auto"`` uses the sampled ink colour, ``"ink"``
      keeps the rendered per-pixel ink
    * ``pose_fit`` -- ``"damp"`` (default) fades the tilt until the glyph
      scale at the page centre clears 85% of the clean height, so the
      pipeline's fit-to-height resize stays ~1:1 (measured at ``h=48``,
      ``w=900``, intensity 0.9: glyph 0.90x, |baseline slope| 0.0019);
      ``"zoom"`` keeps the sampled pose at full strength and spends glyph
      size on it instead (same input: glyph 0.40x, slope 0.0702, ~37x the
      damp tilt).

    The projection is normalised so the plate *inside* its border spans the
    line height: the margin is not added on top of a full-height plate, so
    ``out_h`` equals the input height and a caller's fit-to-height resize is
    ~1:1 instead of shrinking the glyphs. In ``damp`` mode the sampled pose is
    damped until the glyph scale at the page centre clears 85% of the clean
    height (and the projected plate stays inside 1.10 * h): because the caller
    always resizes to canvas height, a tilted plate that rises across a very
    wide line cannot keep both glyph size and full tilt. Glyph size wins, so
    the tilt fades as the aspect grows and the pose approaches frontal. In
    ``zoom`` mode that loop is skipped: the full pose is projected, its
    bounding box is still fitted to the same span (so ``out_h`` is unchanged
    and the memory bound holds), and the glyphs shrink by however much the
    tilt magnified the box. Both modes wager on the same canvas height; they
    differ only in which side pays. Lines at or beyond 4096:1 are left
    untouched in either mode rather than risking a degenerate plate; that is
    far beyond any realistic OCR crop.

    Walls are also bounded by the line's own typography. ``depth`` is the
    upper bound, but the wall height in pixels is capped at half the line's
    narrowest interior ink-free column gap (measured from the ink mask).
    Dense scripts leave only 1-2 px between stacked marks; at the configured
    depth those walls reach across the gap, meet the neighbour's walls and
    fuse glyphs into one connected blob, which keeps the label but destroys
    the sample. Capping preserves the connected components (and therefore
    legibility); the appearance gives way, not the label. When no interior
    gap is measurable -- one touching blob -- the configured depth is used
    unchanged. The cap does not draw from the RNG, so the seeded pose
    sequence is identical with and without it.

    Guards return the untouched input: an unsupported channel count, a side
    shorter than 6 px, no ink, a mostly-ink canvas, ink shorter than 6 px, a
    line at least 4096 times wider than tall, a projection that would clip
    the near plane, or one that loses its convex orientation.
    """
    if img.ndim == 2:
        channels = 1
    elif img.ndim == 3 and img.shape[2] == 3:
        channels = 3
    else:
        return img

    h, w = img.shape[:2]
    if h < 6 or w < 6:
        return img
    # A line this long cannot keep its glyph budget across the pose; return
    # the input rather than a plate the caller would shrink. Checked before
    # any RNG draw, so the seeded pose sequence is unchanged.
    if w >= _EXTRUSION_MAX_ASPECT * h:
        return img

    depth = float(np.clip(depth, 0.0, 0.5))
    yaw = float(np.clip(yaw, 0.0, 60.0))
    pitch = float(np.clip(pitch, 0.0, 60.0))
    shadow = float(np.clip(shadow, 0.0, 1.0))

    bg = _estimate_bg_per_channel(img)
    img_f = img.astype(np.float32)
    if channels == 1:
        deviation = np.abs(img_f - bg[0])
    else:
        deviation = np.max(np.abs(img_f - np.asarray(bg, dtype=np.float32)), axis=2)

    ink = deviation > _HALO_INK_DEV
    ink_count = int(np.count_nonzero(ink))
    # No ink, or a page that is mostly ink: a raised plate would erase the line.
    if ink_count == 0 or ink_count > 0.90 * h * w:
        return img
    ys, _xs = np.nonzero(ink)
    ink_height = int(ys.max() - ys.min() + 1)
    # Under ~6 px there is no extrudable body left.
    if ink_height < 6:
        return img

    # Pose. Drawn in a fixed order from the module RNG so a per-worker seed
    # reproduces the same pose for the same image.
    strength = float(np.clip(intensity, 0.0, 1.0))
    scale = 0.5 + 0.5 * strength
    yaw_deg = yaw * scale * (1.0 if random.random() < 0.5 else -1.0)
    pitch_deg = pitch * scale * (1.0 if random.random() < 0.5 else -1.0)
    roll_deg = random.uniform(-2.0, 2.0) * scale

    yaw_rad, pitch_rad, roll_deg_rad = (
        np.deg2rad(yaw_deg),
        np.deg2rad(pitch_deg),
        np.deg2rad(roll_deg),
    )

    # Camera distance follows the long side so the perspective ratio is the
    # same at every aspect. The focal length starts nominal and is
    # renormalised below, once the projected plate can be measured.
    size = float(max(h, w))
    nominal_focal = 1.6 * size
    page_distance = 1.9 * size
    # Legibility bound: walls may not cross half the line's narrowest gap, or
    # they meet the neighbouring glyph and fuse the pair. The configured depth
    # stays the upper bound (see `_extrusion_depth_px`).
    depth_px = _extrusion_depth_px(depth, ink_height, ink)
    # 2% of the short side: enough that no ink touches the border, and it
    # does not grow with the line the way a long-side margin did.
    margin = int(min(24, max(3, round(0.02 * min(h, w)))))
    # The plate is normalised to the height *inside* the border, so the
    # margins are not added on top of a full-height plate: out_h then equals
    # the input height and the caller's resize back to the line height is
    # ~1:1 instead of shrinking every glyph by 2 * margin / h.
    target_span = max(1.0, float(h - 2 * margin))
    # Near-plane safety check. The 200 px threshold is reduced on small
    # canvases; otherwise a 48 px strip would be rejected wholesale even
    # though its projection is perfectly sane.
    near_z = min(200.0, 0.5 * page_distance)

    axis_x = np.array([1.0, 0.0, 0.0])
    axis_y = np.array([0.0, 1.0, 0.0])
    axis_z = np.array([0.0, 0.0, 1.0])

    def _centre(damping: float) -> np.ndarray:
        # A pitch-tilted page is shifted below the optical axis so its far
        # edge climbs instead of being cropped; this is what makes the plane
        # read as falling away rather than floating. The shift follows the
        # *damped* pitch: the undamped offset is a long lever arm, so at a
        # wide aspect even a negligible residual yaw would swing it across
        # the line and blow up the projected span.
        return np.array(
            [0.0, -0.55 * page_distance * np.sin(pitch_rad * damping), page_distance],
            dtype=np.float64,
        )

    centre = _centre(1.0)

    def _corners(height: float, focal: float, centre: np.ndarray) -> np.ndarray | None:
        origin = (
            centre - height * axis_z - (w / 2.0) * axis_x + (h / 2.0) * axis_y
        )
        points: list[tuple[float, float]] = []
        for px, py in ((0.0, 0.0), (w, 0.0), (w, h), (0.0, h)):
            q = origin + px * axis_x - py * axis_y
            if q[2] <= near_z:
                return None
            points.append((focal * q[0] / q[2], -focal * q[1] / q[2]))
        return np.asarray(points, dtype=np.float64)

    def _project(px: float, py: float, centre: np.ndarray) -> np.ndarray | None:
        """Project one page point at unit focal length (x/z, -y/z)."""
        origin = centre - (w / 2.0) * axis_x + (h / 2.0) * axis_y
        q = origin + px * axis_x - py * axis_y
        if q[2] <= near_z:
            return None
        return np.array([q[0] / q[2], -q[1] / q[2]], dtype=np.float64)

    def _convex(points: np.ndarray | None) -> bool:
        if points is None:
            return False
        for index in range(4):
            ax, ay = points[index]
            bx, by = points[(index + 1) % 4]
            cx, cy = points[(index + 2) % 4]
            if (bx - ax) * (cy - by) - (by - ay) * (cx - bx) <= 1e-6:
                return False
        return True

    # Pose fitting. `damp` fades the tilt until the glyph budget survives the
    # caller's fit-to-height resize; `zoom` keeps the sampled tilt at full
    # strength and lets the glyphs shrink by the same factor instead.
    span_limit = _EXTRUSION_MAX_PROJECTED_SPAN * h
    # On canvases too short for the fixed border to leave 85% of the height,
    # the best a frontal pose can do is target_span / h; asking for more
    # would make the loop return the input on every such line. The 1% slack
    # absorbs the residual tilt left after the last halving.
    glyph_floor = min(_EXTRUSION_MIN_GLYPH_SCALE, 0.99 * target_span / float(h))
    damping = 1.0
    base_quad = face_quad = None
    if str(pose_fit).strip().lower() == "zoom":
        # Full sampled pose: no halving. The projection below still fits the
        # plate's bounding box to the same span, so the canvas height and the
        # memory bound are unchanged; only the glyph scale gives way.
        rot = _extrusion_rotation(yaw_rad, pitch_rad, roll_deg_rad)
        axis_x, axis_y, axis_z = rot[:, 0], rot[:, 1], rot[:, 2]
        centre = _centre(1.0)
        base_quad = _corners(0.0, nominal_focal, centre)
        face_quad = _corners(depth_px, nominal_focal, centre)
        # Near-plane clipping is a guard, not a reason to damp: return the
        # input untouched exactly as the degenerate-projection path does.
        if base_quad is None or face_quad is None:
            return img
    else:
        for _attempt in range(8):
            rot = _extrusion_rotation(
                yaw_rad * damping, pitch_rad * damping, roll_deg_rad * damping
            )
            axis_x, axis_y, axis_z = rot[:, 0], rot[:, 1], rot[:, 2]
            centre = _centre(damping)
            base_quad = _corners(0.0, nominal_focal, centre)
            face_quad = _corners(depth_px, nominal_focal, centre)
            if base_quad is None or face_quad is None:
                damping *= 0.5
                continue
            points = np.vstack([base_quad, face_quad])
            span_px = float(points[:, 1].max() - points[:, 1].min())
            span_unit = span_px / nominal_focal
            # Glyph scale at the page centre after normalising: the projected
            # height of one page pixel there, times the span the plate is fitted
            # to, divided by the bounding-box span that actually gets fitted.
            # A pose that magnifies the near end more than the centre spends the
            # glyph-size budget and is damped further, even if the bbox already
            # fits. Both factors are pure focal-length ratios, so this is a view
            # of the same geometry, not a second camera.
            centre_point = _project(w / 2.0, h / 2.0, centre)
            lower_point = _project(w / 2.0, h / 2.0 + 1.0, centre)
            if centre_point is None or lower_point is None:
                damping *= 0.5
                continue
            glyph_unit = float(np.hypot(*(lower_point - centre_point)))
            glyph_scale = target_span * glyph_unit / max(span_unit, 1e-9)
            if span_px <= span_limit and glyph_scale >= glyph_floor - 1e-9:
                break
            damping *= 0.5
        else:
            # The last of the eight attempts still runs at 1/128 of the sampled
            # tilt; that near-frontal plate projects at ~0.84 * h and clears the
            # glyph budget, so this is unreachable for realistic crops (including
            # the 4096:1 case, which the earlier guard already excludes). A
            # degenerate projection returns the input untouched instead of a
            # silently downscaled copy.
            return img

    if not (_convex(base_quad) and _convex(face_quad)):
        return img
    assert base_quad is not None and face_quad is not None

    # Normalise the projection. Scaling only the focal length is a pure zoom:
    # perspective, the pose and the near-plane geometry are untouched.
    span_points = np.vstack([base_quad, face_quad])[:, 1]
    projected_height = float(span_points.max() - span_points.min())
    focal = nominal_focal * (target_span / max(projected_height, 1e-6))
    base_quad = _corners(0.0, focal, centre)
    face_quad = _corners(depth_px, focal, centre)
    assert base_quad is not None and face_quad is not None

    all_points = np.vstack([base_quad, face_quad])
    min_x, min_y = all_points.min(axis=0)
    max_x, max_y = all_points.max(axis=0)
    out_w = int(np.ceil(max_x - min_x)) + 2 * margin
    out_h = int(np.ceil(max_y - min_y)) + 2 * margin
    # Memory guard only: with the height normalised above, the canvas tracks
    # the input size, so realistic lines never take this path.
    if out_w * out_h > 16 * h * w:
        return img
    offset_x = margin - float(min_x)
    offset_y = margin - float(min_y)

    def _homography(height: float) -> np.ndarray:
        origin = centre - height * axis_z - (w / 2.0) * axis_x + (h / 2.0) * axis_y
        return np.array(
            [
                [
                    focal * axis_x[0] + offset_x * axis_x[2],
                    -focal * axis_y[0] - offset_x * axis_y[2],
                    focal * origin[0] + offset_x * origin[2],
                ],
                [
                    -focal * axis_x[1] + offset_y * axis_x[2],
                    focal * axis_y[1] - offset_y * axis_y[2],
                    -focal * origin[1] + offset_y * origin[2],
                ],
                [axis_x[2], -axis_y[2], origin[2]],
            ],
            dtype=np.float64,
        )

    bg_fill: float | tuple[float, ...] = (
        float(bg[0]) if channels == 1 else tuple(float(v) for v in bg)
    )

    def _warp(page: np.ndarray, height: float, border: float | tuple[float, ...]) -> np.ndarray:
        return cv2.warpPerspective(
            page,
            _homography(height),
            (out_w, out_h),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=border,
        )

    # Paper: the page with the ink footprint erased, so the raised faces and
    # walls provide all the ink pixels instead of a flat ghost underneath.
    paper = img_f.copy()
    paper[ink] = np.asarray(bg, dtype=np.float32)
    out = _warp(paper, 0.0, bg_fill)

    ink_pixels = img_f[ink]
    if channels == 1:
        ink_colour = float(np.median(ink_pixels))
    else:
        ink_colour = tuple(float(v) for v in np.median(ink_pixels, axis=0))

    ink_page = ink.astype(np.float32)

    # Cast shadow: the silhouette offset along a fixed page-space light
    # direction (upper-left light, so the shadow falls down-right), blurred
    # and composited on the page before the walls.
    if shadow > 0.0:
        shadow_sigma = max(1.0, 0.8 * depth_px)
        shadow_shift = max(1.0, 1.15 * depth_px)
        shadow_page = cv2.warpAffine(
            ink_page,
            np.array(
                [[1.0, 0.0, 0.85 * shadow_shift], [0.0, 1.0, shadow_shift]],
                dtype=np.float64,
            ),
            (w, h),
            flags=cv2.INTER_LINEAR,
            borderMode=cv2.BORDER_CONSTANT,
            borderValue=0.0,
        )
        shadow_page = cv2.GaussianBlur(
            shadow_page, (0, 0), sigmaX=shadow_sigma, sigmaY=shadow_sigma
        )
        shadow_warped = np.clip(_warp(shadow_page, 0.0, 0.0), 0.0, 1.0) * (0.75 * shadow)
        shadow_alpha = shadow_warped[..., None] if channels == 3 else shadow_warped
        out = out * (1.0 - shadow_alpha)

    # Walls: one projected silhouette per height slice, far to near. Each
    # slice moves with the page normal, so the walls converge with the plane.
    slice_count = 10
    for index in range(slice_count - 1):
        height = depth_px * index / (slice_count - 1)
        shade = 0.52 + 0.38 * (index / max(1, slice_count - 2))
        mask = np.clip(_warp(ink_page, height, 0.0), 0.0, 1.0)
        alpha = mask[..., None] if channels == 3 else mask
        if isinstance(ink_colour, float):
            wall = float(np.clip(ink_colour * shade, 0.0, 255.0))
        else:
            wall = tuple(float(np.clip(value * shade, 0.0, 255.0)) for value in ink_colour)
        out = out * (1.0 - alpha) + np.asarray(wall, dtype=np.float32) * alpha

    # Top face: the front-most slice, in the sampled ink colour or the
    # original rendered pixels.
    face_mask = np.clip(_warp(ink_page, depth_px, 0.0), 0.0, 1.0)
    face_alpha = face_mask[..., None] if channels == 3 else face_mask
    if str(face_color).strip().lower() == "ink":
        face_page = np.zeros_like(img_f)
        face_page[ink] = img_f[ink]
        face_pixels = _warp(face_page, depth_px, 0.0)
        out = out * (1.0 - face_alpha) + face_pixels
    else:
        out = out * (1.0 - face_alpha) + np.asarray(ink_colour, dtype=np.float32) * face_alpha

    return np.clip(out, 0, 255).astype(np.uint8)


# Registry

# Methods that produce better results when operating on RGB input rather than grayscale.
_RGB_PREFERRED_METHODS: frozenset[str] = frozenset(
    {
        "hsv",
        "reverse",
        "brightness_contrast",
        "gradient_illumination",
        "rotation",
    }
)

# Unified registry: all 28 augmentation methods.
AUG_METHODS: dict[str, Any] = {
    # Generator-side (scanner/camera degradation simulation)
    "sauvola": apply_sauvola,
    "geo_warp": apply_geo_warp,
    "vertical_crop": apply_vertical_crop,
    "blur": apply_blur,
    "distortion": apply_distortion,
    "albu_noise": apply_albu_noise,
    "jpeg_compression": apply_jpeg_compression,
    "rotation": apply_rotation,
    "salt_pepper": apply_salt_pepper,
    "background_texture": apply_background_texture,
    "lowdpi": apply_lowdpi,
    "oversample": apply_oversample,
    "extreme_resize": apply_extreme_resize,
    "low_contrast_caption": apply_low_contrast_caption,
    # Training-time simulation
    "perspective": apply_perspective,
    "elastic": apply_elastic,
    "random_crop": apply_random_crop,
    "online_blur": apply_online_blur,
    "online_noise": apply_online_noise,
    "hsv": apply_hsv,
    "reverse": apply_reverse,
    "brightness_contrast": apply_brightness_contrast,
    "pixelation": apply_pixelation,
    "gradient_illumination": apply_gradient_illumination,
    "morphological": apply_morphological,
    "anisotropic_dilation": apply_anisotropic_dilation,
    "luminous_halo": apply_luminous_halo,
    "extrusion": apply_extrusion,
}

# Replace with Rust-accelerated implementations when available

_RUST_METHODS = [
    "sauvola",
    "geo_warp",
    "vertical_crop",
    "blur",
    "jpeg_compression",
    "rotation",
    "salt_pepper",
    "background_texture",
    "lowdpi",
    "oversample",
    "perspective",
    "elastic",
    "random_crop",
    "online_blur",
    "online_noise",
    "hsv",
    "reverse",
    "brightness_contrast",
    "pixelation",
    # NOTE: gradient_illumination excluded;
    # Rust is grayscale-only but the rendering pipeline passes RGB for _RGB_PREFERRED_METHODS members.
    "morphological",
    "anisotropic_dilation",
]

# Grayscale-only Rust methods that lack a native RGB variant. When the pipeline
# runs in RGB color-mode the clean canvas is a HxWx3 array, but these native
# functions accept only a 2D (HxW) uint8 array -- passing RGB raises the PyO3
# error "'ndarray' object cannot be converted to 'PyArray<T, D>'". Wrap them so
# RGB input is collapsed to grayscale, transformed once, and expanded back to
# RGB. Applying the kernel per-channel would be wrong for the many methods that
# draw fresh randomness each call (perspective, elastic, geo_warp, salt_pepper,
# random_crop, ...): each channel would get a different transform,
# desynchronising the channels and introducing chromatic fringing. A single
# grayscale pass keeps the three channels consistent. (The RGB-preferred methods
# -- hsv, reverse, brightness_contrast, rotation -- are already RGB-aware
# wrappers exported by _rust_accel, drawing one shared random draw and applying
# it to all channels together, and are excluded here.)
_GRAYSCALE_ONLY_RUST_METHODS: frozenset[str] = frozenset(_RUST_METHODS) - _RGB_PREFERRED_METHODS


def _wrap_grayscale_rust_fn(rust_fn: Any) -> Any:
    """Wrap a 2D-only Rust augmentation so RGB input is handled via grayscale.

    RGB (HxWx3) arrays are converted to a single grayscale plane, passed through
    the native 2D kernel once, then broadcast back to 3 channels. Grayscale
    (HxW) input is passed straight through.
    """

    def _wrapper(img: np.ndarray, intensity: float, **kwargs: Any) -> np.ndarray | None:
        if img.ndim == 3 and img.shape[2] == 3:
            gray = cv2.cvtColor(img, cv2.COLOR_RGB2GRAY)
            result = rust_fn(np.ascontiguousarray(gray), intensity)
            if result is None:
                return None
            if result.ndim == 2:
                return cv2.cvtColor(result, cv2.COLOR_GRAY2RGB)
            return result
        return rust_fn(np.ascontiguousarray(img), intensity)

    return _wrapper


PYTHON_AUG_METHODS: dict[str, Any] = dict(AUG_METHODS)
_RUST_ACCEL_FUNCTIONS: set[Any] = set()
try:
    from . import _rust_accel as _ra  # type: ignore[import-untyped,assignment]

    if _ra.HAS_RUST_ACCEL:
        _replaced = 0
        for _method in _RUST_METHODS:
            _rust_fn = getattr(_ra, f"apply_{_method}", None)
            if _rust_fn is not None and _method in AUG_METHODS:
                if _method in _GRAYSCALE_ONLY_RUST_METHODS:
                    fn = _wrap_grayscale_rust_fn(_rust_fn)
                else:
                    fn = _rust_fn
                _RUST_ACCEL_FUNCTIONS.add(fn)
                AUG_METHODS[_method] = fn
                _replaced += 1
        if _replaced:
            _LOGGER.info(
                "Rust acceleration: %d/%d augmentation methods using native code",
                _replaced,
                len(_RUST_METHODS),
            )
except ImportError:
    pass

del _RUST_METHODS

# Backward-compatibility alias.
OFFLINE_AUG_METHODS = AUG_METHODS
