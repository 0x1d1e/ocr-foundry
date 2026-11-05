"""Fixed 5x5-vertex piecewise-affine elastic mesh for page contract v4.

The mesh covers the pre-mesh canvas ``[0,W] x [0,H]`` (pixel-edge float64
coordinates) with 4x4 cells, every cell split along its top-left to
bottom-right diagonal into two triangles (32 total). Boundary vertices are
fixed; the nine interior vertices carry the displacement. Forward and inverse
maps are exact per triangle, so no approximate geometry is introduced.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .errors import InputValidationError

GRID = 5  # vertices per axis
CELLS = GRID - 1
MAX_AMPLITUDE_FRACTION = 0.1  # of the smaller cell dimension
MIN_AREA_RATIO = 0.25  # displaced / source triangle area
INTERIOR = [(j * GRID + i) for j in range(1, CELLS) for i in range(1, CELLS)]
_BOUNDS_TOLERANCE = 1e-6


def triangle_indices() -> np.ndarray:
    """(32, 3) vertex indices, ``vertex = row * GRID + col``, positively oriented."""
    triangles = []
    for j in range(CELLS):
        for i in range(CELLS):
            v00 = j * GRID + i
            v10, v01 = v00 + 1, v00 + GRID
            triangles.append((v00, v10, v01 + 1))  # lx >= ly
            triangles.append((v00, v01 + 1, v01))  # lx <= ly
    return np.asarray(triangles, dtype=np.int64)


def source_vertices(width: float, height: float) -> np.ndarray:
    xs = np.arange(GRID, dtype=np.float64) * (width / CELLS)
    ys = np.arange(GRID, dtype=np.float64) * (height / CELLS)
    return np.stack(np.meshgrid(xs, ys), axis=-1).reshape(-1, 2)


def max_amplitude(width: float, height: float) -> float:
    return MAX_AMPLITUDE_FRACTION * min(width, height) / CELLS


def _signed_areas(vertices: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    a, b, c = (vertices[triangles[:, k]] for k in range(3))
    ab, ac = b - a, c - a
    return 0.5 * (ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0])


def _affines(frm: np.ndarray, to: np.ndarray, triangles: np.ndarray) -> np.ndarray:
    """(32, 3, 2) matrices A with ``[x, y, 1] @ A`` mapping frm triangles onto to."""
    return np.stack([np.linalg.solve(np.c_[frm[t], np.ones(3)], to[t]) for t in triangles])


@dataclass(frozen=True)
class Mesh:
    """Validated source/destination vertex sets plus exact per-triangle maps."""

    source: np.ndarray
    destination: np.ndarray
    triangles: np.ndarray
    width: float
    height: float
    forward_affines: np.ndarray
    inverse_affines: np.ndarray
    inverse_barycentric: np.ndarray

    def locate(self, points: np.ndarray) -> np.ndarray:
        """Source-triangle index of each point; shared edges resolve consistently."""
        fx = points[:, 0] / (self.width / CELLS)
        fy = points[:, 1] / (self.height / CELLS)
        i = np.clip(np.floor(fx), 0, CELLS - 1).astype(np.int64)
        j = np.clip(np.floor(fy), 0, CELLS - 1).astype(np.int64)
        lower = (fx - i) >= (fy - j)
        return 2 * (j * CELLS + i) + np.where(lower, 0, 1)

    def forward(self, points: np.ndarray) -> np.ndarray:
        """Map pre-mesh points to destination; points must lie on the canvas."""
        points = np.asarray(points, dtype=np.float64)
        low, high = (
            -_BOUNDS_TOLERANCE,
            (self.width + _BOUNDS_TOLERANCE, self.height + _BOUNDS_TOLERANCE),
        )
        if (points < low).any() or (points > high).any():
            raise InputValidationError("annotation geometry lies outside the elastic mesh canvas")
        tri = self.locate(points)
        homogeneous = np.c_[points, np.ones(len(points))]
        return np.einsum("nk,nkc->nc", homogeneous, self.forward_affines[tri])

    def inverse(self, points: np.ndarray) -> np.ndarray:
        """Map destination points to pre-mesh points; NaN where no triangle contains them.

        Points on shared edges belong to several triangles that agree exactly;
        the lowest triangle index wins deterministically.
        """
        points = np.asarray(points, dtype=np.float64)
        result = np.full((len(points), 2), np.nan, dtype=np.float64)
        pending = np.ones(len(points), dtype=bool)
        for t, tri in enumerate(self.triangles):
            corners = self.destination[tri]
            low, high = corners.min(axis=0) - 1e-9, corners.max(axis=0) + 1e-9
            candidate = (
                pending
                & (points[:, 0] >= low[0])
                & (points[:, 0] <= high[0])
                & (points[:, 1] >= low[1])
                & (points[:, 1] <= high[1])
            )
            index = np.flatnonzero(candidate)
            if index.size == 0:
                continue
            homogeneous = np.c_[points[index], np.ones(index.size)]
            inside = (homogeneous @ self.inverse_barycentric[t]).min(axis=1) >= -1e-9
            hit = index[inside]
            result[hit] = homogeneous[inside] @ self.inverse_affines[t]
            pending[hit] = False
        return result

    def breaks(self, a: np.ndarray, b: np.ndarray) -> list[float]:
        """Parameters in (0,1) where segment a->b crosses a source mesh edge."""
        cw, ch = self.width / CELLS, self.height / CELLS
        ax, ay = float(a[0]) / cw, float(a[1]) / ch
        bx, by = float(b[0]) / cw, float(b[1]) / ch
        ts: list[float] = []
        for g0, g1, levels in (
            (ax, bx, range(GRID)),
            (ay, by, range(GRID)),
            (ax - ay, bx - by, range(-CELLS, GRID)),
        ):
            if abs(g1 - g0) <= 1e-12:
                continue
            for k in levels:
                t = (k - g0) / (g1 - g0)
                if 1e-12 < t < 1.0 - 1e-12:
                    ts.append(t)
        ts.sort()
        unique: list[float] = []
        for t in ts:
            if not unique or t - unique[-1] > 1e-12:
                unique.append(t)
        return unique

    def polyline(self, points: np.ndarray, closed: bool) -> np.ndarray:
        """Exact image of a pre-mesh polygon/polyline: split at every mesh edge, map all."""
        points = np.asarray(points, dtype=np.float64)
        minimum = 3 if closed else 2
        if points.ndim != 2 or points.shape[1] != 2 or len(points) < minimum:
            kind = "closed polygon" if closed else "open polyline"
            raise InputValidationError(f"elastic mesh {kind} requires at least {minimum} 2D points")
        count = len(points)
        pieces: list[np.ndarray] = []
        for index in range(count if closed else count - 1):
            a, b = points[index], points[(index + 1) % count]
            pieces.append(a)
            pieces.extend(a + t * (b - a) for t in self.breaks(a, b))
        if not closed:
            pieces.append(points[-1])
        return self.forward(np.asarray(pieces, dtype=np.float64))


def make_mesh(width: float, height: float, destination: np.ndarray | None = None) -> Mesh:
    """Build and validate a mesh; ``destination`` defaults to the undisplaced grid."""
    source = source_vertices(width, height)
    destination = source.copy() if destination is None else np.asarray(destination, np.float64)
    triangles = triangle_indices()
    if destination.shape != source.shape or not np.isfinite(destination).all():
        raise InputValidationError("elastic mesh vertices must be finite")
    boundary = np.ones(len(source), dtype=bool)
    boundary[INTERIOR] = False
    if not np.array_equal(destination[boundary], source[boundary]):
        raise InputValidationError("elastic mesh boundary vertices must remain fixed")
    ratio = _signed_areas(destination, triangles) / _signed_areas(source, triangles)
    if not (ratio >= MIN_AREA_RATIO).all():
        raise InputValidationError(
            "elastic mesh draw folds or collapses a triangle "
            f"(minimum area ratio {ratio.min():.3f} < {MIN_AREA_RATIO})"
        )
    return Mesh(
        source,
        destination,
        triangles,
        float(width),
        float(height),
        _affines(source, destination, triangles),
        _affines(destination, source, triangles),
        np.stack([np.linalg.inv(np.c_[destination[t], np.ones(3)]) for t in triangles]),
    )


def displaced_mesh(width: float, height: float, amplitude: float, unit_draws: np.ndarray) -> Mesh:
    """Mesh whose interior vertices move by ``amplitude * unit_draws`` (18 values in [-1,1])."""
    if len(unit_draws) != 2 * len(INTERIOR):
        raise InputValidationError("elastic mesh needs one x and y draw per interior vertex")
    destination = source_vertices(width, height)
    destination[INTERIOR] += amplitude * np.asarray(unit_draws, np.float64).reshape(-1, 2)
    return make_mesh(width, height, destination)
