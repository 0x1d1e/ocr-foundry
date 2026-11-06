"""Deterministic page affine geometry, separate from line augmentation.

Coordinates use continuous pixel edges; pixel (i, j) has center (i+.5, j+.5).
Only numerical errors within 1e-9 pixels of an integer are snapped. OpenCV's
integer-center convention is handled only at the rasterization boundary.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np

from .errors import InputValidationError

_SNAP_TOLERANCE = 1e-9
# Bound memory and respect warpAffine's SHRT_MAX dimension restriction.
_MAX_DIMENSION = 32766
_MAX_PIXELS = 64_000_000


def _transform_regions(lines: list[dict[str, Any]], tables: list[dict[str, Any]] | None, mapper: Any) -> None:
    regions = [word for line in lines for word in line.get("words", [])]
    for table in tables or []:
        regions.append(table)
        regions.extend(table["cells"])
    for region in regions:
        polygon = mapper(region["polygon"])
        bounds = np.asarray(polygon)
        low, high = np.floor(bounds.min(axis=0)).astype(int), np.ceil(bounds.max(axis=0)).astype(int)
        region["polygon"] = polygon
        region["box"] = {"x": int(low[0]), "y": int(low[1]),
                         "w": int(high[0]-low[0]), "h": int(high[1]-low[1])}


def _snap(values: np.ndarray) -> np.ndarray:
    nearest = np.rint(values)
    return np.where(np.abs(values - nearest) <= _SNAP_TOLERANCE, nearest, values)


def _size(width: int, height: int) -> tuple[int, int]:
    if not (1 <= width <= _MAX_DIMENSION and 1 <= height <= _MAX_DIMENSION):
        raise InputValidationError(
            f"page transform dimensions must be between 1 and {_MAX_DIMENSION} pixels"
        )
    if width * height > _MAX_PIXELS:
        raise InputValidationError(f"page transform exceeds {_MAX_PIXELS} pixels")
    return width, height


def _translation(x: float, y: float) -> np.ndarray:
    return np.array([[1, 0, x], [0, 1, y], [0, 0, 1]], dtype=np.float64)


def _corners(x: float, y: float, w: float, h: float) -> list[list[float]]:
    return [[x, y], [x + w, y], [x + w, y + h], [x, y + h]]


def _points(matrix: np.ndarray, points: list[list[float]]) -> np.ndarray:
    array = np.asarray(points, dtype=np.float64)
    result = array @ matrix[:2, :2].T + matrix[:2, 2]
    if not np.isfinite(result).all():
        raise InputValidationError("page transform produced non-finite annotation coordinates")
    return _snap(result)


@dataclass(frozen=True)
class PageTransform:
    """One source-to-output matrix and its pre-crop rasterization plan."""

    matrix: np.ndarray
    expanded_matrix: np.ndarray
    source_size: tuple[int, int]
    expanded_size: tuple[int, int]
    output_size: tuple[int, int]
    crop: tuple[int, int, int, int] | None
    operations: list[dict[str, Any]]
    flip: str = "none"
    def provenance(self) -> dict[str, Any]:
        return {
            "contract_version": 1,
            "coordinate_convention": "continuous_pixel_edges; centers=(i+0.5,j+0.5); x_right,y_down",
            "matrix": self.matrix.tolist(),
            "source_size": list(self.source_size),
            "output_size": list(self.output_size),
            "operations": self.operations,
            "interpolation": "linear",
            "border": {"mode": "constant", "value": 255},
        }

    def points(self, points: list[list[float]]) -> list[list[float]]:
        """Map and validate geometry, allowing only numerical snapping at bounds."""
        result = _points(self.matrix, points)
        width, height = self.output_size
        if (result < 0).any() or (result > [width, height]).any():
            raise InputValidationError(
                "page crop would remove line canvas or annotation geometry; "
                "the complete line canvas including padding must survive"
            )
        return result.tolist()

    def annotations(self, lines: list[dict[str, Any]], spans: list[dict[str, Any]],
                    tables: list[dict[str, Any]] | None = None) -> None:
        """Move existing logical lines and matching one-per-line hierarchy spans."""
        for line, span in zip(lines, spans, strict=True):
            box = line["box"]
            polygon = self.points(_corners(box["x"], box["y"], box["w"], box["h"]))
            bounds = np.asarray(polygon)
            low = np.floor(bounds.min(axis=0)).astype(int)
            high = np.ceil(bounds.max(axis=0)).astype(int)
            line["box"] = {
                "x": int(low[0]),
                "y": int(low[1]),
                "w": int(high[0] - low[0]),
                "h": int(high[1] - low[1]),
            }
            line["canvas_polygon"] = polygon
            if "polygon" in line:
                line["polygon"] = self.points(line["polygon"])
            if "baseline" in line:
                line["baseline"]["points"] = self.points(line["baseline"]["points"])
            span["box"] = line["box"].copy()
            span["canvas_polygon"] = [point.copy() for point in polygon]
        _transform_regions(lines, tables, self.points)

    def raster(self, canvas: np.ndarray) -> np.ndarray:
        """Resample scale/rotation once, then crop without resampling or ink loss."""
        if np.array_equal(self.expanded_matrix, np.eye(3)):
            expanded = canvas
        else:
            cv_matrix = _translation(-0.5, -0.5) @ self.expanded_matrix @ _translation(0.5, 0.5)
            expanded = cv2.warpAffine(
                canvas,
                cv_matrix[:2],
                self.expanded_size,
                flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=255 if canvas.ndim == 2 else (255, 255, 255),
            )
        if self.crop is not None:
            x, y, w, h = self.crop
            # Check every channel, including antialiased fringes outside canvas bounds.
            if any(
                np.any(part != 255)
                for part in (
                    expanded[:y],
                    expanded[y + h :],
                    expanded[y : y + h, :x],
                    expanded[y : y + h, x + w :],
                )
            ):
                raise InputValidationError("page crop would remove nonwhite raster pixels")
            cropped = expanded[y : y + h, x : x + w].copy()
        else:
            cropped = expanded

        if self.flip == "horizontal":
            return cv2.flip(cropped, 1)
        if self.flip == "vertical":
            return cv2.flip(cropped, 0)
        if self.flip == "both":
            return cv2.flip(cropped, -1)
        return cropped


def plan_page_transform(
    width: int,
    height: int,
    scale: float,
    rotation: float,
    crop: tuple[int, int, int, int] | None,
    flip: str = "none",
) -> PageTransform:
    """Validate fixed parameters and plan resize -> expanded CCW rotation -> crop -> flip."""
    if not math.isfinite(scale) or scale <= 0:
        raise InputValidationError("page scale must be a positive finite number")
    if not math.isfinite(rotation):
        raise InputValidationError("page rotation must be finite")
    _size(width, height)
    scaled = [width * scale, height * scale]
    if not all(math.isfinite(value) and value <= _MAX_DIMENSION + 0.5 for value in scaled):
        raise InputValidationError("page scale produces impossible dimensions")
    sw, sh = _size(round(scaled[0]), round(scaled[1]))
    resize = np.diag([sw / width, sh / height, 1.0])
    # Signed remainder retains tiny negative angles that % 360 can round to 360.
    angle = math.remainder(rotation, 360)
    if angle % 90 == 0:
        # Exact cardinal coefficients avoid trig roundoff without erasing small
        # but intentional rotations near a cardinal angle.
        cos, sin = ((1, 0), (0, 1), (-1, 0), (0, -1))[int(angle // 90) % 4]
    else:
        radians = math.radians(angle)
        cos, sin = math.cos(radians), math.sin(radians)
    # In y-down coordinates positive angles move rightward points upward (CCW).
    rotate = np.array([[cos, sin, 0], [-sin, cos, 0], [0, 0, 1]], dtype=np.float64)
    rotate = _translation(sw / 2, sh / 2) @ rotate @ _translation(-sw / 2, -sh / 2)
    corners = _points(rotate, _corners(0, 0, sw, sh))
    low, high = corners.min(axis=0), corners.max(axis=0)
    extent = _snap(high - low)
    ew, eh = _size(math.ceil(extent[0]), math.ceil(extent[1]))
    expanded_matrix = _translation(-low[0], -low[1]) @ rotate @ resize
    matrix = expanded_matrix
    output_size = (ew, eh)
    operations: list[dict[str, Any]] = [
        {
            "operation": "resize",
            "scale": scale,
            "size": [sw, sh],
            "actual_scale": [sw / width, sh / height],
        },
        {"operation": "rotate", "degrees": rotation, "expanded_size": [ew, eh]},
    ]
    if crop is not None:
        if len(crop) != 4 or any(type(value) is not int for value in crop):
            raise InputValidationError("page crop must be an integer rectangle X Y W H")
        x, y, w, h = crop
        if x < 0 or y < 0 or w <= 0 or h <= 0 or x + w > ew or y + h > eh:
            raise InputValidationError("page crop must be positive and inside the expanded page")
        matrix = _translation(-x, -y) @ matrix
        output_size = (w, h)
        operations.append({"operation": "crop", "rectangle": list(crop)})
    if flip not in {"none", "horizontal", "vertical", "both"}:
        raise InputValidationError(f"invalid flip mode {flip!r}; must be 'none', 'horizontal', 'vertical', or 'both'")
    if flip != "none":
        ow, oh = output_size
        sx = -1.0 if flip in {"horizontal", "both"} else 1.0
        sy = -1.0 if flip in {"vertical", "both"} else 1.0
        tx = float(ow) if flip in {"horizontal", "both"} else 0.0
        ty = float(oh) if flip in {"vertical", "both"} else 0.0
        flip_mat = np.array([[sx, 0.0, tx], [0.0, sy, ty], [0.0, 0.0, 1.0]], dtype=np.float64)
        matrix = flip_mat @ matrix
        operations.append({"operation": "flip", "mode": flip})
    return PageTransform(
        matrix, expanded_matrix, (width, height), (ew, eh), output_size, crop, operations, flip
    )
