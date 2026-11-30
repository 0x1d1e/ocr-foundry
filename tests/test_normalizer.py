"""Tests for text cleanup, Khmer syllables, and normalization options."""

from __future__ import annotations

import argparse

import pytest

from ocr_foundry import _rust_accel
from ocr_foundry._khnormal import normalize_khmer
from ocr_foundry.config import GenerationConfig
from ocr_foundry.config_loader import apply_config_defaults, load_yaml_config, validate_config_keys
from ocr_foundry.normalizer import NormalizerConfig, normalize


class TestNormalizerConfig:
    def test_defaults(self):
        cfg = NormalizerConfig()
        assert cfg.unicode_norm == ""
        assert cfg.emoji_replacement == ""
        assert cfg.url_replacement == ""
        assert cfg.remove_zwsp is True
        assert cfg.passthrough is False
        assert cfg.khmer_language == "km"
        assert cfg.fold_coeng_da is False

    def test_khmer_options_round_trip(self):
        cfg = NormalizerConfig(khmer_language="xhm", fold_coeng_da=True)
        assert NormalizerConfig.from_dict(cfg.to_dict()) == cfg

    @pytest.mark.parametrize(("value", "expected"), [("false", False), ("TRUE", True)])
    def test_quoted_fold_option(self, value, expected):
        assert NormalizerConfig(fold_coeng_da=value).fold_coeng_da is expected
        assert NormalizerConfig.from_dict({"fold_coeng_da": value}).fold_coeng_da is expected

    def test_invalid_fold_option(self):
        with pytest.raises(ValueError, match="fold_coeng_da must be true or false"):
            NormalizerConfig.from_dict({"fold_coeng_da": "maybe"})

    def test_invalid_khmer_language(self):
        with pytest.raises(ValueError, match="km or xhm"):
            NormalizerConfig(khmer_language="en")

    def test_passthrough_mode(self):
        cfg = NormalizerConfig(passthrough=True)
        assert cfg.passthrough is True

    def test_to_dict(self):
        cfg = NormalizerConfig(unicode_norm="NFC", remove_zwsp=False)
        d = cfg.to_dict()
        assert d["unicode_norm"] == "NFC"
        assert d["remove_zwsp"] is False

    def test_from_dict(self):
        d = {"unicode_norm": "NFD", "remove_zwsp": False, "emoji_replacement": ""}
        cfg = NormalizerConfig.from_dict(d)
        assert cfg.unicode_norm == "NFD"
        assert cfg.remove_zwsp is False

    def test_from_dict_unknown_keys_ignored(self):
        cfg = NormalizerConfig.from_dict({"unknown": True})
        assert cfg.unicode_norm == ""  # default

    def test_to_fix_text_config(self):
        cfg = NormalizerConfig(unescape_html="auto", fix_encoding=True)
        ft = cfg.to_fix_text_config()
        assert ft is not None
        assert ft.unescape_html == "auto"
        assert ft.fix_encoding is True

    def test_to_fix_text_config_passthrough(self):
        cfg = NormalizerConfig(passthrough=True)
        # In passthrough mode, to_fix_text_config may still return a config;
        # the passthrough flag is handled by normalize() instead
        result = cfg.to_fix_text_config()
        assert result is not None


class TestNormalizerAddArgs:
    def test_adds_arguments(self):
        parser = argparse.ArgumentParser()
        NormalizerConfig.add_args(parser)
        args = parser.parse_args([])
        assert hasattr(args, "norm_unicode_norm")

    def test_adds_arguments_with_prefix(self):
        parser = argparse.ArgumentParser()
        NormalizerConfig.add_args(parser, prefix="--my-")
        args = parser.parse_args([])
        assert hasattr(args, "my_unicode_norm")

    def test_from_args_reads_values(self):
        parser = argparse.ArgumentParser()
        NormalizerConfig.add_args(parser)
        args = parser.parse_args(["--norm-unicode-norm", "NFC", "--norm-no-remove-zwsp"])
        cfg = NormalizerConfig.from_args(args)
        assert cfg.unicode_norm == "NFC"
        assert cfg.remove_zwsp is False  # --norm-no-remove-zwsp sets to False

    def test_from_args_with_prefix(self):
        parser = argparse.ArgumentParser()
        NormalizerConfig.add_args(parser, prefix="--my-")
        args = parser.parse_args(["--my-unicode-norm", "NFD", "--my-fold-coeng-da"])
        cfg = NormalizerConfig.from_args(args, prefix="my_")
        assert cfg.unicode_norm == "NFD"
        assert cfg.fold_coeng_da is True

    def test_cli_overrides_flat_yaml_options(self, tmp_path):
        config_path = tmp_path / "generate.yml"
        config_path.write_text("norm-khmer-language: xhm\nnorm_fold_coeng_da: true\n")
        parser = argparse.ArgumentParser()
        GenerationConfig.add_args(parser)
        yaml_config = load_yaml_config(config_path)
        validate_config_keys(parser, yaml_config, "generate", strict=True)
        apply_config_defaults(parser, yaml_config)

        cfg = GenerationConfig.from_args(parser.parse_args([])).normalizer
        assert (cfg.khmer_language, cfg.fold_coeng_da) == ("xhm", True)
        assert normalize("កា្ដ", cfg) == "ក្ដា\u200d"

        args = parser.parse_args(["--norm-khmer-language", "km"])
        cfg = GenerationConfig.from_args(args).normalizer
        assert normalize("ក្ដា", cfg) == "ក្តា"

        args = parser.parse_args(["--norm-khmer-language", "km", "--no-norm-fold-coeng-da"])
        cfg = GenerationConfig.from_args(args).normalizer
        assert (cfg.khmer_language, cfg.fold_coeng_da) == ("km", False)
        assert normalize("ក្ដា", cfg) == "ក្ដា"

    def test_cli_enables_folding_over_quoted_yaml_false(self, tmp_path):
        config_path = tmp_path / "generate.yml"
        config_path.write_text('norm_fold_coeng_da: "false"\n')
        parser = argparse.ArgumentParser()
        NormalizerConfig.add_args(parser)
        apply_config_defaults(parser, load_yaml_config(config_path))

        cfg = NormalizerConfig.from_args(parser.parse_args([]))
        assert normalize("ក្ដា", cfg) == "ក្ដា"

        cfg = NormalizerConfig.from_args(parser.parse_args(["--norm-fold-coeng-da"]))
        assert normalize("ក្ដា", cfg) == "ក្តា"


class TestNormalize:
    def test_passthrough_returns_original(self):
        cfg = NormalizerConfig(passthrough=True)
        result = normalize("Hello សួស្តី", cfg)
        assert result == "Hello សួស្តី"

    def test_normalize_english(self):
        cfg = NormalizerConfig()
        result = normalize("Hello World!", cfg)
        assert len(result) > 0

    def test_normalize_khmer(self):
        cfg = NormalizerConfig()
        result = normalize("សួស្តី", cfg)
        assert len(result) > 0

    def test_normalize_mixed(self):
        cfg = NormalizerConfig()
        result = normalize("Hello សួស្តី 123", cfg)
        assert len(result) > 0

    def test_coeng_da_is_distinct_by_default(self):
        assert normalize("ក្ដា ក្តា") == "ក្ដា ក្តា"
        assert normalize("ក្ដា ក្តា", NormalizerConfig(fold_coeng_da=True)) == "ក្តា ក្តា"

    def test_middle_khmer_marks_final_coeng_and_preserves_da(self):
        cfg = NormalizerConfig(khmer_language="xhm", fold_coeng_da=True)
        assert normalize("កា្ដ", cfg) == "ក្ដា\u200d"
        assert normalize("ក្ដា", cfg) == "ក្ដា"

    def test_reference_vowel_order(self):
        assert normalize("កើា កុី ងុី") == "កោី ក៊ី ង៉ី"

    @pytest.mark.parametrize(
        ("text", "lang", "expected"),
        [
            ("ា្", "xhm", "\u200dា្"),
            ("◌ើា", "km", "◌ើា"),
            ("ក្\u200c្្", "km", "ក្"),
            ("ក១្។", "km", "ក១្។"),
        ],
    )
    def test_reference_edge_cases(self, text, lang, expected):
        assert normalize_khmer(text, lang) == expected

    def test_cleanup_order_and_replacements(self):
        text = "  \uff21\u200aB\u2028① 😀  https://example.com ! ...\r\n កាា  ៗ  "
        assert normalize(text) == "AB1! …\n កាៗ"

        cfg = NormalizerConfig(
            unicode_norm="NFC",
            remove_zwsp=False,
            emoji_replacement="[EMOJI]",
            url_replacement="[URL]",
            fix_line_breaks=False,
        )
        assert normalize(text, cfg) == "A B ① [EMOJI] [URL]! …\r\n កាៗ"

        cfg = NormalizerConfig(emoji_replacement=None, url_replacement=None)
        assert normalize("😀 https://example.com", cfg) == "😀 https://example.com"

    def test_cleanup_encoding_switch(self):
        text = "FranÃ§ais \u2018Curly\u2019"
        assert normalize(text) == "Francais 'Curly'"
        assert normalize(text, NormalizerConfig(fix_encoding=False)) == "FranA§ais 'Curly'"

    @pytest.mark.parametrize(
        ("options", "expected"),
        [
            ({"policy": "nfc"}, "é កា្ដ"),
            ({"policy": "none"}, "e\u0301 កា្ដ"),
            ({"passthrough": True}, "e\u0301 កា្ដ"),
        ],
    )
    def test_other_policies_skip_khmer_rules(self, options, expected):
        cfg = NormalizerConfig(khmer_language="xhm", fold_coeng_da=True, **options)
        assert normalize("e\u0301 កា្ដ", cfg) == expected


def test_khmer_normalization_without_native_symbol(monkeypatch):
    monkeypatch.setattr(_rust_accel, "_normalize_khmer_native", None)
    cfg = NormalizerConfig(khmer_language="xhm", fold_coeng_da=True)
    assert normalize("កា្ដ កើា", cfg) == "ក្ដា\u200d កោី"


@pytest.mark.parametrize("lang", ["km", "xhm"])
@pytest.mark.parametrize("fold_coeng_da", [False, True])
def test_native_khmer_matches_python(lang, fold_coeng_da):
    native = _rust_accel._normalize_khmer_native
    if native is None:
        pytest.skip("Rust extension with Khmer normalization is unavailable")
    text = "English\0😀 កា្ដ ក្តា កើា កុី ងុី ក្រុ្ក ក្\u200c្្ ◌ើា ក១្។ ា្"
    assert native(text, lang, fold_coeng_da) == normalize_khmer(
        text, lang, fold_coeng_da=fold_coeng_da
    )


def test_normalization_preserves_surrogates_when_requested():
    cfg = NormalizerConfig(fix_surrogates=False)
    assert normalize("ក្ដា\ud800កើា\udfff", cfg) == "ក្ដា\ud800កោី\udfff"
