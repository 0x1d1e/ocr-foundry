"""Contract v4 page geometry: perspective + seeded piecewise-affine elastic mesh.

Pipeline (pixel-edge float64 coordinates, pixel (i, j) centered at (i+.5, j+.5)):

    source -> actual resize -> expanded rotation        (``plan_page_transform``)
           -> perspective homography on the rotated page corners
           -> support expansion (translate so the bilinear footprint fits)
           -> elastic 5x5 piecewise-affine mesh (optional)
           -> integer crop
           -> (photometric degradation lives in ``layout_degradation``)

Pre-mesh geometry composes into one homogeneous matrix ``H`` (division by the
third coordinate is mandatory). Annotation points go forward through ``H`` and
the mesh. Pixels go backwards: each destination center is mapped through the
exact inverse mesh and ``H^-1``, then shifted by -.5 for ``cv2.remap`` (integer
centers) with a constant white border. Maps are built in row strips; only the
strip is cast to float32, at the OpenCV boundary.

With neither perspective nor mesh, the unchanged affine planner is reused and
the model is plain ``homography`` (an affine matrix).
"""

from __future__ import annotations

import math
import numbers
from typing import TYPE_CHECKING, Any

import cv2
import numpy as np

from . import layout_degradation as degradation
from . import layout_mesh as mesh_mod
from .errors import InputValidationError
from .layout_transform import (
    PageTransform,
    _corners,
    _points,
    _size,
    _snap,
    _translation,
    plan_page_transform,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

CONTRACT_VERSION = 2
PERSPECTIVE_BOUND = 0.1  # of the smaller expanded-page dimension
_STRIP_PIXELS = 1 << 20
_FAR = -1.0e6  # remap coordinate that always lands in the white border
_COORDINATE_CONVENTION = "continuous_pixel_edges; centers=(i+0.5,j+0.5); x_right,y_down"
_BORDER = {"mode": "constant", "value": 255}


def validate_perspective(offsets: Sequence[float] | None) -> tuple[float, ...] | None:
    """Return the eight offsets, or None for absent/all-zero (a no-op)."""
    if offsets is None:
        return None
    if isinstance(offsets, (str, bytes, bytearray, memoryview)):
        raise InputValidationError("page perspective must be eight finite numbers")
    try:
        raw = list(offsets)
    except TypeError as exc:
        raise InputValidationError("page perspective must be eight finite numbers") from exc
    if len(raw) != 8 or any(
        isinstance(v, (bool, np.bool_))
        or not isinstance(v, numbers.Real)
        or not math.isfinite(float(v))
        for v in raw
    ):
        raise InputValidationError("page perspective must be eight finite numbers")
    values = tuple(float(v) for v in raw)
    return None if all(v == 0.0 for v in values) else values


def validate_elastic_amplitude(amplitude: float) -> float:
    """Validate and normalize the non-negative elastic mesh amplitude bound."""
    if isinstance(amplitude, (bool, np.bool_)) or not isinstance(amplitude, numbers.Real):
        raise InputValidationError("page elastic amplitude must be a number")
    value = float(amplitude)
    if not math.isfinite(value) or value < 0:
        raise InputValidationError("page elastic amplitude must be finite and non-negative")
    return value


def _divide(matrix: np.ndarray, points: np.ndarray) -> np.ndarray:
    """Apply a homography with mandatory homogeneous division."""
    homogeneous = np.c_[points, np.ones(len(points))] @ matrix.T
    w = homogeneous[:, 2]
    if not (np.isfinite(homogeneous).all() and (w > 0).all()):
        raise InputValidationError("page perspective denominator is not positive over the page")
    return homogeneous[:, :2] / w[:, None]


def homography_from_corners(source: np.ndarray, target: np.ndarray) -> np.ndarray:
    """Exact float64 DLT with h33=1 for four corner correspondences."""
    rows, rhs = [], []
    for (x, y), (u, v) in zip(source, target, strict=True):
        rows += [[x, y, 1, 0, 0, 0, -u * x, -u * y], [0, 0, 0, x, y, 1, -v * x, -v * y]]
        rhs += [u, v]
    try:
        h = np.linalg.solve(np.asarray(rows, np.float64), np.asarray(rhs, np.float64))
    except np.linalg.LinAlgError as exc:
        raise InputValidationError("page perspective homography is singular") from exc
    return np.append(h, 1.0).reshape(3, 3)


def validate_homography(
    matrix: np.ndarray,
    corners: np.ndarray,
    targets: np.ndarray,
    support_corners: np.ndarray,
) -> None:
    """Reject non-finite, non-convex, singular, poorly conditioned or pole-crossing maps."""
    if not np.isfinite(matrix).all():
        raise InputValidationError("page perspective homography is not finite")
    cross = []
    for k in range(4):
        e1 = targets[(k + 1) % 4] - targets[k]
        e2 = targets[(k + 2) % 4] - targets[(k + 1) % 4]
        cross.append(e1[0] * e2[1] - e1[1] * e2[0])
    if not all(c > 0 for c in cross):
        raise InputValidationError("page perspective must stay convex and keep orientation")
    with np.errstate(all="ignore"):
        if not np.isfinite(cond := np.linalg.cond(matrix)) or cond > 1e8:
            raise InputValidationError("page perspective homography is not well conditioned")
    homogeneous = np.c_[support_corners, np.ones(4)] @ matrix.T
    w = homogeneous[:, 2]
    if not (np.isfinite(w).all() and (w > 0).all() and w.min() >= 1e-3 * w.max()):
        raise InputValidationError(
            "page perspective denominator changes sign or approaches zero over the source support"
        )
    page = np.c_[corners, np.ones(4)] @ matrix.T
    scale = float(np.abs(targets).max()) or 1.0
    if not np.allclose(page[:, :2] / page[:, 2:3], targets, rtol=0, atol=1e-6 * scale):
        raise InputValidationError("page perspective homography does not reproject its corners")


class PageWarp:
    """A planned v4 page transform with the same interface as ``PageTransform``."""

    def __init__(
        self,
        *,
        affine: PageTransform,
        h: np.ndarray | None,
        support_quad: np.ndarray | None,
        mesh: mesh_mod.Mesh | None,
        premesh_size: tuple[int, int],
        crop: tuple[int, int, int, int] | None,
        flip: str = "none",
        operations: list[dict[str, Any]],
        extra: dict[str, Any],
    ) -> None:
        self.affine = affine
        self.h = h
        self.support_quad = support_quad
        self.mesh = mesh
        self.premesh_size = premesh_size
        self.crop = crop
        self.flip = flip
        self.operations = operations
        self.extra = extra
        self.warped = h is not None
        if not self.warped:
            self.output_size = affine.output_size
        elif crop is not None:
            self.output_size = (crop[2], crop[3])
        else:
            self.output_size = premesh_size
        self.crop_translation = (-crop[0], -crop[1]) if crop is not None else (0, 0)
        self.source_size = affine.source_size

    # ----- geometry -------------------------------------------------------------------------
    def _forward(self, points: np.ndarray, *, closed: bool | None = None) -> np.ndarray:
        """Map source points; ``closed`` True/False splits polygons/polylines at mesh edges."""
        if not self.warped:
            return _points(self.affine.matrix, points.tolist())
        assert self.h is not None
        pre = _divide(self.h, points)
        if self.mesh is None:
            mapped = pre
        elif closed is None:
            mapped = self.mesh.forward(pre)
        else:
            mapped = self.mesh.polyline(pre, closed)
        mapped = mapped + np.asarray(self.crop_translation, np.float64)
        if self.flip != "none":
            w, h = (self.crop[2], self.crop[3]) if self.crop is not None else self.premesh_size
            if self.flip in {"horizontal", "both"}:
                mapped[:, 0] = float(w) - mapped[:, 0]
            if self.flip in {"vertical", "both"}:
                mapped[:, 1] = float(h) - mapped[:, 1]
        if not np.isfinite(mapped).all():
            raise InputValidationError("page transform produced non-finite annotation coordinates")
        return _snap(mapped)
    def points(self, points: list[list[float]], *, closed: bool | None = None) -> list[list[float]]:
        result = self._forward(np.asarray(points, np.float64), closed=closed)
        width, height = self.output_size
        if (result < 0).any() or (result > [width, height]).any():
            raise InputValidationError(
                "page crop would remove line canvas or annotation geometry; "
                "the complete line canvas including padding must survive"
            )
        return result.tolist()

    def annotations(self, lines: list[dict[str, Any]], spans: list[dict[str, Any]],
                    tables: list[dict[str, Any]] | None = None) -> None:
        for line, span in zip(lines, spans, strict=True):
            box = line["box"]
            polygon = self.points(_corners(box["x"], box["y"], box["w"], box["h"]), closed=True)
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
                line["polygon"] = self.points(line["polygon"], closed=True)
            if "baseline" in line:
                line["baseline"]["points"] = self.points(line["baseline"]["points"], closed=False)
            span["box"] = line["box"].copy()
            span["canvas_polygon"] = [point.copy() for point in polygon]
        from .layout_transform import _transform_regions
        _transform_regions(lines, tables, lambda polygon: self.points(polygon, closed=True))

    # ----- pixels ---------------------------------------------------------------------------
    def _in_support(self, q: np.ndarray) -> np.ndarray:
        assert self.support_quad is not None
        inside = np.ones(len(q), dtype=bool)
        quad = self.support_quad
        for k in range(4):
            a, b = quad[k], quad[(k + 1) % 4]
            inside &= (b[0] - a[0]) * (q[:, 1] - a[1]) - (b[1] - a[1]) * (q[:, 0] - a[0]) >= 0
        return inside

    def _warp(self, canvas: np.ndarray) -> np.ndarray:
        assert self.h is not None
        width, height = self.premesh_size
        inverse = np.linalg.inv(self.h)
        shape = (height, width) if canvas.ndim == 2 else (height, width, canvas.shape[2])
        out = np.full(shape, 255, dtype=np.uint8)
        border = 255 if canvas.ndim == 2 else (255, 255, 255)
        rows = max(1, _STRIP_PIXELS // width)
        xs = np.arange(width, dtype=np.float64) + 0.5
        for y0 in range(0, height, rows):
            y1 = min(height, y0 + rows)
            gx, gy = np.meshgrid(xs, np.arange(y0, y1, dtype=np.float64) + 0.5)
            dest = np.stack([gx.ravel(), gy.ravel()], axis=1)
            pre = dest if self.mesh is None else self.mesh.inverse(dest)
            usable = np.isfinite(pre).all(axis=1)
            usable[usable] = self._in_support(pre[usable])  # before any horizon evaluation
            src = np.full((len(dest), 2), _FAR, dtype=np.float64)
            homogeneous = np.c_[pre[usable], np.ones(int(usable.sum()))] @ inverse.T
            ok = np.abs(homogeneous[:, 2]) > 1e-12
            values = np.full((len(homogeneous), 2), _FAR, dtype=np.float64)
            values[ok] = homogeneous[ok, :2] / homogeneous[ok, 2:3] - 0.5
            src[usable] = values
            maps = src.astype(np.float32).reshape(y1 - y0, width, 2)  # float32 only at cv2
            out[y0:y1] = cv2.remap(
                canvas,
                maps[..., 0],
                maps[..., 1],
                cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=border,
            )
        return out

    def raster(self, canvas: np.ndarray) -> np.ndarray:
        if not self.warped:
            return self.affine.raster(canvas)
        full = self._warp(canvas)
        if self.crop is not None:
            x, y, w, h = self.crop
            if any(
                np.any(part != 255)
                for part in (full[:y], full[y + h :], full[y : y + h, :x], full[y : y + h, x + w :])
            ):
                raise InputValidationError("page crop would remove nonwhite raster pixels")
            cropped = full[y : y + h, x : x + w].copy()
        else:
            cropped = full
        if self.flip == "horizontal":
            return cv2.flip(cropped, 1)
        if self.flip == "vertical":
            return cv2.flip(cropped, 0)
        if self.flip == "both":
            return cv2.flip(cropped, -1)
        return cropped

    # ----- provenance -----------------------------------------------------------------------
    def provenance(self) -> dict[str, Any]:
        affine_resampled = not self.warped and not np.array_equal(
            self.affine.expanded_matrix, np.eye(3)
        )
        resampled = self.warped or affine_resampled
        record: dict[str, Any] = {
            "contract_version": CONTRACT_VERSION,
            "coordinate_convention": _COORDINATE_CONVENTION,
            "model": "piecewise_affine_mesh" if self.mesh is not None else "homography",
            "source_size": list(self.source_size),
            "output_size": list(self.output_size),
            "operations": self.operations,
            "interpolation": "linear" if resampled else "none",
        }
        if resampled:
            record["border"] = dict(_BORDER)
        if self.mesh is None:
            if self.warped:
                assert self.h is not None
                record["matrix"] = (_translation(*self.crop_translation) @ self.h).tolist()
            else:
                record["matrix"] = self.affine.matrix.tolist()
        else:
            assert self.h is not None
            record["pre_mesh_matrix"] = self.h.tolist()
            record["elastic"] = {
                **self.extra["elastic"],
                "source_vertices": self.mesh.source.tolist(),
                "destination_vertices": self.mesh.destination.tolist(),
                "triangles": self.mesh.triangles.tolist(),
                "crop_translation": list(self.crop_translation),
            }
        if self.warped:
            record["support"] = self.extra["support"]
            record["raster"] = {
                "method": "inverse_map_remap",
                "destination_samples": "pixel centers (i+0.5,j+0.5)",
                "remap_offset": -0.5,
                "map_precision": "float64 geometry, float32 at cv2.remap only",
            }
        elif affine_resampled:
            record["raster"] = {
                "method": "warp_affine",
                "destination_samples": "pixel centers (i+0.5,j+0.5)",
                "center_shift": -0.5,
            }
        else:
            record["raster"] = {
                "method": "crop_slice" if self.crop is not None else "identity",
            }
        return record


def plan_page_warp(
    width: int,
    height: int,
    scale: float,
    rotation: float,
    crop: tuple[int, int, int, int] | None,
    perspective: Sequence[float] | None,
    elastic_amplitude: float,
    flip: str = "none",
    *,
    seed: int,
    page_id: str,
) -> PageWarp:
    """Plan a v4 geometry; every option may be a no-op (photometric-only identity)."""
    offsets = validate_perspective(perspective)
    amplitude = validate_elastic_amplitude(elastic_amplitude)
    if flip not in {"none", "horizontal", "vertical", "both"}:
        raise InputValidationError(f"invalid flip mode {flip!r}; must be 'none', 'horizontal', 'vertical', or 'both'")
    if offsets is None and amplitude == 0.0:
        affine = plan_page_transform(width, height, scale, rotation, crop, flip=flip)
        return PageWarp(
            affine=affine,
            h=None,
            support_quad=None,
            mesh=None,
            premesh_size=affine.output_size,
            crop=crop,
            flip=flip,
            operations=list(affine.operations),
            extra={},
        )

    affine = plan_page_transform(width, height, scale, rotation, None, flip="none")
    ew, eh = affine.expanded_size
    operations = list(affine.operations)
    corners = np.asarray(_corners(0, 0, ew, eh), np.float64)
    support = np.asarray(_corners(-0.5, -0.5, width + 1.0, height + 1.0), np.float64)
    h = affine.expanded_matrix.copy()
    if offsets is not None:
        bound = PERSPECTIVE_BOUND * min(ew, eh)
        if any(abs(v) > bound for v in offsets):
            raise InputValidationError(
                f"page perspective offsets must each be within {bound:g} pixels "
                f"({PERSPECTIVE_BOUND:.0%} of the smaller expanded page dimension)"
            )
        targets = corners + np.asarray(offsets, np.float64).reshape(4, 2)
        p = homography_from_corners(corners, targets)
        validate_homography(p, corners, targets, _points(affine.expanded_matrix, support.tolist()))
        h = p @ h
        operations.append(
            {
                "operation": "perspective",
                "corner_order": ["TL", "TR", "BR", "BL"],
                "corner_offsets": list(offsets),
                "reference": "expanded rotated page",
                "matrix": p.tolist(),
            }
        )
    quad = _divide(h, support)  # raises unless the support has a positive denominator
    low = np.floor(_snap(quad.min(axis=0)))
    high = np.ceil(_snap(quad.max(axis=0)))
    width2, height2 = _size(int(high[0] - low[0]), int(high[1] - low[1]))
    h = _translation(-low[0], -low[1]) @ h
    quad = quad - low
    operations.append(
        {
            "operation": "support_expansion",
            "translation": [-float(low[0]), -float(low[1])],
            "size": [width2, height2],
        }
    )
    support_info = {
        "source_rectangle": [-0.5, -0.5, width + 0.5, height + 0.5],
        "rule": "bilinear footprint of the source canvas, including the half-pixel fringe",
        "outward_bounds": "floor/ceil of the transformed support quad",
    }
    mesh = None
    extra: dict[str, Any] = {"support": support_info}
    if amplitude > 0:
        limit = mesh_mod.max_amplitude(width2, height2)
        if amplitude > limit:
            raise InputValidationError(
                f"page elastic amplitude must not exceed {limit:g} pixels "
                f"({mesh_mod.MAX_AMPLITUDE_FRACTION:.0%} of the smaller mesh cell dimension)"
            )
        draws = degradation.uniform_symmetric(
            seed, page_id, "elastic_mesh", 2 * len(mesh_mod.INTERIOR)
        )
        mesh = mesh_mod.displaced_mesh(width2, height2, amplitude, draws)
        operations.append(
            {
                "operation": "elastic_mesh",
                "grid": [mesh_mod.GRID, mesh_mod.GRID],
                "amplitude": amplitude,
                "max_amplitude": limit,
            }
        )
        extra["elastic"] = {
            "seed": seed,
            "stream_key": degradation.stream_key(seed, page_id, "elastic_mesh").decode(),
            "amplitude": amplitude,
            "min_triangle_area_ratio": mesh_mod.MIN_AREA_RATIO,
        }
    if crop is not None:
        if len(crop) != 4 or any(type(value) is not int for value in crop):
            raise InputValidationError("page crop must be an integer rectangle X Y W H")
        x, y, w, hh = crop
        if x < 0 or y < 0 or w <= 0 or hh <= 0 or x + w > width2 or y + hh > height2:
            raise InputValidationError("page crop must be positive and inside the warped page")
        operations.append({"operation": "crop", "rectangle": list(crop)})
    if flip != "none":
        operations.append({"operation": "flip", "mode": flip})
    return PageWarp(
        affine=affine,
        h=h,
        support_quad=quad,
        mesh=mesh,
        premesh_size=(width2, height2),
        crop=crop,
        flip=flip,
        operations=operations,
        extra=extra,
    )
