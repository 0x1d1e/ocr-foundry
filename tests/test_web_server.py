"""Tests for the OCR Foundry Studio web backend, CLI subcommand, and Doc-Synth bridge."""

from __future__ import annotations

import base64
import io
import json
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from contextlib import nullcontext
from pathlib import Path
from typing import Any

import cv2
import numpy as np
import pytest
from PIL import Image

from ocr_foundry import __version__
from ocr_foundry.cli import main
from ocr_foundry.web.server import create_server


def _build_minimal_ttf(dest: Path) -> Path:
    """Create a minimal valid TTF covering printable ASCII for self-contained tests."""
    from fontTools.fontBuilder import FontBuilder
    from fontTools.pens.ttGlyphPen import TTGlyphPen

    glyph_names = [".notdef", "space"] + [f"c_{code}" for code in range(33, 127)]
    fb = FontBuilder(1000, isTTF=True)
    fb.setupGlyphOrder(glyph_names)
    cmap = {32: "space", **{code: f"c_{code}" for code in range(33, 127)}}
    fb.setupCharacterMap(cmap)

    pen = TTGlyphPen(None)
    pen.moveTo((100, 0))
    pen.lineTo((100, 700))
    pen.lineTo((500, 700))
    pen.lineTo((500, 0))
    pen.closePath()
    rect_glyph = pen.glyph()

    empty_pen = TTGlyphPen(None)
    empty_glyph = empty_pen.glyph()

    glyf: dict[str, Any] = {".notdef": rect_glyph, "space": empty_glyph}
    metrics: dict[str, tuple[int, int]] = {".notdef": (600, 100), "space": (300, 0)}
    for code in range(33, 127):
        gname = f"c_{code}"
        glyf[gname] = rect_glyph
        metrics[gname] = (600, 100)

    fb.setupGlyf(glyf)
    fb.setupHorizontalMetrics(metrics)
    fb.setupHorizontalHeader(ascent=800, descent=-200)
    fb.setupNameTable({"familyName": "TestSans", "styleName": "Regular"})
    fb.setupOS2()
    fb.setupPost()
    dest.parent.mkdir(parents=True, exist_ok=True)
    fb.font.save(str(dest))
    return dest


@pytest.fixture()
def sample_fonts_dir(tmp_path: Path) -> Path:
    fonts_dir = tmp_path / "fonts"
    english_dir = fonts_dir / "english"
    english_dir.mkdir(parents=True, exist_ok=True)
    sys_font = Path("/usr/share/fonts/TTF/DejaVuSans.ttf")
    if sys_font.is_file():
        shutil.copy2(sys_font, english_dir / "DejaVuSans.ttf")
    else:
        _build_minimal_ttf(english_dir / "TestSans.ttf")
    return fonts_dir


@pytest.fixture()
def running_server(tmp_path: Path):
    workspace = tmp_path / "workspace"
    srv = create_server(
        host="127.0.0.1",
        port=0,
        workspace=workspace,
        doc_synth_dir=tmp_path / "missing_web",
    )
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    host, port = srv.server_address[:2]
    base_url = f"http://{host}:{port}"
    try:
        yield srv, base_url, workspace
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=3.0)


def _http_request(
    url: str,
    *,
    method: str = "GET",
    json_body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, str], bytes]:
    data = json.dumps(json_body).encode("utf-8") if json_body is not None else None
    headers = {"Content-Type": "application/json"} if json_body is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return int(resp.status), dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as exc:
        return int(exc.code), dict(exc.headers.items()), exc.read()


def _http_json(
    url: str,
    *,
    method: str = "GET",
    json_body: dict[str, Any] | None = None,
) -> tuple[int, dict[str, Any]]:
    status, _, raw = _http_request(url, method=method, json_body=json_body)
    return status, json.loads(raw.decode("utf-8"))


def _decode_data_url_png(data_url: str) -> Image.Image:
    prefix = "data:image/png;base64,"
    assert data_url.startswith(prefix)
    raw = base64.b64decode(data_url[len(prefix) :])
    img = Image.open(io.BytesIO(raw))
    img.load()
    return img


# ---------------------------------------------------------------------------
# CLI registration & lazy loading
# ---------------------------------------------------------------------------


def test_cli_web_lazy_loading_and_help(capsys):
    res = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys, ocr_foundry.cli; "
                "ocr_foundry.cli._make_parser(); "
                "assert 'ocr_foundry.web_cmd' not in sys.modules; "
                "assert 'ocr_foundry.web.server' not in sys.modules"
            ),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, res.stderr

    with pytest.raises(SystemExit) as exc:
        main(["web", "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for flag in ("--host", "--port", "--workspace", "--doc-synth-dir", "--open"):
        assert flag in out


def test_cli_web_validation_and_dispatch(tmp_path: Path, monkeypatch):
    with pytest.raises(SystemExit) as bad_port:
        main(["web", "--port", "70000"])
    assert bad_port.value.code == 2

    with pytest.raises(SystemExit) as bad_dir:
        main(["web", "--doc-synth-dir", str(tmp_path / "does_not_exist")])
    assert bad_dir.value.code == 2

    captured: dict[str, Any] = {}

    def fake_serve(**kwargs: Any) -> int:
        captured.update(kwargs)
        return 0

    monkeypatch.setattr("ocr_foundry.web.server.serve", fake_serve)
    bundle = tmp_path / "bundle"
    monkeypatch.setattr("ocr_foundry.web.frontend.prepare_frontend", lambda: nullcontext(bundle))
    doc_dir = tmp_path / "web"
    doc_dir.mkdir()
    ws = tmp_path / "ws"
    with pytest.raises(SystemExit) as ok:
        main(
            [
                "web",
                "--host",
                "127.0.0.1",
                "--port",
                "8123",
                "--workspace",
                str(ws),
                "--doc-synth-dir",
                str(doc_dir),
                "--open",
            ]
        )
    assert ok.value.code == 0
    assert captured["host"] == "127.0.0.1"
    assert captured["port"] == 8123
    assert captured["workspace"] == ws.resolve()
    assert captured["doc_synth_dir"] == doc_dir.resolve()
    assert captured["open_browser"] is True
    assert captured["static_dir"] == bundle


def test_woff2_font_coverage(tmp_path: Path):
    from fontTools.ttLib import TTFont

    from ocr_foundry.text_support import font_codepoints

    ttf = _build_minimal_ttf(tmp_path / "TestSans.ttf")
    woff2 = tmp_path / "TestSans.woff2"
    with TTFont(str(ttf)) as font:
        font.flavor = "woff2"
        font.save(str(woff2))

    assert woff2.read_bytes().startswith(b"wOF2")
    assert font_codepoints(str(woff2)) == frozenset(range(32, 127))


# ---------------------------------------------------------------------------
# Health, capabilities, static assets, SPA fallback & path confinement
# ---------------------------------------------------------------------------


def test_health_capabilities_and_fallback_html(running_server):
    _, base_url, workspace = running_server

    status, health = _http_json(f"{base_url}/api/health")
    assert status == 200
    assert health == {"ok": True, "version": __version__}

    status, caps = _http_json(f"{base_url}/api/capabilities")
    assert status == 200
    assert caps["version"] == __version__
    assert caps["workspace"] == str(workspace)
    assert caps["foundry"]["available"] is True
    assert "web" in caps["foundry"]["commands"]
    assert caps["doc_synth"]["available"] is False

    status, headers, body = _http_request(f"{base_url}/")
    assert status == 200
    assert "text/html" in headers.get("Content-Type", "")
    assert b"OCR Foundry Studio" in body


def test_static_serving_spa_fallback_and_traversal(tmp_path: Path):
    static_dir = tmp_path / "static"
    (static_dir / "assets").mkdir(parents=True)
    (static_dir / "index.html").write_text("<html><body>SPA_INDEX</body></html>", encoding="utf-8")
    (static_dir / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")
    secret = tmp_path / "secret.txt"
    secret.write_text("TOP_SECRET", encoding="utf-8")

    srv = create_server(
        host="127.0.0.1",
        port=0,
        workspace=tmp_path / "ws",
        static_dir=static_dir,
        doc_synth_dir=tmp_path / "missing_web",
    )
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    host, port = srv.server_address[:2]
    base_url = f"http://{host}:{port}"
    try:
        st, hdrs, body = _http_request(f"{base_url}/assets/app.js")
        assert st == 200
        assert "javascript" in hdrs.get("Content-Type", "")
        assert body == b"console.log('ok');"

        st, _, body = _http_request(f"{base_url}/studio/layout")
        assert st == 200
        assert b"SPA_INDEX" in body

        for bad_path in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"):
            st, payload = _http_json(f"{base_url}{bad_path}")
            assert st == 403
            assert payload["code"] == "PATH_FORBIDDEN"
    finally:
        srv.shutdown()
        srv.server_close()
        t.join(timeout=3.0)


# ---------------------------------------------------------------------------
# Foundry info, preview-line, verify, layout/preview
# ---------------------------------------------------------------------------


def test_foundry_info_does_not_create_missing_fonts_dir(
    running_server, tmp_path: Path, sample_fonts_dir: Path
):
    _, base_url, _ = running_server
    missing_fonts = tmp_path / "no_such_fonts"

    status, info = _http_json(f"{base_url}/api/foundry/info?fonts_dir={missing_fonts}")
    assert status == 200
    assert info["fonts_dir_exists"] is False
    assert not missing_fonts.exists()
    assert len(info["augmentations"]) == 28
    assert len(info["text_decorations"]) == 6
    assert len(info["text_effects"]) == 12
    assert [n["id"] for n in info["normalizers"]] == ["legacy-khmer", "nfc", "none"]
    assert any(c["name"] == "generate.yml" for c in info["configs"])

    status, info_ok = _http_json(f"{base_url}/api/foundry/info?fonts_dir={sample_fonts_dir}")
    assert status == 200
    assert info_ok["fonts_dir_exists"] is True
    assert len(info_ok["fonts"]["english"]) >= 1
    assert len(info_ok["fonts"]["all"]) >= 1
    assert "english" in info_ok["fonts"]["pools"]
    assert len(info_ok["fonts"]["by_pool"]["english"]) >= 1


def test_foundry_preview_line_and_verify(running_server, sample_fonts_dir: Path):
    _, base_url, _ = running_server

    status, preview = _http_json(
        f"{base_url}/api/foundry/preview-line",
        method="POST",
        json_body={
            "text": "Hello OCR 2026",
            "normalizer": "nfc",
            "fonts_dir": str(sample_fonts_dir),
            "aug_method": "blur",
            "aug_intensity": 0.4,
            "color_mode": 3,
            "bg_color_mode": "paper_tones",
            "seed": 42,
        },
    )
    assert status == 200
    assert preview["normalized_text"] == "Hello OCR 2026"
    assert preview["applied_augmentation"] == "blur"
    assert preview["diagnostics"]["profile"]["char_count"] == len("Hello OCR 2026")
    assert "feasible" in preview["diagnostics"]["ctc"]
    clean_img = _decode_data_url_png(preview["clean_data_url"])
    aug_img = _decode_data_url_png(preview["augmented_data_url"])
    assert clean_img.height == 48
    assert aug_img.height == 48

    status, verified = _http_json(
        f"{base_url}/api/foundry/verify",
        method="POST",
        json_body={
            "texts": ["Hello OCR"],
            "methods": ["blur", "text_deco_bold", "text_effect_shadow"],
            "min_intensity": 0.1,
            "max_intensity": 0.9,
            "fonts_dir": str(sample_fonts_dir),
            "repeats": 1,
        },
    )
    assert status == 200
    assert [r["method"] for r in verified["results"]] == [
        "blur",
        "text_deco_bold",
        "text_effect_shadow",
    ]
    for item in verified["results"]:
        grid = _decode_data_url_png(item["comparison_data_url"])
        assert grid.width > 0 and grid.height > 0


def test_foundry_layout_preview(running_server, sample_fonts_dir: Path):
    _, base_url, _ = running_server

    status, res = _http_json(
        f"{base_url}/api/foundry/layout/preview",
        method="POST",
        json_body={
            "lines": ["Line one", "Line two", "Line three"],
            "fonts_dir": str(sample_fonts_dir),
            "page_width": 600,
            "page_height": 800,
            "include_baseline": True,
            "include_polygon": True,
            "hierarchy": True,
        },
    )
    assert status == 200
    assert res["pages_written"] == 1
    assert res["lines_written"] == 3
    assert len(res["annotation"]["lines"]) == 3
    page_img = _decode_data_url_png(res["image_data_url"])
    assert page_img.size == (600, 800)


# ---------------------------------------------------------------------------
# Background jobs, path confinement, combine & LMDB viewer
# ---------------------------------------------------------------------------


def _wait_for_job(base_url: str, job_id: str, timeout: float = 20.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        st, job = _http_json(f"{base_url}/api/jobs/{job_id}")
        assert st == 200
        if job["status"] in ("completed", "failed"):
            return job
        time.sleep(0.1)
    raise AssertionError(f"Timed out waiting for job {job_id}")


def test_jobs_generate_layout_combine_lmdb_and_confinement(running_server, sample_fonts_dir: Path):
    _, base_url, workspace = running_server

    # Path confinement on job outputs and LMDB query
    st, err = _http_json(
        f"{base_url}/api/foundry/jobs/generate",
        method="POST",
        json_body={
            "corpus_text": "hello\n",
            "output_dir": "../outside",
            "fonts_dir": str(sample_fonts_dir),
        },
    )
    assert st == 403
    assert err["code"] == "PATH_FORBIDDEN"

    st, err = _http_json(f"{base_url}/api/foundry/lmdb?path=../../outside")
    assert st == 403
    assert err["code"] == "PATH_FORBIDDEN"

    # Generate job (with storage=both so raw + lmdb exist)
    st, gen_resp = _http_json(
        f"{base_url}/api/foundry/jobs/generate",
        method="POST",
        json_body={
            "corpus_text": "Alpha line\nBeta line\nGamma line\nDelta line\nEpsilon line\n",
            "output_dir": "gen_ds",
            "fonts_dir": str(sample_fonts_dir),
            "copies": 1,
            "storage": "both",
            "workers": 1,
            "split_ratios": [60, 20, 20],
        },
    )
    assert st == 202
    gen_job = _wait_for_job(base_url, gen_resp["job_id"])
    assert gen_job["status"] == "completed", gen_job
    assert (workspace / "gen_ds" / "train" / "lmdb" / "data.mdb").is_file()
    assert (workspace / "gen_ds" / "vocab.json").is_file()

    # Datasets discovery & LMDB pagination
    st, ds_list = _http_json(f"{base_url}/api/foundry/datasets")
    assert st == 200
    assert any(d["path"] == "gen_ds" for d in ds_list["datasets"])
    assert "gen_ds/train/lmdb" in ds_list["lmdbs"]

    st, lmdb_page = _http_json(
        f"{base_url}/api/foundry/lmdb?path=gen_ds/train/lmdb&offset=0&limit=2"
    )
    assert st == 200
    assert lmdb_page["total"] >= 1
    assert len(lmdb_page["samples"]) >= 1
    first_sample = lmdb_page["samples"][0]
    assert first_sample["data_url"].startswith("data:image/jpeg;base64,")
    assert first_sample["label"]

    # Layout job
    st, layout_resp = _http_json(
        f"{base_url}/api/foundry/jobs/layout",
        method="POST",
        json_body={
            "lines": ["First row", "Second row"],
            "output_dir": "layout_ds",
            "fonts_dir": str(sample_fonts_dir),
            "page_width": 600,
            "page_height": 600,
        },
    )
    assert st == 202
    layout_job = _wait_for_job(base_url, layout_resp["job_id"])
    assert layout_job["status"] == "completed", layout_job
    assert (workspace / "layout_ds" / "annotations.jsonl").is_file()

    # Combine job
    st, combine_resp = _http_json(
        f"{base_url}/api/foundry/jobs/combine",
        method="POST",
        json_body={
            "input_dirs": ["gen_ds"],
            "output_dir": "combined_ds",
        },
    )
    assert st == 202
    combine_job = _wait_for_job(base_url, combine_resp["job_id"])
    assert combine_job["status"] == "completed", combine_job
    assert (workspace / "combined_ds" / "train" / "lmdb" / "data.mdb").is_file()

    # Generate job accepts `lines` array as well as `corpus_text`
    st, gen_lines_resp = _http_json(
        f"{base_url}/api/foundry/jobs/generate",
        method="POST",
        json_body={
            "lines": ["Inline one", "Inline two"],
            "output_dir": "gen_lines_ds",
            "fonts_dir": str(sample_fonts_dir),
            "copies": 1,
            "workers": 1,
        },
    )
    assert st == 202
    gen_lines_job = _wait_for_job(base_url, gen_lines_resp["job_id"])
    assert gen_lines_job["status"] == "completed", gen_lines_job


# ---------------------------------------------------------------------------
# Evaluation & Benchmarks
# ---------------------------------------------------------------------------


def test_evaluate_and_benchmarks(running_server):
    _, base_url, _ = running_server

    ref_jsonl = "\n".join(
        [
            json.dumps({"id": "1", "text": "សួស្តី", "metadata": {"language": "km", "width": 120}}),
            json.dumps({"id": "2", "text": "Hello", "metadata": {"language": "en", "width": 100}}),
        ]
    )
    pred_jsonl = "\n".join(
        [
            json.dumps({"id": "1", "text": "សួស្តី"}),
            json.dumps({"id": "2", "text": "Hallo"}),
        ]
    )

    st, ev = _http_json(
        f"{base_url}/api/foundry/evaluate",
        method="POST",
        json_body={
            "reference_jsonl": ref_jsonl,
            "predictions_jsonl": pred_jsonl,
            "normalization": "NFC",
            "word_tokenization": True,
            "include_diagnostics": True,
        },
    )
    assert st == 200
    assert ev["report"]["word_tokenization"] == "whitespace"
    assert ev["report"]["raw"]["overall"]["samples"] == 2
    assert ev["report"]["raw"]["overall"]["exact_lines"] == 1
    assert "strata" in ev["diagnostics"]
    assert len(ev["diagnostics"]["samples"]) == 2

    st, err = _http_json(
        f"{base_url}/api/foundry/evaluate",
        method="POST",
        json_body={"reference_path": "../../etc/passwd", "predictions_jsonl": pred_jsonl},
    )
    assert st == 403
    assert err["code"] == "PATH_FORBIDDEN"

    st, bench_list = _http_json(f"{base_url}/api/foundry/benchmarks")
    assert st == 200
    assert any(s["id"] == "real_doc_v1" for s in bench_list["suites"])

    st, cmp_res = _http_json(
        f"{base_url}/api/foundry/benchmarks/compare",
        method="POST",
        json_body={"suite": "real_doc_v1", "splits": ["test"]},
    )
    assert st == 200
    assert cmp_res["report"]["release_id"] == "real-doc-v1"
    assert "real-doc-v1" in cmp_res["markdown"] or "tesseract-5.5.4" in cmp_res["markdown"]

    st, err = _http_json(
        f"{base_url}/api/foundry/benchmarks/compare",
        method="POST",
        json_body={"lock_path": "../pyproject.toml"},
    )
    assert st == 403
    assert err["code"] == "PATH_FORBIDDEN"


# ---------------------------------------------------------------------------
# Doc-Synth Export & Bridge (503 fallback + mocked worker proxy/shutdown)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("annotation_id", "page_id"),
    [("doc_0001", "doc_0001"), (" ទំព័រ 1.v2", " ទំព័រ 1.v2"), (None, "doc_0001")],
)
def test_export_doc_synth_to_foundry(running_server, annotation_id, page_id):
    _, base_url, workspace = running_server
    ds_dir = workspace / "doc_synth"
    (ds_dir / "annotations").mkdir(parents=True)
    (ds_dir / "images").mkdir(parents=True)

    img = np.full((200, 400, 3), 255, dtype=np.uint8)
    cv2.putText(img, "Line A", (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 0, 0), 2)
    cv2.imwrite(str(ds_dir / "images" / "doc_0001.png"), img)
    cv2.imwrite(str(ds_dir / "images" / "doc_0001_clean.png"), img)

    ann = {
        "id": annotation_id,
        "split": "train",
        "clean_image": "images/doc_0001_clean.png",
        "captured_image": "images/doc_0001.png",
        "lines": [
            {
                "id": "l1",
                "text": "Line Alpha",
                "language": "en",
                "bbox": [10, 20, 180, 40],
                "polygon": [[10, 20], [190, 20], [190, 60], [10, 60]],
                "visible": True,
                "ignore": False,
            },
            {
                "id": "l2",
                "text": "ប្រព័ន្ធ OCR",
                "language": "km",
                "bbox": [10, 80, 200, 45],
                "visible": True,
                "ignore": False,
            },
            {
                "id": "l3",
                "text": "Occluded line",
                "language": "en",
                "bbox": [10, 140, 150, 30],
                "visible": False,
                "ignore": True,
            },
        ],
    }
    (ds_dir / "annotations" / "doc_0001.json").write_text(json.dumps(ann), encoding="utf-8")
    (ds_dir / "metadata.json").write_text(
        json.dumps({"pages": [{"id": "doc_0001", "annotation_path": "annotations/doc_0001.json"}]}),
        encoding="utf-8",
    )

    st, res = _http_json(
        f"{base_url}/api/doc-synth/export-foundry",
        method="POST",
        json_body={
            "source_dir": "doc_synth",
            "output_dir": "exported_lines",
            "image_source": "captured",
        },
    )
    assert st == 200
    assert res["exported_count"] == 2
    assert res["skipped_count"] == 1
    assert res["splits"] == {"train": 2}

    labels_txt = (workspace / "exported_lines" / "train" / "labels.txt").read_text(encoding="utf-8")
    lines = labels_txt.splitlines()
    assert len(lines) == 2
    assert lines == [f"{page_id}_0000.png\tLine Alpha", f"{page_id}_0001.png\tប្រព័ន្ធ OCR"]
    images_dir = workspace / "exported_lines" / "train" / "images"
    assert {path.name for path in images_dir.iterdir()} == {
        f"{page_id}_0000.png",
        f"{page_id}_0001.png",
    }
    meta_lines = (
        (workspace / "exported_lines" / "train" / "metadata.jsonl")
        .read_text(encoding="utf-8")
        .strip()
        .splitlines()
    )
    assert len(meta_lines) == 2
    record = json.loads(meta_lines[0])
    assert record["image"] == f"{page_id}_0000.png"
    assert record["source_page"] == page_id
    assert record["image_source"] == "captured"

    st, err = _http_json(
        f"{base_url}/api/doc-synth/export-foundry",
        method="POST",
        json_body={
            "source_dir": "doc_synth",
            "output_dir": "exported_lines",
            "image_source": "captured",
        },
    )
    assert st == 409
    assert err["code"] == "ALREADY_EXISTS"

    st, res_ow = _http_json(
        f"{base_url}/api/doc-synth/export-foundry",
        method="POST",
        json_body={
            "source_dir": "doc_synth",
            "output_dir": "exported_lines",
            "image_source": "clean",
            "overwrite": True,
        },
    )
    assert st == 200
    assert res_ow["exported_count"] == 2

    st, err = _http_json(
        f"{base_url}/api/doc-synth/export-foundry",
        method="POST",
        json_body={"source_dir": "../outside", "output_dir": "exported_lines"},
    )
    assert st == 403
    assert err["code"] == "PATH_FORBIDDEN"


@pytest.mark.parametrize(
    "page_id", ["page/one", "page\\one", "page\x00one", "page\tone", ".", "..", "C:page"]
)
@pytest.mark.parametrize("overwrite", [False, True])
def test_export_doc_synth_rejects_invalid_page_id(running_server, monkeypatch, page_id, overwrite):
    _, base_url, workspace = running_server
    ds_dir = workspace / "doc_synth"
    annotations_dir = ds_dir / "annotations"
    annotations_dir.mkdir(parents=True)
    image = np.full((12, 12, 3), 255, dtype=np.uint8)
    assert cv2.imwrite(str(ds_dir / "page.png"), image)
    annotation = {"captured_image": "page.png", "lines": [{"text": "OCR", "bbox": [1, 1, 8, 8]}]}
    for stem, annotation_id in [("a", "valid"), ("b", page_id)]:
        (annotations_dir / f"{stem}.json").write_text(
            json.dumps({**annotation, "id": annotation_id}), encoding="utf-8"
        )

    crop_writes = []

    def record_crop(path, _crop):
        crop_writes.append(path)
        return True

    monkeypatch.setattr(cv2, "imwrite", record_crop)
    output_dir = workspace / "exported_lines"
    if overwrite:
        output_dir.mkdir()
        (output_dir / "previous.txt").write_text("previous export", encoding="utf-8")

    st, err = _http_json(
        f"{base_url}/api/doc-synth/export-foundry",
        method="POST",
        json_body={"output_dir": "exported_lines", "overwrite": overwrite},
    )
    assert st == 403
    assert err["code"] == "PATH_FORBIDDEN"
    assert crop_writes == []
    if overwrite:
        assert {path.name for path in output_dir.iterdir()} == {"previous.txt"}
        assert (output_dir / "previous.txt").read_text(encoding="utf-8") == "previous export"
    else:
        assert not output_dir.exists()


@pytest.fixture()
def doc_synth_export_source(running_server) -> Path:
    _, _, workspace = running_server
    source_dir = workspace / "batch" / "doc_synth"
    images_dir = source_dir / "images"
    images_dir.mkdir(parents=True)
    image = np.full((12, 12, 3), 255, dtype=np.uint8)
    assert cv2.imwrite(str(images_dir / "page.png"), image)
    annotation = source_dir / "annotations" / "page.json"
    annotation.parent.mkdir()
    annotation.write_text(
        json.dumps({"id": "page", "lines": [{"text": "OCR", "bbox": [1, 1, 8, 8]}]}),
        encoding="utf-8",
    )
    return source_dir


@pytest.mark.parametrize(
    "output_dir",
    ["batch/doc_synth", "batch", "batch/doc_synth/images", "batch/doc_synth/annotations"],
    ids=["source", "ancestor", "source-images", "source-annotations"],
)
def test_export_doc_synth_rejects_overwrite_overlapping_source(
    running_server, doc_synth_export_source: Path, monkeypatch, output_dir: str
):
    _, base_url, _ = running_server
    sentinel = doc_synth_export_source / "images" / "page.png"
    original = sentinel.read_bytes()
    removals = []

    def reject_removal(path):
        removals.append(path)
        raise AssertionError("Source overlap must be rejected before deletion")

    monkeypatch.setattr(shutil, "rmtree", reject_removal)
    st, err = _http_json(
        f"{base_url}/api/doc-synth/export-foundry",
        method="POST",
        json_body={"source_dir": "batch/doc_synth", "output_dir": output_dir, "overwrite": True},
    )
    assert removals == []
    assert sentinel.read_bytes() == original
    assert st == 403
    assert err["code"] == "PATH_FORBIDDEN"


def test_export_doc_synth_confines_crop_symlink(
    running_server, doc_synth_export_source: Path, monkeypatch
):
    _, base_url, workspace = running_server
    output_dir = workspace / "exported_lines"
    crop_path = output_dir / "train" / "images" / "page_0000.png"
    crop_path.parent.mkdir(parents=True)
    sentinel = output_dir / "sentinel.png"
    sentinel.write_bytes(b"keep")
    try:
        crop_path.symlink_to(sentinel)
    except (NotImplementedError, OSError):
        pytest.skip("Symlinks are unavailable")

    crop_writes = []

    def record_crop(path, _crop):
        crop_writes.append(path)
        return True

    # Preserve the fixture so the request reaches the final crop path check.
    monkeypatch.setattr(shutil, "rmtree", lambda _path: None)
    monkeypatch.setattr(cv2, "imwrite", record_crop)
    st, err = _http_json(
        f"{base_url}/api/doc-synth/export-foundry",
        method="POST",
        json_body={
            "source_dir": str(doc_synth_export_source.relative_to(workspace)),
            "output_dir": "exported_lines",
            "overwrite": True,
        },
    )
    assert st == 403
    assert err["code"] == "PATH_FORBIDDEN"
    assert crop_writes == []
    assert sentinel.read_bytes() == b"keep"


def test_doc_synth_unavailable_returns_503_gracefully(running_server):
    _, base_url, _ = running_server
    for bad_route in (
        "/api/dataset/page/../secret",
        "/api/dataset/page/%2e%2e/secret",
        "/sample_output/../secret.png",
        "/sample_output/%2e%2e/secret.png",
    ):
        st, payload = _http_json(f"{base_url}{bad_route}")
        assert st == 403
        assert payload["code"] == "PATH_FORBIDDEN"

    for method, route in (
        ("GET", "/api/catalog"),
        ("GET", "/api/dataset"),
        ("GET", "/api/dataset/page/doc_0001"),
        ("GET", "/api/self-test?force=1"),
        ("GET", "/sample_output/images/doc_0001.png"),
        ("POST", "/api/synthesize"),
        ("POST", "/api/generate-batch"),
    ):
        st, payload = _http_json(
            f"{base_url}{route}",
            method=method,
            json_body={} if method == "POST" else None,
        )
        assert st == 503
        assert payload["code"] == "DOC_SYNTH_UNAVAILABLE"


@pytest.fixture()
def doc_synth_worker(tmp_path: Path, monkeypatch) -> Path:
    doc_dir = tmp_path / "web"
    (doc_dir / "node_modules").mkdir(parents=True)
    (doc_dir / "doc_synth_worker.ts").touch()
    worker_py = doc_dir / "mock_worker.py"

    which = shutil.which
    monkeypatch.setattr(
        shutil, "which", lambda cmd: sys.executable if cmd == "node" else which(cmd)
    )
    monkeypatch.setattr(
        "ocr_foundry.web.doc_synth_bridge.find_chromium_executable", lambda: Path(sys.executable)
    )
    monkeypatch.setattr(
        "ocr_foundry.web.doc_synth_bridge._find_tsx_command",
        lambda _d, _w: [sys.executable, str(worker_py)],
    )
    return worker_py


@pytest.mark.parametrize(
    ("worker_code", "startup_timeout"),
    [("raise SystemExit(1)", 2.0), ("import sys\nsys.stdin.read()", 0.2)],
    ids=["early-exit", "timeout"],
)
def test_doc_synth_startup_failure_returns_503(
    tmp_path: Path, monkeypatch, doc_synth_worker: Path, worker_code: str, startup_timeout: float
):
    class BoundedLock:
        def __init__(self):
            self.lock = threading.Lock()

        def __enter__(self):
            assert self.lock.acquire(timeout=3), "Doc-Synth lifecycle lock did not become available"

        def __exit__(self, *_exc):
            self.lock.release()

    doc_synth_worker.write_text(worker_code, encoding="utf-8")
    srv = create_server(
        host="127.0.0.1", port=0, workspace=tmp_path / "ws", doc_synth_dir=doc_synth_worker.parent
    )
    bridge = srv.doc_synth_bridge
    monkeypatch.setattr(bridge, "_startup_timeout", startup_timeout)
    monkeypatch.setattr(bridge, "_lock", BoundedLock())
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    host, port = srv.server_address[:2]
    base_url = f"http://{host}:{port}"

    try:
        st, payload = _http_json(f"{base_url}/api/catalog")
        assert st == 503
        assert payload["code"] == "DOC_SYNTH_UNAVAILABLE"
        assert "failed to signal readiness" in payload["error"]
        assert payload["capabilities"]["available"] is True
        assert payload["capabilities"]["worker_running"] is False
        assert bridge._process is None
        assert bridge._worker_url is None

        st, caps = _http_json(f"{base_url}/api/capabilities")
        assert st == 200
        assert caps["doc_synth"] == payload["capabilities"]
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(timeout=3)
    assert not thread.is_alive()


def test_doc_synth_bridge_subprocess_proxy_and_clean_shutdown(
    tmp_path: Path, doc_synth_worker: Path
):
    doc_synth_worker.write_text(
        """
import json, sys, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

workspace = sys.argv[sys.argv.index("--workspace") + 1]

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        if self.path.startswith("/sample_output/"):
            body = b"SAMPLE_BYTES"
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        body = json.dumps({"route": self.path, "workspace": workspace}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length else b"{}"
        body = json.dumps({"route": self.path, "echo": json.loads(raw)}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
port = srv.server_address[1]
threading.Thread(target=srv.serve_forever, daemon=True).start()
print(json.dumps({"ready": True, "url": f"http://127.0.0.1:{port}"}), flush=True)
sys.stdin.read()
srv.shutdown()
srv.server_close()
""",
        encoding="utf-8",
    )
    workspace = tmp_path / "ws"
    srv = create_server(
        host="127.0.0.1", port=0, workspace=workspace, doc_synth_dir=doc_synth_worker.parent
    )
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    host, port = srv.server_address[:2]
    base_url = f"http://{host}:{port}"

    proc_ref: subprocess.Popen[str] | None = None
    try:
        st, cat = _http_json(f"{base_url}/api/catalog")
        assert st == 200
        assert cat["route"] == "/api/catalog"
        assert cat["workspace"] == str(workspace.resolve())

        proc_ref = srv.doc_synth_bridge._process
        assert proc_ref is not None and proc_ref.poll() is None

        st, synth = _http_json(
            f"{base_url}/api/synthesize",
            method="POST",
            json_body={"templateId": "invoice_01", "seed": 7},
        )
        assert st == 200
        assert synth["echo"] == {"templateId": "invoice_01", "seed": 7}

        st, _, raw = _http_request(f"{base_url}/sample_output/demo.bin")
        assert st == 200
        assert raw == b"SAMPLE_BYTES"
    finally:
        srv.shutdown()
        srv.server_close()
        t.join(timeout=3.0)

    assert proc_ref is not None
    assert proc_ref.poll() is not None
