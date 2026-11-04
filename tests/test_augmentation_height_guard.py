"""Observe selection and application, independently of optional native kernels."""

import argparse
from unittest.mock import MagicMock

import numpy as np
import pytest

from khocr_gen.augmentation import AUG_METHODS, TEXT_HEIGHT_GUARDED_METHODS
from khocr_gen.config import AugMethodConfig, GenerationConfig
from khocr_gen.config_loader import apply_config_defaults, load_yaml_config, validate_config_keys
from khocr_gen.rendering import ImageRenderer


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
