"""Export transactions exercise real pagination, transforms and persistence without fonts."""

from __future__ import annotations

import json
import os
import shutil
import stat
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pytest

from ocr_foundry import layout as layout_module
from ocr_foundry.cli import main
from ocr_foundry.config import GenerationConfig
from ocr_foundry.layout import LayoutConfig, generate_layout


@pytest.fixture(autouse=True)
def clean_renderer(monkeypatch):
    class Renderer:
        def __init__(self, *_args):
            pass

        def render_clean_with_meta(self, text, **_kwargs):
            image = np.full((12, len(text) * 3), 255, dtype=np.uint8)
            image[3:9, 1:-1] = 0
            return image, 12, {"font": "fixture.ttf", "font_size": 10}

    monkeypatch.setattr(layout_module, "FontManager", lambda **_kwargs: object())
    monkeypatch.setattr(layout_module, "ImageRenderer", Renderer)


@pytest.fixture
def corpus(tmp_path):
    path = tmp_path / "corpus.jsonl"
    path.write_text(
        json.dumps({"text": "Hi", "source_group": "A"})
        + "\n"
        + json.dumps({"text": "A longer line", "source_group": "B"})
        + "\n",
        encoding="utf-8",
    )
    return path


def _layout(**kwargs):
    return LayoutConfig(page_width=100, page_height=60, margin=5, **kwargs)


def _argv(corpus, output, *extra):
    return [
        "layout",
        "--corpus",
        str(corpus),
        "--fonts",
        str(corpus.parent),
        "--output",
        str(output),
        "--page-width",
        "100",
        "--page-height",
        "60",
        "--margin",
        "5",
        *extra,
    ]


def _unchanged(output, existed, inode):
    if existed:
        assert output.is_dir()
        assert list(output.iterdir()) == []
        assert output.stat().st_ino == inode
    else:
        assert not output.exists()
    assert not list(output.parent.glob(f".{output.name}.staging-*"))


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("transformed", [False, True])
def test_publish_only_after_all_pages_close(corpus, tmp_path, monkeypatch, existing, transformed):
    output = tmp_path / "out"
    if existing:
        output.mkdir()
    original = layout_module._write_page
    written = []

    def observe(page, **kwargs):
        if existing:
            assert list(output.iterdir()) == []
        else:
            assert not output.exists()
        assert kwargs["pages_dir"].parent.parent.parent == output.parent
        original(page, **kwargs)
        written.append(kwargs["page_index"])

    monkeypatch.setattr(layout_module, "_write_page", observe)
    options = {"page_rotation": 90, "hierarchy": True} if transformed else {}
    result = generate_layout(corpus, output, GenerationConfig(), _layout(**options), verbose=False)
    assert written == [0, 1]
    assert result.output_dir == output
    assert result.pages_written == result.lines_written == 2
    records = [json.loads(line) for line in (output / "annotations.jsonl").read_text().splitlines()]
    assert [record["document_id"] for record in records] == ["A", "B"]
    assert [record["schema_version"] for record in records] == [3 if transformed else 1] * 2
    assert all((output / record["image"]).is_file() for record in records)
    assert not list(tmp_path.glob(".out.staging-*"))


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("failure", ["crop", "render", "image", "annotation", "close"])
def test_later_failure_rolls_back_cli_export(
    corpus, tmp_path, monkeypatch, existing, failure, capsys
):
    output = tmp_path / "out"
    if existing:
        output.mkdir()
    inode = output.stat().st_ino if existing else None
    written = []
    original_write = layout_module.write_output_image

    def write_image(path, *args, **kwargs):
        result = original_write(path, *args, **kwargs)
        written.append(path.name)
        if failure == "image" and len(written) == 2:
            return False  # The encoder left a file before reporting failure.
        return result

    monkeypatch.setattr(layout_module, "write_output_image", write_image)
    original_render = layout_module.ImageRenderer.render_clean_with_meta

    def render(renderer, text, **kwargs):
        if failure == "render" and text == "A longer line":
            raise RuntimeError("injected rendering failure")
        return original_render(renderer, text, **kwargs)

    monkeypatch.setattr(layout_module.ImageRenderer, "render_clean_with_meta", render)
    original_open = Path.open

    @contextmanager
    def fail_annotations(path, *args, **kwargs):
        with original_open(path, *args, **kwargs) as stream:

            class Annotations:
                count = 0

                def write(self, text):
                    self.count += 1
                    if failure == "annotation" and self.count == 2:
                        raise OSError("injected annotation write failure")
                    return stream.write(text)

            yield Annotations()
        if failure == "close":
            raise OSError("injected annotation close failure")

    def open_file(path, *args, **kwargs):
        if path.name == "annotations.jsonl" and args and args[0] == "w":
            return fail_annotations(path, *args, **kwargs)
        return original_open(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", open_file)
    extra = ["--page-crop", "0", "0", "20", "60"] if failure == "crop" else []
    with pytest.raises(SystemExit) as exc:
        main(_argv(corpus, output, *extra))
    assert exc.value.code == 2
    assert len(written) == (1 if failure in {"crop", "render"} else 2)
    _unchanged(output, existing, inode)
    log = capsys.readouterr().out
    assert "error:" in log
    assert "  Annotations:" not in log


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize(
    "v4_options",
    [
        ["--page-noise", "2"],
        ["--page-perspective", "1", "0", "0", "0", "0", "0", "0", "0", "--page-noise", "2"],
        ["--page-elastic-amplitude", "0.5", "--page-contrast", "0.9"],
    ],
    ids=["noise", "perspective", "elastic-contrast"],
)
def test_v4_failure_on_later_page_leaves_no_destination_or_staging(
    corpus, tmp_path, monkeypatch, existing, v4_options, capsys
):
    output = tmp_path / "out"
    if existing:
        output.mkdir()
    inode = output.stat().st_ino if existing else None
    written = []
    original_write = layout_module.write_output_image

    def write_image(path, *args, **kwargs):
        written.append(path.name)
        return original_write(path, *args, **kwargs)

    monkeypatch.setattr(layout_module, "write_output_image", write_image)
    # Page 1 ("Hi", narrow ink) satisfies the crop; page 2 ("A longer line") does not.
    # No geometry-only option is used, so this is the v4 path (schema 4) on both pages.
    crop = ["--page-crop", "0", "0", "20", "60"]
    with pytest.raises(SystemExit) as exc:
        main(_argv(corpus, output, *v4_options, *crop))
    assert exc.value.code == 2
    assert written == ["page_000000.png"], "page 1 must be written (and then rolled back)"
    _unchanged(output, existing, inode)
    assert not list(tmp_path.glob(".out.staging-*"))
    assert list(tmp_path.iterdir()).count(output) == (1 if existing else 0)
    log = capsys.readouterr().out
    assert "error:" in log
    assert "  Annotations:" not in log


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("reason", ["empty", "document_cap"])
def test_zero_pages_preserve_destination_and_statistics(corpus, tmp_path, existing, reason):
    output = tmp_path / "out"
    if existing:
        output.mkdir()
    inode = output.stat().st_ino if existing else None
    options = {}
    if reason == "empty":
        corpus.write_text("", encoding="utf-8")
    else:
        corpus.write_text(
            "\n".join(json.dumps({"text": "line", "source_group": "A"}) for _ in range(6))
        )
        options = {"max_pages_per_doc": 1}
    result = generate_layout(corpus, output, GenerationConfig(), _layout(**options), verbose=False)
    assert result.pages_written == result.lines_written == 0
    assert result.rejected_documents == (1 if reason == "document_cap" else 0)
    assert result.rejected_lines == (6 if reason == "document_cap" else 0)
    _unchanged(output, existing, inode)


def test_cli_zero_pages_does_not_advertise_an_export(corpus, tmp_path, capsys):
    corpus.write_text("", encoding="utf-8")
    output = tmp_path / "out"
    with pytest.raises(SystemExit) as exc:
        main(_argv(corpus, output))
    assert exc.value.code == 2
    assert not output.exists()
    log = capsys.readouterr().out
    assert "no pages were generated" in log
    assert "  Annotations:" not in log


@pytest.mark.parametrize("kind", ["nonempty", "file", "symlink", "dangling_symlink"])
def test_refuses_occupied_destination_api_and_cli(corpus, tmp_path, kind):
    output = tmp_path / "out"
    target = tmp_path / "target"
    if kind == "nonempty":
        output.mkdir()
        (output / "annotations.jsonl").write_bytes(b"keep annotations")
        (output / "pages").mkdir()
        (output / "pages" / "page_000000.png").write_bytes(b"keep image")
    elif kind == "file":
        output.write_bytes(b"keep file")
    else:
        if kind == "symlink":
            target.mkdir()
        output.symlink_to(target, target_is_directory=True)
    before = (
        {str(p): p.read_bytes() for p in output.rglob("*") if p.is_file()}
        if kind == "nonempty"
        else None
    )
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        generate_layout(corpus, output, GenerationConfig(), _layout(), verbose=False)
    with pytest.raises(SystemExit) as exc:
        main(_argv(corpus, output))
    assert exc.value.code == 1
    if kind == "nonempty":
        assert {str(p): p.read_bytes() for p in output.rglob("*") if p.is_file()} == before
    elif kind == "file":
        assert output.read_bytes() == b"keep file"
    else:
        assert output.is_symlink()
        assert output.readlink() == target
        assert target.exists() == (kind == "symlink")
    assert not list(tmp_path.glob(".out.staging-*"))


@pytest.mark.parametrize("existing", [False, True])
@pytest.mark.parametrize("when", ["render", "rename"])
def test_concurrent_content_survives(corpus, tmp_path, monkeypatch, existing, when):
    output = tmp_path / "out"
    if existing:
        output.mkdir()
    original_write = layout_module._write_page
    original_rename = Path.rename

    def occupy():
        output.mkdir(exist_ok=True)
        (output / "keep.txt").write_bytes(b"concurrent content")

    def write_page(page, **kwargs):
        original_write(page, **kwargs)
        if when == "render" and kwargs["page_index"] == 1:
            occupy()

    def rename(path, target):
        if when == "rename":
            occupy()  # After the final emptiness check: the OS must refuse.
        return original_rename(path, target)

    monkeypatch.setattr(layout_module, "_write_page", write_page)
    monkeypatch.setattr(Path, "rename", rename)
    with pytest.raises(FileExistsError, match="refusing to overwrite"):
        generate_layout(corpus, output, GenerationConfig(), _layout(), verbose=False)
    assert (output / "keep.txt").read_bytes() == b"concurrent content"
    assert sorted(p.name for p in output.iterdir()) == ["keep.txt"]
    assert not list(tmp_path.glob(".out.staging-*"))


@pytest.mark.parametrize("when", ["render", "rename"])
def test_concurrent_symlink_never_follows_or_cleans_target(corpus, tmp_path, monkeypatch, when):
    output = tmp_path / "out"
    external = tmp_path / "external"
    external.mkdir()
    (external / "keep.txt").write_bytes(b"external content")
    original_write = layout_module._write_page
    original_rename = Path.rename

    def write_page(page, **kwargs):
        original_write(page, **kwargs)
        if when == "render" and kwargs["page_index"] == 1:
            output.symlink_to(external, target_is_directory=True)

    def rename(path, target):
        if when == "rename":
            output.symlink_to(external, target_is_directory=True)
        return original_rename(path, target)

    monkeypatch.setattr(layout_module, "_write_page", write_page)
    monkeypatch.setattr(Path, "rename", rename)
    with pytest.raises(OSError):
        generate_layout(corpus, output, GenerationConfig(), _layout(), verbose=False)
    assert output.is_symlink()
    assert output.readlink() == external
    assert (external / "keep.txt").read_bytes() == b"external content"
    assert sorted(p.name for p in external.iterdir()) == ["keep.txt"]
    assert not list(tmp_path.glob(".out.staging-*"))


def test_promotion_error_cleans_staging_and_preserves_empty_dir(corpus, tmp_path, monkeypatch):
    output = tmp_path / "out"
    output.mkdir()
    inode = output.stat().st_ino

    def denied(*_args):
        raise PermissionError("injected promotion failure")

    monkeypatch.setattr(Path, "rename", denied)
    with pytest.raises(PermissionError, match="promotion failure"):
        generate_layout(corpus, output, GenerationConfig(), _layout(), verbose=False)
    _unchanged(output, True, inode)


@pytest.mark.parametrize("spelling", [".", "x/.."])
@pytest.mark.parametrize("failure", [False, True])
@pytest.mark.parametrize("cli", [False, True])
def test_lexical_cwd_destination(corpus, tmp_path, monkeypatch, spelling, failure, cli):
    output = tmp_path / "out"
    output.mkdir()
    output.chmod(0o775)
    inode = output.stat().st_ino
    monkeypatch.chdir(output)
    original_write = layout_module._write_page
    written = []

    def write_page(page, **kwargs):
        assert list(output.iterdir()) == []
        assert kwargs["pages_dir"].parent.parent.parent == tmp_path
        if failure and written:
            raise RuntimeError("later page failure")
        original_write(page, **kwargs)
        written.append(kwargs["page_index"])

    monkeypatch.setattr(layout_module, "_write_page", write_page)
    try:
        if cli:
            with pytest.raises(SystemExit) as exc:
                main(_argv(corpus, spelling))
            assert exc.value.code == (2 if failure else 0)
        elif failure:
            with pytest.raises(RuntimeError, match="later page failure"):
                generate_layout(corpus, spelling, GenerationConfig(), _layout(), verbose=False)
        else:
            result = generate_layout(corpus, spelling, GenerationConfig(), _layout(), verbose=False)
            assert result.output_dir == Path(spelling)
            assert result.pages_written == 2
    finally:
        # Atomic replacement leaves the process's cwd referring to the old inode.
        monkeypatch.chdir(tmp_path)
    if failure:
        assert written == [0]
        _unchanged(output, True, inode)
    else:
        assert len((output / "annotations.jsonl").read_text().splitlines()) == 2
    assert stat.S_IMODE(output.stat().st_mode) == 0o775
    assert not list(tmp_path.glob(".out.staging-*"))


def test_fresh_output_uses_mkdir_permissions(corpus, tmp_path, monkeypatch):
    reference = tmp_path / "reference"
    reference.mkdir()
    (reference / "pages").mkdir()
    (reference / "annotations.jsonl").touch()

    def no_umask(*_args):
        pytest.fail("library must not change the process umask")

    monkeypatch.setattr(os, "umask", no_umask)
    output = tmp_path / "out"
    generate_layout(corpus, output, GenerationConfig(), _layout(), verbose=False)
    for relative in [".", "pages", "annotations.jsonl"]:
        assert stat.S_IMODE((output / relative).stat().st_mode) == stat.S_IMODE(
            (reference / relative).stat().st_mode
        )
        assert (output / relative).stat().st_gid == (reference / relative).stat().st_gid


@pytest.mark.parametrize("mode", [0o775, 0o2770])
def test_existing_output_retains_access_and_inheritance(corpus, tmp_path, mode):
    output = tmp_path / "out"
    output.mkdir()
    output.chmod(mode)
    before = output.stat()
    generate_layout(corpus, output, GenerationConfig(), _layout(), verbose=False)
    after = output.stat()
    assert (stat.S_IMODE(after.st_mode), after.st_uid, after.st_gid) == (
        mode, before.st_uid, before.st_gid
    )
    assert (output / "pages").stat().st_gid == before.st_gid
    if mode & stat.S_ISGID:
        assert (output / "pages").stat().st_mode & stat.S_ISGID


@pytest.mark.skipif(sys.platform != "linux" or not shutil.which("setfacl"), reason="Linux ACL tools")
@pytest.mark.parametrize("existing", [False, True])
def test_acl_preservation_and_child_inheritance(corpus, tmp_path, existing):
    output = tmp_path / "out"
    parent = output if existing else tmp_path
    if existing:
        output.mkdir()
    subprocess.run(
        ["setfacl", "-m", f"u:{os.getuid() + 1}:r-x,d:u:{os.getuid() + 1}:r-x", str(parent)],
        check=True,
    )
    reference = parent / "reference"
    reference.mkdir()
    (reference / "pages").mkdir()
    (reference / "annotations.jsonl").touch()
    expected = {
        relative: {name: os.getxattr(reference / relative, name)
                   for name in os.listxattr(reference / relative)}
        for relative in [".", "pages", "annotations.jsonl"]
    }
    shutil.rmtree(reference)
    if existing:
        expected["."] = {name: os.getxattr(output, name) for name in os.listxattr(output)}
    generate_layout(corpus, output, GenerationConfig(), _layout(), verbose=False)
    for relative, attrs in expected.items():
        assert {name: os.getxattr(output / relative, name)
                for name in os.listxattr(output / relative)} == attrs


@pytest.mark.parametrize("failure", [False, True])
def test_extended_attribute_copy_or_explicit_failure(corpus, tmp_path, monkeypatch, failure):
    output = tmp_path / "out"
    output.mkdir()
    os.setxattr(output, "user.export-test", b"preserved")
    inode = output.stat().st_ino
    if failure:
        def denied(*_args):
            raise PermissionError("cannot copy output metadata")
        monkeypatch.setattr(os, "setxattr", denied)
        with pytest.raises(PermissionError, match="cannot copy output metadata"):
            generate_layout(corpus, output, GenerationConfig(), _layout(), verbose=False)
        _unchanged(output, True, inode)
    else:
        generate_layout(corpus, output, GenerationConfig(), _layout(), verbose=False)
    assert os.getxattr(output, "user.export-test") == b"preserved"


def test_metadata_change_during_export_is_preserved(corpus, tmp_path, monkeypatch):
    output = tmp_path / "out"
    output.mkdir()
    inode = output.stat().st_ino
    original_write = layout_module._write_page

    def write_page(page, **kwargs):
        original_write(page, **kwargs)
        output.chmod(0o775)

    monkeypatch.setattr(layout_module, "_write_page", write_page)
    with pytest.raises(FileExistsError, match="changed during export"):
        generate_layout(corpus, output, GenerationConfig(), _layout(), verbose=False)
    _unchanged(output, True, inode)
    assert stat.S_IMODE(output.stat().st_mode) == 0o775
