"""Tests for AugMethodConfig and GenerationConfig."""

from __future__ import annotations

import argparse
import random

import pytest

from ocr_foundry.config import (
    TEXT_EFFECT_NAMES,
    AugMethodConfig,
    ExtrusionConfig,
    GenerationConfig,
    TextDecorationConfig,
    TextEffectConfig,
)
from ocr_foundry.config_loader import apply_config_defaults, load_yaml_config, validate_config_keys
from ocr_foundry.errors import InputValidationError
from ocr_foundry.normalizer import NormalizerConfig


class TestAugMethodConfig:
    def test_defaults(self):
        cfg = AugMethodConfig()
        assert cfg.prob == 0.0
        assert cfg.min == 0.0
        assert cfg.max == 1.0
        assert not cfg.enabled

    def test_enabled(self):
        cfg = AugMethodConfig(prob=0.5)
        assert cfg.enabled

    def test_sample_intensity(self):
        cfg = AugMethodConfig(min=0.2, max=0.8)
        for _ in range(100):
            v = cfg.sample_intensity()
            assert 0.2 <= v <= 0.8

    def test_sample_intensity_default_range(self):
        cfg = AugMethodConfig()
        for _ in range(100):
            v = cfg.sample_intensity()
            assert 0.0 <= v <= 1.0

    def test_to_dict_via_generation_config(self):
        cfg = AugMethodConfig(prob=0.3, min=0.1, max=0.9)
        assert cfg.prob == 0.3
        assert cfg.min == 0.1
        assert cfg.max == 0.9


class TestExtrusionConfig:
    def test_defaults(self):
        cfg = ExtrusionConfig()
        assert (cfg.prob, cfg.min, cfg.max) == (0.0, 0.0, 1.0)
        assert cfg.depth == 0.12
        assert cfg.yaw == 26.0
        assert cfg.pitch == 18.0
        assert cfg.shadow == 0.55
        assert cfg.face_color == "auto"
        assert cfg.pose_fit == "damp"
        assert not cfg.enabled

    def test_generation_config_default(self):
        cfg = GenerationConfig()
        assert isinstance(cfg.extrusion, ExtrusionConfig)
        assert cfg.extrusion.prob == 0.0
        assert cfg.extrusion.min == 0.3
        assert cfg.extrusion.max == 0.9
        assert not cfg.extrusion.enabled

    def test_face_color_normalised(self):
        assert ExtrusionConfig(face_color=" INK ").face_color == "ink"

    def test_pose_fit_normalised(self):
        assert ExtrusionConfig(pose_fit=" ZOOM ").pose_fit == "zoom"

    def test_pose_fit_rejects_unknown_value(self):
        with pytest.raises(InputValidationError, match=r"pose_fit must be one of .*'damp', 'zoom'"):
            ExtrusionConfig(pose_fit="wide")

    @pytest.mark.parametrize(
        "kwargs",
        [
            {"depth": 0.0},
            {"depth": -0.1},
            {"depth": 0.51},
            {"depth": float("nan")},
            {"yaw": -1.0},
            {"yaw": 60.0},
            {"yaw": float("inf")},
            {"pitch": -1.0},
            {"pitch": 60.0},
            {"pitch": float("-inf")},
            {"shadow": -0.01},
            {"shadow": 1.01},
            {"shadow": float("nan")},
            {"face_color": "white"},
            {"depth": True},
        ],
    )
    def test_rejects_out_of_range_knobs(self, kwargs):
        with pytest.raises(InputValidationError):
            ExtrusionConfig(**kwargs)

    def test_from_args_parses_flags(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(
            [
                "--extrusion-prob",
                "0.5",
                "--extrusion-min",
                "0.2",
                "--extrusion-max",
                "0.8",
                "--extrusion-depth",
                "0.2",
                "--extrusion-yaw",
                "30",
                "--extrusion-pitch",
                "20",
                "--extrusion-shadow",
                "0.7",
                "--extrusion-face-color",
                "ink",
                "--extrusion-pose-fit",
                "zoom",
            ]
        )
        cfg = GenerationConfig.from_args(args)
        assert cfg.extrusion == ExtrusionConfig(
            prob=0.5,
            min=0.2,
            max=0.8,
            depth=0.2,
            yaw=30.0,
            pitch=20.0,
            shadow=0.7,
            face_color="ink",
            pose_fit="zoom",
        )

    def test_yaml_flat_keys_map_to_extrusion_fields(self, tmp_path):
        # The YAML loader normalises hyphens to underscores and pushes values
        # into argparse via set_defaults; each knob must land on its dest.
        path = tmp_path / "extrusion.yml"
        path.write_text(
            "extrusion-prob: 1.0\n"
            "extrusion-min: 0.3\n"
            "extrusion-max: 0.9\n"
            "extrusion-depth: 0.2\n"
            "extrusion-yaw: 30\n"
            "extrusion-pitch: 20\n"
            "extrusion-shadow: 0.7\n"
            "extrusion-face-color: ink\n"
            "extrusion-pose-fit: zoom\n"
        )
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        loaded = load_yaml_config(path)
        validate_config_keys(parser, loaded, "generate", strict=True)
        apply_config_defaults(parser, loaded)
        cfg = GenerationConfig.from_args(parser.parse_args([]))
        assert cfg.extrusion.prob == 1.0
        assert cfg.extrusion.min == 0.3
        assert cfg.extrusion.max == 0.9
        assert cfg.extrusion.depth == 0.2
        assert cfg.extrusion.yaw == 30.0
        assert cfg.extrusion.pitch == 20.0
        assert cfg.extrusion.shadow == 0.7
        assert cfg.extrusion.face_color == "ink"
        assert cfg.extrusion.pose_fit == "zoom"

    def test_to_dict_from_dict_preserves_extra_fields(self):
        cfg = GenerationConfig(
            extrusion=ExtrusionConfig(
                prob=0.6,
                min=0.2,
                max=0.8,
                depth=0.2,
                yaw=30.0,
                pitch=20.0,
                shadow=0.7,
                face_color="ink",
                pose_fit="zoom",
            )
        )
        d = cfg.to_dict()
        assert d["extrusion"] == {
            "prob": 0.6,
            "min": 0.2,
            "max": 0.8,
            "depth": 0.2,
            "yaw": 30.0,
            "pitch": 20.0,
            "shadow": 0.7,
            "face_color": "ink",
            "pose_fit": "zoom",
        }
        assert GenerationConfig.from_dict(d).extrusion == cfg.extrusion

    def test_from_dict_keeps_explicit_knobs(self):
        cfg = GenerationConfig.from_dict(
            {
                "extrusion": {
                    "prob": 1.0,
                    "min": 0.5,
                    "max": 1.0,
                    "depth": 0.2,
                    "yaw": 30,
                    "pitch": 20,
                    "shadow": 0.7,
                }
            }
        )
        assert cfg.extrusion.prob == 1.0
        assert cfg.extrusion.min == 0.5
        assert cfg.extrusion.max == 1.0
        assert cfg.extrusion.depth == 0.2
        assert cfg.extrusion.yaw == 30.0
        assert cfg.extrusion.pitch == 20.0
        assert cfg.extrusion.shadow == 0.7

    def test_from_dict_tolerates_absent_extra_fields(self):
        cfg = GenerationConfig.from_dict({"extrusion": {"prob": 0.4, "min": 0.1, "max": 0.6}})
        assert cfg.extrusion.depth == 0.12
        assert cfg.extrusion.yaw == 26.0
        assert cfg.extrusion.pitch == 18.0
        assert cfg.extrusion.shadow == 0.55
        assert cfg.extrusion.face_color == "auto"
        assert cfg.extrusion.pose_fit == "damp"

    def test_other_methods_keep_three_field_dicts(self):
        d = GenerationConfig(blur=AugMethodConfig(prob=0.3, min=0.1, max=0.9)).to_dict()
        assert d["blur"] == {"prob": 0.3, "min": 0.1, "max": 0.9}


class TestExtrusionUsageErrors:
    """An invalid knob is a usage error: `error:` line and exit 2, no traceback."""

    @staticmethod
    def _run(capsys, argv):
        from ocr_foundry.cli import main

        with pytest.raises(SystemExit) as excinfo:
            main(argv)
        captured = capsys.readouterr()
        return excinfo.value.code, captured.out + captured.err

    def test_invalid_knob_flag_exits_2(self, tmp_path, capsys):
        code, output = self._run(
            capsys,
            [
                "generate",
                "--extrusion-depth",
                "0.7",
                "--corpus",
                str(tmp_path / "corpus.txt"),
                "--lines",
                "1",
                "--output",
                str(tmp_path / "out"),
            ],
        )
        assert code == 2
        assert "error: extrusion depth must be in (0, 0.5], got 0.7" in output
        assert "Traceback" not in output

    def test_invalid_pose_fit_flag_exits_2(self, tmp_path, capsys):
        code, output = self._run(
            capsys,
            [
                "generate",
                "--extrusion-pose-fit",
                "wide",
                "--corpus",
                str(tmp_path / "corpus.txt"),
                "--lines",
                "1",
                "--output",
                str(tmp_path / "out"),
            ],
        )
        assert code == 2
        assert "error:" in output
        assert "invalid choice: 'wide'" in output
        assert "Traceback" not in output

    def test_invalid_knob_in_yaml_exits_2(self, tmp_path, capsys):
        config = tmp_path / "bad.yml"
        config.write_text("extrusion-face-color: white\n", encoding="utf-8")
        code, output = self._run(
            capsys,
            [
                "generate",
                "-c",
                str(config),
                "--corpus",
                str(tmp_path / "corpus.txt"),
                "--lines",
                "1",
                "--output",
                str(tmp_path / "out"),
            ],
        )
        assert code == 2
        assert "error: extrusion face_color must be one of" in output
        assert "Traceback" not in output


class TestGenerationConfigDefaults:
    def test_default_image_height(self):
        cfg = GenerationConfig()
        assert cfg.image_height == 48

    def test_default_copies(self):
        cfg = GenerationConfig()
        assert cfg.copies == 3

    def test_default_retry_limit(self):
        cfg = GenerationConfig()
        assert cfg.retry_limit == 10

    def test_some_aug_methods_enabled_by_default(self):
        cfg = GenerationConfig()
        enabled = cfg.enabled_aug_methods()
        assert len(enabled) > 0
        # Remaining methods (currently 15) start disabled by default
        remaining = {
            "low_contrast_caption",
            "perspective",
            "elastic",
            "random_crop",
            "online_blur",
            "online_noise",
            "hsv",
            "reverse",
            "brightness_contrast",
            "pixelation",
            "gradient_illumination",
            "morphological",
            "anisotropic_dilation",
            "luminous_halo",
            "extrusion",
        }
        for name, m in cfg.iter_aug_methods():
            if name in remaining:
                assert m.prob == 0.0, f"{name} should default to prob=0"

    def test_iter_aug_methods_count(self):
        cfg = GenerationConfig()
        methods = list(cfg.iter_aug_methods())
        # 28 methods in unified registry
        assert len(methods) == 28

    def test_enabled_aug_methods_nonempty_by_default(self):
        cfg = GenerationConfig()
        assert len(cfg.enabled_aug_methods()) > 0

    def test_enabled_aug_methods_with_explicit_sauvola(self):
        cfg = GenerationConfig(sauvola=AugMethodConfig(prob=0.5, min=0.0, max=1.0))
        enabled = cfg.enabled_aug_methods()
        enabled_names = [name for name, _ in enabled]
        assert "sauvola" in enabled_names

    def test_copies_default(self):
        cfg = GenerationConfig()
        assert cfg.copies == 3

    def test_default_color_mode(self):
        cfg = GenerationConfig()
        assert cfg.color_mode == 1

    def test_default_output_format(self):
        cfg = GenerationConfig()
        assert cfg.output_format == "jpg"

    def test_default_jpeg_quality(self):
        cfg = GenerationConfig()
        assert cfg.jpeg_quality == 90

    def test_default_storage(self):
        cfg = GenerationConfig()
        assert cfg.storage == "raw"


class TestGenerationConfigSerialization:
    def test_to_dict_roundtrip(self):
        cfg = GenerationConfig(image_height=64, copies=5)
        d = cfg.to_dict()
        restored = GenerationConfig.from_dict(d)
        assert restored.image_height == 64
        assert restored.copies == 5

    def test_to_dict_includes_aug_methods(self):
        cfg = GenerationConfig(blur=AugMethodConfig(prob=0.3, min=0.1, max=0.9))
        d = cfg.to_dict()
        assert "blur" in d
        assert isinstance(d["blur"], dict)
        assert d["blur"]["prob"] == 0.3
        assert d["blur"]["min"] == 0.1
        assert d["blur"]["max"] == 0.9

    def test_from_dict_unknown_keys_ignored(self):
        cfg = GenerationConfig.from_dict({"unknown_key": 999})
        assert cfg.image_height == 48  # default

    def test_to_dict_from_dict_preserves_normalizer(self):
        cfg = GenerationConfig(
            normalizer=NormalizerConfig(
                unicode_norm="NFC",
                remove_zwsp=False,
            )
        )
        d = cfg.to_dict()
        restored = GenerationConfig.from_dict(d)
        assert restored.normalizer.unicode_norm == "NFC"
        assert restored.normalizer.remove_zwsp is False


class TestGenerationConfigAddArgs:
    def test_creates_argument_groups(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        # Just verifying it doesn't crash
        assert True

    def test_from_args_parses_height(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(["--height", "64"])
        cfg = GenerationConfig.from_args(args)
        assert cfg.image_height == 64

    def test_from_args_parses_copies(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(["--copies", "10"])
        cfg = GenerationConfig.from_args(args)
        assert cfg.copies == 10

    def test_luminous_halo_cli_and_yaml_roundtrip(self):
        from ocr_foundry.config_loader import apply_config_defaults

        cfg = GenerationConfig()
        assert cfg.luminous_halo.prob == 0.0
        assert cfg.luminous_halo.min == 0.1
        assert cfg.luminous_halo.max == 0.75

        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        apply_config_defaults(
            parser,
            {
                "luminous-halo-prob": 0.35,
                "luminous-halo-min": 0.2,
                "luminous-halo-max": 0.5,
            },
        )
        from_yaml = GenerationConfig.from_args(parser.parse_args([]))
        assert from_yaml.luminous_halo.prob == 0.35
        assert from_yaml.luminous_halo.min == 0.2
        assert from_yaml.luminous_halo.max == 0.5

        overridden = GenerationConfig.from_args(parser.parse_args(["--luminous-halo-prob", "0.1"]))
        assert overridden.luminous_halo.prob == 0.1
        assert overridden.luminous_halo.min == 0.2
        assert overridden.luminous_halo.max == 0.5

        restored = GenerationConfig.from_dict(overridden.to_dict())
        assert restored.luminous_halo.prob == 0.1
        assert restored.luminous_halo.min == 0.2
        assert restored.luminous_halo.max == 0.5

    def test_from_args_parses_aug_method(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(["--blur-prob", "0.5", "--blur-min", "0.1", "--blur-max", "0.9"])
        cfg = GenerationConfig.from_args(args)
        assert cfg.blur.prob == 0.5
        assert cfg.blur.min == 0.1
        assert cfg.blur.max == 0.9

    def test_from_args_parses_multi_word_aug_method(self):
        """Regression test: multi-word method names (e.g. background_texture)
        must have their CLI --<name>-prob/-min/-max flags applied.

        argparse derives `dest` from the option string by replacing "-" with
        "_", so the dest for --background-texture-min is the underscored
        attr_name itself ("background_texture_min"); from_args() must look
        up that exact name rather than re-dashing attr_name (which produces
        a lookup key like "background-texture_min" that can never match any
        argparse dest and silently falls back to the dataclass default).
        """
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(
            [
                "--background-texture-prob",
                "0.9",
                "--background-texture-min",
                "0.2",
                "--background-texture-max",
                "0.6",
                "--salt-pepper-min",
                "0.3",
                "--salt-pepper-max",
                "0.5",
            ]
        )
        cfg = GenerationConfig.from_args(args)
        assert cfg.background_texture.prob == 0.9
        assert cfg.background_texture.min == 0.2
        assert cfg.background_texture.max == 0.6
        assert cfg.salt_pepper.min == 0.3
        assert cfg.salt_pepper.max == 0.5

    def test_from_args_defaults_uses_code_defaults(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args([])
        cfg = GenerationConfig.from_args(args)
        # from_args uses code defaults (not all-zero), so some methods are enabled
        assert len(cfg.enabled_aug_methods()) > 0

    def test_from_args_parses_oversample_rare_chars(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(
            [
                "--oversample-rare-chars",
                "--rare-char-percentile",
                "10",
                "--rare-char-multiplier",
                "4",
            ]
        )
        cfg = GenerationConfig.from_args(args)
        assert cfg.oversample_rare_chars is True
        assert cfg.rare_char_percentile == 10.0
        assert cfg.rare_char_multiplier == 4.0

    def test_from_args_oversample_rare_chars_defaults_off(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args([])
        cfg = GenerationConfig.from_args(args)
        assert cfg.oversample_rare_chars is False
        assert cfg.rare_char_percentile == 5.0
        assert cfg.rare_char_multiplier == 3.0

    def test_from_args_parses_color_mode(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(["--color-mode", "3"])
        cfg = GenerationConfig.from_args(args)
        assert cfg.color_mode == 3

    def test_from_args_parses_output_format(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(["--output-format", "png"])
        cfg = GenerationConfig.from_args(args)
        assert cfg.output_format == "png"

    def test_from_args_parses_storage_lmdb(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(["--storage", "lmdb"])
        cfg = GenerationConfig.from_args(args)
        assert cfg.storage == "lmdb"

    def test_from_args_parses_storage_both(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(["--storage", "both"])
        cfg = GenerationConfig.from_args(args)
        assert cfg.storage == "both"

    def test_from_args_storage_default_is_raw(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args([])
        cfg = GenerationConfig.from_args(args)
        assert cfg.storage == "raw"


class TestAugMethodConfigDictInit:
    def test_constructor_init(self):
        cfg = GenerationConfig(
            sauvola=AugMethodConfig(prob=0.2, min=0.1, max=0.5),
            blur=AugMethodConfig(prob=0.3, min=0.0, max=0.8),
        )
        assert cfg.sauvola.prob == 0.2
        assert cfg.sauvola.min == 0.1
        assert cfg.sauvola.max == 0.5
        assert cfg.blur.prob == 0.3
        assert cfg.blur.min == 0.0
        assert cfg.blur.max == 0.8

    def test_partial_constructor_init(self):
        cfg = GenerationConfig(rotation=AugMethodConfig(prob=0.5))
        assert cfg.rotation.prob == 0.5
        assert cfg.rotation.min == 0.0  # default from AugMethodConfig
        assert cfg.rotation.max == 1.0  # default from AugMethodConfig

    def test_default_init(self):
        cfg = GenerationConfig()
        assert cfg.geo_warp.prob == 0.2
        assert cfg.geo_warp.min == 0.1
        assert cfg.geo_warp.max == 0.9


class TestSplitRatioResolution:
    def test_default_ratios_when_neither_specified(self):
        cfg = GenerationConfig()
        train, val, test = cfg.resolve_split_ratios()
        assert pytest.approx(train) == 0.80
        assert pytest.approx(val) == 0.10
        assert pytest.approx(test) == 0.10

    def test_only_val_percent_specified_sets_test_to_zero(self):
        cfg = GenerationConfig(val_percent=15.0)
        train, val, test = cfg.resolve_split_ratios()
        assert pytest.approx(train) == 0.85
        assert pytest.approx(val) == 0.15
        assert pytest.approx(test) == 0.0

    def test_only_test_percent_specified_sets_val_to_zero(self):
        cfg = GenerationConfig(test_percent=20.0)
        train, val, test = cfg.resolve_split_ratios()
        assert pytest.approx(train) == 0.80
        assert pytest.approx(val) == 0.0
        assert pytest.approx(test) == 0.20

    def test_both_val_and_test_percent_specified(self):
        cfg = GenerationConfig(val_percent=10.0, test_percent=20.0)
        train, val, test = cfg.resolve_split_ratios()
        assert pytest.approx(train) == 0.70
        assert pytest.approx(val) == 0.10
        assert pytest.approx(test) == 0.20

    def test_split_ratios_explicit_overrides_all(self):
        cfg = GenerationConfig(val_percent=10.0, test_percent=20.0, split_ratios=(70, 15, 15))
        train, val, test = cfg.resolve_split_ratios()
        assert pytest.approx(train) == 0.70
        assert pytest.approx(val) == 0.15
        assert pytest.approx(test) == 0.15

    def test_disable_split_via_zeros(self):
        cfg = GenerationConfig(val_percent=0.0, test_percent=0.0)
        train, val, test = cfg.resolve_split_ratios()
        assert pytest.approx(train) == 1.0
        assert pytest.approx(val) == 0.0
        assert pytest.approx(test) == 0.0

    def test_disable_split_via_split_ratios(self):
        cfg = GenerationConfig(split_ratios=(100, 0, 0))
        train, val, test = cfg.resolve_split_ratios()
        assert pytest.approx(train) == 1.0
        assert pytest.approx(val) == 0.0
        assert pytest.approx(test) == 0.0

    def test_cli_parsing_split_ratios(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(["--split-ratios", "70", "15", "15"])
        cfg = GenerationConfig.from_args(args)
        assert cfg.split_ratios == (70.0, 15.0, 15.0)
        train, val, test = cfg.resolve_split_ratios()
        assert pytest.approx(train) == 0.70
        assert pytest.approx(val) == 0.15
        assert pytest.approx(test) == 0.15


class TestBgColorMode:
    def test_default_bg_color_mode(self):
        cfg = GenerationConfig()
        assert cfg.bg_color_mode == "random"

    def test_cli_parsing_bg_color_mode(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(["--bg-color-mode", "dark_mode"])
        cfg = GenerationConfig.from_args(args)
        assert cfg.bg_color_mode == "dark_mode"


class TestVariableLineHeightConfig:
    def test_defaults_are_fixed_mode(self):
        cfg = GenerationConfig()
        assert cfg.line_height_mode == "fixed"
        assert cfg.font_size_mode == "fixed"
        assert cfg.vertical_padding_mode == "fixed"
        assert cfg.record_metadata is False

    def test_cli_parsing_variable_height_flags(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(
            [
                "--line-height-mode",
                "variable",
                "--min-line-height",
                "32",
                "--max-line-height",
                "96",
                "--line-height-step",
                "8",
                "--line-height-distribution",
                "triangular",
                "--default-line-height",
                "48",
                "--font-size-mode",
                "proportional",
                "--min-font-scale",
                "0.6",
                "--max-font-scale",
                "0.85",
                "--vertical-padding-mode",
                "random",
                "--min-vertical-padding-ratio",
                "0.05",
                "--max-vertical-padding-ratio",
                "0.2",
                "--record-metadata",
            ]
        )
        cfg = GenerationConfig.from_args(args)
        assert cfg.line_height_mode == "variable"
        assert cfg.min_line_height == 32
        assert cfg.max_line_height == 96
        assert cfg.line_height_step == 8
        assert cfg.line_height_distribution == "triangular"
        assert cfg.default_line_height == 48
        assert cfg.font_size_mode == "proportional"
        assert cfg.min_font_scale == 0.6
        assert cfg.max_font_scale == 0.85
        assert cfg.vertical_padding_mode == "random"
        assert cfg.min_vertical_padding_ratio == 0.05
        assert cfg.max_vertical_padding_ratio == 0.2
        assert cfg.record_metadata is True

    def test_default_line_height_defaults_to_none(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args([])
        cfg = GenerationConfig.from_args(args)
        assert cfg.default_line_height is None

    def test_to_dict_from_dict_roundtrip(self):
        cfg = GenerationConfig(
            line_height_mode="bucketed",
            min_line_height=24,
            max_line_height=88,
            line_height_step=16,
            font_size_mode="proportional",
            record_metadata=True,
        )
        restored = GenerationConfig.from_dict(cfg.to_dict())
        assert restored.line_height_mode == "bucketed"
        assert restored.min_line_height == 24
        assert restored.max_line_height == 88
        assert restored.line_height_step == 16
        assert restored.font_size_mode == "proportional"
        assert restored.record_metadata is True


class TestTextDecorationConfig:
    def test_defaults_off(self):
        cfg = GenerationConfig()
        assert not cfg.text_deco.enabled
        assert cfg.text_deco.color_prob == 0.0
        assert cfg.text_deco.underline_prob == 0.0
        assert cfg.text_deco.subscript_prob == 0.0
        assert cfg.text_deco.superscript_prob == 0.0
        assert cfg.text_deco.italic_prob == 0.0
        assert cfg.text_deco.bold_prob == 0.0

    def test_from_args_parses_flags(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        args = parser.parse_args(
            [
                "--text-deco-color-prob",
                "0.5",
                "--text-deco-underline-prob",
                "0.3",
                "--text-deco-subscript-prob",
                "0.1",
                "--text-deco-superscript-prob",
                "0.2",
                "--text-deco-italic-prob",
                "0.4",
                "--text-deco-bold-prob",
                "0.6",
            ]
        )
        cfg = GenerationConfig.from_args(args)
        assert cfg.text_deco.color_prob == 0.5
        assert cfg.text_deco.underline_prob == 0.3
        assert cfg.text_deco.subscript_prob == 0.1
        assert cfg.text_deco.superscript_prob == 0.2
        assert cfg.text_deco.italic_prob == 0.4
        assert cfg.text_deco.bold_prob == 0.6

    def test_flat_yaml_keys_map_to_argparse_dests(self):
        # The YAML loader normalizes hyphens to underscores and pushes values
        # into argparse via set_defaults; dest must match the attr names.
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        parser.set_defaults(text_deco_color_prob=0.9, text_deco_underline_prob=0.8)
        args = parser.parse_args([])
        cfg = GenerationConfig.from_args(args)
        assert cfg.text_deco.color_prob == 0.9
        assert cfg.text_deco.underline_prob == 0.8

    def test_to_dict_from_dict_roundtrip(self):
        deco = TextDecorationConfig(color_prob=0.5, bold_prob=0.2)
        cfg = GenerationConfig(text_deco=deco)
        d = cfg.to_dict()
        assert d["text_deco"] == {
            "color_prob": 0.5,
            "underline_prob": 0.0,
            "subscript_prob": 0.0,
            "superscript_prob": 0.0,
            "italic_prob": 0.0,
            "bold_prob": 0.2,
        }
        rebuilt = GenerationConfig.from_dict(d)
        assert rebuilt.text_deco.color_prob == 0.5
        assert rebuilt.text_deco.bold_prob == 0.2

    def test_probabilities_clamped(self):
        deco = TextDecorationConfig(color_prob=1.5, underline_prob=-0.5)
        assert deco.color_prob == 1.0
        assert deco.underline_prob == 0.0


class TestTextEffectConfig:
    def test_defaults_off(self):
        cfg = GenerationConfig()
        assert not cfg.text_effect.enabled
        for name in TEXT_EFFECT_NAMES:
            assert getattr(cfg.text_effect, f"{name}_prob") == 0.0

    def test_enabled_when_any_prob_set(self):
        assert TextEffectConfig(glow_prob=0.3).enabled
        assert TextEffectConfig(huge_prob=0.1).enabled

    def test_probabilities_clamped(self):
        eff = TextEffectConfig(glow_prob=1.5, shadow_prob=-0.5)
        assert eff.glow_prob == 1.0
        assert eff.shadow_prob == 0.0

    def test_from_args_parses_all_flags(self):
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        argv = []
        for i, name in enumerate(TEXT_EFFECT_NAMES):
            argv += [f"--text-effect-{name}-prob", str(round(0.05 * (i + 1), 3))]
        args = parser.parse_args(argv)
        cfg = GenerationConfig.from_args(args)
        for i, name in enumerate(TEXT_EFFECT_NAMES):
            assert getattr(cfg.text_effect, f"{name}_prob") == round(0.05 * (i + 1), 3)

    def test_to_dict_from_dict_roundtrip(self):
        eff = TextEffectConfig(glow_prob=0.4, huge_prob=0.2)
        cfg = GenerationConfig(text_effect=eff)
        d = cfg.to_dict()
        assert d["text_effect"]["glow_prob"] == 0.4
        assert d["text_effect"]["huge_prob"] == 0.2
        assert d["text_effect"]["tiny_prob"] == 0.0

        rebuilt = GenerationConfig.from_dict(d)
        assert rebuilt.text_effect.glow_prob == 0.4
        assert rebuilt.text_effect.huge_prob == 0.2

    def test_sample_picks_one_effect_when_forced(self):
        from ocr_foundry.rendering import ImageRenderer

        random.seed(0)
        assert ImageRenderer._sample_effect(TextEffectConfig(glow_prob=1.0)) == "glow"

    def test_sample_returns_none_when_disabled(self):
        from ocr_foundry.rendering import ImageRenderer

        assert ImageRenderer._sample_effect(TextEffectConfig()) is None
