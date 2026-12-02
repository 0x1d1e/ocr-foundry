from __future__ import annotations

import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from ocr_foundry.web import frontend, server


@pytest.fixture
def source_web(tmp_path, monkeypatch):
    root = tmp_path / "checkout"
    monkeypatch.setattr(frontend, "__file__", str(root / "src/ocr_foundry/web/frontend.py"))
    web = root / "web"
    (web / "src").mkdir(parents=True)
    (root / "pyproject.toml").touch()
    for name in ("package.json", "package-lock.json", "vite.config.ts", "index.html"):
        (web / name).touch()
    monkeypatch.setattr(frontend.shutil, "which", lambda executable: executable)
    return web


@pytest.fixture
def cache(source_web):
    return source_web.parent / "dist" / ".ocr-foundry-build"


@pytest.fixture
def fake_npm(cache, monkeypatch):
    commands = []

    def run(command, *, cwd, check):
        assert cwd == cache / "workspace"
        assert (cwd / "vite.config.ts").is_file()
        assert check
        commands.append(command[1])
        if command[1] == "ci":
            vite = cwd / "node_modules" / "vite"
            vite.mkdir(parents=True, exist_ok=True)
            (vite / "package.json").touch()
        else:
            assert command[1:5] == ["run", "build", "--", "--outDir"]
            bundle = Path(command[-1])
            bundle.mkdir()
            (bundle / "index.html").write_text(f"bundle {len(commands)}", encoding="utf-8")

    monkeypatch.setattr(frontend.subprocess, "run", run)
    return commands


def _read_bundle():
    with frontend.prepare_frontend() as bundle:
        assert bundle is not None
        return (bundle / "index.html").read_text(encoding="utf-8")


def test_reuses_private_dependencies_and_prunes_superseded_bundles(source_web, cache, fake_npm):
    worker_font = source_web / "node_modules" / "worker-font.woff2"
    worker_font.parent.mkdir()
    worker_font.write_bytes(b"worker font")
    with frontend.prepare_frontend() as first:
        assert first is not None
        (old_generation,) = cache.glob("build-*")
        assert _read_bundle() == "bundle 2"
        assert fake_npm == ["ci", "run"]

        source = source_web / "src" / "new.ts"
        source.touch()
        public = source_web / "public" / "icon.svg"
        public.parent.mkdir()
        public.touch()
        assert _read_bundle() == "bundle 3"
        assert not old_generation.exists()
        mirror = cache / "workspace"
        assert (mirror / "src" / source.name).is_file()
        assert (mirror / "public" / public.name).is_file()

        source.unlink()
        public.unlink()
        assert _read_bundle() == "bundle 4"
        assert not (mirror / "src" / source.name).exists()
        assert not (mirror / "public" / public.name).exists()

        config = source_web / ".npmrc"
        config.write_text("fund=false\n", encoding="utf-8")
        assert _read_bundle() == "bundle 6"
        assert (mirror / config.name).read_bytes() == config.read_bytes()

        config.unlink()
        assert _read_bundle() == "bundle 8"
        assert not (mirror / config.name).exists()
        (generation,) = cache.glob("build-*")
        (generation / "bundle" / "index.html").write_text("replaced", encoding="utf-8")
        assert _read_bundle() == "bundle 9"
        assert fake_npm == ["ci", "run", "run", "run", "ci", "run", "ci", "run", "run"]
        assert len(list(cache.glob("build-*"))) == 1
        assert (first / "index.html").read_text(encoding="utf-8") == "bundle 2"
        assert worker_font.read_bytes() == b"worker font"
    assert not first.exists()


def test_concurrent_launches_share_a_finished_build(fake_npm):
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(_read_bundle)
        second = pool.submit(_read_bundle)
        assert first.result() == second.result() == "bundle 2"
    assert fake_npm == ["ci", "run"]


def test_failed_build_keeps_previous_bundle_and_retries(
    source_web, cache, fake_npm, monkeypatch, capsys
):
    assert _read_bundle() == "bundle 2"
    (previous,) = cache.glob("build-*")
    (source_web / "src" / "new.ts").touch()

    def fail(command, *, cwd, check):
        assert command[1] == "run"
        bundle = Path(command[-1])
        bundle.mkdir()
        (bundle / "index.html").touch()
        raise subprocess.CalledProcessError(1, command)

    with monkeypatch.context() as patch:
        patch.setattr(frontend.subprocess, "run", fail)
        assert _read_bundle() == "bundle 2"
        assert list(cache.glob("build-*")) == [previous]
        assert "rerun `ocr-foundry web`" in capsys.readouterr().err
    assert _read_bundle() == "bundle 3"
    assert not previous.exists()
    assert fake_npm == ["ci", "run", "run"]


def test_removed_manifest_keeps_previous_bundle_without_running_npm(source_web, fake_npm):
    assert _read_bundle() == "bundle 2"
    (source_web / "package.json").unlink()
    assert _read_bundle() == "bundle 2"
    assert fake_npm == ["ci", "run"]


def test_missing_node_keeps_api_fallback(source_web, monkeypatch, capsys):
    monkeypatch.setattr(frontend.shutil, "which", lambda executable: None)
    monkeypatch.setattr(frontend, "resolve_static_dir", lambda **kwargs: None)
    with frontend.prepare_frontend() as bundle:
        assert bundle is None
    error = capsys.readouterr().err
    assert "Node.js and npm must be available on PATH" in error
    assert "serving the API status page" in error


def test_missing_node_keeps_legacy_dist_fallback(source_web, monkeypatch):
    monkeypatch.setattr(frontend.shutil, "which", lambda executable: None)
    monkeypatch.setattr(server, "__file__", frontend.__file__)
    dist = source_web / "dist"
    dist.mkdir()
    (dist / "index.html").touch()
    with frontend.prepare_frontend() as bundle:
        assert bundle == dist


def test_wheel_ignores_source_web_in_working_directory(source_web, tmp_path, monkeypatch):
    monkeypatch.chdir(source_web.parent)
    module = tmp_path / "venv/lib/site-packages/ocr_foundry/web/frontend.py"
    static = module.parent / "static"
    static.mkdir(parents=True)
    (static / "index.html").touch()
    monkeypatch.setattr(frontend, "__file__", str(module))

    def unexpected_lookup(executable):
        pytest.fail(f"Unexpected lookup of {executable}")

    monkeypatch.setattr(frontend.shutil, "which", unexpected_lookup)
    with frontend.prepare_frontend() as bundle:
        assert bundle is None
