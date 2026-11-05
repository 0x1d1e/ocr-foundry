"""Font-independent raster/annotation regressions for the v3 page contract."""

from __future__ import annotations

import io
import json

import cv2
import numpy as np
import pytest

from khocr_gen.errors import InputValidationError
from khocr_gen.layout import LayoutConfig, _Placement, _RenderedLine, _write_page
from khocr_gen.layout_transform import plan_page_transform


def _write(tmp_path, image, *, x=2, y=3, **options):
    tmp_path.mkdir(exist_ok=True)
    annotations = io.StringIO()
    h, w = image.shape[:2]
    line = _RenderedLine("label", image, "source", "document", "en", "font", 28)
    _write_page(
        [[_Placement(line, image, x, y, w, h)]],
        page_index=0,
        document_id="document",
        layout=LayoutConfig(
            page_width=10,
            page_height=10,
            margin=0,
            **options,
        ),
        pages_dir=tmp_path,
        annotations=annotations,
        color_mode=1 if image.ndim == 2 else 3,
    )
    record = json.loads(annotations.getvalue())
    raster = cv2.imread(str(tmp_path / "page_000000.png"), cv2.IMREAD_UNCHANGED)
    return record, raster


@pytest.mark.parametrize("shape", [(1, 1), (1, 3), (5, 1), (3, 5)])
@pytest.mark.parametrize("angle,turns", [(90, 1), (-90, -1), (180, 2), (450, 1)])
def test_cardinal_rotation_moves_every_pixel_and_expands(shape, angle, turns):
    image = np.arange(np.prod(shape), dtype=np.uint8).reshape(shape)
    plan = plan_page_transform(shape[1], shape[0], 1, angle, None)
    expected = np.rot90(image, turns)
    np.testing.assert_array_equal(plan.raster(image), expected)
    assert plan.output_size == (expected.shape[1], expected.shape[0])


def test_scale_uses_half_pixel_centers_and_white_border():
    plan = plan_page_transform(1, 1, 2, 0, None)
    assert plan.points([[0.5, 0.5]]) == [[1.0, 1.0]]
    # Inverse mapping samples at (-.25,-.25), etc.; 9/16 ink + 7/16 white.
    np.testing.assert_array_equal(
        plan.raster(np.zeros((1, 1), np.uint8)), np.full((2, 2), 112, np.uint8)
    )


def test_rounded_scale_uses_actual_ratios():
    plan = plan_page_transform(3, 5, 1.5, 0, None)
    assert plan.output_size == (4, 8)  # Python round-to-even, then actual sx/sy.
    np.testing.assert_allclose(plan.matrix, np.diag([4 / 3, 8 / 5, 1]))
    assert plan.points([[3, 5]]) == [[4.0, 8.0]]


@pytest.mark.parametrize("angle", [30, -30, 45, -45])
def test_noncardinal_expansion_and_outward_box_rounding(tmp_path, angle):
    image = np.zeros((3, 4), np.uint8)
    record, raster = _write(tmp_path, image, page_rotation=angle)
    radians = np.deg2rad(angle)
    c, s = np.cos(radians), np.sin(radians)
    rotation = np.array([[c, s], [-s, c]])
    page = np.array([[0, 0], [10, 0], [10, 10], [0, 10]]) @ rotation.T
    expected = np.array([[2, 3], [6, 3], [6, 6], [2, 6]]) @ rotation.T - page.min(axis=0)
    line = record["lines"][0]
    np.testing.assert_allclose(line["canvas_polygon"], expected, atol=1e-9)
    low, high = np.floor(expected.min(axis=0)), np.ceil(expected.max(axis=0))
    assert line["box"] == {
        "x": low[0],
        "y": low[1],
        "w": high[0] - low[0],
        "h": high[1] - low[1],
    }
    size = np.ceil(page.max(axis=0) - page.min(axis=0)).astype(int)
    assert (record["width"], record["height"]) == tuple(size)
    assert raster.shape == (size[1], size[0])


def test_v3_geometry_metadata_hierarchy_and_single_resampling(tmp_path, monkeypatch):
    image = np.full((3, 4), 255, np.uint8)
    image[1, 1:3] = 0
    calls = []
    original = cv2.warpAffine

    def warp(*args, **kwargs):
        calls.append(1)
        return original(*args, **kwargs)

    monkeypatch.setattr(cv2, "warpAffine", warp)
    record, raster = _write(
        tmp_path,
        image,
        page_scale=2,
        page_rotation=90,
        include_baseline=True,
        include_polygon=True,
        hierarchy=True,
    )
    assert calls == [1]
    assert record["schema_version"] == 3
    assert record["document_id"] == "document"
    line = record["lines"][0]
    assert {
        k: line[k]
        for k in (
            "text",
            "font",
            "font_size",
            "source_id",
            "source_group",
            "language",
            "reading_order",
        )
    } == {
        "text": "label",
        "font": "font",
        "font_size": 28,
        "source_id": "source",
        "source_group": "document",
        "language": "en",
        "reading_order": 0,
    }
    assert line["box"] == {"x": 6, "y": 8, "w": 6, "h": 8}
    assert line["canvas_polygon"] == [[6, 16], [6, 8], [12, 8], [12, 16]]
    assert line["polygon"] == [[8, 14], [8, 10], [10, 10], [10, 14]]
    assert line["baseline"] == {
        "kind": "ink_projection_peak",
        "points": [[9, 15], [9, 9]],
    }
    span = record["spans"][0]
    assert span["box"] == line["box"]
    assert span["canvas_polygon"] == line["canvas_polygon"]
    assert record["blocks"] == [{"id": "block_000", "line_orders": [0]}]
    provenance = record["transform"]
    assert provenance["contract_version"] == 1
    assert provenance["source_size"] == [10, 10]
    assert provenance["output_size"] == [20, 20]
    assert [op["operation"] for op in provenance["operations"]] == ["resize", "rotate"]
    np.testing.assert_array_equal(provenance["matrix"], [[0, 2, 0], [-2, 0, 20], [0, 0, 1]])
    assert raster.shape == (20, 20)


def test_blank_line_omits_v3_heuristics(tmp_path):
    record, _ = _write(
        tmp_path,
        np.full((1, 1), 255, np.uint8),
        page_crop=(0, 0, 10, 10),
        include_baseline=True,
        include_polygon=True,
    )
    assert record["schema_version"] == 3
    assert "baseline" not in record["lines"][0]
    assert "polygon" not in record["lines"][0]


def test_safe_crop_translates_geometry_and_exact_pixels(tmp_path):
    image = np.full((3, 4, 3), 255, np.uint8)
    image[1, 1:3] = (0, 10, 80)
    full, pixels = _write(tmp_path / "full", image, page_rotation=90)
    cropped, actual = _write(tmp_path / "crop", image, page_rotation=90, page_crop=(2, 3, 5, 6))
    np.testing.assert_array_equal(actual, pixels[3:9, 2:7])
    expected = np.array(full["lines"][0]["canvas_polygon"]) - [2, 3]
    np.testing.assert_array_equal(cropped["lines"][0]["canvas_polygon"], expected)
    assert cropped["transform"]["operations"][-1] == {
        "operation": "crop",
        "rectangle": [2, 3, 5, 6],
    }
    matrix = np.array(full["transform"]["matrix"])
    matrix[:2, 2] -= [2, 3]
    np.testing.assert_array_equal(cropped["transform"]["matrix"], matrix)


def test_crop_rejects_even_blank_canvas_padding_before_write(tmp_path):
    image = np.full((3, 4), 255, np.uint8)
    image[1, 2] = 0
    with pytest.raises(InputValidationError, match="including padding"):
        _write(tmp_path, image, page_crop=(3, 3, 7, 7))
    assert not list(tmp_path.glob("*.png"))


@pytest.mark.parametrize("rgb", [False, True])
def test_crop_rejects_every_nonwhite_channel(rgb):
    image = np.full((5, 5, 3) if rgb else (5, 5), 255, np.uint8)
    image[0, 0] = (255, 255, 254) if rgb else 254
    plan = plan_page_transform(5, 5, 1, 0, (1, 1, 4, 4))
    with pytest.raises(InputValidationError, match="nonwhite raster"):
        plan.raster(image)


def test_crop_rejects_interpolation_fringe_outside_canvas_polygon():
    image = np.full((5, 5), 255, np.uint8)
    image[2, 2] = 0
    plan = plan_page_transform(5, 5, 2, 0, (4, 4, 2, 2))
    lines = [{"box": {"x": 2, "y": 2, "w": 1, "h": 1}}]
    plan.annotations(lines, [{}])  # Complete transformed canvas fits exactly.
    with pytest.raises(InputValidationError, match="nonwhite raster"):
        plan.raster(image)


@pytest.mark.parametrize(
    "options,match",
    [
        ({"page_scale": 0}, "scale"),
        ({"page_scale": -1}, "scale"),
        ({"page_scale": float("nan")}, "scale"),
        ({"page_scale": float("inf")}, "scale"),
        ({"page_scale": 1e308}, "dimensions"),
        ({"page_scale": 1e-30}, "dimensions"),
        ({"page_scale": 100}, "dimensions"),
        ({"page_scale": 8}, "pixels"),
        ({"page_rotation": float("nan")}, "rotation"),
        ({"page_rotation": float("inf")}, "rotation"),
        ({"page_crop": (0, 0, 0, 1)}, "positive"),
        ({"page_crop": (-1, 0, 1, 1)}, "inside"),
        ({"page_crop": (999, 0, 2, 1)}, "inside"),
        ({"page_crop": (0, 0, 1.5, 1)}, "integer"),
    ],
)
def test_invalid_transform_parameters(options, match):
    with pytest.raises(InputValidationError, match=match):
        LayoutConfig(**options)


def test_numerical_integer_snapping_and_identity_path(tmp_path, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("identity transform must not resample")

    monkeypatch.setattr(cv2, "warpAffine", unexpected)
    record, _ = _write(tmp_path, np.zeros((1, 1), np.uint8), page_rotation=360)
    assert record["schema_version"] == 1
    assert "transform" not in record
    assert "canvas_polygon" not in record["lines"][0]
    plan = plan_page_transform(3, 5, 1, 90, None)
    assert plan.points([[0, 0], [3, 5]]) == [[0, 3], [5, 0]]


def test_small_intentional_rotation_is_not_snapped_away():
    angle = 1e-8
    plan = plan_page_transform(1000, 1400, 1, angle, None)
    assert plan.matrix[0, 1] == pytest.approx(np.sin(np.deg2rad(angle)), abs=1e-20)
    assert plan.matrix[0, 1] > 0
    assert plan.expanded_size == (1001, 1401)


@pytest.mark.parametrize("angle", [-1e-14, -1e-15, 1e-14])
def test_tiny_signed_rotation_preserves_sign_and_valid_bounds(angle):
    config = LayoutConfig(page_rotation=angle)
    assert config.transform_enabled
    plan = plan_page_transform(1000, 1400, 1, angle, None)
    assert plan.matrix[0, 1] == pytest.approx(np.sin(np.deg2rad(angle)), abs=1e-32)
    assert plan.matrix[1, 0] == pytest.approx(-np.sin(np.deg2rad(angle)), abs=1e-32)
    assert plan.output_size == (1000, 1400)
    assert plan.points([[0, 0], [1000, 1400]]) == [[0, 0], [1000, 1400]]


def test_single_ink_cell_baseline_and_polygon(tmp_path):
    record, _ = _write(
        tmp_path,
        np.zeros((1, 1), np.uint8),
        page_scale=0.5,
        include_baseline=True,
        include_polygon=True,
    )
    line = record["lines"][0]
    assert line["box"] == {"x": 1, "y": 1, "w": 1, "h": 1}
    assert line["polygon"] == line["canvas_polygon"]
    assert line["polygon"] == [[1, 1.5], [1.5, 1.5], [1.5, 2], [1, 2]]
    assert line["baseline"] == {
        "kind": "ink_projection_peak",
        "points": [[1.25, 1.75], [1.25, 1.75]],
    }
