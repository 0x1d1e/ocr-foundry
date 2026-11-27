"""Font-independent contract v4 checks: perspective, elastic mesh, crop safety, photometrics."""

from __future__ import annotations

import hashlib
import io
import json

import cv2
import numpy as np
import pytest

from ocr_foundry import layout_degradation as degradation
from ocr_foundry import layout_mesh as mesh_mod
from ocr_foundry.errors import InputValidationError
from ocr_foundry.layout import LayoutConfig, _Placement, _RenderedLine, _write_page
from ocr_foundry.layout_transform import plan_page_transform
from ocr_foundry.layout_warp import (
    PageWarp,
    homography_from_corners,
    plan_page_warp,
    validate_homography,
)

PERSPECTIVE = [5, 2, -3, 4, -2, -6, 4, -1]


def _plan(width=200, height=100, *, scale=1, rotation=0, crop=None, perspective=None, amp=0.0):
    return plan_page_warp(
        width, height, scale, rotation, crop, perspective, amp, seed=7, page_id="page_000000"
    )


def _manual(destination, width=200, height=100, crop=None) -> PageWarp:
    """A mesh-only warp whose pre-mesh space equals the source (identity H)."""
    mesh = mesh_mod.make_mesh(width, height, destination)
    quad = np.array([[0, 0], [width, 0], [width, height], [0, height]], float)
    return PageWarp(
        affine=plan_page_transform(width, height, 1, 0, None),
        h=np.eye(3),
        support_quad=quad,
        mesh=mesh,
        premesh_size=(width, height),
        crop=crop,
        operations=[],
        extra={"support": {}, "elastic": {}},
    )


def _bent(dy=-8.0, dx=0.0, width=200, height=100) -> np.ndarray:
    destination = mesh_mod.source_vertices(width, height)
    destination[12] += (dx, dy)  # centre vertex (100, 50)
    return destination


def _marker_centroid(image: np.ndarray) -> np.ndarray:
    weight = 255.0 - image.astype(np.float64)
    ys, xs = np.mgrid[0 : image.shape[0], 0 : image.shape[1]]
    return np.array([((xs + 0.5) * weight).sum(), ((ys + 0.5) * weight).sum()]) / weight.sum()


# ----------------------------------------------------------------------------- perspective
def test_perspective_fiducials_match_independent_cv2_homography():
    plan = _plan(perspective=PERSPECTIVE)
    corners = np.array([[0, 0], [200, 0], [200, 100], [0, 100]], np.float32)
    targets = corners + np.array(PERSPECTIVE, np.float32).reshape(4, 2)
    expected = cv2.getPerspectiveTransform(corners, targets)
    probe = np.array([[0, 0], [200, 0], [200, 100], [0, 100], [100, 50], [37.25, 81.5]])
    got = plan._forward(probe)
    homogeneous = np.c_[probe, np.ones(len(probe))] @ expected.T
    reference = homogeneous[:, :2] / homogeneous[:, 2:3]
    translation = got[0] - reference[0]
    np.testing.assert_allclose(got - translation, reference, atol=1e-6)
    assert np.allclose(translation, np.round(translation))  # integer support shift only
    np.testing.assert_allclose(got[:4] - translation, targets, atol=1e-6)
    # Perspective is not affine: the page centre is not the mean of the corners.
    assert not np.allclose(got[4], got[:4].mean(axis=0), atol=1e-3)


def test_perspective_inverse_direction_and_half_pixel_marker():
    plan = _plan(perspective=PERSPECTIVE)
    image = np.full((100, 200), 255, np.uint8)
    image[48:53, 98:103] = 0  # 5x5 marker centred at source (100.5, 50.5)
    centroid = _marker_centroid(plan.raster(image))
    expected = plan._forward(np.array([[100.5, 50.5]]))[0]
    assert np.abs(centroid - expected).max() < 0.15


def test_near_identity_perspective_resamples_pixel_centers_exactly():
    image = np.random.default_rng(1).integers(0, 255, (40, 30), dtype=np.uint8)  # H=40, W=30
    plan = _plan(30, 40, perspective=[1e-12] * 8)
    out = plan.raster(image)
    # Support expansion adds a one-pixel white fringe; interior pixel centres coincide.
    assert out.shape == (42, 32)
    assert np.abs(out[1:-1, 1:-1].astype(int) - image).max() <= 1


def test_composition_scale_rotation_perspective_support_translation():
    plan = _plan(120, 80, scale=1.5, rotation=20, perspective=[3, 1, -2, 2, 1, -4, 2, 0])
    affine = plan_page_transform(120, 80, 1.5, 20, None)
    ew, eh = affine.expanded_size
    corners = np.array([[0, 0], [ew, 0], [ew, eh], [0, eh]], np.float64)
    targets = corners + np.array([3, 1, -2, 2, 1, -4, 2, 0], np.float64).reshape(4, 2)
    persp = homography_from_corners(corners, targets)
    probe = np.array([[0, 0], [120, 80], [60, 40], [13.5, 61.25]])
    mid = np.c_[probe, np.ones(4)] @ (persp @ affine.expanded_matrix).T
    mid = mid[:, :2] / mid[:, 2:3]
    got = plan._forward(probe)
    np.testing.assert_allclose(got - mid, np.tile(got[0] - mid[0], (4, 1)), atol=1e-9)
    assert (got >= 0).all() and (got <= plan.premesh_size).all()


@pytest.mark.parametrize(
    "offsets,match",
    [
        ([1, 2, 3], "eight"),
        ([float("nan")] + [0] * 7, "eight"),
        ([float("inf")] + [0] * 7, "eight"),
        ([11] + [0] * 7, "within"),
        (["x"] * 8, "eight"),
        ("12345678", "eight"),
        (b"\x00" * 8, "eight"),
        (bytearray(8), "eight"),
        ([True] + [0] * 7, "eight"),
        ([False] * 8, "eight"),
    ],
)
def test_invalid_perspective_options(offsets, match):
    with pytest.raises(InputValidationError, match=match):
        _plan(perspective=offsets)
    with pytest.raises(InputValidationError, match=match):
        LayoutConfig(page_width=200, page_height=100, margin=0, page_perspective=offsets)


def test_all_zero_perspective_is_a_noop_and_stays_affine_path():
    plan = _plan(perspective=[0] * 8)
    assert not plan.warped


def test_perspective_pole_fold_and_singular_are_rejected():
    corners = np.array([[0, 0], [100, 0], [100, 100], [0, 100]], float)
    flipped = corners[[1, 0, 3, 2]]  # orientation reversed
    with pytest.raises(InputValidationError, match="convex"):
        validate_homography(np.eye(3), corners, flipped, corners)
    pole = np.eye(3)
    pole[2] = [0.02, 0, 1]  # denominator hits zero at x = -50, inside the support
    with pytest.raises(InputValidationError, match="denominator"):
        validate_homography(pole, corners, corners, corners - [60, 0])
    with pytest.raises(InputValidationError, match=r"singular|conditioned"):
        homography_from_corners(corners, np.zeros((4, 2)))
    with pytest.raises(InputValidationError, match="finite"):
        validate_homography(np.full((3, 3), np.nan), corners, corners, corners)


def test_oversized_warp_fails_before_allocation(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("allocation before the size guard")

    monkeypatch.setattr(np, "full", forbidden)
    with pytest.raises(InputValidationError, match="pixels"):
        _plan(8000, 8000, perspective=[1] + [0] * 7)
    with pytest.raises(InputValidationError, match="32766"):
        _plan(32760, 1000, perspective=[0, 0, 10, 0, 0, 0, 0, 0])


# ----------------------------------------------------------------------------------- mesh
def test_mesh_shared_edges_vertices_boundary_and_roundtrip():
    mesh = mesh_mod.make_mesh(200, 100, _bent(-8, 5))
    # Boundary fixed; moved vertex lands exactly on its destination.
    edge = np.array([[0, 0], [200, 0], [200, 100], [0, 100], [100, 0], [0, 50], [200, 25]], float)
    np.testing.assert_array_equal(mesh.forward(edge), edge)
    np.testing.assert_allclose(mesh.forward(np.array([[100.0, 50.0]])), [[105, 42]], atol=1e-12)
    # Every vertex and every shared edge point maps identically from either side.
    for tri in mesh.triangles:
        for a, b in ((0, 1), (1, 2), (2, 0)):
            p, q = mesh.source[tri[a]], mesh.source[tri[b]]
            mids = np.array([p + t * (q - p) for t in (0.0, 0.25, 0.5, 1.0)])
            expected = np.array(
                [
                    mesh.destination[tri[a]]
                    + t * (mesh.destination[tri[b]] - mesh.destination[tri[a]])
                    for t in (0.0, 0.25, 0.5, 1.0)
                ]
            )
            np.testing.assert_allclose(mesh.forward(mids), expected, atol=1e-9)
    rng = np.random.default_rng(3)
    pts = rng.uniform(0, [200, 100], (400, 2))
    np.testing.assert_allclose(mesh.inverse(mesh.forward(pts)), pts, atol=1e-9)
    assert np.isnan(mesh.inverse(np.array([[-5.0, 3.0]]))).all()


def test_mesh_interior_matches_independent_cv2_affine_per_triangle():
    mesh = mesh_mod.make_mesh(200, 100, _bent(-8, 5))
    rng = np.random.default_rng(4)
    for tri in mesh.triangles:
        src = mesh.source[tri].astype(np.float32)
        dst = mesh.destination[tri].astype(np.float32)
        matrix = cv2.getAffineTransform(src, dst)
        weights = rng.dirichlet([1, 1, 1], 5)
        points = weights @ mesh.source[tri]
        expected = points @ matrix[:, :2].T + matrix[:, 2]
        np.testing.assert_allclose(mesh.forward(points), expected, atol=1e-3)


def test_mesh_rejects_fold_moved_boundary_and_nonfinite():
    fold = mesh_mod.source_vertices(200, 100)
    fold[12] += (60, 0)
    with pytest.raises(InputValidationError, match="folds"):
        mesh_mod.make_mesh(200, 100, fold)
    moved = mesh_mod.source_vertices(200, 100)
    moved[0] += 1
    with pytest.raises(InputValidationError, match="boundary"):
        mesh_mod.make_mesh(200, 100, moved)
    bad = mesh_mod.source_vertices(200, 100)
    bad[12] = np.nan
    with pytest.raises(InputValidationError, match="finite"):
        mesh_mod.make_mesh(200, 100, bad)


@pytest.mark.parametrize("amplitude", [-1, float("nan"), float("inf"), 1e6, False, True, "0"])
def test_invalid_elastic_amplitude(amplitude):
    with pytest.raises(InputValidationError, match="amplitude"):
        _plan(amp=amplitude)  # type: ignore[arg-type]
    with pytest.raises(InputValidationError, match="amplitude"):
        LayoutConfig(
            page_width=200,
            page_height=100,
            margin=0,
            page_elastic_amplitude=amplitude,  # type: ignore[arg-type]
        )


def test_mesh_polyline_rejects_degenerate_point_counts():
    mesh = mesh_mod.make_mesh(200, 100, _bent(-8))
    for bad, closed in [
        (np.empty((0, 2)), False),
        (np.empty((0, 2)), True),
        (np.array([[10.0, 20.0]]), False),
        (np.array([[10.0, 20.0]]), True),
        (np.array([[10.0, 20.0], [30.0, 40.0]]), True),
        (np.array([10.0, 20.0, 30.0]), False),
        (np.zeros((3, 3)), True),
    ]:
        with pytest.raises(InputValidationError, match="elastic mesh"):
            mesh.polyline(bad, closed=closed)


def test_mesh_breaks_no_duplicate_vertices_on_mesh_aligned_edges():
    # Exact reproduction cases where 1/cw roundoff or homography ULP drift hit endpoints.
    cases = [
        (
            plan_page_warp(1000, 1400, 1.0, 0.0, None, None, 5.0, seed=1, page_id="page_000000"),
            {"x": 500, "y": 700, "w": 200, "h": 48},
            [[500, 700], [700, 700]],
        ),
        (
            plan_page_warp(
                100,
                94,
                1.0,
                0.0,
                None,
                [5, 0, -5, 0, 0, 0, 0, 0],
                2.0,
                seed=1,
                page_id="page_000000",
            ),
            {"x": 0, "y": 47, "w": 50, "h": 20},
            [[0, 47], [50, 47]],
        ),
    ]
    for warp, box, baseline in cases:
        line = {"box": dict(box), "baseline": {"points": baseline}}
        warp.annotations([line], [{}])
        poly = np.asarray(line["canvas_polygon"], dtype=np.float64)
        closed_edges = np.linalg.norm(np.roll(poly, -1, axis=0) - poly, axis=1)
        assert (closed_edges > 1e-3).all(), closed_edges
        base = np.asarray(line["baseline"]["points"], dtype=np.float64)
        open_edges = np.linalg.norm(np.diff(base, axis=0), axis=1)
        assert (open_edges > 1e-3).all(), open_edges

    # Direct mesh-aligned rectangle + diagonal polyline starting and ending on mesh vertices.
    dst = mesh_mod.source_vertices(1002, 1402)
    dst[12] += (-15.0, 12.0)
    mesh = mesh_mod.make_mesh(1002, 1402, dst)
    cw, ch = 1002 / 4, 1402 / 4
    rect = np.array([[cw, ch], [3 * cw, ch], [3 * cw, 2 * ch], [cw, 2 * ch]], dtype=np.float64)
    mapped_rect = mesh.polyline(rect, closed=True)
    assert (np.linalg.norm(np.roll(mapped_rect, -1, axis=0) - mapped_rect, axis=1) > 1.0).all()
    diag = np.array([[cw, ch], [3 * cw, 3 * ch]], dtype=np.float64)
    mapped_diag = mesh.polyline(diag, closed=False)
    assert (np.linalg.norm(np.diff(mapped_diag, axis=0), axis=1) > 1.0).all()


def test_midpoint_displacement_adds_exact_vertices_and_all_vertex_aabb():
    warp = _manual(_bent(-8))
    line = {
        "box": {"x": 0, "y": 50, "w": 200, "h": 25},
        "baseline": {"points": [[0, 50], [200, 50]]},
    }
    span: dict = {}
    warp.annotations([line], [span])
    polygon = np.array(line["canvas_polygon"])
    assert warp.mesh is not None
    dest = warp.mesh.destination
    # Top edge passes through the three row-2 vertices; the bent centre one rose to y=42.
    expected_top = [dest[10], dest[11], dest[12], dest[13], dest[14]]
    np.testing.assert_allclose(polygon[:5], expected_top, atol=1e-9)
    assert polygon[2].tolist() == [100, 42]
    # Bottom edge is split at the three row-3 vertices too: 4 + 3 + 3 extra points.
    assert len(polygon) == 4 + 3 + 3
    assert line["box"] == {"x": 0, "y": 42, "w": 200, "h": 33}
    # A corners-only AABB would have started at y=50: the bend is represented.
    assert span["box"] == line["box"]
    assert span["canvas_polygon"] == line["canvas_polygon"]
    np.testing.assert_allclose(line["baseline"]["points"], expected_top, atol=1e-9)
    assert np.asarray(line["baseline"]["points"])[0].tolist() == [0, 50]
    assert np.asarray(line["baseline"]["points"])[-1].tolist() == [200, 50]


def test_crop_catches_displaced_midpoint_even_when_corners_survive():
    corners_fit = _manual(_bent(-8), crop=(0, 50, 200, 50))
    line = {"box": {"x": 0, "y": 50, "w": 200, "h": 25}}
    with pytest.raises(InputValidationError, match="including padding"):
        corners_fit.annotations([line], [{}])
    assert corners_fit.crop_translation == (0, -50)


def test_mesh_raster_moves_marker_with_annotation_and_reproduces():
    warp = _manual(_bent(-8, 6))
    assert warp.mesh is not None
    image = np.full((100, 200), 255, np.uint8)
    image[54:59, 128:133] = 0  # wholly inside one triangle, where the map is exactly affine
    assert len(set(warp.mesh.locate(np.array([[128.0, 54.0], [133.0, 59.0]])))) == 1
    out = warp.raster(image)
    expected = warp._forward(np.array([[130.5, 56.5]]))[0]
    assert np.abs(_marker_centroid(out) - expected).max() < 0.15
    # The marker really moved: the undisplaced position is several pixels away.
    assert np.abs(expected - [130.5, 56.5]).max() > 0.5
    np.testing.assert_array_equal(out, warp.raster(image))


# ------------------------------------------------------------------------- crop / raster
def test_crop_rejects_blank_padding_loss_in_v4():
    plan = _plan(perspective=PERSPECTIVE, crop=(30, 30, 100, 40))
    line = {"box": {"x": 10, "y": 10, "w": 150, "h": 60}}
    with pytest.raises(InputValidationError, match="including padding"):
        plan.annotations([line], [{}])


@pytest.mark.parametrize("channel", [0, 1, 2])
def test_crop_rejects_single_channel_fringe(channel):
    warp = _manual(mesh_mod.source_vertices(20, 20), 20, 20, crop=(2, 2, 16, 16))
    image = np.full((20, 20, 3), 255, np.uint8)
    image[0, 0, channel] = 254
    with pytest.raises(InputValidationError, match="nonwhite raster"):
        warp.raster(image)


def test_crop_rejects_interpolation_only_fringe():
    image = np.full((100, 200), 255, np.uint8)
    image[50, 100] = 0
    full = _plan(perspective=PERSPECTIVE)
    rows, cols = np.nonzero(full.raster(image) != 255)
    assert cols.max() > cols.min()  # bilinear footprint is wider than the source pixel
    x0, y0, x1, y1 = cols.min(), rows.min(), cols.max() + 1, rows.max() + 1
    exact = _plan(perspective=PERSPECTIVE, crop=(int(x0), int(y0), int(x1 - x0), int(y1 - y0)))
    assert exact.raster(image).shape == (y1 - y0, x1 - x0)
    tight = _plan(
        perspective=PERSPECTIVE, crop=(int(x0) + 1, int(y0), int(x1 - x0 - 1), int(y1 - y0))
    )
    with pytest.raises(InputValidationError, match="nonwhite raster"):
        tight.raster(image)


def test_support_footprint_survives_when_ink_touches_page_edge():
    image = np.zeros((100, 200), np.uint8)  # ink on every edge pixel
    plan = _plan(perspective=PERSPECTIVE)
    out = plan.raster(image)
    support = plan.support_quad
    assert out.shape == (plan.premesh_size[1], plan.premesh_size[0])
    # Nothing nonwhite beyond the transformed bilinear support (outward bounds hold).
    rows, cols = np.nonzero(out != 255)
    assert cols.min() >= np.floor(support[:, 0].min()) and cols.max() < np.ceil(support[:, 0].max())
    assert rows.min() >= np.floor(support[:, 1].min()) and rows.max() < np.ceil(support[:, 1].max())


# ------------------------------------------------------------------------- photometrics
def test_photometric_exact_values_saturation_and_channel_sharing():
    gray = np.array([[0, 255, 100]], np.uint8)
    out = degradation.apply_photometric(gray, contrast=0.75, noise=0, seed=1, page_id="p")
    np.testing.assert_array_equal(out, [[64, 255, 139]])  # floor(255-.75*(255-p)+.5)
    rgb = np.full((40, 40, 3), 3, np.uint8)
    noisy = degradation.apply_photometric(rgb, contrast=1.0, noise=8, seed=1, page_id="p")
    assert (noisy[..., 0] == noisy[..., 1]).all() and (noisy[..., 1] == noisy[..., 2]).all()
    delta = noisy.astype(int) - 3
    assert delta.min() >= -3 and delta.max() <= 8 and len(np.unique(delta)) > 3
    white = degradation.apply_photometric(
        np.full((40, 40), 255, np.uint8), contrast=1.0, noise=8, seed=1, page_id="p"
    )
    assert white.max() == 255 and white.min() >= 247


def test_photometric_streams_are_stable_and_page_specific():
    base = np.full((64, 64), 128, np.uint8)
    one = degradation.apply_photometric(base, contrast=1.0, noise=5, seed=3, page_id="a")
    again = degradation.apply_photometric(base, contrast=1.0, noise=5, seed=3, page_id="a")
    other = degradation.apply_photometric(base, contrast=1.0, noise=5, seed=3, page_id="b")
    np.testing.assert_array_equal(one, again)
    assert not np.array_equal(one, other)
    # Independent recomputation straight from the documented SHAKE-256 stream.
    key = b"ocr-foundry/layout/v4/photometric_noise/3/a"
    words = np.frombuffer(hashlib.shake_256(key + b"/block/0").digest(32), "<u4").astype(np.uint64)
    expected = 128 + ((words * np.uint64(11)) >> np.uint64(32)).astype(np.int64) - 5
    np.testing.assert_array_equal(one[0, :8], expected)
    # Frozen values guard against accidental algorithm drift.
    assert one[0, :8].tolist() == [124, 123, 123, 128, 132, 129, 133, 126]


@pytest.mark.parametrize(
    "contrast,noise,match",
    [
        (0.7, 0, "contrast"),
        (1.1, 0, "contrast"),
        (float("nan"), 0, "contrast"),
        (1.0, 9, "noise"),
        (1.0, -1, "noise"),
        (1.0, 1.5, "noise"),
    ],
)
def test_invalid_photometric_options(contrast, noise, match):
    with pytest.raises(InputValidationError, match=match):
        LayoutConfig(page_contrast=contrast, page_noise=noise)


# --------------------------------------------------------------- page-level integration
def _page(tmp_path, image, **options):
    tmp_path.mkdir(exist_ok=True)
    annotations = io.StringIO()
    h, w = image.shape[:2]
    line = _RenderedLine("label", image, "source", "document", "en", "font", 28)
    _write_page(
        [[_Placement(line, image, 40, 30, w, h)]],
        page_index=0,
        document_id="document",
        layout=LayoutConfig(page_width=200, page_height=100, margin=0, **options),
        pages_dir=tmp_path,
        annotations=annotations,
        color_mode=1 if image.ndim == 2 else 3,
    )
    record = json.loads(annotations.getvalue())
    return record, cv2.imread(str(tmp_path / "page_000000.png"), cv2.IMREAD_UNCHANGED)


def _line_image():
    image = np.full((20, 90), 255, np.uint8)
    image[8:13, 10:80] = 0
    return image


def test_v4_record_geometry_hierarchy_labels_and_provenance(tmp_path):
    record, raster = _page(
        tmp_path,
        _line_image(),
        page_perspective=tuple(PERSPECTIVE),
        page_elastic_amplitude=2.0,
        include_baseline=True,
        include_polygon=True,
        hierarchy=True,
        seed=11,
    )
    assert record["schema_version"] == 4
    line = record["lines"][0]
    assert line["text"] == "label" and line["reading_order"] == 0
    assert line["source_id"] == "source" and line["language"] == "en"
    assert record["spans"][0]["canvas_polygon"] == line["canvas_polygon"]
    assert record["blocks"] == [{"id": "block_000", "line_orders": [0]}]
    assert line["baseline"]["kind"] == "ink_projection_peak"
    assert len(line["baseline"]["points"]) >= 2 and len(line["polygon"]) >= 4
    transform = record["transform"]
    assert transform["contract_version"] == 2
    assert transform["model"] == "piecewise_affine_mesh"
    assert "matrix" not in transform  # no false global matrix
    assert len(transform["pre_mesh_matrix"]) == 3
    elastic = transform["elastic"]
    assert len(elastic["source_vertices"]) == len(elastic["destination_vertices"]) == 25
    assert len(elastic["triangles"]) == 32
    assert transform["output_size"] == [record["width"], record["height"]]
    assert [op["operation"] for op in transform["operations"]] == [
        "resize",
        "rotate",
        "perspective",
        "support_expansion",
        "elastic_mesh",
    ]
    assert "degradation" not in record
    box = line["box"]
    ink = raster[box["y"] : box["y"] + box["h"], box["x"] : box["x"] + box["w"]]
    assert (ink < 128).any()
    assert raster.shape == (record["height"], record["width"])


def test_homography_only_v4_records_full_matrix_and_model(tmp_path):
    record, _ = _page(tmp_path, _line_image(), page_perspective=tuple(PERSPECTIVE))
    transform = record["transform"]
    assert transform["model"] == "homography" and "elastic" not in transform
    probe = np.array(record["lines"][0]["canvas_polygon"][0])
    matrix = np.array(transform["matrix"])
    mapped = matrix @ [40, 30, 1]
    np.testing.assert_allclose(mapped[:2] / mapped[2], probe, atol=1e-9)


def test_blank_line_omits_optional_geometry_in_v4(tmp_path):
    record, _ = _page(
        tmp_path,
        np.full((20, 90), 255, np.uint8),
        page_elastic_amplitude=1.0,
        include_baseline=True,
        include_polygon=True,
    )
    assert record["schema_version"] == 4
    assert "baseline" not in record["lines"][0] and "polygon" not in record["lines"][0]


def test_photometric_toggles_leave_geometry_identical_and_skip_resampling(tmp_path, monkeypatch):
    image = _line_image()
    geometry = {"page_perspective": tuple(PERSPECTIVE), "page_elastic_amplitude": 2.0, "seed": 5}
    plain, raster_plain = _page(tmp_path / "a", image, **geometry)
    noisy, raster_noisy = _page(tmp_path / "b", image, page_contrast=0.8, page_noise=4, **geometry)
    for key in ("lines", "width", "height", "transform"):
        assert plain[key] == noisy[key]
    assert not np.array_equal(raster_plain, raster_noisy)
    assert noisy["degradation"]["seed"] == 5
    assert noisy["degradation"]["effects"]["noise"]["amplitude"] == 4
    assert noisy["degradation"]["effects"]["contrast"]["factor"] == 0.8

    def unexpected(*args, **kwargs):
        pytest.fail("photometric-only pages must not resample")

    monkeypatch.setattr(cv2, "remap", unexpected)
    monkeypatch.setattr(cv2, "warpAffine", unexpected)
    only, raster_only = _page(tmp_path / "c", image, page_noise=3, seed=5)
    assert only["schema_version"] == 4
    assert only["transform"]["model"] == "homography"
    assert only["transform"]["interpolation"] == "none"
    assert "border" not in only["transform"]
    assert "support" not in only["transform"]
    assert only["transform"]["raster"] == {"method": "identity"}
    np.testing.assert_array_equal(only["transform"]["matrix"], np.eye(3))
    assert raster_only.shape == (100, 200)  # identity geometry: page size unchanged

    cropped, _ = _page(tmp_path / "d", image, page_crop=(10, 10, 180, 80), page_noise=2, seed=5)
    assert cropped["transform"]["interpolation"] == "none"
    assert "border" not in cropped["transform"] and "support" not in cropped["transform"]
    assert cropped["transform"]["raster"] == {"method": "crop_slice"}


def test_affine_plus_photometric_provenance_and_cli_help_wording(tmp_path):
    import argparse

    from ocr_foundry import layout_cmd

    image = _line_image()
    rec, _ = _page(tmp_path / "aff_photo", image, page_rotation=5, page_contrast=0.9, seed=5)
    tr = rec["transform"]
    assert rec["schema_version"] == 4 and tr["contract_version"] == 2
    assert tr["model"] == "homography"
    assert tr["interpolation"] == "linear"
    assert tr["border"] == {"mode": "constant", "value": 255}
    assert "support" not in tr
    assert tr["raster"]["method"] == "warp_affine"

    parser = argparse.ArgumentParser()
    layout_cmd.add_args(parser)
    help_text = parser.format_help()
    assert "10% of the smaller expanded page dimension" in " ".join(help_text.split())


def test_noise_does_not_perturb_mesh_and_seeds_are_page_specific(tmp_path):
    geometry = {"page_elastic_amplitude": 2.0, "seed": 9}
    a, _ = _page(tmp_path / "a", _line_image(), **geometry)
    b, _ = _page(tmp_path / "b", _line_image(), page_noise=8, **geometry)
    assert a["transform"]["elastic"] == b["transform"]["elastic"]
    other = plan_page_warp(200, 100, 1, 0, None, None, 2.0, seed=9, page_id="page_000001")
    again = plan_page_warp(200, 100, 1, 0, None, None, 2.0, seed=9, page_id="page_000000")
    assert other.mesh is not None and again.mesh is not None
    assert not np.array_equal(other.mesh.destination, again.mesh.destination)
    np.testing.assert_allclose(
        again.mesh.destination, a["transform"]["elastic"]["destination_vertices"]
    )


def test_affine_only_options_stay_v3_and_rgb_pages_are_supported(tmp_path):
    record, _ = _page(tmp_path / "v3", _line_image(), page_rotation=5)
    assert record["schema_version"] == 3 and record["transform"]["contract_version"] == 1
    rgb = np.repeat(_line_image()[..., None], 3, axis=2)
    rgb[9, 20] = (255, 255, 0)
    record, raster = _page(
        tmp_path / "rgb", rgb, page_perspective=tuple(PERSPECTIVE), page_noise=2, page_contrast=0.9
    )
    assert record["schema_version"] == 4 and raster.ndim == 3 and raster.shape[2] == 3
