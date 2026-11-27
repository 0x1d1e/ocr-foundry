"""Frozen benchmark suites: freeze/verify/compare around the offline scorer.

All data here is synthetic fixture bytes; nothing is an OCR benchmark result.
"""

from __future__ import annotations

import json
import shutil
import unicodedata
from typing import TYPE_CHECKING

import pytest

from ocr_foundry import benchmark
from ocr_foundry.benchmark import (
    check_near_duplicate_leakage,
    compare,
    format_comparison_markdown,
    freeze,
    load_suite,
    verify,
)
from ocr_foundry.cli import main
from ocr_foundry.evaluation import evaluate_files

if TYPE_CHECKING:
    from pathlib import Path

NFD_E = unicodedata.normalize("NFD", "é")  # two codepoints
NFC_E = "é"


def _write_jsonl(path: Path, rows: list[dict]) -> None:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")


def _ref(sample_id, text, doc, crop, *, lang="km", script="Khmr", domain="forms", resolution="unknown"):
    meta = {
        "language": lang,
        "script": script,
        "domain": domain,
        "document_id": doc,
        "crop": {"path": crop, "bounds": [0, 0, 10, 4]},
    }
    if resolution != "unknown":
        meta["resolution"] = resolution
    return {
        "id": sample_id,
        "text": text,
        "metadata": meta,
    }


def _pred(sample_id, text, status="ok", **extra):
    row = {"id": sample_id, "text": text, "status": status, **extra}
    if status == "failed":
        row.setdefault("reason", "decoder crashed")
    return row


def _spec(**overrides):
    spec = {
        "schema_version": 1,
        "release_id": "fixture-1",
        "data_kind": "fixture",
        "references": "refs.jsonl",
        "documents": [
            {
                "id": "d1",
                "source_group": "g1",
                "split": "dev",
                "source": "src/d1.bin",
                "provenance": "synthetic",
                "rights": "none",
            },
            {
                "id": "d2",
                "source_group": "g2",
                "split": "test",
                "source": "src/d2.bin",
                "provenance": "synthetic",
                "rights": "none",
            },
            {
                "id": "d3",
                "source_group": "g3",
                "split": "test",
                "source": "src/d3.bin",
                "provenance": "synthetic",
                "rights": "none",
            },
        ],
        "runs": [
            {
                "name": "base",
                "role": "baseline",
                "predictions": "preds/base.jsonl",
                "metadata": {"model": "m0", "seed": 1},
            },
            {
                "name": "recipe-a",
                "role": "recipe",
                "predictions": "preds/recipe-a.jsonl",
                "metadata": {"model": "m1", "recipe": "synthetic-v2"},
            },
            {
                "name": "no-aug",
                "role": "ablation",
                "predictions": "preds/no-aug.jsonl",
                "metadata": {},
            },
        ],
    }
    spec.update(overrides)
    return spec


@pytest.fixture
def suite(tmp_path):
    """A complete suite: dev doc d1, test docs d2 (Khmer) and d3 (English/Latin)."""
    root = tmp_path / "suite"
    (root / "src").mkdir(parents=True)
    (root / "crops").mkdir()
    (root / "preds").mkdir()
    for name in ("d1", "d2", "d3"):
        (root / "src" / f"{name}.bin").write_bytes(f"source {name}".encode())
    for name in ("c1", "c2", "c3", "c4"):
        (root / "crops" / f"{name}.png").write_bytes(f"crop {name}".encode())
    _write_jsonl(
        root / "refs.jsonl",
        [
            _ref("d1/1", "សួស្តី", "d1", "crops/c1.png"),
            _ref("d2/1", "ខ្មែរ", "d2", "crops/c2.png"),
            _ref("d3/1", "Caf" + NFC_E, "d3", "crops/c3.png", lang="en", script="Latn"),
            _ref("d3/2", "", "d3", "crops/c4.png", lang="en", script="Latn", domain="letters"),
        ],
    )
    _write_jsonl(
        root / "preds" / "base.jsonl",
        [
            _pred("d1/1", "សួស្តី"),
            _pred("d2/1", "ខ្មែរ"),
            _pred("d3/1", "Caf" + NFD_E),  # raw differs, NFC equal
            _pred("d3/2", ""),  # successful empty output on an empty reference
        ],
    )
    _write_jsonl(
        root / "preds" / "recipe-a.jsonl",
        [
            _pred("d1/1", "សួស្តី"),
            _pred("d2/1", "", "failed"),  # failed attempt still counts in the denominator
            _pred("d3/1", "Cafe"),
            _pred("d3/2", "x"),
        ],
    )
    _write_jsonl(
        root / "preds" / "no-aug.jsonl",
        [_pred("d1/1", ""), _pred("d2/1", "ខ្មែរ"), _pred("d3/1", "Café"), _pred("d3/2", "")],
    )
    (root / "manifest.json").write_text(json.dumps(_spec()), "utf-8")
    return root


def _frozen(root):
    freeze(root / "manifest.json")
    return root / "benchmark.lock.json"


def _mutate_manifest(root, fn):
    spec = _spec()
    fn(spec)
    (root / "manifest.json").write_text(json.dumps(spec), "utf-8")


def _ids(runs, name):
    return next(r for r in runs if r["name"] == name)


# ----------------------------------------------------------------------- freeze


def test_freeze_is_deterministic_and_relocatable(suite, tmp_path):
    lock = _frozen(suite)
    first = lock.read_bytes()
    moved = tmp_path / "elsewhere" / "copy"
    shutil.copytree(suite, moved)
    (moved / "benchmark.lock.json").unlink()
    freeze(moved / "manifest.json")
    assert (moved / "benchmark.lock.json").read_bytes() == first
    assert str(tmp_path).encode() not in first
    # A lock copied with its files verifies at the new location too.
    shutil.copytree(suite, tmp_path / "third")
    assert verify(tmp_path / "third" / "benchmark.lock.json")["status"] == "ok"


def test_freeze_refuses_overwrite_and_leaves_lock_intact(suite):
    lock = _frozen(suite)
    before = lock.read_bytes()
    with pytest.raises(ValueError, match="overwrite"):
        freeze(suite / "manifest.json")
    assert lock.read_bytes() == before


def test_failed_freeze_writes_no_lock(suite):
    (suite / "crops" / "c1.png").unlink()
    with pytest.raises(ValueError, match="missing"):
        freeze(suite / "manifest.json")
    assert not (suite / "benchmark.lock.json").exists()


def test_adding_a_run_keeps_dataset_fingerprint_only(suite):
    first = json.loads(_frozen(suite).read_text())
    _write_jsonl(suite / "preds" / "extra.jsonl", [_pred(i, "") for i in _all_ids()])
    spec = _spec()
    spec["runs"].append(
        {"name": "extra", "role": "ablation", "predictions": "preds/extra.jsonl", "metadata": {}}
    )
    (suite / "manifest.json").write_text(json.dumps(spec), "utf-8")
    (suite / "benchmark.lock.json").unlink()
    second = json.loads(_frozen(suite).read_text())
    assert first["dataset_fingerprint"] == second["dataset_fingerprint"]
    assert first["suite_fingerprint"] != second["suite_fingerprint"]


def _all_ids():
    return ["d1/1", "d2/1", "d3/1", "d3/2"]


def test_hashes_are_sha256_of_bytes(suite):
    import hashlib

    lock = json.loads(_frozen(suite).read_text())
    assert (
        lock["reference"]["sha256"]
        == hashlib.sha256((suite / "refs.jsonl").read_bytes()).hexdigest()
    )
    assert lock["documents"][0]["source"]["sha256"] == hashlib.sha256(b"source d1").hexdigest()
    assert lock["crops"][0]["sha256"] == hashlib.sha256(b"crop c1").hexdigest()
    assert lock["crops"][0]["bounds"] == [0, 0, 10, 4]


# ----------------------------------------------------------------------- verify


@pytest.mark.parametrize(
    "relative",
    ["refs.jsonl", "src/d2.bin", "crops/c3.png", "preds/recipe-a.jsonl"],
)
def test_verify_detects_tampered_and_missing_artifacts(suite, relative):
    _frozen(suite)
    target = suite / relative
    assert verify(suite / "benchmark.lock.json")["status"] == "ok"
    original = target.read_bytes()
    target.write_bytes(original + b" ")
    with pytest.raises(ValueError):
        verify(suite / "benchmark.lock.json")
    target.unlink()
    with pytest.raises(ValueError, match="missing"):
        verify(suite / "benchmark.lock.json")


def test_verify_detects_edited_lock(suite):
    lock = _frozen(suite)
    data = json.loads(lock.read_text())
    data["runs"][0]["metadata"]["model"] = "swapped"
    lock.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="does not match"):
        verify(lock)
    data["extra"] = 1
    lock.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        verify(lock)


def test_verify_expected_fingerprints(suite):
    lock = _frozen(suite)
    data = json.loads(lock.read_text())
    ok = verify(
        lock,
        expect_dataset_fingerprint=data["dataset_fingerprint"],
        expect_suite_fingerprint=data["suite_fingerprint"],
    )
    assert ok["suite_fingerprint"] == data["suite_fingerprint"]
    with pytest.raises(ValueError, match="fingerprint"):
        verify(lock, expect_dataset_fingerprint="0" * 64)


@pytest.mark.parametrize(
    "bad_path", ["../outside.bin", "/etc/passwd", "src/../d1.bin", "C:/x.bin", "src\\d1.bin"]
)
def test_paths_must_stay_inside_root(suite, bad_path):
    _mutate_manifest(suite, lambda s: s["documents"][0].update(source=bad_path))
    with pytest.raises(ValueError, match="relative path"):
        freeze(suite / "manifest.json")


def test_symlink_escape_is_rejected(suite, tmp_path):
    outside = tmp_path / "outside.bin"
    outside.write_bytes(b"x")
    (suite / "src" / "d1.bin").unlink()
    (suite / "src" / "d1.bin").symlink_to(outside)
    with pytest.raises(ValueError, match="escapes"):
        freeze(suite / "manifest.json")


def test_split_leakage_by_identical_crop_bytes(suite):
    (suite / "crops" / "c2.png").write_bytes((suite / "crops" / "c1.png").read_bytes())
    with pytest.raises(ValueError, match="split leakage: identical crop"):
        freeze(suite / "manifest.json")


def test_split_leakage_by_identical_source_bytes(suite):
    (suite / "src" / "d2.bin").write_bytes((suite / "src" / "d1.bin").read_bytes())
    with pytest.raises(ValueError, match="split leakage: identical source"):
        freeze(suite / "manifest.json")


def test_identical_bytes_within_one_split_are_allowed(suite):
    (suite / "crops" / "c3.png").write_bytes((suite / "crops" / "c2.png").read_bytes())
    assert freeze(suite / "manifest.json")["references"] == 4


def test_source_group_cannot_span_splits(suite):
    _mutate_manifest(suite, lambda s: s["documents"][1].update(source_group="g1"))
    with pytest.raises(ValueError, match="source_group 'g1'"):
        freeze(suite / "manifest.json")


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda s: s["documents"].append(dict(s["documents"][0])), "duplicate document id"),
        (lambda s: s["runs"].append(dict(s["runs"][0])), "duplicate run name"),
        (lambda s: s["documents"][0].update(split="validation"), "split must be one of"),
        (lambda s: s["runs"][0].update(role="champion"), "role must be one of"),
        (lambda s: s.update(data_kind="production"), "data_kind must be one of"),
        (lambda s: s.update(release_id=""), "release_id"),
        (lambda s: s.update(schema_version=2), "schema_version"),
        (lambda s: s["documents"][0].pop("rights"), "missing fields"),
        (lambda s: s["documents"][0].update(rights=" "), "rights"),
        (lambda s: s["runs"][0]["metadata"].update(weights="x"), "unknown fields"),
        (lambda s: s["documents"].pop(), "unknown documents"),
        (
            lambda s: s["documents"].append(
                {**s["documents"][0], "id": "d9", "source_group": "g9", "source": "src/d1.bin"}
            ),
            "shared",
        ),
    ],
)
def test_manifest_schema_errors(suite, mutate, message):
    _mutate_manifest(suite, mutate)
    with pytest.raises(ValueError, match=message):
        freeze(suite / "manifest.json")
    assert not (suite / "benchmark.lock.json").exists()


def test_unreferenced_document_rejected(suite):
    _mutate_manifest(
        suite,
        lambda s: s["documents"].append(
            {**s["documents"][0], "id": "d9", "source_group": "g9", "source": "src/d3.bin"}
        ),
    )
    with pytest.raises(ValueError):
        freeze(suite / "manifest.json")


@pytest.mark.parametrize(
    ("row_edit", "message"),
    [
        (lambda m: m.pop("document_id"), "document_id"),
        (lambda m: m.pop("script"), "script"),
        (lambda m: m.pop("domain"), "domain"),
        (lambda m: m.pop("language"), "language"),
        (lambda m: m.pop("crop"), "crop"),
        (lambda m: m["crop"].update(bounds=[5, 5, 5, 9]), "bounds"),
        (lambda m: m["crop"].update(bounds=[0, 0, 1]), "bounds"),
        (lambda m: m["crop"].update(bounds=[0, 0, 1.5, 2]), "bounds"),
        (lambda m: m["crop"].update(path="../c1.png"), "relative path"),
        (lambda m: m["crop"].update(path="crops/c2.png"), "more than one reference"),
    ],
)
def test_reference_metadata_requirements(suite, row_edit, message):
    rows = [json.loads(line) for line in (suite / "refs.jsonl").read_text("utf-8").splitlines()]
    row_edit(rows[0]["metadata"])
    _write_jsonl(suite / "refs.jsonl", rows)
    with pytest.raises(ValueError, match=message):
        freeze(suite / "manifest.json")


def test_duplicate_reference_id_rejected(suite):
    rows = [json.loads(line) for line in (suite / "refs.jsonl").read_text("utf-8").splitlines()]
    rows.append(rows[0])
    _write_jsonl(suite / "refs.jsonl", rows)
    with pytest.raises(ValueError, match="duplicate id"):
        freeze(suite / "manifest.json")


def _rewrite_run(suite, rows):
    _write_jsonl(suite / "preds" / "base.jsonl", rows)


@pytest.mark.parametrize(
    ("rows", "message"),
    [
        ([_pred(i, "") for i in ("d1/1", "d2/1", "d3/1")], "missing prediction IDs"),
        ([_pred(i, "") for i in (*_all_ids(), "zzz")], "extra prediction IDs"),
        ([_pred(i, "") for i in (*_all_ids(), "d1/1")], "duplicate id"),
        ([_pred(i, "") for i in _all_ids()[:3]] + [_pred("d3/2", "x", "failed")], "empty text"),
        (
            [_pred(i, "") for i in _all_ids()[:3]] + [_pred("d3/2", "", "failed", reason=" ")],
            "reason",
        ),
        (
            [_pred(i, "") for i in _all_ids()[:3]]
            + [{"id": "d3/2", "text": "", "status": "failed"}],
            "reason",
        ),
        ([_pred(i, "") for i in _all_ids()[:3]] + [{"id": "d3/2", "text": ""}], "status"),
        ([_pred(i, "") for i in _all_ids()[:3]] + [_pred("d3/2", "", "skipped")], "status"),
        (
            [_pred(i, "") for i in _all_ids()[:3]] + [_pred("d3/2", "", reason="why")],
            "reason is only",
        ),
        ([_pred(i, "") for i in _all_ids()[:3]] + [{"id": "d3/2", "status": "ok"}], "text"),
        ([], "empty corpus"),
    ],
)
def test_prediction_contract(suite, rows, message):
    _rewrite_run(suite, rows)
    with pytest.raises(ValueError, match=message):
        freeze(suite / "manifest.json")
    assert not (suite / "benchmark.lock.json").exists()


def test_invalid_json_and_nan_rejected(suite):
    (suite / "preds" / "base.jsonl").write_text('{"id":"d1/1","text":NaN,"status":"ok"}\n')
    with pytest.raises(ValueError, match="invalid JSON"):
        freeze(suite / "manifest.json")


# ---------------------------------------------------------------------- compare


def test_compare_scores_match_existing_scorer(suite):
    lock = _frozen(suite)
    report = compare(
        lock, splits=["dev", "test"], normalization="NFC", word_tokenization="whitespace"
    )
    # Existing scorer on the same frozen bytes, with prediction text only.
    for name in ("base", "recipe-a", "no-aug"):
        plain = suite / f"plain-{name}.jsonl"
        _write_jsonl(
            plain,
            [
                {"id": r["id"], "text": r["text"]}
                for r in map(
                    json.loads, (suite / "preds" / f"{name}.jsonl").read_text("utf-8").splitlines()
                )
            ],
        )
        expected = evaluate_files(
            suite / "refs.jsonl", plain, normalization="NFC", word_tokenization="whitespace"
        )
        run = _ids(report["runs"], name)
        for variant in ("raw", "normalized"):
            assert run[variant]["overall"]["metrics"] == expected[variant]["overall"]
            by_language = {k: v["metrics"] for k, v in run[variant]["by_language"].items()}
            assert by_language == expected[variant]["by_language"]
    assert report["runtime"]["unicode_version"] == unicodedata.unidata_version


def test_compare_known_values_nfc_failed_and_empty(suite):
    report = compare(_frozen(suite), splits=["dev", "test"], normalization="NFC")
    base = _ids(report["runs"], "base")
    assert base["raw"]["overall"]["metrics"]["character_edits"] == 2  # NFD e + accent vs NFC
    assert base["normalized"]["overall"]["metrics"]["cer"] == 0.0
    assert base["raw"]["overall"]["counts"] == {
        "attempted": 4, "succeeded": 4, "failed": 0, "empty_output": 1,
    }  # fmt: skip
    recipe = _ids(report["runs"], "recipe-a")
    assert recipe["raw"]["overall"]["counts"] == {
        "attempted": 4, "succeeded": 3, "failed": 1, "empty_output": 0,
    }  # fmt: skip
    km = recipe["raw"]["by_language"]["km"]
    assert km["counts"]["failed"] == 1 and km["counts"]["attempted"] == 2
    # Failed Khmer line is a full deletion over the fixed denominator, not dropped.
    assert km["metrics"]["reference_characters"] == len("សួស្តី") + len("ខ្មែរ")
    assert km["metrics"]["character_edits"] == len("ខ្មែរ")
    assert _ids(report["runs"], "no-aug")["raw"]["overall"]["counts"]["empty_output"] == 2


def test_compare_fixed_denominators_across_runs_and_strata(suite):
    report = compare(_frozen(suite), splits=["test"])
    assert report["selection"]["references"] == 3
    denominators = {
        run["name"]: (
            run["raw"]["overall"]["metrics"]["reference_characters"],
            {k: v["metrics"]["reference_characters"] for k, v in run["raw"]["by_script"].items()},
            {k: v["metrics"]["reference_characters"] for k, v in run["raw"]["by_domain"].items()},
        )
        for run in report["runs"]
    }
    assert len({repr(v) for v in denominators.values()}) == 1
    assert set(report["runs"][0]["raw"]["by_script"]) == {"Khmr", "Latn"}
    assert set(report["runs"][0]["raw"]["by_domain"]) == {"forms", "letters"}


def test_compare_deltas_and_undefined_to_null(suite):
    report = compare(_frozen(suite), splits=["test"], baseline="base")
    assert report["baseline"] == "base" and "base" not in report["deltas"]
    delta = report["deltas"]["recipe-a"]
    assert delta["baseline"] == "base"
    overall = delta["raw"]["overall"]
    recipe = _ids(report["runs"], "recipe-a")["raw"]["overall"]["metrics"]
    base = _ids(report["runs"], "base")["raw"]["overall"]["metrics"]
    assert overall["cer"] == recipe["cer"] - base["cer"]
    assert overall["failed"] == 1
    # domain "letters" has a single empty reference: CER undefined for every run.
    assert delta["raw"]["by_domain"]["letters"]["cer"] is None
    assert json.loads(json.dumps(report, allow_nan=False)) == report


def test_compare_baseline_selection(suite):
    lock = _frozen(suite)
    assert compare(lock, splits=["test"], baseline="no-aug")["baseline"] == "no-aug"
    with pytest.raises(ValueError, match="unknown baseline"):
        compare(lock, splits=["test"], baseline="nope")
    _mutate_manifest(suite, lambda s: s["runs"][1].update(role="baseline"))
    lock.unlink()
    lock = _frozen(suite)
    with pytest.raises(ValueError, match="--baseline is required"):
        compare(lock, splits=["test"])


def test_compare_split_selection_and_empty_selection(suite):
    lock = _frozen(suite)
    dev = compare(lock, splits=["dev"])
    assert dev["selection"]["references"] == 1 and dev["splits"] == ["dev"]
    with pytest.raises(ValueError, match="no frozen references"):
        compare(lock, splits=["train"])
    with pytest.raises(ValueError, match="splits"):
        compare(lock, splits=["bogus"])


def test_compare_verifies_before_scoring(suite):
    lock = _frozen(suite)
    (suite / "preds" / "base.jsonl").write_bytes(b"")
    with pytest.raises(ValueError):
        compare(lock, splits=["test"])


def test_adding_run_keeps_existing_scores(suite):
    before = compare(_frozen(suite), splits=["test"])
    spec = _spec()
    _write_jsonl(suite / "preds" / "x.jsonl", [_pred(i, "") for i in _all_ids()])
    spec["runs"].append(
        {"name": "x", "role": "ablation", "predictions": "preds/x.jsonl", "metadata": {}}
    )
    (suite / "manifest.json").write_text(json.dumps(spec), "utf-8")
    (suite / "benchmark.lock.json").unlink()
    after = compare(_frozen(suite), splits=["test"])
    assert _ids(after["runs"], "base") == _ids(before["runs"], "base")


def test_load_suite_exposes_closure(suite):
    loaded = load_suite(_frozen(suite))
    assert set(loaded.predictions) == {"base", "recipe-a", "no-aug"}
    assert benchmark.SCHEMA_VERSION == 1


# -------------------------------------------------------------------------- CLI


def _cli(args):
    with pytest.raises(SystemExit) as info:
        main(args)
    return info.value.code


def test_cli_freeze_verify_compare(suite, capsys):
    assert _cli(["benchmark", "freeze", "--manifest", str(suite / "manifest.json")]) == 0
    assert json.loads(capsys.readouterr().out)["lock"] == "benchmark.lock.json"
    lock = str(suite / "benchmark.lock.json")
    assert _cli(["benchmark", "verify", "--lock", lock]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"
    assert _cli(["benchmark", "compare", "--lock", lock, "--split", "test", "--split", "dev"]) == 0
    assert json.loads(capsys.readouterr().out)["splits"] == ["dev", "test"]


def test_cli_errors_exit_2_without_stdout(suite, capsys):
    assert _cli(["benchmark", "freeze", "--manifest", str(suite / "manifest.json")]) == 0
    capsys.readouterr()
    lock = str(suite / "benchmark.lock.json")
    (suite / "crops" / "c1.png").write_bytes(b"tampered")
    for args in (["verify"], ["compare", "--split", "test"]):
        assert _cli(["benchmark", *args, "--lock", lock]) == 2
        out = capsys.readouterr()
        assert out.out == "" and "error:" in out.err
    assert _cli(["benchmark", "freeze", "--manifest", str(suite / "manifest.json")]) == 2
    out = capsys.readouterr()
    assert out.out == "" and "overwrite" in out.err


def test_existing_evaluate_cli_unchanged(tmp_path, capsys):
    reference = tmp_path / "r.jsonl"
    prediction = tmp_path / "p.jsonl"
    _write_jsonl(reference, [{"id": "a", "text": "abc", "metadata": {"language": "en"}}])
    _write_jsonl(prediction, [{"id": "a", "text": "abd"}])  # no status field needed
    code = _cli(["evaluate", "--reference", str(reference), "--predictions", str(prediction)])
    assert code == 0
    assert json.loads(capsys.readouterr().out)["raw"]["overall"]["character_edits"] == 1


# ------------------------------------------------------------- review round 1


def test_lock_must_sit_directly_beside_manifest(suite, capsys):
    manifest = str(suite / "manifest.json")
    for nested in ("locks/x.json", "a/b/x.json"):
        assert _cli(["benchmark", "freeze", "--manifest", manifest, "--lock", nested]) == 2
        out = capsys.readouterr()
        assert out.out == "" and "directly beside the manifest" in out.err
        assert not (suite / nested.split("/")[0]).exists()  # nothing created
    assert _cli(["benchmark", "freeze", "--manifest", manifest, "--lock", "my.lock.json"]) == 0
    assert json.loads(capsys.readouterr().out)["lock"] == "my.lock.json"
    assert _cli(["benchmark", "verify", "--lock", str(suite / "my.lock.json")]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"


@pytest.mark.parametrize("label", ["counts", "metrics", "overall", "by_language"])
@pytest.mark.parametrize("field", ["language", "script", "domain"])
def test_reserved_looking_stratum_labels_are_just_labels(suite, field, label):
    rows = [json.loads(line) for line in (suite / "refs.jsonl").read_text("utf-8").splitlines()]
    for row in rows:
        row["metadata"][field] = label
    rows[0]["metadata"][field] = "other"
    _write_jsonl(suite / "refs.jsonl", rows)
    report = compare(_frozen(suite), splits=["dev", "test"], baseline="base")
    for run in report["runs"]:
        block = run["raw"][f"by_{field}"]
        assert set(block) == {label, "other"}
        assert block[label]["counts"]["attempted"] == 3
        assert block[label]["metrics"]["samples"] == 3
        assert block["other"]["counts"]["attempted"] == 1
    delta = report["deltas"]["recipe-a"]["raw"][f"by_{field}"]
    assert set(delta) == {label, "other"}
    assert delta[label]["failed"] == 1 and delta["other"]["failed"] == 0


def test_deeply_nested_json_is_a_value_error(suite, capsys):
    deep = "[" * 200_000
    (suite / "manifest.json").write_text(deep)
    with pytest.raises(ValueError, match="invalid JSON"):
        freeze(suite / "manifest.json")
    assert _cli(["benchmark", "freeze", "--manifest", str(suite / "manifest.json")]) == 2
    out = capsys.readouterr()
    assert out.out == "" and "error:" in out.err and "Traceback" not in out.err
    (suite / "manifest.json").write_text(json.dumps(_spec()))
    (suite / "preds" / "base.jsonl").write_text('{"id":"a","text":' + deep + "\n")
    with pytest.raises(ValueError, match="invalid JSON"):
        freeze(suite / "manifest.json")


def test_lock_comparison_is_value_exact(suite):
    """Reformatting is tolerated, but any value change (even 1 vs 1.0) is not."""
    lock = _frozen(suite)
    data = json.loads(lock.read_text())
    lock.write_text(json.dumps(data, indent=4, sort_keys=False))
    assert verify(lock)["status"] == "ok"
    data["reference"]["records"] = float(data["reference"]["records"])
    lock.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="does not match"):
        verify(lock)


def test_deeply_nested_run_metadata_is_rejected_cleanly(suite):
    nested: object = "x"
    for _ in range(500):
        nested = [nested]
    _mutate_manifest(suite, lambda s: s["runs"][0]["metadata"].update(model=nested))
    with pytest.raises(ValueError, match="nests deeper"):
        freeze(suite / "manifest.json")


def _nested_lists(count: int) -> object:
    value: object = "leaf"
    for _ in range(count):
        value = [value]
    return value


def test_run_metadata_depth_boundary_roundtrips_at_32_and_rejects_33(suite, capsys):
    manifest = suite / "manifest.json"
    # The metadata object is level 1, so 31 nested lists inside it reach depth 32.
    _mutate_manifest(suite, lambda s: s["runs"][0]["metadata"].update(model=_nested_lists(31)))
    assert _cli(["benchmark", "freeze", "--manifest", str(manifest)]) == 0
    capsys.readouterr()
    lock = suite / "benchmark.lock.json"
    assert _cli(["benchmark", "verify", "--lock", str(lock)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "ok"
    assert _cli(["benchmark", "compare", "--lock", str(lock), "--split", "test"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert _ids(report["runs"], "base")["metadata"]["model"] == _nested_lists(31)
    lock.unlink()

    _mutate_manifest(suite, lambda s: s["runs"][0]["metadata"].update(model=_nested_lists(32)))
    assert _cli(["benchmark", "freeze", "--manifest", str(manifest)]) == 2
    out = capsys.readouterr()
    assert out.out == "" and "nests deeper than 32" in out.err and "Traceback" not in out.err
    assert not lock.exists()


def test_evaluation_strata_includes_resolution(tmp_path: Path):
    root = tmp_path / "res_suite"
    (root / "crops").mkdir(parents=True)
    (root / "preds").mkdir(parents=True)
    (root / "src").mkdir(parents=True)
    (root / "src" / "d1.bin").write_bytes(b"doc1")
    (root / "src" / "d2.bin").write_bytes(b"doc2")
    (root / "crops" / "c1.png").write_bytes(b"crop1")
    (root / "crops" / "c2.png").write_bytes(b"crop2")

    _write_jsonl(
        root / "refs.jsonl",
        [
            _ref("d1/1", "High res text", "d1", "crops/c1.png", lang="en", script="Latn", resolution="300dpi"),
            _ref("d2/1", "Low res text", "d2", "crops/c2.png", lang="en", script="Latn", resolution="150dpi"),
        ],
    )
    _write_jsonl(
        root / "preds" / "base.jsonl",
        [
            _pred("d1/1", "High res text"),
            _pred("d2/1", "Low res text"),
        ],
    )
    _write_jsonl(
        root / "preds" / "candidate.jsonl",
        [
            _pred("d1/1", "High res text"),
            _pred("d2/1", "Low res error"),
        ],
    )
    spec = {
        "schema_version": 1,
        "release_id": "res-fixture-1",
        "data_kind": "fixture",
        "references": "refs.jsonl",
        "documents": [
            {
                "id": "d1",
                "source_group": "g1",
                "split": "test",
                "source": "src/d1.bin",
                "provenance": "synthetic",
                "rights": "none",
            },
            {
                "id": "d2",
                "source_group": "g2",
                "split": "test",
                "source": "src/d2.bin",
                "provenance": "synthetic",
                "rights": "none",
            },
        ],
        "runs": [
            {
                "name": "base",
                "role": "baseline",
                "predictions": "preds/base.jsonl",
                "metadata": {"model": "m0"},
            },
            {
                "name": "candidate",
                "role": "recipe",
                "predictions": "preds/candidate.jsonl",
                "metadata": {"model": "m1"},
            },
        ],
    }
    (root / "manifest.json").write_text(json.dumps(spec), "utf-8")
    lock_path = root / "benchmark.lock.json"
    freeze(root / "manifest.json")

    report = compare(lock_path, splits=["test"], baseline="base", normalization="NFC")
    base_run = next(r for r in report["runs"] if r["name"] == report["baseline"])
    cand_run = next(r for r in report["runs"] if r["name"] == "candidate")

    # Verify "by_resolution" stratum is populated in raw and normalized blocks
    assert "by_resolution" in base_run["raw"]
    assert "by_resolution" in base_run["normalized"]
    assert set(base_run["raw"]["by_resolution"].keys()) == {"300dpi", "150dpi"}

    # Base run has perfect accuracy on both strata
    assert base_run["raw"]["by_resolution"]["300dpi"]["metrics"]["cer"] == 0.0
    assert base_run["raw"]["by_resolution"]["300dpi"]["metrics"]["line_accuracy"] == 1.0
    assert base_run["raw"]["by_resolution"]["150dpi"]["metrics"]["cer"] == 0.0

    # Candidate has error on 150dpi but perfect on 300dpi
    assert cand_run["raw"]["by_resolution"]["300dpi"]["metrics"]["cer"] == 0.0
    assert cand_run["raw"]["by_resolution"]["150dpi"]["metrics"]["cer"] > 0.0
    assert cand_run["raw"]["by_resolution"]["150dpi"]["metrics"]["line_accuracy"] == 0.0

    # Verify deltas contain by_resolution breakdown
    cand_deltas = report["deltas"]["candidate"]["raw"]["by_resolution"]
    assert "300dpi" in cand_deltas and "150dpi" in cand_deltas
    assert cand_deltas["300dpi"]["cer"] == 0.0
    assert cand_deltas["150dpi"]["cer"] > 0.0
    assert cand_deltas["150dpi"]["line_accuracy"] == -1.0


def test_near_duplicate_leakage_detection():
    train_line = "The quick brown fox jumps over the lazy dog."
    test_near_dup = "The quick brown fox jumped over the lazy dog."
    different_line = "Completely unrelated document sentence with unique vocabulary."

    records = {
        "train": [
            ("tr-1", train_line),
            ("tr-2", "Unique training sample here"),
        ],
        "test": [
            ("te-1", test_near_dup),
            ("te-2", different_line),
        ],
        "val": [
            ("va-1", "Another completely independent validation record"),
        ],
    }

    leaks = check_near_duplicate_leakage(records, threshold=0.8, ngram_size=3)
    assert len(leaks) == 1
    leak = leaks[0]
    assert leak["splits"] == ("train", "test")
    assert leak["id_a"] == "tr-1"
    assert leak["id_b"] == "te-1"
    assert leak["similarity"] >= 0.8
    assert leak["text_a"] == train_line
    assert leak["text_b"] == test_near_dup

    # Threshold higher than similarity returns no leaks
    strict_leaks = check_near_duplicate_leakage(records, threshold=0.99, ngram_size=3)
    assert len(strict_leaks) == 0

    # Within-split duplicates do NOT trigger cross-split leakage
    same_split_records = {
        "train": [
            ("tr-1", train_line),
            ("tr-2", test_near_dup),
        ],
        "test": [
            ("te-1", different_line),
        ],
    }
    assert len(check_near_duplicate_leakage(same_split_records, threshold=0.8)) == 0

    # Plain string sequences without IDs also work (IDs auto-generated as split:index)
    plain_records = {
        "train": [train_line],
        "test": [test_near_dup],
    }
    plain_leaks = check_near_duplicate_leakage(plain_records, threshold=0.8)
    assert len(plain_leaks) == 1
    assert plain_leaks[0]["id_a"] == "train:0"
    assert plain_leaks[0]["id_b"] == "test:0"


def test_benchmark_compare_format_markdown_cli(suite, capsys):
    assert _cli(["benchmark", "freeze", "--manifest", str(suite / "manifest.json")]) == 0
    capsys.readouterr()
    lock = str(suite / "benchmark.lock.json")

    code = _cli(["benchmark", "compare", "--lock", lock, "--split", "test", "--format", "markdown"])
    assert code == 0
    out = capsys.readouterr().out

    # Markdown structure verification
    assert out.startswith("# Benchmark Comparison")
    assert "- **Splits**: test" in out
    assert "- **Baseline**: base" in out
    assert "- **Variant**: raw" in out
    assert "- **Data Kind**: fixture" in out
    assert "- **Evidence Note**:" in out
    assert "fixture" in out.lower()
    assert "| Run | Role | CER | Line Accuracy | Δ CER | Δ Line Accuracy |" in out
    assert "| :--- | :--- | :---: | :---: | :---: | :---: |" in out

    # Verify baseline row has "-" for deltas
    lines = [item.strip() for item in out.splitlines() if item.strip()]
    base_rows = [row for row in lines if row.startswith("| base | baseline |")]
    assert len(base_rows) == 1
    assert "| - | - |" in base_rows[0]

    # Verify candidate runs (recipe-a, no-aug) are present with computed metrics/deltas
    recipe_rows = [row for row in lines if row.startswith("| recipe-a | recipe |")]
    assert len(recipe_rows) == 1

    # Verify format_comparison_markdown helper directly with normalized variant
    report = compare(lock, splits=["test"])
    md_norm = format_comparison_markdown(report, variant="normalized")
    assert "- **Variant**: normalized" in md_norm
    assert "| Run | Role | CER | Line Accuracy | Δ CER | Δ Line Accuracy |" in md_norm


def test_verify_cli_checks_near_duplicates_when_requested(suite, capsys):
    refs_path = suite / "refs.jsonl"
    refs = [json.loads(line) for line in refs_path.read_text().splitlines()]
    refs[0]["text"] = "The quick brown fox jumps over the lazy dog."
    refs[-1]["text"] = "The quick brown fox jumped over the lazy dog."
    _write_jsonl(refs_path, refs)
    freeze(suite / "manifest.json")
    lock = str(suite / "benchmark.lock.json")
    assert _cli(["benchmark", "verify", "--lock", lock]) == 0
    assert json.loads(capsys.readouterr().out)["near_duplicates_checked"] is False
    assert _cli(["benchmark", "verify", "--lock", lock, "--check-near-duplicates"]) == 2
    assert "near-duplicate cross-split leakage" in capsys.readouterr().err
    assert _cli([
        "benchmark", "verify", "--lock", lock, "--check-near-duplicates",
        "--near-duplicate-threshold", "0.99",
    ]) == 0
    assert json.loads(capsys.readouterr().out)["near_duplicates_checked"] is True


# --------------------------------------------------------------- strict images


@pytest.fixture
def strict_suite(suite):
    from PIL import Image

    spec = _spec(profile="strict-image-v1", data_kind="real_document")
    (suite / "pages").mkdir()
    for index, doc in enumerate(spec["documents"], 1):
        page_path = f"pages/{doc['id']}.png"
        Image.new("RGB", (20, 12), (index, 20, 30)).save(suite / page_path)
        doc["pages"] = [{"id": "p1", "image": page_path, "width": 20, "height": 12}]
    for index in range(1, 5):
        Image.new("RGB", (10, 4), (index, 40, 50)).save(suite / f"crops/c{index}.png")
    (suite / "evidence").mkdir()
    spec["evidence"] = {}
    for key in benchmark.EVIDENCE_KEYS:
        relative = f"evidence/{key}.txt"
        (suite / relative).write_text(f"synthetic test evidence: {key}\n", "utf-8")
        spec["evidence"][key] = relative
    rows = [json.loads(line) for line in (suite / "refs.jsonl").read_text().splitlines()]
    for row in rows:
        row["metadata"]["page_id"] = "p1"
        if row["text"] == "":
            row["metadata"].update(blank=True, blank_reason="intentionally selected blank fixture")
    _write_jsonl(suite / "refs.jsonl", rows)
    (suite / "manifest.json").write_text(json.dumps(spec), "utf-8")
    return suite


def _edit_strict_manifest(root, edit):
    path = root / "manifest.json"
    spec = json.loads(path.read_text("utf-8"))
    edit(spec)
    path.write_text(json.dumps(spec), "utf-8")


def test_strict_freeze_is_deterministic_relocatable_and_scores(strict_suite, tmp_path):
    import hashlib

    path = _frozen(strict_suite)
    original = path.read_bytes()
    loaded = load_suite(path)
    lock = loaded.lock
    assert lock["profile"] == "strict-image-v1"
    assert set(lock["evidence"]) == set(benchmark.EVIDENCE_KEYS)
    for evidence in lock["evidence"].values():
        assert evidence["sha256"] == hashlib.sha256(
            (strict_suite / evidence["path"]).read_bytes()
        ).hexdigest()
    page = lock["documents"][0]["pages"][0]
    assert page["decoded"] == {"format": "PNG", "mode": "RGB", "width": 20, "height": 12}
    assert page["image"]["sha256"] == hashlib.sha256(
        (strict_suite / page["image"]["path"]).read_bytes()
    ).hexdigest()
    assert lock["crops"][0]["decoded"] == {
        "format": "PNG", "mode": "RGB", "width": 10, "height": 4,
    }
    assert lock["crops"][0]["page_id"] == "p1"
    assert loaded.references["d3/2"].blank is True
    assert lock["crops"][-1]["blank_reason"] == "intentionally selected blank fixture"
    moved = tmp_path / "strict-moved"
    shutil.copytree(strict_suite, moved)
    assert verify(moved / path.name)["status"] == "ok"
    (moved / path.name).unlink()
    _frozen(moved)
    assert (moved / path.name).read_bytes() == original
    report = compare(path, splits=["dev", "test"], normalization="NFC")
    assert _ids(report["runs"], "base")["normalized"]["overall"]["metrics"]["cer"] == 0


@pytest.mark.parametrize("relative", ["crops/c1.png", "pages/d1.png"])
@pytest.mark.parametrize("content", [b"not an image", b"\x89PNG\r\n\x1a\n"])
def test_strict_rejects_invalid_image_bytes(strict_suite, relative, content):
    (strict_suite / relative).write_bytes(content)
    with pytest.raises(ValueError, match=r"(?:reference 'd1/1' crop|document 'd1' page 'p1').*cannot decode"):
        freeze(strict_suite / "manifest.json")
    assert not (strict_suite / "benchmark.lock.json").exists()


@pytest.mark.parametrize("relative", ["crops/c1.png", "pages/d1.png"])
def test_strict_rejects_truncated_pixel_data(strict_suite, relative):
    from PIL import Image

    path = strict_suite / relative
    Image.new("RGB", (80, 80), (10, 20, 30)).save(path, format="BMP")
    path.write_bytes(path.read_bytes()[:-100])
    with pytest.raises(ValueError, match="cannot decode image"):
        freeze(strict_suite / "manifest.json")


@pytest.mark.parametrize("bounds", [[11, 0, 21, 4], [0, 9, 10, 13], [0, 0, 9, 4]])
def test_strict_rejects_bounds_and_crop_pixel_mismatch(strict_suite, bounds):
    rows = [json.loads(line) for line in (strict_suite / "refs.jsonl").read_text().splitlines()]
    rows[0]["metadata"]["crop"]["bounds"] = bounds
    _write_jsonl(strict_suite / "refs.jsonl", rows)
    with pytest.raises(ValueError, match=r"outside page|crop dimensions differ"):
        freeze(strict_suite / "manifest.json")


@pytest.mark.parametrize(
    ("row_index", "edit", "message"),
    [
        (0, lambda m: m.pop("page_id"), "page_id"),
        (0, lambda m: m.update(page_id="absent"), "unknown page"),
        (0, lambda m: m.update(page_id=" "), "page_id"),
        (3, lambda m: m.pop("blank"), "blank must be true"),
        (0, lambda m: m.update(blank=True), "blank must be true"),
        (0, lambda m: m.update(blank=0), "blank must be a boolean"),
        (3, lambda m: m.pop("blank_reason"), "blank_reason"),
        (3, lambda m: m.update(blank_reason=" "), "blank_reason"),
        (0, lambda m: m.update(blank_reason="unexpected"), "blank_reason"),
    ],
)
def test_strict_reference_page_and_blank_policy(strict_suite, row_index, edit, message):
    rows = [json.loads(line) for line in (strict_suite / "refs.jsonl").read_text().splitlines()]
    edit(rows[row_index]["metadata"])
    _write_jsonl(strict_suite / "refs.jsonl", rows)
    with pytest.raises(ValueError, match=message):
        freeze(strict_suite / "manifest.json")


@pytest.mark.parametrize("relative", ["crops/c1.png", "pages/d1.png"])
@pytest.mark.parametrize(("mode", "format", "message"), [
    ("CMYK", "JPEG", "disallowed image mode 'CMYK'"),
    ("RGB", "GIF", "disallowed image format 'GIF'"),
])
def test_strict_rejects_disallowed_modes_and_formats(strict_suite, relative, mode, format, message):
    from PIL import Image

    size = (20, 12) if relative.startswith("pages/") else (10, 4)
    Image.new(mode, size).save(strict_suite / relative, format=format)
    with pytest.raises(ValueError, match=message):
        freeze(strict_suite / "manifest.json")


@pytest.mark.parametrize(("mode", "format"), [
    ("1", "PNG"), ("L", "JPEG"), ("LA", "PNG"), ("P", "PNG"),
    ("RGB", "TIFF"), ("RGBA", "WEBP"), ("RGB", "BMP"),
])
def test_strict_accepts_supported_modes_and_formats(strict_suite, mode, format):
    from PIL import Image

    Image.new(mode, (10, 4)).save(strict_suite / "crops/c1.png", format=format)
    lock = load_suite(_frozen(strict_suite)).lock
    assert lock["crops"][0]["decoded"]["format"] == format
    assert lock["crops"][0]["decoded"]["mode"] == mode


@pytest.mark.parametrize(
    ("edit", "message"),
    [
        (lambda s: s.update(data_kind="fixture"), "requires data_kind real_document"),
        (lambda s: s.pop("evidence"), "missing fields"),
        (lambda s: s["evidence"].pop("rights"), "missing fields"),
        (lambda s: s["evidence"].update(extra="evidence/rights.txt"), "unknown fields"),
        (lambda s: s["evidence"].update(rights="../outside.txt"), "relative path"),
        (lambda s: s["documents"][0].pop("pages"), "missing fields"),
        (lambda s: s["documents"][0].update(pages=[]), "pages must be a nonempty list"),
        (lambda s: s["documents"][0]["pages"][0].update(width=True), "positive integer"),
        (lambda s: s["documents"][0]["pages"][0].update(height=0), "positive integer"),
        (lambda s: s["documents"][0]["pages"][0].update(width=20.0), "positive integer"),
        (lambda s: s["documents"][0]["pages"][0].update(width=21), "page dimensions differ"),
        (lambda s: s["documents"][0]["pages"][0].update(id=""), "nonempty string"),
        (lambda s: s["documents"][0]["pages"].append(dict(s["documents"][0]["pages"][0])), "duplicate page id"),
        (lambda s: s["documents"][1]["pages"][0].update(image="pages/d1.png"), "shared with another page"),
        (lambda s: s["documents"][0]["pages"][0].update(extra=1), "unknown fields"),
        (lambda s: s["documents"][0].update(extra=1), "unknown fields"),
        (lambda s: s.update(extra=1), "unknown fields"),
    ],
)
def test_strict_manifest_schema(strict_suite, edit, message):
    _edit_strict_manifest(strict_suite, edit)
    with pytest.raises(ValueError, match=message):
        freeze(strict_suite / "manifest.json")
    assert not (strict_suite / "benchmark.lock.json").exists()


@pytest.mark.parametrize("key", benchmark.EVIDENCE_KEYS)
def test_strict_evidence_tamper_missing_and_fingerprint(strict_suite, key):
    lock_path = _frozen(strict_suite)
    original = json.loads(lock_path.read_text())
    path = strict_suite / original["evidence"][key]["path"]
    path.write_bytes(path.read_bytes() + b"changed")
    with pytest.raises(ValueError, match="does not match its files"):
        verify(lock_path)
    lock_path.unlink()
    changed = json.loads(_frozen(strict_suite).read_text())
    assert original["dataset_fingerprint"] != changed["dataset_fingerprint"]
    tampered_lock = json.loads(lock_path.read_text())
    tampered_lock["evidence"][key]["sha256"] = "0" * 64
    lock_path.write_text(json.dumps(tampered_lock))
    with pytest.raises(ValueError, match=f"lock.evidence.{key}.sha256"):
        verify(lock_path)
    lock_path.write_text(json.dumps(original))
    path.unlink()
    with pytest.raises(ValueError, match=r"evidence.*missing"):
        verify(lock_path)


@pytest.mark.parametrize("relative", ["crops/c1.png", "pages/d1.png"])
def test_strict_detects_changed_decodable_images(strict_suite, relative):
    from PIL import Image

    path = _frozen(strict_suite)
    original_lock = path.read_text()
    target = strict_suite / relative
    original_image = target.read_bytes()
    size = (20, 12) if relative.startswith("pages/") else (10, 4)
    Image.new("RGB", size, (200, 100, 50)).save(target)
    with pytest.raises(ValueError, match="does not match its files"):
        verify(path)
    target.write_bytes(original_image)
    tampered_lock = json.loads(original_lock)
    if relative.startswith("pages/"):
        tampered_lock["documents"][0]["pages"][0]["image"]["sha256"] = "0" * 64
        path.write_text(json.dumps(tampered_lock))
        with pytest.raises(ValueError, match=r"lock\.documents\[0\]\.pages\[0\]\.image\.sha256"):
            verify(path)
    else:
        tampered_lock["crops"][0]["sha256"] = "0" * 64
        path.write_text(json.dumps(tampered_lock))
        with pytest.raises(ValueError, match=r"lock\.crops\[0\]\.sha256"):
            verify(path)
    path.write_text(original_lock)


def test_strict_rejects_tampered_declared_page_dimensions(strict_suite):
    path = _frozen(strict_suite)
    lock = json.loads(path.read_text())
    lock["documents"][0]["pages"][0]["width"] = 21
    path.write_text(json.dumps(lock))
    with pytest.raises(ValueError, match="page dimensions differ"):
        verify(path)


def test_strict_ignores_extra_jsonl_fields(strict_suite):
    for relative in ("refs.jsonl", "preds/base.jsonl"):
        path = strict_suite / relative
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        for row in rows:
            row["extra"] = {"ignored": True}
            row.setdefault("metadata", {})["extra"] = "ignored"
        _write_jsonl(path, rows)
    assert verify(_frozen(strict_suite))["status"] == "ok"


def test_explicit_legacy_profile_produces_identical_opaque_lock(suite, monkeypatch):
    def no_pillow():
        pytest.fail("legacy suites must not import Pillow")

    monkeypatch.setattr(benchmark, "_image_module", no_pillow)
    path = _frozen(suite)
    before = path.read_bytes()
    lock = json.loads(before)
    assert "profile" not in lock and "evidence" not in lock
    assert all("pages" not in doc for doc in lock["documents"])
    _mutate_manifest(suite, lambda s: s.update(profile="legacy-v1"))
    path.unlink()
    assert _frozen(suite).read_bytes() == before
    assert verify(path)["status"] == "ok"


@pytest.mark.parametrize("profile", [None, "legacy-v1", "unknown-v1"])
def test_legacy_rejects_strict_fields_and_unknown_profile(suite, profile):
    spec = _spec()
    if profile is not None:
        spec["profile"] = profile
    if profile != "unknown-v1":
        spec["evidence"] = {}
    (suite / "manifest.json").write_text(json.dumps(spec))
    with pytest.raises(ValueError, match=r"unknown fields|profile must be one of"):
        freeze(suite / "manifest.json")


def test_historical_real_doc_v1_lock_verifies_and_refreezes_identically(tmp_path):
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "benchmarks" / "real_doc_v1"
    original = (root / "benchmark.lock.json").read_bytes()
    assert verify(root / "benchmark.lock.json")["references"] == 103
    moved = tmp_path / "historical"
    shutil.copytree(root, moved)
    (moved / "benchmark.lock.json").unlink()
    assert _frozen(moved).read_bytes() == original


# ------------------------------------------------------------- bootstrap uncertainty


def test_bootstrap_deterministic_same_seed(suite):
    lock = _frozen(suite)
    cfg = {"replicates": 30, "seed": 42, "cluster": "source_group", "confidence": 0.95}
    r1 = compare(lock, splits=["test"], bootstrap=cfg)
    r2 = compare(lock, splits=["test"], bootstrap=cfg)
    assert r1["uncertainty"] == r2["uncertainty"]
    unc = r1["uncertainty"]
    assert unc["enabled"] is True
    assert unc["cluster"] == "source_group"
    assert unc["replicates"] == 30
    assert unc["seed"] == 42
    assert unc["confidence"] == 0.95
    assert unc["interval_method"] == "percentile"
    assert unc["clusters"] == 2
    assert unc["clusters_total"] == 2
    assert unc["total_clusters"] == 2
    assert unc["limitation"] is None
    assert unc["limitations"] == []
    assert unc["zero_denominator_draws"] == 0
    assert unc["warnings"] == []

    base_cer = unc["runs"]["base"]["raw"]["cer"]
    assert base_cer["point"] == r1["runs"][0]["raw"]["overall"]["metrics"]["cer"]
    assert base_cer["lower"] is not None and base_cer["upper"] is not None
    assert base_cer["lower"] <= base_cer["upper"]

    base_acc = unc["runs"]["base"]["raw"]["line_accuracy"]
    assert base_acc["point"] == r1["runs"][0]["raw"]["overall"]["metrics"]["line_accuracy"]
    assert base_acc["lower"] is not None and base_acc["upper"] is not None
    assert base_acc["lower"] <= base_acc["upper"]

    d_cer = unc["deltas"]["recipe-a"]["raw"]["cer"]
    assert d_cer["point"] == r1["deltas"]["recipe-a"]["raw"]["overall"]["cer"]
    assert d_cer["lower"] is not None and d_cer["upper"] is not None
    assert d_cer["lower"] <= d_cer["upper"]


def test_bootstrap_different_seed_changes_intervals(suite):
    lock = _frozen(suite)
    r1 = compare(lock, splits=["dev", "test"], bootstrap={"replicates": 15, "seed": 1})
    r2 = compare(lock, splits=["dev", "test"], bootstrap={"replicates": 15, "seed": 2})
    assert (
        r1["uncertainty"]["runs"]["recipe-a"]["raw"]["cer"]["point"]
        == r2["uncertainty"]["runs"]["recipe-a"]["raw"]["cer"]["point"]
    )
    assert (
        r1["uncertainty"]["runs"]["recipe-a"]["raw"]["cer"]["lower"]
        != r2["uncertainty"]["runs"]["recipe-a"]["raw"]["cer"]["lower"]
        or r1["uncertainty"]["runs"]["recipe-a"]["raw"]["cer"]["upper"]
        != r2["uncertainty"]["runs"]["recipe-a"]["raw"]["cer"]["upper"]
    )


def test_bootstrap_identical_paired_draws_for_deltas(suite):
    clone_preds = suite / "preds" / "base_clone.jsonl"
    clone_preds.write_bytes((suite / "preds" / "base.jsonl").read_bytes())
    manifest = json.loads((suite / "manifest.json").read_text("utf-8"))
    manifest["runs"].append({
        "name": "base-clone",
        "role": "recipe",
        "predictions": "preds/base_clone.jsonl",
        "metadata": {"model": "m0"},
    })
    (suite / "manifest.json").write_text(json.dumps(manifest), "utf-8")
    lock = _frozen(suite)
    rep = compare(lock, splits=["test"], bootstrap={"replicates": 40, "seed": 42})
    clone_d_cer = rep["uncertainty"]["deltas"]["base-clone"]["raw"]["cer"]
    clone_d_acc = rep["uncertainty"]["deltas"]["base-clone"]["raw"]["line_accuracy"]
    assert clone_d_cer["point"] == 0.0
    assert clone_d_cer["lower"] == 0.0
    assert clone_d_cer["upper"] == 0.0
    assert clone_d_acc["point"] == 0.0
    assert clone_d_acc["lower"] == 0.0
    assert clone_d_acc["upper"] == 0.0

def test_bootstrap_cluster_resampling_never_splits_source_group(tmp_path):
    root = tmp_path / "sg_suite"
    root.mkdir()
    (root / "crops").mkdir()
    (root / "src").mkdir()
    (root / "preds").mkdir()
    for i in range(1, 5):
        (root / "crops" / f"c{i}.png").write_bytes(f"crop{i}".encode())
    (root / "src" / "d1.bin").write_bytes(b"src1")
    (root / "src" / "d2.bin").write_bytes(b"src2")
    (root / "src" / "d3.bin").write_bytes(b"src3")

    # Two docs in source_group "g_multi", one in "g_single"
    docs = [
        {"id": "d1", "source_group": "g_multi", "split": "test", "source": "src/d1.bin", "provenance": "p", "rights": "r"},
        {"id": "d2", "source_group": "g_multi", "split": "test", "source": "src/d2.bin", "provenance": "p", "rights": "r"},
        {"id": "d3", "source_group": "g_single", "split": "test", "source": "src/d3.bin", "provenance": "p", "rights": "r"},
    ]
    refs = [
        _ref("d1/1", "line one", "d1", "crops/c1.png"),
        _ref("d2/1", "line two", "d2", "crops/c2.png"),
        _ref("d2/2", "line three", "d2", "crops/c3.png"),
        _ref("d3/1", "line four", "d3", "crops/c4.png"),
    ]
    _write_jsonl(root / "refs.jsonl", refs)
    preds_base = [
        _pred("d1/1", "line one"),
        _pred("d2/1", "line two"),
        _pred("d2/2", "line three"),
        _pred("d3/1", "line four"),
    ]
    preds_cand = [
        _pred("d1/1", "line X"),
        _pred("d2/1", "line Y"),
        _pred("d2/2", "line Z"),
        _pred("d3/1", "line four"),
    ]
    _write_jsonl(root / "preds" / "base.jsonl", preds_base)
    _write_jsonl(root / "preds" / "cand.jsonl", preds_cand)

    spec = {
        "schema_version": 1,
        "release_id": "sg-test-rel",
        "data_kind": "fixture",
        "references": "refs.jsonl",
        "documents": docs,
        "runs": [
            {"name": "base", "role": "baseline", "predictions": "preds/base.jsonl", "metadata": {"model": "m"}},
            {"name": "cand", "role": "recipe", "predictions": "preds/cand.jsonl", "metadata": {"model": "m"}},
        ],
    }
    (root / "manifest.json").write_text(json.dumps(spec), "utf-8")
    lock = _frozen(root)

    rep = compare(lock, splits=["test"], bootstrap={"replicates": 20, "seed": 42, "cluster": "source_group"})
    assert rep["uncertainty"]["clusters"] == 2

    # Now check directly via suite closure that cluster_map keeps d1/1, d2/1, d2/2 together under g_multi
    loaded = benchmark.load_suite(lock)
    doc_to_group = {d["id"]: d["source_group"] for d in loaded.lock["documents"]}
    cmap = {}
    for sid in ["d1/1", "d2/1", "d2/2", "d3/1"]:
        gid = doc_to_group[loaded.references[sid].document_id]
        cmap.setdefault(gid, []).append(sid)
    assert set(cmap["g_multi"]) == {"d1/1", "d2/1", "d2/2"}
    assert set(cmap["g_single"]) == {"d3/1"}


def test_bootstrap_document_cluster_mode_differs_from_source_group(tmp_path):
    root = tmp_path / "doc_cluster_suite"
    root.mkdir()
    (root / "crops").mkdir()
    (root / "src").mkdir()
    (root / "preds").mkdir()
    for i in range(1, 4):
        (root / "crops" / f"c{i}.png").write_bytes(f"crop{i}".encode())
    (root / "src" / "d1.bin").write_bytes(b"src1")
    (root / "src" / "d2.bin").write_bytes(b"src2")
    (root / "src" / "d3.bin").write_bytes(b"src3")

    docs = [
        {"id": "d1", "source_group": "g1", "split": "test", "source": "src/d1.bin", "provenance": "p", "rights": "r"},
        {"id": "d2", "source_group": "g1", "split": "test", "source": "src/d2.bin", "provenance": "p", "rights": "r"},
        {"id": "d3", "source_group": "g2", "split": "test", "source": "src/d3.bin", "provenance": "p", "rights": "r"},
    ]
    refs = [
        _ref("d1/1", "apple", "d1", "crops/c1.png"),
        _ref("d2/1", "banana", "d2", "crops/c2.png"),
        _ref("d3/1", "cherry", "d3", "crops/c3.png"),
    ]
    _write_jsonl(root / "refs.jsonl", refs)
    _write_jsonl(root / "preds" / "base.jsonl", [_pred("d1/1", "apple"), _pred("d2/1", "b"), _pred("d3/1", "c")])
    _write_jsonl(root / "preds" / "cand.jsonl", [_pred("d1/1", "a"), _pred("d2/1", "banana"), _pred("d3/1", "cherry")])

    spec = {
        "schema_version": 1,
        "release_id": "doc-clust-rel",
        "data_kind": "fixture",
        "references": "refs.jsonl",
        "documents": docs,
        "runs": [
            {"name": "base", "role": "baseline", "predictions": "preds/base.jsonl", "metadata": {"model": "m"}},
            {"name": "cand", "role": "recipe", "predictions": "preds/cand.jsonl", "metadata": {"model": "m"}},
        ],
    }
    (root / "manifest.json").write_text(json.dumps(spec), "utf-8")
    lock = _frozen(root)

    rep_sg = compare(lock, splits=["test"], bootstrap={"replicates": 40, "seed": 42, "cluster": "source_group"})
    rep_doc = compare(lock, splits=["test"], bootstrap={"replicates": 40, "seed": 42, "cluster": "document"})

    assert rep_sg["uncertainty"]["cluster"] == "source_group"
    assert rep_sg["uncertainty"]["clusters"] == 2
    assert rep_doc["uncertainty"]["cluster"] == "document"
    assert rep_doc["uncertainty"]["clusters"] == 3
    assert (
        rep_sg["uncertainty"]["runs"]["base"]["raw"]["cer"]["lower"]
        != rep_doc["uncertainty"]["runs"]["base"]["raw"]["cer"]["lower"]
        or rep_sg["uncertainty"]["runs"]["base"]["raw"]["cer"]["upper"]
        != rep_doc["uncertainty"]["runs"]["base"]["raw"]["cer"]["upper"]
    )


def test_bootstrap_zero_denominator_draws_excluded_and_count_reported(tmp_path):
    root = tmp_path / "zero_denom_suite"
    root.mkdir()
    (root / "crops").mkdir()
    (root / "src").mkdir()
    (root / "preds").mkdir()
    (root / "crops" / "c1.png").write_bytes(b"c1")
    (root / "crops" / "c2.png").write_bytes(b"c2")
    (root / "src" / "d1.bin").write_bytes(b"src1")
    (root / "src" / "d2.bin").write_bytes(b"src2")

    docs = [
        {"id": "d1", "source_group": "g_empty", "split": "test", "source": "src/d1.bin", "provenance": "p", "rights": "r"},
        {"id": "d2", "source_group": "g_text", "split": "test", "source": "src/d2.bin", "provenance": "p", "rights": "r"},
    ]
    # d1 has empty text (0 reference chars), d2 has "hello"
    refs = [
        _ref("d1/1", "", "d1", "crops/c1.png"),
        _ref("d2/1", "hello", "d2", "crops/c2.png"),
    ]
    _write_jsonl(root / "refs.jsonl", refs)
    _write_jsonl(root / "preds" / "base.jsonl", [_pred("d1/1", ""), _pred("d2/1", "hello")])
    _write_jsonl(root / "preds" / "cand.jsonl", [_pred("d1/1", "x"), _pred("d2/1", "he")])

    spec = {
        "schema_version": 1,
        "release_id": "zero-denom-rel",
        "data_kind": "fixture",
        "references": "refs.jsonl",
        "documents": docs,
        "runs": [
            {"name": "base", "role": "baseline", "predictions": "preds/base.jsonl", "metadata": {"model": "m"}},
            {"name": "cand", "role": "recipe", "predictions": "preds/cand.jsonl", "metadata": {"model": "m"}},
        ],
    }
    (root / "manifest.json").write_text(json.dumps(spec), "utf-8")
    lock = _frozen(root)

    rep = compare(lock, splits=["test"], bootstrap={"replicates": 50, "seed": 42})
    unc = rep["uncertainty"]
    # With 2 clusters and 50 draws, draws sampling (g_empty, g_empty) produce 0 reference chars
    assert unc["zero_denominator_draws"] > 0
    assert any("zero reference characters" in w for w in unc["warnings"])
    # Non-zero draws still yield valid CER percentiles
    cand_cer = unc["runs"]["cand"]["raw"]["cer"]
    assert cand_cer["point"] is not None
    assert cand_cer["lower"] is not None and cand_cer["upper"] is not None
    assert cand_cer["lower"] <= cand_cer["upper"]


def test_bootstrap_sparse_single_cluster_returns_null_with_limitation(suite):
    lock = _frozen(suite)
    # Split "dev" in suite contains only document d1 in source_group "g1"
    rep = compare(lock, splits=["dev"], bootstrap={"replicates": 20, "seed": 42})
    unc = rep["uncertainty"]
    assert unc["clusters"] == 1
    assert unc["clusters_total"] == 1
    assert unc["limitation"] == "insufficient_independent_clusters"
    assert unc["limitations"] == ["insufficient_independent_clusters"]
    assert unc["zero_denominator_draws"] == 0
    assert unc["warnings"] == []

    base_cer = unc["runs"]["base"]["raw"]["cer"]
    assert base_cer["point"] is not None
    assert base_cer["lower"] is None
    assert base_cer["upper"] is None

    base_acc = unc["runs"]["base"]["raw"]["line_accuracy"]
    assert base_acc["point"] is not None
    assert base_acc["lower"] is None
    assert base_acc["upper"] is None

    delta_cer = unc["deltas"]["recipe-a"]["raw"]["cer"]
    assert delta_cer["point"] is not None
    assert delta_cer["lower"] is None
    assert delta_cer["upper"] is None


def test_existing_compare_json_remains_unchanged_when_bootstrap_disabled(suite):
    lock = _frozen(suite)
    r1 = compare(lock, splits=["test"])
    assert "uncertainty" not in r1
    r2 = compare(lock, splits=["test"], bootstrap=None)
    assert "uncertainty" not in r2
    r3 = compare(lock, splits=["test"], bootstrap={"replicates": 0})
    assert "uncertainty" not in r3
    assert r1 == r2 == r3


def test_cli_bootstrap_disabled_unchanged_and_enabled_parses_flags(suite, capsys):
    _frozen(suite)
    lock_path = str(suite / "benchmark.lock.json")

    # Disabled by default
    assert _cli(["benchmark", "compare", "--lock", lock_path]) == 0
    res_default = json.loads(capsys.readouterr().out)
    assert "uncertainty" not in res_default

    # Explicit flags
    cmd = [
        "benchmark",
        "compare",
        "--lock",
        lock_path,
        "--bootstrap-replicates",
        "25",
        "--bootstrap-seed",
        "42",
        "--bootstrap-cluster",
        "source_group",
        "--bootstrap-confidence",
        "0.90",
    ]
    assert _cli(cmd) == 0
    res_boot = json.loads(capsys.readouterr().out)
    assert res_boot["uncertainty"]["enabled"] is True
    assert res_boot["uncertainty"]["replicates"] == 25
    assert res_boot["uncertainty"]["seed"] == 42
    assert res_boot["uncertainty"]["cluster"] == "source_group"
    assert res_boot["uncertainty"]["confidence"] == 0.90


def test_bootstrap_invalid_configuration_errors(suite, capsys):
    lock = _frozen(suite)
    lock_path = str(suite / "benchmark.lock.json")

    # API errors
    for bad_reps in [1, -1, True]:
        with pytest.raises(ValueError, match="bootstrap replicates must be an integer >= 2"):
            compare(lock, splits=["test"], bootstrap={"replicates": bad_reps})

    for bad_seed in [True, "bad"]:
        with pytest.raises(ValueError, match="bootstrap seed must be a non-boolean integer"):
            compare(lock, splits=["test"], bootstrap={"replicates": 10, "seed": bad_seed})

    for bad_conf in [0.0, 1.0, 1.5, -0.1, True]:
        with pytest.raises(ValueError, match="bootstrap confidence must be a float between 0 and 1 exclusive"):
            compare(lock, splits=["test"], bootstrap={"replicates": 10, "confidence": bad_conf})

    with pytest.raises(ValueError, match="bootstrap cluster must be 'source_group' or 'document'"):
        compare(lock, splits=["test"], bootstrap={"replicates": 10, "cluster": "word"})

    with pytest.raises(ValueError, match="unknown bootstrap option"):
        compare(lock, splits=["test"], bootstrap={"replicates": 10, "bogus": True})

    # CLI exit 2 semantics
    assert _cli(["benchmark", "compare", "--lock", lock_path, "--bootstrap-replicates", "1"]) == 2
    out = capsys.readouterr()
    assert out.out == ""
    assert "replicates must be an integer >= 2" in out.err

    assert _cli(["benchmark", "compare", "--lock", lock_path, "--bootstrap-replicates", "10", "--bootstrap-confidence", "1.5"]) == 2
    out = capsys.readouterr()
    assert out.out == ""
    assert "confidence" in out.err

    assert _cli(["benchmark", "compare", "--lock", lock_path, "--bootstrap-cluster", "invalid"]) == 2
    out = capsys.readouterr()
    assert out.out == ""
