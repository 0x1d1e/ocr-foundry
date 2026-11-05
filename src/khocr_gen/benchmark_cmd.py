"""Frozen-benchmark CLI (freeze/verify/compare); independent of rendering dependencies."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import argparse

from .benchmark import DEFAULT_LOCK, SPLITS, compare, freeze, verify


def _expectations(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--expect-dataset-fingerprint", help="Fail unless the dataset matches")
    parser.add_argument("--expect-suite-fingerprint", help="Fail unless dataset+runs match")


def add_args(parser: argparse.ArgumentParser) -> None:
    sub = parser.add_subparsers(dest="benchmark_command", metavar="ACTION", required=True)
    p = sub.add_parser("freeze", help="Validate a manifest and write a new lock beside it")
    p.add_argument("--manifest", required=True, help="Suite manifest JSON; its directory is root")
    p.add_argument("--lock", default=DEFAULT_LOCK, help="New lock path relative to the root")
    p = sub.add_parser("verify", help="Verify a lock against its files and leakage rules")
    p.add_argument("--lock", required=True)
    _expectations(p)
    p = sub.add_parser("compare", help="Verify, then score all named runs on frozen references")
    p.add_argument("--lock", required=True)
    p.add_argument(
        "--split",
        action="append",
        choices=SPLITS,
        help="Split to score (repeatable); default: test",
    )
    p.add_argument("--baseline", help="Baseline run name (default: the only baseline-role run)")
    p.add_argument("--normalization", choices=["none", "NFC"], default="none")
    p.add_argument("--word-tokenization", choices=["whitespace"], default=None)
    _expectations(p)


def run(args: argparse.Namespace) -> int:
    expected = {
        "expect_dataset_fingerprint": getattr(args, "expect_dataset_fingerprint", None),
        "expect_suite_fingerprint": getattr(args, "expect_suite_fingerprint", None),
    }
    try:
        if args.benchmark_command == "freeze":
            report = freeze(args.manifest, args.lock)
        elif args.benchmark_command == "verify":
            report = verify(args.lock, **expected)
        else:
            report = compare(
                args.lock,
                splits=args.split or ["test"],
                baseline=args.baseline,
                normalization=args.normalization,
                word_tokenization=args.word_tokenization,
                **expected,
            )
        output = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(output)
    return 0
