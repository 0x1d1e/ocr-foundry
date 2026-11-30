"""Tests for parallel worker utilities."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import numpy as np
import pytest
from PIL import Image

from khocr_gen import parallel
from khocr_gen.config import GenerationConfig, TextDecorationConfig
from khocr_gen.parallel import (
    _init_render_worker,
    _render_sample_batch,
    ensure_worker_main_guard,
    resolve_chunk_size,
    resolve_mp_context,
    resolve_worker_count,
)

_FONTS_DIR = Path(__file__).resolve().parent.parent / "fonts"
_HAS_REAL_FONTS = (_FONTS_DIR / "khmer").is_dir() and any((_FONTS_DIR / "khmer").iterdir())


class TestResolveWorkerCount:
    def test_negative_workers_treated_as_auto(self):
        """Negative workers get clamped to 0 (auto), which may return cpu_count."""
        result = resolve_worker_count(-1, 10_000)
        # With enough samples, auto resolves to cpu_count
        assert result >= 1

    def test_explicit_one(self):
        result = resolve_worker_count(1, 10_000)
        assert result == 1

    def test_explicit_more_than_cpu(self):
        cpu_count = os.cpu_count() or 1
        result = resolve_worker_count(999, 10_000)
        assert result == cpu_count

    def test_explicit_within_cpu(self):
        cpu_count = os.cpu_count() or 1
        if cpu_count >= 2:
            result = resolve_worker_count(2, 10_000)
            assert result == 2

    def test_auto_with_small_sample_count(self):
        result = resolve_worker_count(0, 100)
        assert result == 1

    def test_auto_with_large_sample_count(self):
        cpu_count = os.cpu_count() or 1
        result = resolve_worker_count(0, 100_000)
        expected = max(1, cpu_count // 2)
        assert result == expected

    def test_zero_samples_returns_one(self):
        result = resolve_worker_count(0, 0)
        assert result == 1

    def test_auto_single_cpu(self, monkeypatch):
        monkeypatch.setattr(os, "cpu_count", lambda: 1)
        result = resolve_worker_count(0, 10_000)
        assert result == 1

    def test_explicit_two_with_single_cpu(self, monkeypatch):
        monkeypatch.setattr(os, "cpu_count", lambda: 1)
        result = resolve_worker_count(2, 10_000)
        assert result == 1


class TestResolveChunkSize:
    def test_zero_samples(self):
        result = resolve_chunk_size(0, 4)
        assert result == 64  # _DEFAULT_RENDER_CHUNK_SIZE

    def test_single_worker(self):
        result = resolve_chunk_size(10_000, 1)
        assert result == 64

    def test_multi_worker_large_count(self):
        result = resolve_chunk_size(100_000, 8)
        # target = 100000 / (8*32) = 390
        # clamp: max(16, min(256, max(64, 390))) = 256
        assert result == 256

    def test_multi_worker_small_count(self):
        result = resolve_chunk_size(1_000, 4)
        # target = 1000 / (4*32) = 7
        # clamp: max(16, min(256, max(64, 7))) = 64
        assert result == 64

    def test_minimum_16(self):
        result = resolve_chunk_size(500, 16)
        # target = 500 / (16*32) = 0
        # clamp: max(16, min(256, max(64, 0))) = 64
        assert result >= 16

    def test_maximum_256(self):
        result = resolve_chunk_size(1_000_000, 4)
        assert result <= 256


class TestResolveMpContext:
    def test_returns_context_and_name(self, monkeypatch):
        monkeypatch.delenv("KHOCR_GEN_MP_START_METHOD", raising=False)
        ctx, name = resolve_mp_context()
        assert name in ("forkserver", "spawn")
        assert ctx.get_start_method() == name

    def test_linux_default_does_not_fork_from_worker_threads(self, monkeypatch):
        monkeypatch.delenv("KHOCR_GEN_MP_START_METHOD", raising=False)
        if sys.platform != "linux":
            pytest.skip("forkserver is the Linux default")
        _ctx, name = resolve_mp_context()
        assert name == "forkserver"

    def test_env_override_valid(self, monkeypatch):
        monkeypatch.setenv("KHOCR_GEN_MP_START_METHOD", "spawn")
        _ctx, name = resolve_mp_context()
        assert name == "spawn"

    def test_env_override_fork_remains_available(self, monkeypatch):
        import multiprocessing as mp

        if "fork" not in mp.get_all_start_methods():
            pytest.skip("fork is not available")
        monkeypatch.setenv("KHOCR_GEN_MP_START_METHOD", "fork")
        ctx, name = resolve_mp_context()
        assert name == "fork"
        assert ctx.get_start_method() == "fork"

    def test_env_override_invalid_falls_back(self, monkeypatch):
        monkeypatch.setenv("KHOCR_GEN_MP_START_METHOD", "invalid_method")
        _ctx, name = resolve_mp_context()
        assert name == "spawn"

    def test_env_override_empty_uses_default(self, monkeypatch):
        monkeypatch.setenv("KHOCR_GEN_MP_START_METHOD", "")
        _ctx, name = resolve_mp_context()
        assert name in ("forkserver", "spawn")


def _script(path: Path, body: str, guarded: bool) -> None:
    if guarded:
        body = f"def main():\n{body}\nif __name__ == '__main__':\n    main()\n"
    else:
        body = body if body.endswith("\n") else body + "\n"
    path.write_text(body, encoding="utf-8")


class TestWorkerMainGuard:
    def test_fork_and_interactive_do_not_need_a_guard(self, tmp_path):
        unguarded = tmp_path / "unguarded.py"
        unguarded.write_text("generate()\n", encoding="utf-8")
        module = SimpleNamespace(__file__=str(unguarded))
        ensure_worker_main_guard("fork", module)
        ensure_worker_main_guard("forkserver", SimpleNamespace(__file__=None))

    def test_guarded_script_is_allowed(self, tmp_path):
        path = tmp_path / "guarded.py"
        _script(path, "    return\n", guarded=True)
        ensure_worker_main_guard("forkserver", SimpleNamespace(__file__=str(path)))
        ensure_worker_main_guard("spawn", SimpleNamespace(__file__=str(path)))

    @pytest.mark.parametrize(
        "source",
        [
            'if False:\n    if __name__ == "__main__":\n        generate()\ngenerate()\n',
            'def main():\n    if __name__ == "__main__":\n        generate()\nmain()\n',
            'note = """\nif __name__ == "__main__":\n    generate()\n"""\ngenerate()\n',
        ],
        ids=["dead", "nested", "quoted"],
    )
    def test_dead_nested_or_quoted_guard_is_rejected(self, tmp_path, source):
        path = tmp_path / "not_a_guard.py"
        path.write_text(source, encoding="utf-8")
        with pytest.raises(RuntimeError, match='if __name__ == "__main__"') as error:
            ensure_worker_main_guard("spawn", SimpleNamespace(__file__=str(path)))
        message = str(error.value)
        assert "BrokenProcessPool" in message
        assert "KHOCR_GEN_MP_START_METHOD=fork" in message

    def test_unguarded_script_is_rejected_before_pool_start(self, tmp_path):
        path = tmp_path / "unguarded.py"
        path.write_text("generate()\n", encoding="utf-8")
        with pytest.raises(RuntimeError, match='if __name__ == "__main__"') as error:
            ensure_worker_main_guard("forkserver", SimpleNamespace(__file__=str(path)))
        message = str(error.value)
        assert "BrokenProcessPool" in message
        assert "KHOCR_GEN_MP_START_METHOD=fork" in message

    def test_generation_refuses_unguarded_script_and_runs_guarded_one(self, tmp_path):
        from PIL import features

        font_cands = [
            Path("/usr/share/fonts/noto/NotoSans-Regular.ttf"),
            Path("/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf"),
        ]
        font = next((p for p in font_cands if p.is_file()), font_cands[0])
        if not font.is_file() or not features.check_feature("raqm"):
            pytest.skip("Noto Sans or RAQM unavailable")
        fonts = tmp_path / "fonts" / "custom"
        fonts.mkdir(parents=True)
        (fonts / font.name).symlink_to(font)
        corpus = tmp_path / "corpus.txt"
        corpus.write_text("Hello\nWorld\n", encoding="utf-8")

        def source(output: Path, mode: str) -> str:
            call = f"""
from khocr_gen.config import GenerationConfig
from khocr_gen.data_generator import DatasetGenerator
from khocr_gen.normalizer import NormalizerConfig
cfg = GenerationConfig(
    multilingual=True,
    fonts_dir={str(fonts.parent)!r},
    font_pool="custom",
    clean_prob=1,
    normalizer=NormalizerConfig(policy="nfc"),
)
DatasetGenerator(cfg).generate_dataset(
    {str(corpus)!r},
    {str(output)!r},
    copies=1,
    min_length=1,
    max_length=260,
    val_ratio=0,
    test_ratio=0,
    workers=2,
)
"""
            call = call.lstrip()
            if mode == "unguarded":
                return call
            if mode == "dead":
                return 'if False:\n    if __name__ == "__main__":\n        pass\n' + call
            indented = "\n".join(f"    {line}" if line else "" for line in call.splitlines())
            return f"def main():\n{indented}\n\nif __name__ == '__main__':\n    main()\n"

        unguarded = tmp_path / "unguarded_gen.py"
        unguarded.write_text(source(tmp_path / "unguarded-out", "unguarded"), encoding="utf-8")
        env = os.environ.copy()
        env.pop("KHOCR_GEN_MP_START_METHOD", None)
        failed = subprocess.run(
            [sys.executable, str(unguarded)],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
            env=env,
        )
        combined = failed.stdout + failed.stderr
        assert failed.returncode != 0
        assert "Refusing to start forkserver workers" in combined
        assert "concurrent.futures.process.BrokenProcessPool" not in combined
        assert not (tmp_path / "unguarded-out" / "train" / "labels.txt").exists()

        dead = tmp_path / "dead_guard_gen.py"
        dead.write_text(source(tmp_path / "dead-out", "dead"), encoding="utf-8")
        dead_run = subprocess.run(
            [sys.executable, str(dead)],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
            env=env,
        )
        dead_combined = dead_run.stdout + dead_run.stderr
        assert dead_run.returncode != 0
        assert "Refusing to start forkserver workers" in dead_combined
        assert "concurrent.futures.process.BrokenProcessPool" not in dead_combined
        assert not (tmp_path / "dead-out" / "train" / "labels.txt").exists()

        guarded = tmp_path / "guarded_gen.py"
        guarded.write_text(source(tmp_path / "guarded-out", "guarded"), encoding="utf-8")
        completed = subprocess.run(
            [sys.executable, str(guarded)],
            cwd=tmp_path,
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
            env=env,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        labels = (tmp_path / "guarded-out" / "train" / "labels.txt").read_text(encoding="utf-8")
        assert {line.split("\t", 1)[1] for line in labels.splitlines()} == {"Hello", "World"}


def test_worker_augments_existing_image_without_rendering_text(tmp_path, monkeypatch):
    source_dir = tmp_path / "source"
    source_dir.mkdir()
    pixels = np.array([[[10, 20, 30], [40, 50, 60]]], dtype=np.uint8)
    Image.fromarray(pixels).save(source_dir / "input.png")

    enabled_methods = GenerationConfig().enabled_aug_methods()
    augmented = 255 - pixels
    renderer = SimpleNamespace(
        _cfg=SimpleNamespace(enabled_aug_methods=lambda: enabled_methods),
        render_with_one_augmentation=Mock(return_value=("clean", np.zeros_like(pixels), {})),
        augment_image=Mock(return_value=[("first", augmented), ("second", pixels)]),
    )
    monkeypatch.setattr(
        parallel,
        "_WORKER_STATE",
        {
            "renderer": renderer,
            "split_name": "train",
            "output_images_dir": tmp_path,
            "font_mode": "random",
            "retry_limit": 3,
            "image_dir": source_dir,
            "output_format": "png",
        },
    )

    labels, attempted, succeeded, errors, _, _, heights = _render_sample_batch(
        [(0, "Hello", "input.png")]
    )

    renderer.render_with_one_augmentation.assert_not_called()
    renderer.augment_image.assert_called_once()
    (image, methods), kwargs = renderer.augment_image.call_args
    np.testing.assert_array_equal(image, pixels)
    assert methods is enabled_methods
    assert kwargs == {"script": "Latn"}
    assert not errors
    assert attempted == succeeded == 1
    assert labels == ["train_000000.png\tHello\n"]
    assert heights == [1]
    with Image.open(tmp_path / "train_000000.png") as output:
        np.testing.assert_array_equal(np.asarray(output), augmented)


@pytest.mark.skipif(not _HAS_REAL_FONTS, reason="real fonts not available")
class TestParallelWorkerRecordMetadata:
    def test_worker_record_includes_decorations(self, tmp_path):
        """Parallel worker sidecar records carry the `decorations` key (spec parity)."""
        cfg = GenerationConfig(
            fonts_dir=str(_FONTS_DIR), text_deco=TextDecorationConfig(underline_prob=1.0)
        )
        _init_render_worker(
            {
                **cfg.to_dict(),
                "split_name": "train",
                "output_images_dir": str(tmp_path),
                "font_mode": "random",
                "retry_limit": 3,
                "record_metadata": True,
                "output_format": "jpg",
                "jpeg_quality": 90,
            }
        )
        _labels, _attempted, success_count, _errors, meta_lines, _prov_lines, _heights = (
            _render_sample_batch([(0, "Hello", None)])
        )
        assert success_count == 1
        assert len(meta_lines) == 1
        record = json.loads(meta_lines[0])
        assert "underline" in record["decorations"]
