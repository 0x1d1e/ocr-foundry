"""Installed entry point metadata and offline CLI acceptance."""

import json
from importlib.metadata import PackageNotFoundError, distribution

import pytest

from khocr_gen.cli import main


def test_both_executables_keep_legacy_import_target():
    try:
        dist = distribution("ocr-foundry")
    except PackageNotFoundError:
        dist = distribution("khocr-gen")
    points = {
        p.name: p.value
        for p in dist.entry_points
        if p.group == "console_scripts"
    }
    assert points["khocr-gen"] == points["ocr-foundry"] == "khocr_gen.cli:main"


def test_evaluate_cli_raw_and_nfc(tmp_path, capsys):
    reference = tmp_path / "reference.jsonl"
    prediction = tmp_path / "prediction.jsonl"
    reference.write_text(
        json.dumps({"id": "line-1", "text": "Café", "metadata": {"language": "fr"}}) + "\n"
    )
    prediction.write_text(json.dumps({"id": "line-1", "text": "Café"}) + "\n")
    with pytest.raises(SystemExit) as exit_info:
        main(
            [
                "evaluate",
                "--reference",
                str(reference),
                "--predictions",
                str(prediction),
                "--normalization",
                "NFC",
            ]
        )
    assert exit_info.value.code == 0
    result = json.loads(capsys.readouterr().out)
    assert result["raw"]["overall"]["cer"] > 0
    assert result["normalized"]["overall"]["cer"] == 0


def test_evaluate_cli_errors_have_no_partial_json(tmp_path, capsys):
    reference = tmp_path / "bad.jsonl"
    reference.write_text('{"id": "duplicate", "text": "ខ្មែរ"}\n' * 2)
    with pytest.raises(SystemExit) as exit_info:
        main(["evaluate", "--reference", str(reference), "--predictions", str(reference)])
    assert exit_info.value.code == 2
    output = capsys.readouterr()
    assert output.out == "" and "error:" in output.err
