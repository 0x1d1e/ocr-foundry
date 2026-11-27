"""Real shaper/raster/CLI checks for word, vertical and table layout contracts."""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
from pathlib import Path

import cv2
import pytest
from PIL import features

from ocr_foundry.config import GenerationConfig, TextDecorationConfig
from ocr_foundry.errors import InputValidationError
from ocr_foundry.fonts import FontManager
from ocr_foundry.layout import LayoutConfig, generate_layout
from ocr_foundry.layout_shaping import render_positioned
from ocr_foundry.rendering import ImageRenderer

ROOT = Path(__file__).resolve().parents[1]
def _resolve_font(primary: Path, *candidates: Path) -> Path:
    if primary.is_file():
        return primary
    for cand in candidates:
        if cand.is_file():
            return cand
    return primary


LATIN = _resolve_font(
    ROOT / "fonts/english/ARIAL.TTF",
    Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    Path("/usr/share/fonts/TTF/DejaVuSans.ttf"),
    Path("/usr/share/fonts/noto/NotoSans-Regular.ttf"),
    Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
)
ARABIC = _resolve_font(
    Path("/usr/share/fonts/noto/NotoSansArabic-Regular.ttf"),
    Path("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf"),
)
KHMER = _resolve_font(
    ROOT / "fonts/khmer/NotoSansKhmer-Regular.ttf",
    Path("/usr/share/fonts/noto/NotoSansKhmer-Regular.ttf"),
    Path("/usr/share/fonts/truetype/noto/NotoSansKhmer-Regular.ttf"),
)
CJK = _resolve_font(
    Path("/usr/share/fonts/noto-cjk/NotoSerifCJK-Regular.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc"),
    Path("/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc"),
    Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
)
pytestmark = pytest.mark.skipif(
    not features.check_feature("raqm") or not LATIN.exists(),
    reason="real RAQM/fonts unavailable",
)


def _pool(tmp_path, *fonts):
    root = tmp_path / "fonts"
    root.mkdir(exist_ok=True)
    for font in fonts:
        (root / font.name).symlink_to(font)
    return root


def _records(output):
    return [json.loads(line) for line in (output / "annotations.jsonl").read_text().splitlines()]


def _cli(tmp_path, text, *options, fonts=None, fallback=False, expected=0):
    corpus = tmp_path / "corpus.txt"
    corpus.write_text(text, encoding="utf-8")
    output = tmp_path / "out"
    args = ["layout", "--corpus", str(corpus), "--output", str(output), "--fonts", str(fonts or ROOT / "fonts"),
            "--multilingual", "--include-words", "--page-width", "400", "--page-height", "300", "--margin", "20", *options]
    code = ("import sys; sys.modules['_rust_accel']=None; " if fallback else "") + "from ocr_foundry.cli import main; main()"
    result = subprocess.run([sys.executable, "-c", code, *args], cwd=ROOT, capture_output=True, text=True, timeout=60,
                            env={**os.environ, "PYTHONPATH": str(ROOT / "src")})
    assert result.returncode == expected, result.stdout + result.stderr
    return output, result


def _assert_words(page):
    raster = cv2.imread(str(page["_path"]), cv2.IMREAD_GRAYSCALE)
    assert raster is not None
    for line in page["lines"]:
        for word in line["words"]:
            assert line["text"][word["start"]:word["end"]] == word["text"]
            assert word["line_id"] == line["id"]
            box = word["box"]
            assert 0 <= box["x"] < box["x"]+box["w"] <= page["width"]
            assert 0 <= box["y"] < box["y"]+box["h"] <= page["height"]
            assert raster[box["y"]:box["y"]+box["h"], box["x"]:box["x"]+box["w"]].min() < 200
            for x, y in word["polygon"]:
                assert box["x"] <= x <= box["x"]+box["w"]
                assert box["y"] <= y <= box["y"]+box["h"]


def test_cli_whitespace_unicode_and_python_fallback(tmp_path):
    pool = _pool(tmp_path, LATIN, KHMER)
    output, _ = _cli(tmp_path, "Hello world\nភាសាខ្មែរ\nភាសា\u200bខ្មែរ\n", fonts=pool, fallback=True)
    pages = _records(output)
    lines = [line for page in pages for line in page["lines"]]
    assert [[w["text"] for w in line["words"]] for line in lines] == [["Hello", "world"], ["ភាសាខ្មែរ"], ["ភាសា\u200bខ្មែរ"]]
    assert [(w["start"], w["end"]) for w in lines[0]["words"]] == [(0, 5), (6, 11)]
    assert lines[0]["words"][0]["box"]["x"] < lines[0]["words"][1]["box"]["x"]
    for page in pages:
        page["_path"] = output / page["image"]
        _assert_words(page)


@pytest.mark.parametrize("fallback", [False, True])
def test_mixed_rtl_positions_follow_whole_paragraph(tmp_path, fallback):
    pool = _pool(tmp_path, LATIN, ARABIC, KHMER) if fallback else _pool(tmp_path, LATIN)
    # ARIAL or DejaVu has Arabic and Latin; adding Khmer forces multiple font ranges.
    text = "مرحبا Hello 123" + (" ភាសាខ្មែរ" if fallback else "")
    output, _ = _cli(tmp_path, text, *( ["--cluster-font-fallback"] if fallback else []), fonts=pool)
    line = _records(output)[0]["lines"][0]
    assert line["text"] == text
    words = {w["text"]: w for w in line["words"]}
    assert words["مرحبا"]["box"]["x"] > words["Hello"]["box"]["x"]
    assert words["123"]["box"]["x"] > words["Hello"]["box"]["x"]


@pytest.mark.skipif(not CJK.exists(), reason="native vertical CJK font unavailable")
@pytest.mark.parametrize("mode", ["vertical-rl", "vertical-lr"])
@pytest.mark.parametrize("tables", [False, True])
def test_real_vertical_cjk_and_table_combination(tmp_path, mode, tables):
    pool = _pool(tmp_path, CJK)
    options = ["--writing-mode", mode, "--include-baseline", "--hierarchy"]
    if tables:
        options += ["--enable-tables", "--table-rows", "1", "--table-cols", "2"]
    output, _ = _cli(tmp_path, "日本 語文\n縦書 文字\n最後 行\n", *options, fonts=pool)
    pages = _records(output)
    assert sum(len(p["lines"]) for p in pages) == 3
    if tables:
        assert len(pages) == 2
        assert len(pages[-1]["tables"][0]["cells"][-1]["line_orders"]) == 0
    else:
        x = [line["box"]["x"] for line in pages[0]["lines"]]
        assert x == sorted(x, reverse=mode == "vertical-rl")
    for page in pages:
        page["_path"] = output / page["image"]
        _assert_words(page)
        for line in page["lines"]:
            first, second = line["words"]
            assert first["box"]["y"] < second["box"]["y"]
            assert line["box"]["h"] > line["box"]["w"]
            assert line["baseline"]["kind"] == "vertical_canvas_centerline"


@pytest.mark.parametrize("warp", [False, True])
def test_tables_words_and_all_geometry_survive_transforms(tmp_path, warp):
    options = ["--enable-tables", "--table-rows", "2", "--table-cols", "2", "--hierarchy",
               "--page-direction", "rtl", "--page-scale", "1.2", "--page-rotation", "12", "--page-flip", "both"]
    if warp:
        options += ["--page-elastic-amplitude", "2", "--page-perspective", "0", "2", "-2", "0", "0", "-2", "2", "0"]
    output, _ = _cli(tmp_path, "\n".join(f"Hello word{i}" for i in range(7)), *options, fonts=_pool(tmp_path, LATIN))
    pages = _records(output)
    assert len(pages) == 2
    assert sum(len(p["lines"]) for p in pages) == 7
    for page in pages:
        page["_path"] = output / page["image"]
        _assert_words(page)
        table = page["tables"][0]
        assert table["line_orders"] == list(range(len(page["lines"])))
        assert page["blocks"][0]["table_id"] == table["id"]
        assert page["lines"][0]["cell_id"].endswith("c001")
        for item in [table, *table["cells"]]:
            polygon, box = item["polygon"], item["box"]
            assert box["x"] == math.floor(min(p[0] for p in polygon))
            assert box["w"] == math.ceil(max(p[0] for p in polygon))-box["x"]
            assert all(0 <= x <= page["width"] and 0 <= y <= page["height"] for x, y in polygon)
        if warp:
            assert len(table["polygon"]) > 4  # Intersections with mesh edges, not four-corner sampling.


def test_unsafe_crop_is_transactional_for_table_and_word_geometry(tmp_path):
    output, result = _cli(tmp_path, "Hello world\n", "--enable-tables", "--table-cols", "2",
                          "--page-crop", "0", "0", "200", "100", fonts=_pool(tmp_path, LATIN), expected=2)
    assert "crop" in result.stdout
    assert not output.exists()


@pytest.mark.parametrize("options", [["--table-rows", "0"], ["--table-cols", "-1"],
                                     ["--table-padding", "-1"], ["--table-border-width", "-1"],
                                     ["--page-scale-range", "2", "1"], ["--page-rotation-range", "nan", "1"]])
def test_invalid_cli_ranges_publish_nothing(tmp_path, options):
    output, _ = _cli(tmp_path, "Hello world", *options, expected=2)
    assert not output.exists()


def test_word_offsets_follow_combining_marks_and_explicit_unicode_whitespace(tmp_path):
    pool = _pool(tmp_path, LATIN)
    cfg = GenerationConfig(fonts_dir=str(pool), multilingual=True, image_height=48, image_width=300)
    renderer = ImageRenderer(FontManager(fonts_dir=str(pool), multilingual=True), cfg)
    # NBSP and EM SPACE delimit; combining marks and ZWSP do not.
    result = render_positioned(renderer, "A\u0301\u2003B\u00a0C\u200bD", "horizontal-tb", True, 10)
    assert result is not None
    image, _, meta = result
    assert image.shape == (48, 300)
    assert [(w["start"], w["end"]) for w in meta["words"]] == [(0, 2), (3, 4), (5, 8)]


def test_decorated_words_share_raster_geometry(tmp_path):
    pool = _pool(tmp_path, LATIN)
    cfg = GenerationConfig(fonts_dir=str(pool),
                           text_deco=TextDecorationConfig(bold_prob=1, italic_prob=1, underline_prob=1,
                                                         subscript_prob=1, superscript_prob=1))
    corpus = tmp_path / "corpus.txt"
    corpus.write_text("Hello world")
    output = tmp_path / "out"
    generate_layout(corpus, output, cfg, LayoutConfig(include_words=True), verbose=False)
    page = _records(output)[0]
    page["_path"] = output / page["image"]
    _assert_words(page)


def test_missing_shared_raqm_fails_before_output(monkeypatch):
    import ocr_foundry.layout_shaping as shaping
    shaping._raqm.cache_clear()
    monkeypatch.setattr(shaping.ctypes.util, "find_library", lambda _: None)
    with pytest.raises(InputValidationError, match="shared libraqm"):
        LayoutConfig(include_words=True)
    shaping._raqm.cache_clear()


def test_layout_yaml_routes_options_and_cli_override(tmp_path):
    pool = _pool(tmp_path, LATIN)
    config = tmp_path / "layout.yml"
    config.write_text("include_words: true\nenable_tables: true\ntable_rows: 1\ntable_cols: 2\nwriting_mode: horizontal-tb\n")
    output, _ = _cli(tmp_path, "Hello world\nSecond line\n", "--config", str(config), "--table-rows", "2", fonts=pool)
    page = _records(output)[0]
    assert len(page["tables"][0]["cells"]) == 2
    assert len(page["lines"][0]["words"]) == 2


@pytest.mark.skipif(not CJK.exists(), reason="native CJK font unavailable")
def test_vertical_glyph_stays_upright_and_offsets_count_codepoints(tmp_path, monkeypatch):
    from fontTools.ttLib import TTFont

    pool = _pool(tmp_path, CJK)
    monkeypatch.setattr(FontManager, "_STANDARD_SIZES", [48])
    cfg = GenerationConfig(fonts_dir=str(pool), multilingual=True)
    renderer = ImageRenderer(FontManager(fonts_dir=str(pool), multilingual=True), cfg)
    horizontal = render_positioned(renderer, "本", "horizontal-tb", True, 10)
    vertical = render_positioned(renderer, "本", "vertical-rl", True, 10)
    assert horizontal is not None and vertical is not None
    def ink(image):
        x, y, w, h = cv2.boundingRect((image < 128).astype("uint8"))
        return cv2.resize(image[y:y+h, x:x+w], (64, 64))
    # Upright outline, not a rotated horizontal glyph.
    assert abs(ink(horizontal[0]).astype(float) - ink(vertical[0]).astype(float)).mean() < 5
    with TTFont(CJK, fontNumber=0) as font:
        cmap = font.getBestCmap() or {}
        scalar = next(cp for cp in cmap if isinstance(cp, int) and cp > 0xFFFF)
    source = "日" + chr(scalar) + " 本"
    result = render_positioned(renderer, source, "vertical-rl", True, 10)
    assert result is not None
    assert [(word["start"], word["end"]) for word in result[2]["words"]] == [(0, 2), (3, 4)]


def test_table_height_overflow_and_document_groups(tmp_path):
    pool = _pool(tmp_path, LATIN)
    corpus = tmp_path / "corpus.jsonl"
    corpus.write_text("\n".join(json.dumps({"text": f"Hello {i}", "source_group": doc})
                               for doc in ("A", "B") for i in range(5)))
    output = tmp_path / "out"
    result = generate_layout(corpus, output, GenerationConfig(fonts_dir=str(pool), multilingual=True),
                             LayoutConfig(page_width=400, page_height=110, margin=20, include_words=True,
                                          enable_tables=True, table_rows=3, table_columns=2), verbose=False)
    pages = _records(output)
    assert result.lines_written == 10 and result.rejected_lines == 0
    assert len(pages) == 6  # Height, rather than the configured 3-row limit, paginates.
    for page in pages:
        assert {line["source_group"] for line in page["lines"]} == {page["document_id"]}
        assert all(cell["row"] == 0 for cell in page["tables"][0]["cells"])
    assert [page["document_id"] for page in pages] == ["A"]*3 + ["B"]*3


def test_public_freetype_abi_offsets():
    import ctypes as ct

    from ocr_foundry.layout_shaping import _FTBitmap, _FTFace, _FTSlot

    assert _FTBitmap.buffer.offset == 16
    assert _FTBitmap.pixel_mode.offset == 26
    assert _FTSlot.glyph_index.offset == 24
    assert _FTSlot.bitmap.offset == 152
    assert _FTSlot.bitmap_left.offset == 192
    assert _FTSlot.bitmap_top.offset == 196
    assert _FTFace.family_name.offset == 40
    assert _FTFace.bbox.offset == 104
    assert _FTFace.glyph.offset == 152
    assert ct.sizeof(_FTBitmap) == 40
    assert ct.sizeof(_FTSlot) >= 196 + ct.sizeof(ct.c_int)
    assert ct.sizeof(_FTFace) >= 152 + ct.sizeof(ct.c_void_p)
