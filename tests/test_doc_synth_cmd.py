from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from ocr_foundry import doc_synth_cmd
from ocr_foundry.cli import main
from ocr_foundry.web import doc_synth_bridge


@pytest.fixture
def doc_synth_runtime(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    web = tmp_path / "web"
    script = web / "src" / "cli" / "generate.ts"
    script.parent.mkdir(parents=True)
    script.touch()
    (web / "doc_synth_worker.ts").touch()
    local_bin = web / "node_modules" / ".bin"
    local_bin.mkdir(parents=True)
    (local_bin / "tsx").touch()
    monkeypatch.setattr(doc_synth_cmd.shutil, "which", lambda _: "/path/to/node")
    monkeypatch.setattr(doc_synth_bridge, "find_chromium_executable", lambda: Path("chromium"))
    return web


def _run_cli(*options: str) -> int:
    with pytest.raises(SystemExit) as exc:
        main(["doc-synth", *options])
    code = exc.value.code
    assert isinstance(code, int)
    return code


@pytest.mark.parametrize("custom_workspace", [False, True])
def test_doc_synth_dispatch_and_publish(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doc_synth_runtime: Path, custom_workspace: bool
):
    web = doc_synth_runtime
    workspace = tmp_path / ("custom workspace" if custom_workspace else "output")
    options: list[str] = []
    if custom_workspace:
        web = web.rename(tmp_path / "custom worker")
        options = ["--workspace", workspace.name, "--doc-synth-dir", web.name]
    destination = workspace / "doc_synth"
    metadata = {"count": 2, "seed": -42, "pages": [{"id": "doc_0001"}, {"id": "doc_0002"}]}

    def generate(command, *, cwd, env, check):
        assert command[:-1] == [
            str(web / "node_modules" / ".bin" / "tsx"),
            str(web / "src" / "cli" / "generate.ts"),
            "--count",
            "2",
            "--seed",
            "-42",
            "--out",
        ]
        assert cwd == web
        assert env["PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH"] == str(tmp_path / "chromium")
        assert check is True
        staged = Path(command[-1])
        assert staged.parent.parent == workspace
        assert not destination.exists()
        staged.mkdir()
        (staged / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")

    monkeypatch.setattr(doc_synth_cmd.subprocess, "run", generate)
    assert _run_cli("--count", "2", "--seed", "-42", *options) == 0
    assert list(workspace.iterdir()) == [destination]
    assert json.loads((destination / "metadata.json").read_text(encoding="utf-8")) == metadata


@pytest.mark.parametrize("worker_fails", [False, True])
def test_doc_synth_discards_partial_output(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    doc_synth_runtime: Path,
    capsys,
    worker_fails: bool,
):
    def generate(command, **_kwargs):
        staged = Path(command[-1])
        staged.mkdir()
        (staged / "metadata.json").write_text('{"count": 2, "pages": []}', encoding="utf-8")
        if worker_fails:
            raise subprocess.CalledProcessError(3, command)

    monkeypatch.setattr(doc_synth_cmd.subprocess, "run", generate)
    assert _run_cli("--count", "2") == 1
    assert list((tmp_path / "output").iterdir()) == []
    expected = "exited with status 3" if worker_fails else "incomplete metadata.json"
    assert expected in capsys.readouterr().err


@pytest.mark.parametrize("missing", ["Node.js", "Chromium"])
def test_doc_synth_reports_missing_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, doc_synth_runtime: Path, capsys, missing: str
):
    if missing == "Node.js":
        monkeypatch.setattr(doc_synth_cmd.shutil, "which", lambda _: None)
    else:
        monkeypatch.setattr(doc_synth_bridge, "find_chromium_executable", lambda: None)
    generate = Mock()
    monkeypatch.setattr(doc_synth_cmd.subprocess, "run", generate)

    assert _run_cli() == 1
    assert missing in capsys.readouterr().err
    assert not (tmp_path / "output").exists()
    generate.assert_not_called()


def test_doc_synth_preserves_existing_dataset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys
):
    monkeypatch.chdir(tmp_path)
    destination = tmp_path / "output" / "doc_synth"
    destination.mkdir(parents=True)
    metadata = destination / "metadata.json"
    metadata.write_text("{}", encoding="utf-8")
    generate = Mock()
    monkeypatch.setattr(doc_synth_cmd.subprocess, "run", generate)

    assert _run_cli() == 1
    assert "Use a different --workspace" in capsys.readouterr().err
    assert metadata.read_text(encoding="utf-8") == "{}"
    generate.assert_not_called()
