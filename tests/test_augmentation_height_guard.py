"""Observe selection and application, independently of optional native kernels."""

import argparse
from unittest.mock import MagicMock

import numpy as np
import pytest

from ocr_foundry.augmentation import AUG_METHODS, TEXT_HEIGHT_GUARDED_METHODS
from ocr_foundry.config import AugMethodConfig, GenerationConfig
from ocr_foundry.config_loader import apply_config_defaults, load_yaml_config, validate_config_keys
from ocr_foundry.rendering import ImageRenderer


def _renderer(monkeypatch, height=11, minimum=12, decorations=False):
    renderer = ImageRenderer(
        MagicMock(), GenerationConfig(min_text_height_for_augmentation=minimum)
    )
    image = np.full((48, 80), 255, dtype=np.uint8)
    image[10 : 10 + height, 20:60] = 0
    meta = {"decorations": ["underline"]} if decorations else {}
    monkeypatch.setattr(renderer, "_render_clean", lambda *args: (image, 48, meta))
    return renderer, image


@pytest.mark.parametrize("method", sorted(TEXT_HEIGHT_GUARDED_METHODS))
def test_below_threshold_neither_samples_nor_applies(monkeypatch, method):
    renderer, image = _renderer(monkeypatch)
    cfg = AugMethodConfig(prob=1)
    sample = MagicMock(side_effect=AssertionError("guarded intensity sampled"))
    monkeypatch.setattr(cfg, "sample_intensity", sample)
    apply = MagicMock(side_effect=AssertionError("guarded kernel applied"))
    monkeypatch.setitem(AUG_METHODS, method, apply)
    one = renderer.render_with_one_augmentation("label", [(method, cfg)])
    assert one is not None and one[0] == "clean"
    np.testing.assert_array_equal(one[1], image)
    many = renderer.render_with_augmentations("label", [(method, cfg)])
    assert [name for name, _, _ in many] == ["clean"]
    assert renderer._apply_augmentation(image, method, 0.5, text_height=11) is None
    sample.assert_not_called()
    apply.assert_not_called()


@pytest.mark.parametrize("height", [12, 13])
def test_at_or_above_boundary_applies_exactly_one(monkeypatch, height):
    renderer, image = _renderer(monkeypatch, height=height)
    applied = []
    for method in ["blur", "pixelation"]:
        monkeypatch.setitem(
            AUG_METHODS, method, lambda img, intensity: applied.append(intensity) or img.copy()
        )
    result = renderer.render_with_one_augmentation(
        "label", [("blur", AugMethodConfig(prob=1)), ("pixelation", AugMethodConfig(prob=1))]
    )
    assert result is not None and result[0] in {"blur", "pixelation"}
    assert len(applied) == 1
    np.testing.assert_array_equal(image, result[1])


def test_color_remains_eligible_and_weights_renormalize(monkeypatch):
    renderer, _ = _renderer(monkeypatch)
    monkeypatch.setitem(AUG_METHODS, "reverse", lambda img, intensity: 255 - img)
    result = renderer.render_with_one_augmentation(
        "label", [("blur", AugMethodConfig(prob=1)), ("reverse", AugMethodConfig(prob=0.001))]
    )
    assert result is not None and result[0] == "reverse"


@pytest.mark.parametrize("decorations", [False, True])
def test_unknown_or_empty_ink_is_conservatively_blocked(monkeypatch, decorations):
    renderer, _ = _renderer(monkeypatch, height=0, decorations=decorations)
    result = renderer.render_with_one_augmentation("label", [("blur", AugMethodConfig(prob=1))])
    assert result is not None and result[0] == "clean"


def test_external_background_does_not_masquerade_as_glyphs(monkeypatch):
    renderer, _ = _renderer(monkeypatch)
    image = np.zeros((100, 200, 3), dtype=np.uint8)
    results = renderer.augment_image(image, [("blur", AugMethodConfig(prob=1))])
    assert results[0][0] == "clean"
    np.testing.assert_array_equal(results[0][1], image)


def test_disabled_guard_preserves_legacy_and_empty_selection(monkeypatch):
    renderer, _ = _renderer(monkeypatch, minimum=0)
    apply = MagicMock(side_effect=lambda img, intensity: img.copy())
    monkeypatch.setitem(AUG_METHODS, "blur", apply)
    assert (
        renderer.render_with_one_augmentation("label", [("blur", AugMethodConfig(prob=1))])[0]
        == "blur"
    )
    apply.assert_called_once()
    assert renderer.render_with_one_augmentation("label", []) is None


def test_ink_measurement_excludes_padding_and_faint_fringe():
    image = np.full((96, 50, 3), 255, dtype=np.uint8)
    image[1:90] = 200
    image[20:32, 5:30] = 0
    assert ImageRenderer._measure_line_ink_height(image) == 12


def test_yaml_cli_worker_roundtrip(tmp_path):
    path = tmp_path / "config.yml"
    path.write_text("min-text-height-for-augmentation: 18\n")
    parser = argparse.ArgumentParser()
    GenerationConfig.add_args(parser)
    loaded = load_yaml_config(path)
    validate_config_keys(parser, loaded, "generate", strict=True)
    apply_config_defaults(parser, loaded)
    yaml_cfg = GenerationConfig.from_args(parser.parse_args([]))
    assert yaml_cfg.min_text_height_for_augmentation == 18
    cli_cfg = GenerationConfig.from_args(
        parser.parse_args(["--min-text-height-for-augmentation", "12"])
    )
    assert cli_cfg.min_text_height_for_augmentation == 12
    assert GenerationConfig.from_dict(cli_cfg.to_dict()).min_text_height_for_augmentation == 12
    assert GenerationConfig().min_text_height_for_augmentation == 0


@pytest.mark.parametrize("value", [-1, True, 1.5, "12", None])
def test_invalid_threshold_rejected(value):
    with pytest.raises(ValueError, match="non-negative integer"):
        GenerationConfig.from_dict({"min_text_height_for_augmentation": value})


def test_glyph_mask_guard_with_decorations(monkeypatch):
    renderer = ImageRenderer(
        MagicMock(), GenerationConfig(min_glyph_height_for_augmentation=16)
    )
    image = np.full((48, 80), 255, dtype=np.uint8)
    # Underline spanning 20 rows total ink
    image[10:30, 20:60] = 0
    # But glyph mask has only 10 rows
    mask = np.zeros((48, 80), dtype=np.uint8)
    mask[15:25, 20:60] = 255
    meta = {"decorations": ["underline"], "glyph_mask": mask}
    monkeypatch.setattr(renderer, "_render_clean", lambda *args: (image, 48, meta))

    cfg = AugMethodConfig(prob=1)
    sample = MagicMock(side_effect=AssertionError("guarded intensity sampled"))
    monkeypatch.setattr(cfg, "sample_intensity", sample)
    apply = MagicMock(side_effect=AssertionError("guarded kernel applied"))
    monkeypatch.setitem(AUG_METHODS, "blur", apply)

    one = renderer.render_with_one_augmentation("label", [("blur", cfg)])
    assert one is not None and one[0] == "clean"
    sample.assert_not_called()
    apply.assert_not_called()


def test_augment_image_with_external_mask(monkeypatch):
    renderer = ImageRenderer(
        MagicMock(), GenerationConfig(min_glyph_height_for_augmentation=16)
    )
    image = np.zeros((100, 200, 3), dtype=np.uint8)
    # Mask height is 10 (< 16): should be guarded
    small_mask = np.zeros((100, 200), dtype=np.uint8)
    small_mask[10:20, 10:50] = 255
    results = renderer.augment_image(image, [("blur", AugMethodConfig(prob=1))], mask=small_mask)
    assert results[0][0] == "clean"

    # Mask height is 20 (>= 16): allowed
    large_mask = np.zeros((100, 200), dtype=np.uint8)
    large_mask[10:30, 10:50] = 255
    apply = MagicMock(side_effect=lambda img, intensity, **kwargs: img.copy())
    monkeypatch.setitem(AUG_METHODS, "blur", apply)
    results_large = renderer.augment_image(image, [("blur", AugMethodConfig(prob=1))], mask=large_mask)
    assert results_large[0][0] == "blur"


def test_script_intensity_scaling_in_render(monkeypatch):
    renderer = ImageRenderer(
        MagicMock(),
        GenerationConfig(script_intensity_scales={"Khmr": 0.5, "Latn": 0.8}),
    )
    image = np.full((48, 80), 255, dtype=np.uint8)
    meta = {}
    monkeypatch.setattr(renderer, "_render_clean", lambda *args: (image, 48, meta))

    cfg = AugMethodConfig(prob=1, min=1.0, max=1.0)
    recorded_intensities = []
    monkeypatch.setattr(
        renderer,
        "_apply_augmentation",
        lambda img, method, intensity, *args, **kwargs: (
            recorded_intensities.append(intensity) or img.copy()
        ),
    )

    renderer.render_with_one_augmentation("សួស្តី", [("gaussian_noise", cfg)])
    assert len(recorded_intensities) == 1
    assert pytest.approx(recorded_intensities[0], 0.001) == 0.5

    renderer.render_with_one_augmentation("Hello", [("gaussian_noise", cfg)])
    assert len(recorded_intensities) == 2
    assert pytest.approx(recorded_intensities[1], 0.001) == 0.8


@pytest.mark.parametrize("value", [-1, True, 1.5, "12", None])
def test_invalid_glyph_threshold_rejected(value):
    with pytest.raises(ValueError, match="min_glyph_height_for_augmentation must be a non-negative integer"):
        GenerationConfig.from_dict({"min_glyph_height_for_augmentation": value})


def test_script_mapping_yaml_cli_precedence(tmp_path):
    path = tmp_path / "config.yml"
    path.write_text("script_intensity_scales:\n  Khmr: 0.7\n  Latn: 0.9\n")
    parser = argparse.ArgumentParser()
    GenerationConfig.add_args(parser)
    loaded = load_yaml_config(path)
    validate_config_keys(parser, loaded, "generate", strict=True)
    apply_config_defaults(parser, loaded)
    cfg = GenerationConfig.from_args(parser.parse_args([]))
    assert cfg.script_intensity_scales == {"Khmr": 0.7, "Latn": 0.9}
    cfg = GenerationConfig.from_args(parser.parse_args(["--script-intensity-scale", "Latn=1"]))
    assert cfg.script_intensity_scales == {"Latn": 1.0}
    assert GenerationConfig.from_dict(cfg.to_dict()).script_intensity_scales == {"Latn": 1.0}


def test_pixel_height_scaling_reaches_both_render_apis(monkeypatch):
    from ocr_foundry.config import ExtremeResizeConfig

    renderer, _ = _renderer(monkeypatch, minimum=0)
    renderer._cfg.script_intensity_scales = {"Latn": 1.0}
    observed = []
    monkeypatch.setattr(
        renderer, "_apply_augmentation",
        lambda image, method, intensity, *args, **kwargs: observed.append(intensity) or image,
    )
    methods = [("extreme_resize", ExtremeResizeConfig(prob=1, min=48, max=48))]
    assert renderer.render_with_one_augmentation("Hello", methods) is not None
    assert renderer.render_with_augmentations("Hello", methods)
    assert observed == [48.0, 48.0]


def test_decorated_image_and_mask_share_one_render_and_one_padding_draw(monkeypatch):
    from ocr_foundry.rendering import DecorStyle

    renderer = ImageRenderer(MagicMock(), GenerationConfig(image_width=200, random_align_when_padded=True))
    image = np.full((48, 80), 255, dtype=np.uint8)
    image[10:20, 20:60] = 0
    mask = 255 - image
    render = MagicMock(return_value=(image, MagicMock(path="font.ttf", size=28), mask))
    placement = MagicMock(side_effect=lambda choices: choices[-1])
    monkeypatch.setattr(renderer, "_sample_decorations", lambda text: DecorStyle(underline=True))
    monkeypatch.setattr(renderer, "_render_decorated_impl", render)
    monkeypatch.setattr("ocr_foundry.rendering.random.choice", placement)
    result = renderer._render_clean("Hello", False, None, 1)
    assert result is not None
    pixels, _, meta = result
    np.testing.assert_array_equal(pixels < 128, meta["glyph_mask"] > 128)
    assert np.argwhere(meta["glyph_mask"] > 128)[:, 1].min() == 140
    render.assert_called_once()
    placement.assert_called_once()


def test_font_mapping_yaml_cli_precedence(tmp_path):
    path = tmp_path / "config.yml"
    path.write_text("font_intensity_scales:\n  Moul.ttf: 0.7\n  Arial.ttf: 0.9\n")
    parser = argparse.ArgumentParser()
    GenerationConfig.add_args(parser)
    loaded = load_yaml_config(path)
    validate_config_keys(parser, loaded, "generate", strict=True)
    apply_config_defaults(parser, loaded)
    cfg = GenerationConfig.from_args(parser.parse_args([]))
    assert cfg.font_intensity_scales == {"Moul.ttf": 0.7, "Arial.ttf": 0.9}
    cfg = GenerationConfig.from_args(parser.parse_args(["--font-intensity-scale", "Arial.ttf=0.5"]))
    assert cfg.font_intensity_scales == {"Arial.ttf": 0.5}
    assert GenerationConfig.from_dict(cfg.to_dict()).font_intensity_scales == {"Arial.ttf": 0.5}


@pytest.mark.parametrize("key", ["font_intensity_scales", "script_intensity_scales"])
@pytest.mark.parametrize("value", ["bad", "=1", "font=-1", "font=nan", "font=inf", {"font": True}, {"font": None}])
def test_invalid_intensity_factors_rejected(key, value):
    from ocr_foundry.errors import InputValidationError

    with pytest.raises(InputValidationError):
        GenerationConfig.from_dict({key: value})


def test_font_identity_paths_override_unique_filenames(tmp_path):
    from ocr_foundry.augmentation import match_font_scale

    path = tmp_path / "fonts" / "Moul.ttf"
    scales = {"Moul.ttf": 0.8, str(path): 0.5}
    assert match_font_scale(path, scales) == 0.5
    assert match_font_scale("elsewhere/Moul.ttf", scales) == 0.8
    assert match_font_scale("elsewhere/Other.ttf", scales) == 1.0
    assert match_font_scale(None, scales) == 1.0


def test_duplicate_font_filenames_require_exact_path(tmp_path):
    from ocr_foundry.errors import InputValidationError

    manager = MagicMock()
    first = str(tmp_path / "a" / "same.ttf")
    second = str(tmp_path / "b" / "same.ttf")
    manager.all_fonts = [(first, 28, None), (first, 32, None), (second, 28, None)]
    with pytest.raises(InputValidationError, match="Ambiguous font intensity"):
        ImageRenderer(manager, GenerationConfig(font_intensity_scales={"same.ttf": 0.8}))
    ImageRenderer(manager, GenerationConfig(font_intensity_scales={first: 0.8}))


def test_font_and_script_factors_reach_all_augmentation_apis(monkeypatch):
    from ocr_foundry.config import ExtremeResizeConfig

    cfg = GenerationConfig(
        script_intensity_scales={"Latn": 0.5},
        font_intensity_scales={"primary.ttf": 0.5, "secondary.ttf": 0.9},
    )
    renderer = ImageRenderer(MagicMock(), cfg)
    image = np.full((48, 80), 255, dtype=np.uint8)
    meta = {"font": "primary.ttf", "fonts": ["primary.ttf", "secondary.ttf"]}
    monkeypatch.setattr(renderer, "_render_clean", lambda *args: (image, 48, meta))
    observed = []
    monkeypatch.setattr(
        renderer, "_apply_augmentation",
        lambda image, method, intensity, *args, **kwargs: observed.append(intensity) or image,
    )
    methods = [("blur", AugMethodConfig(prob=1, min=1, max=1))]
    result = renderer.render_with_one_augmentation("Hello", methods)
    assert result is not None and result[2]["augmentation_intensity"] == 0.25
    assert renderer.render_with_augmentations("Hello", methods)
    assert renderer.augment_image(image, methods, script="Latn", font="primary.ttf")
    assert observed == [0.25, 0.25, 0.25]
    pixels: list[tuple[str, AugMethodConfig]] = [("extreme_resize", ExtremeResizeConfig(prob=1, min=48, max=48))]
    assert renderer.render_with_one_augmentation("Hello", pixels) is not None
    assert observed[-1] == 12.0
    cfg.font_intensity_scales = {"primary.ttf": 0}
    assert renderer.render_with_one_augmentation("Hello", pixels) is not None
    assert observed[-1] == 1.0
    cfg.font_intensity_scales = {"primary.ttf": 8}
    assert renderer.render_with_one_augmentation("Hello", methods) is not None
    assert observed[-1] == 1.0
