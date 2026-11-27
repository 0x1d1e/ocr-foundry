"""Font-backed end-to-end checks for the v4 page contract (CLI, grayscale/RGB, Python-only)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import cv2
import pytest

_FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"
_HAS_FONTS = (_FONTS_DIR / "khmer").is_dir() and any((_FONTS_DIR / "khmer").iterdir())
pytestmark = pytest.mark.skipif(not _HAS_FONTS, reason="real fonts not available")

_NO_RUST = (
    "import sys, importlib.abc\n"
    "class Block(importlib.abc.MetaPathFinder):\n"
    "    def find_spec(self, name, path=None, target=None):\n"
    "        if name == '_rust_accel':\n"
    "            raise ModuleNotFoundError('blocked')\n"
    "sys.meta_path.insert(0, Block())\n"
    "from ocr_foundry import _rust_accel\n"
    "assert not _rust_accel.HAS_RUST_ACCEL\n"
    "from ocr_foundry.cli import main\n"
    "main(sys.argv[1:])\n"
)
_V4 = [
    "--page-perspective", "6", "3", "-5", "4", "-4", "-6", "5", "-2",
    "--page-elastic-amplitude", "3", "--page-contrast", "0.85", "--page-noise", "3",
]  # fmt: skip
_LAYOUT = [
    "--page-width", "640", "--page-height", "240", "--margin", "20", "--line-height", "48",
    "--columns", "2", "--page-direction", "rtl", "--include-baseline", "--include-polygon",
    "--hierarchy", "--seed", "31",
]  # fmt: skip


def _corpus(path: Path) -> Path:
    rows = []
    for doc in ("A", "B"):
        for k, text in enumerate(
            ["Hello OCR 123", "សួស្តី ខ្មែរ ១២៣", "Mixed ខ្មែរ English", "Order 456", "Final 789"]
        ):
            rows.append({"text": text, "source_id": f"{doc}/{k}", "source_group": f"doc-{doc}"})
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n", "utf-8")
    return path


def _run(out: Path, corpus: Path, *extra: str, color: int = 1, rustless: bool = False):
    args = ["layout", "--corpus", str(corpus), "--fonts", str(_FONTS_DIR), "--output", str(out)]
    args += ["--color-mode", str(color), *_LAYOUT, *extra]
    command = [sys.executable, "-I", "-c", _NO_RUST, *args] if rustless else None
    command = command or [sys.executable, "-m", "ocr_foundry.cli", *args]
    return subprocess.run(command, capture_output=True, text=True, check=False)


def _records(out: Path) -> list[dict]:
    lines = (out / "annotations.jsonl").read_text("utf-8").splitlines()
    return [json.loads(line) for line in lines]


def _tree(out: Path) -> dict[str, bytes]:
    return {str(p.relative_to(out)): p.read_bytes() for p in sorted(out.rglob("*")) if p.is_file()}


@pytest.fixture(scope="module")
def corpus(tmp_path_factory) -> Path:
    return _corpus(tmp_path_factory.mktemp("corpus") / "corpus.jsonl")


@pytest.mark.parametrize("color", [1, 3])
def test_v4_cli_rtl_hierarchy_pages_move_annotations_and_keep_labels(tmp_path, corpus, color):
    plain, v4 = tmp_path / "plain", tmp_path / "v4"
    assert _run(plain, corpus, color=color).returncode == 0
    result = _run(v4, corpus, *_V4, color=color, rustless=True)
    assert result.returncode == 0, result.stderr
    before, after = _records(plain), _records(v4)
    assert [r["page_id"] for r in before] == [r["page_id"] for r in after]
    assert len(after) >= 2
    for old, new in zip(before, after, strict=True):
        assert new["schema_version"] == 4 and new["document_id"] == old["document_id"]
        assert [(x["text"], x.get("source_id"), x["reading_order"]) for x in old["lines"]] == [
            (x["text"], x.get("source_id"), x["reading_order"]) for x in new["lines"]
        ]
        assert new["blocks"] == old["blocks"]
        assert [s["reading_order"] for s in new["spans"]] == [
            x["reading_order"] for x in old["lines"]
        ]
        degradation = new["degradation"]
        assert degradation["effects"]["noise"]["amplitude"] == 3
        image = cv2.imread(str(v4 / new["image"]), cv2.IMREAD_UNCHANGED)
        assert image is not None
        assert image.shape[:2] == (new["height"], new["width"])
        assert image.ndim == (2 if color == 1 else 3)
        for line, span in zip(new["lines"], new["spans"], strict=True):
            box = line["box"]
            assert box["x"] >= 0 and box["x"] + box["w"] <= new["width"]
            assert box["y"] >= 0 and box["y"] + box["h"] <= new["height"]
            assert span["canvas_polygon"] == line["canvas_polygon"]
            region = image[box["y"] : box["y"] + box["h"], box["x"] : box["x"] + box["w"]]
            assert (region < 160).any()  # ink survives inside the transformed box
        assert new["transform"]["model"] == "piecewise_affine_mesh"
        assert "matrix" not in new["transform"]


def test_v4_is_seed_reproducible_and_python_only_matches_native(tmp_path, corpus):
    one, two, three = (tmp_path / n for n in ("one", "two", "three"))
    assert _run(one, corpus, *_V4, rustless=True).returncode == 0
    assert _run(two, corpus, *_V4, rustless=True).returncode == 0
    assert _tree(one) == _tree(two)
    assert _run(three, corpus, *_V4).returncode == 0  # ambient interpreter (Rust if present)
    assert _tree(one) == _tree(three)
    meshes = [r["transform"]["elastic"]["destination_vertices"] for r in _records(one)]
    assert len(meshes) >= 2 and meshes[0] != meshes[1]  # page-specific streams


def test_photometric_only_cli_moves_nothing(tmp_path, corpus):
    plain, noisy = tmp_path / "plain", tmp_path / "noisy"
    geometry = [
        "--page-elastic-amplitude",
        "3",
        "--page-perspective",
        *["6", "3", "-5", "4", "-4", "-6", "5", "-2"],
    ]
    assert _run(plain, corpus, *geometry).returncode == 0
    assert (
        _run(noisy, corpus, *geometry, "--page-noise", "6", "--page-contrast", "0.8").returncode
        == 0
    )
    for a, b in zip(_records(plain), _records(noisy), strict=True):
        for key in ("lines", "spans", "blocks", "transform", "width", "height"):
            assert a[key] == b[key]
        assert "degradation" in b and "degradation" not in a


@pytest.mark.parametrize("flags", [["--page-contrast", "0.5"], ["--page-noise", "9"]])
def test_invalid_cli_values_exit_2_without_pages(tmp_path, corpus, flags):
    result = _run(tmp_path / "out", corpus, *flags)
    assert result.returncode == 2 and "error:" in result.stdout
    assert not list((tmp_path / "out").glob("pages/*.png"))


def test_default_options_remain_v1_v2_bytes_when_explicitly_neutral(tmp_path, corpus):
    neutral = [
        "--page-perspective", *["0"] * 8,
        "--page-elastic-amplitude", "0", "--page-contrast", "1", "--page-noise", "0",
    ]  # fmt: skip
    default, explicit = tmp_path / "default", tmp_path / "explicit"
    assert _run(default, corpus).returncode == 0
    assert _run(explicit, corpus, *neutral).returncode == 0
    assert _tree(default) == _tree(explicit)
    assert all(r["schema_version"] == 2 for r in _records(default))
    scaled = ["--page-scale", "1.1", "--page-rotation", "7"]
    v3a, v3b = tmp_path / "v3a", tmp_path / "v3b"
    assert _run(v3a, corpus, *scaled).returncode == 0
    assert _run(v3b, corpus, *scaled, *neutral).returncode == 0
    assert _tree(v3a) == _tree(v3b)
    assert all(r["schema_version"] == 3 for r in _records(v3a))
