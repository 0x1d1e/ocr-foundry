"""Prepare local Vite assets for the Studio CLI."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from filelock import FileLock, Timeout

from .server import resolve_static_dir

if TYPE_CHECKING:
    from collections.abc import Iterator

_REQUIRED_INPUTS = ("index.html", "package.json", "package-lock.json", "vite.config.ts")
_MANIFEST = ("package.json", "package-lock.json", ".npmrc")
_INPUT_PATTERNS = (
    "index.html",
    *_MANIFEST,
    "vite.config.*",
    "tsconfig*.json",
    ".env*",
    "src/**/*",
    "public/**/*",
)
_BUILD_ERRORS = (OSError, RuntimeError, subprocess.CalledProcessError)


def _file_snapshot(root: Path, files: list[Path]) -> str:
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        with path.open("rb") as stream:
            digest.update(hashlib.file_digest(stream, "sha256").digest())
    return digest.hexdigest()


def _input_files(web: Path) -> set[Path]:
    return {
        path.relative_to(web)
        for pattern in _INPUT_PATTERNS
        for path in web.glob(pattern)
        if path.is_file()
    }


def _inputs(web: Path, files: set[Path]) -> str:
    # Rebuild bundles produced before Studio had a private npm workspace.
    return "isolated-v1:" + _file_snapshot(web, [web / path for path in files])


def _mirror_inputs(web: Path, build_root: Path, files: set[Path]) -> None:
    for name in ("src", "public"):
        directory = build_root / name
        if directory.exists():
            shutil.rmtree(directory)
    for path in _input_files(build_root) - files:
        (build_root / path).unlink()
    for path in files:
        target = build_root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(web / path, target)


def _bundle_snapshot(bundle: Path) -> str:
    return _file_snapshot(bundle, [path for path in bundle.rglob("*") if path.is_file()])


def _cached_bundle(cache: Path) -> tuple[Path | None, str | None]:
    try:
        state = json.loads((cache / "current.json").read_text(encoding="utf-8"))
        name = state["generation"]
        if not isinstance(name, str) or not name.startswith("build-") or Path(name).name != name:
            return None, None
        bundle = cache / name / "bundle"
        if (bundle / "index.html").is_file() and _bundle_snapshot(bundle) == state["output"]:
            return bundle, state["inputs"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None, None


def _build(web: Path, cache: Path, files: set[Path], inputs: str) -> Path:
    missing = [name for name in _REQUIRED_INPUTS if Path(name) not in files]
    if missing:
        raise RuntimeError(f"Missing frontend inputs: {', '.join(missing)}")

    npm = shutil.which("npm")
    if npm is None or shutil.which("node") is None:
        raise RuntimeError("Node.js and npm must be available on PATH")

    build_root = cache / "workspace"
    build_root.mkdir(mode=0o700, exist_ok=True)
    _mirror_inputs(web, build_root, files)
    if _inputs(build_root, _input_files(build_root)) != inputs:
        raise RuntimeError("frontend inputs changed while copying")

    modules = build_root / "node_modules"
    install_stamp = modules / ".ocr-foundry-install"
    install_key = _file_snapshot(
        build_root, [build_root / name for name in _MANIFEST if Path(name) in files]
    )
    if (
        not (modules / "vite" / "package.json").is_file()
        or not install_stamp.is_file()
        or install_stamp.read_text(encoding="utf-8") != install_key
    ):
        install_stamp.unlink(missing_ok=True)
        print("Installing Studio dependencies with npm ci...", file=sys.stderr, flush=True)
        subprocess.run([npm, "ci", "--include=dev"], cwd=build_root, check=True)
        install_stamp.write_text(install_key, encoding="utf-8")

    generation = Path(tempfile.mkdtemp(prefix="build-", dir=cache))
    bundle = generation / "bundle"
    published = False
    try:
        print("Building Studio frontend with npm run build...", file=sys.stderr, flush=True)
        subprocess.run(
            [npm, "run", "build", "--", "--outDir", str(bundle)], cwd=build_root, check=True
        )
        if not (bundle / "index.html").is_file():
            raise RuntimeError("npm build did not produce index.html")
        if _inputs(web, _input_files(web)) != inputs:
            raise RuntimeError("frontend inputs changed during the build")
        state = {
            "generation": generation.name,
            "inputs": inputs,
            "output": _bundle_snapshot(bundle),
        }
        pending = generation / "current.json"
        pending.write_text(json.dumps(state), encoding="utf-8")
        os.replace(pending, cache / "current.json")
        published = True
        return bundle
    finally:
        if not published:
            shutil.rmtree(generation, ignore_errors=True)


@contextmanager
def prepare_frontend() -> Iterator[Path | None]:
    """Provide a private bundle for the server lifetime when running from source."""
    module = Path(__file__).resolve()
    root = module.parents[3]
    web = root / "web"
    if (
        module.parents[2].name != "src"
        or not (root / "pyproject.toml").is_file()
        or not web.is_dir()
    ):
        yield None
        return

    cache = root / "dist" / ".ocr-foundry-build"
    with tempfile.TemporaryDirectory(prefix="ocr-foundry-studio-") as server_dir:
        bundle = None
        error = None
        try:
            cache.mkdir(parents=True, exist_ok=True)
            with FileLock(str(cache / "build.lock"), timeout=180):
                cached, previous_inputs = _cached_bundle(cache)
                try:
                    files = _input_files(web)
                    inputs = _inputs(web, files)
                    if cached is None or previous_inputs != inputs:
                        cached = _build(web, cache, files, inputs)
                except _BUILD_ERRORS as exc:
                    error = exc
                if cached is not None:
                    bundle = shutil.copytree(cached, Path(server_dir) / "bundle")
                    for generation in cache.glob("build-*"):
                        if generation != cached.parent and generation.is_dir():
                            shutil.rmtree(generation, ignore_errors=True)
        except (OSError, Timeout) as exc:
            error = exc
        if error is not None:
            bundle = bundle or resolve_static_dir(repo_root=root)
            fallback = (
                f"serving existing bundle at {bundle}" if bundle else "serving the API status page"
            )
            print(
                f"Studio frontend build failed ({error}). Check Node.js/npm and the build output, "
                f"then rerun `ocr-foundry web`. For now, {fallback}.",
                file=sys.stderr,
            )
        yield bundle
