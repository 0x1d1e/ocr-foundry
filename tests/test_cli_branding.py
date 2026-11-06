"""Observe both installed command aliases and the stable distribution boundary."""

import subprocess
import sys
from importlib.metadata import PackageNotFoundError, distribution
from pathlib import Path

import pytest

from khocr_gen import __version__
from khocr_gen.cli import main


@pytest.fixture(params=["ocr-foundry", "khocr-gen"])
def executable(request):
    # Use the console scripts from this interpreter's environment, not PATH.
    suffix = ".exe" if sys.platform == "win32" else ""
    path = Path(sys.executable).parent / f"{request.param}{suffix}"
    assert path.is_file(), f"Installed console script missing: {path}"
    return path


def test_installed_help_and_error_keep_invoked_name(executable, tmp_path):
    help_result = subprocess.run([str(executable), "--help"], capture_output=True, text=True)
    assert help_result.returncode == 0
    assert help_result.stdout.startswith(f"usage: {executable.stem} ")
    assert "OCR Foundry - synthetic OCR" in help_result.stdout

    leaf_help = subprocess.run(
        [str(executable), "generate", "--help"], cwd=tmp_path, capture_output=True, text=True
    )
    assert leaf_help.returncode == 0
    assert leaf_help.stdout.startswith(f"usage: {executable.stem} generate ")
    assert "--config" in leaf_help.stdout

    invalid = subprocess.run([str(executable), "unknown-command"], capture_output=True, text=True)
    assert invalid.returncode == 2
    assert invalid.stdout == ""
    assert f"{executable.stem}: error:" in invalid.stderr


def test_installed_version_retains_distribution_identity(executable):
    try:
        installed = distribution("ocr-foundry")
    except PackageNotFoundError:
        installed = distribution("khocr-gen")
    assert installed.version == "0.2.0"
    assert installed.version == __version__
    assert installed.metadata["Name"] == "ocr-foundry"
    assert installed.metadata["Summary"].startswith("OCR Foundry - ")
    result = subprocess.run([str(executable), "--version"], capture_output=True, text=True)
    assert result.returncode == 0
    expected = (
        f"khocr-gen {installed.version}"
        if executable.stem == "khocr-gen"
        else f"OCR Foundry {installed.version} (ocr-foundry {installed.version})"
    )
    assert result.stdout.strip() == expected


def test_installed_generation_count_and_missing_input(executable, tmp_path):
    corpus = tmp_path / "corpus.txt"
    corpus.write_text("Hello world\nAnother line\n", encoding="utf-8")
    config = tmp_path / "recipe.yml"
    config.write_text("min_length: 1\ncopies: 7\n", encoding="utf-8")
    args = [
        str(executable),
        "generate",
        "--count-only",
        "--config",
        str(config),
        "--corpus",
        str(corpus),
        "--copies",
        "2",
        "--workers",
        "1",
    ]
    result = subprocess.run(args, cwd=tmp_path, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "Lines to generate     :            2" in result.stdout
    assert "Augmented copies      : 2" in result.stdout

    corpus.unlink()
    missing = subprocess.run(args, cwd=tmp_path, capture_output=True, text=True)
    assert missing.returncode == 2
    assert "Corpus file not found:" in missing.stdout


@pytest.mark.parametrize("invocation", ["khocr-gen.exe", "ocr-foundry.exe", "cli.py"])
def test_windows_and_module_usage(invocation, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", [invocation])
    with pytest.raises(SystemExit) as result:
        main(["--help"])
    assert result.value.code == 0
    command = "khocr-gen" if invocation == "khocr-gen.exe" else "ocr-foundry"
    assert capsys.readouterr().out.startswith(f"usage: {command} ")
