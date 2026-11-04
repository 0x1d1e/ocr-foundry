"""Whole-line shaping, coverage, normalization, and worker boundaries.

System-font integration tests skip explicitly when the required fonts/RAQM are
unavailable. Fixtures and generated images stay in pytest's temporary directory.
"""

from __future__ import annotations

import argparse
import json
import unicodedata
from pathlib import Path

import pytest
from PIL import features

from khocr_gen import _rust_accel
from khocr_gen.config import GenerationConfig
from khocr_gen.corpus import count_corpus, load_corpus
from khocr_gen.data_generator import DatasetGenerator
from khocr_gen.fonts import FontManager
from khocr_gen.generate import add_args, run
from khocr_gen.normalizer import NormalizerConfig, normalize
from khocr_gen.rendering import ImageRenderer
from khocr_gen.text_support import (
    coverage_error,
    invalid_control,
    line_separator_error,
    needs_glyph,
)

_NOTO = Path("/usr/share/fonts/noto")
_CASES = [
    ("NotoSans-Regular.ttf", "Café Ελληνικά Русский", "auto"),
    ("NotoSansArabic-Regular.ttf", "مرحبا بالعالم", "rtl"),
    ("NotoSansDevanagari-Regular.ttf", "नमस्ते दुनिया", "ltr"),
    ("NotoSansBengali-Regular.ttf", "বাংলা ভাষা", "ltr"),
    ("NotoSansTamil-Regular.ttf", "தமிழ் மொழி", "ltr"),
    ("NotoSansKhmer-Regular.ttf", "សួស្តី", "auto"),
]


def _fonts(tmp_path, font_path):
    if not font_path.is_file() or not features.check_feature("raqm"):
        pytest.skip(f"RAQM/system font unavailable: {font_path}")
    pool = tmp_path / "fonts" / "custom" / "nested"
    pool.mkdir(parents=True)
    (pool / font_path.name).symlink_to(font_path)
    return pool.parent.parent


def _cfg(fonts, **kwargs):
    return GenerationConfig(
        multilingual=True,
        fonts_dir=str(fonts),
        font_pool="custom",
        clean_prob=1,
        normalizer=NormalizerConfig(policy="nfc"),
        **kwargs,
    )


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize(("filename", "text", "direction"), _CASES)
def test_whole_line_render_native_and_fallback(
    tmp_path, monkeypatch, native, filename, text, direction
):
    fonts = _fonts(tmp_path, _NOTO / filename)
    monkeypatch.setattr(_rust_accel, "HAS_RUST_ACCEL", native)
    cfg = _cfg(fonts, direction=direction)
    renderer = ImageRenderer(
        FontManager(fonts_dir=str(fonts), multilingual=True, font_pool="custom"), cfg
    )
    result = renderer.render_with_one_augmentation(text, [], retry_limit=1)
    assert result is not None and result[0] == "clean"
    image = result[1]
    assert image.shape[0] == 48 and image.min() < 128
    assert image[0].mean() > 230 and image[-1].mean() > 230
    assert result[2]["augmentation_reason"] == "clean_probability"


def test_cjk_collection_face_zero(tmp_path):
    path = Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc")
    fonts = _fonts(tmp_path, path)
    manager = FontManager(fonts_dir=str(fonts), multilingual=True)
    cfg = _cfg(fonts)
    renderer = ImageRenderer(manager, cfg)
    font = renderer._select_font("中文 日本語 한국어", 48, 1)
    assert font is not None and font.index == 0
    assert renderer.render("中文 日本語 한국어", augment=False) is not None


def test_exhaustive_selection_ignores_retry_luck(tmp_path):
    fonts = _fonts(tmp_path, _NOTO / "NotoSansArabic-Regular.ttf")
    latin = _NOTO / "NotoSans-Regular.ttf"
    if not latin.exists():
        pytest.skip("Noto Sans not available")
    (fonts / "custom" / latin.name).symlink_to(latin)
    renderer = ImageRenderer(FontManager(fonts_dir=str(fonts), multilingual=True), _cfg(fonts))
    for _ in range(12):
        font = renderer._select_font("مرحبا", 48, retry_limit=1)
        assert font is not None and "Arabic" in font.path


def test_shared_controls_and_fail_closed_cmap(tmp_path):
    font = _NOTO / "NotoSansArabic-Regular.ttf"
    if not font.exists():
        pytest.skip("Noto Arabic unavailable")
    assert coverage_error(str(font), "⁧مرحبا‍️⁩") is None
    assert line_separator_error("\u2067\u200d") is None
    assert invalid_control("\u2067\u200d") is None
    assert needs_glyph(" ") is False
    assert needs_glyph("\u2028") is True
    assert coverage_error(str(font), "A\u2028B") == "unsupported line separator U+2028"
    assert coverage_error(str(font), "A\u2029B") == "unsupported line separator U+2029"
    assert "unsupported control" in (coverage_error(str(font), "مرحبا\u0000") or "")
    assert "missing glyphs" in (coverage_error(str(font), "\U0010ffff") or "")
    corrupt = tmp_path / "bad.ttf"
    corrupt.write_bytes(b"not a font")
    assert "cannot inspect font cmap" in (coverage_error(str(corrupt), "Hello") or "")


def test_missing_raqm_is_actionable(tmp_path, monkeypatch):
    monkeypatch.setattr(features, "check_feature", lambda name: False)
    with pytest.raises(ValueError, match="requires Pillow with RAQM"):
        ImageRenderer(FontManager(fonts_dir=str(tmp_path)), GenerationConfig(multilingual=True))


@pytest.mark.parametrize("field", ["mixed_font_prob", "text_deco", "text_effect"])
def test_unsafe_multilingual_span_paths_rejected(field):
    from khocr_gen.config import TextDecorationConfig, TextEffectConfig

    value = {
        "mixed_font_prob": 1,
        "text_deco": TextDecorationConfig(subscript_prob=1),
        "text_effect": TextEffectConfig(pixel_prob=1),
    }[field]
    with pytest.raises(ValueError, match="whole-line"):
        GenerationConfig.from_dict({"multilingual": True, field: value})


@pytest.mark.parametrize("policy", ["nfc", "none"])
def test_normalization_preserves_accents_urls_width_and_controls(policy):
    text = "Café Ａ https://example.org/ ⁧العربية‍⁩"  # noqa: RUF001 -- exercise fullwidth retention
    assert normalize(text, NormalizerConfig(policy=policy)) == text
    decomposed = "Café"
    assert normalize(decomposed, NormalizerConfig(policy=policy)) == (
        "Café" if policy == "nfc" else decomposed
    )


def test_normalizer_ipc_preserves_every_option_and_count_worker_policy(tmp_path):
    cfg = GenerationConfig(
        normalizer=NormalizerConfig(
            policy="nfc",
            fix_encoding=False,
            uncurl_quotes=False,
            fix_line_breaks=False,
            remove_control_chars=False,
            max_decode_length=12345,
        )
    )
    restored = GenerationConfig.from_dict(cfg.to_dict())
    assert restored.normalizer == cfg.normalizer
    corpus = tmp_path / "corpus.txt"
    corpus.write_text("Café\nCafé\nhttps://example.org/\n" * 20)
    expected = count_corpus(corpus, workers=1, normalizer=cfg.normalizer)
    assert expected["passing"] == 60
    assert count_corpus(corpus, workers=2, normalizer=cfg.normalizer) == expected
    assert len(list(load_corpus(corpus, normalizer=cfg.normalizer))) == 60
    assert count_corpus(corpus, workers=1)["passing"] < expected["passing"]


def test_cli_language_and_policy_roundtrip():
    parser = argparse.ArgumentParser()
    add_args(parser)
    cfg = GenerationConfig.from_args(
        parser.parse_args(
            [
                "--multilingual",
                "--language",
                "ar",
                "--font-pool",
                "arabic",
                "--direction",
                "rtl",
                "--shaping-language",
                "ar",
            ]
        )
    )
    assert cfg.normalizer.policy == "nfc"
    assert cfg.language == "ar" and cfg.font_pool == "arabic"
    assert GenerationConfig.from_dict(cfg.to_dict()) == cfg
    assert GenerationConfig.from_args(parser.parse_args([])).normalizer.policy == "legacy-khmer"


@pytest.mark.parametrize("workers", [1, 2])
def test_serial_and_workers_preserve_logical_labels_and_decisions(tmp_path, workers):
    fonts = _fonts(tmp_path, _NOTO / "NotoSansArabic-Regular.ttf")
    cfg = _cfg(fonts, language="ar", direction="rtl", record_metadata=True, output_format="png")
    corpus = tmp_path / "corpus.txt"
    lines = ["مرحبا بالعالم", "⁧العربية⁩"]
    corpus.write_text("\n".join(lines) + "\n")
    output = tmp_path / "out"
    generator = DatasetGenerator(cfg)
    counts = generator.generate_dataset(
        corpus,
        output,
        copies=1,
        min_length=1,
        max_length=260,
        val_ratio=0,
        test_ratio=0,
        workers=workers,
    )
    assert counts == {"train": 2}
    labels = [
        line.split("\t", 1) for line in (output / "train" / "labels.txt").read_text().splitlines()
    ]
    assert {text for _, text in labels} == set(lines)
    assert all(
        name.endswith(".png") and (output / "train" / "images" / name).exists()
        for name, _ in labels
    )
    records = [
        json.loads(line) for line in (output / "train" / "metadata.jsonl").read_text().splitlines()
    ]
    assert all(r["augmentation"] == "clean" and r["language"] == "ar" for r in records)


def test_corpus_rejects_line_separators_but_keeps_allowed_controls(tmp_path):
    corpus = tmp_path / "corpus.txt"
    corpus.write_text(
        "A\u2028B\nHello\u2028\nHello\u2029world\n\u2067Hello\u2069\n",
        encoding="utf-8",
    )
    assert list(load_corpus(corpus, min_length=1, max_length=260)) == ["\u2067Hello\u2069"]
    assert count_corpus(corpus, min_length=1, max_length=260)["passing"] == 1


@pytest.mark.parametrize("text", ["A\u2028B", "Hello\u2028", "A\u2029B"])
def test_line_separators_do_not_expand_into_copies(tmp_path, capsys, text):
    fonts = _fonts(tmp_path, _NOTO / "NotoSans-Regular.ttf")
    corpus = tmp_path / "corpus.txt"
    corpus.write_text(text + "\n", encoding="utf-8")
    output = tmp_path / "out"
    parser = argparse.ArgumentParser()
    add_args(parser)
    args = parser.parse_args(
        [
            "--multilingual",
            "--fonts",
            str(fonts),
            "--corpus",
            str(corpus),
            "--output",
            str(output),
            "--copies",
            "3",
            "--split-ratios",
            "100",
            "0",
            "0",
        ]
    )
    assert run(args) == 2
    message = capsys.readouterr().out
    assert "unsupported line separator" in message
    separator = next(char for char in text if unicodedata.category(char) in {"Zl", "Zp"})
    assert f"U+{ord(separator):04X}" in message
    assert not (output / "train" / "labels.txt").exists()
    assert list(output.rglob("*.jpg")) == []
    assert list(output.rglob("*.png")) == []


def test_unsupported_whole_line_cli_returns_nonzero(tmp_path, capsys):
    fonts = _fonts(tmp_path, _NOTO / "NotoSans-Regular.ttf")
    corpus = tmp_path / "corpus.txt"
    corpus.write_text("\U0010ffff\n")
    parser = argparse.ArgumentParser()
    add_args(parser)
    args = parser.parse_args(
        [
            "--multilingual",
            "--fonts",
            str(fonts),
            "--corpus",
            str(corpus),
            "--output",
            str(tmp_path / "out"),
            "--copies",
            "1",
            "--split-ratios",
            "100",
            "0",
            "0",
        ]
    )
    assert run(args) == 2
    assert "preflight rejected 1 / 1 lines" in capsys.readouterr().out


def test_realistic_preset_parser_and_guard_contract():
    from khocr_gen.config_loader import (
        apply_config_defaults,
        load_yaml_config,
        validate_config_keys,
    )

    path = Path(__file__).resolve().parent.parent / "configs" / "multilingual-realistic.yml"
    parser = argparse.ArgumentParser()
    add_args(parser)
    values = load_yaml_config(path)
    validate_config_keys(parser, values, "generate", strict=True)
    apply_config_defaults(parser, values)
    cfg = GenerationConfig.from_args(parser.parse_args([]))
    assert cfg.multilingual and cfg.normalizer.policy == "nfc"
    assert cfg.clean_prob == 0.25 and cfg.min_text_height_for_augmentation == 24
    assert cfg.vertical_crop.prob == cfg.random_crop.prob == 0
    assert not cfg.oversample_rare_chars and cfg.max_length == 4096


def test_external_test_file_is_pre_normalized_reference(tmp_path):
    fonts = _fonts(tmp_path, _NOTO / "NotoSans-Regular.ttf")
    corpus = tmp_path / "corpus.txt"
    corpus.write_text("Café\n")
    external = tmp_path / "external.txt"
    external.write_text("Résumé\n")
    output = tmp_path / "out"
    generator = DatasetGenerator(_cfg(fonts))
    generator.generate_dataset(
        corpus,
        output,
        test_file=external,
        copies=1,
        min_length=1,
        max_length=260,
        val_ratio=0,
        test_ratio=0,
        workers=1,
    )
    assert (output / "train" / "labels.txt").read_text().split("\t", 1)[1].strip() == "Café"
    assert (output / "test" / "labels.txt").read_text().split("\t", 1)[1].strip() == "Résumé"


def test_named_pool_discovery_and_missing_pool(tmp_path):
    fonts = tmp_path / "fonts"
    (fonts / "arabic" / "nested").mkdir(parents=True)
    (fonts / "arabic" / "nested" / "font.otc").touch()
    manager = FontManager(fonts_dir=str(fonts), multilingual=True, font_pool="arabic")
    assert len(manager._pool_for("anything")) == 6
    with pytest.raises(ValueError, match="Unknown font pool"):
        FontManager(fonts_dir=str(fonts), multilingual=True, font_pool="absent")
