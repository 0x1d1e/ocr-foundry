"""Frozen-benchmark CLI (freeze/verify/compare); independent of rendering dependencies."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import argparse

from .benchmark import (
    DEFAULT_LOCK,
    SPLITS,
    compare,
    format_comparison_markdown,
    freeze,
    verify,
)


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
    p.add_argument(
        "--check-near-duplicates",
        action="store_true",
        default=False,
        help="Opt-in cross-split near-duplicate line leakage detection via character n-gram Jaccard similarity",
    )
    p.add_argument(
        "--near-duplicate-threshold",
        type=float,
        default=0.8,
        help="Jaccard similarity threshold for near-duplicate detection (default: 0.8)",
    )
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
    p.add_argument(
        "--format",
        choices=["text", "json", "markdown"],
        default="text",
        help="Output format (default: text)",
    )
    p.add_argument(
        "--bootstrap-replicates",
        type=int,
        default=0,
        help="Bootstrap replicates for cluster uncertainty (default: 0, disabled)",
    )
    p.add_argument(
        "--bootstrap-seed",
        type=int,
        default=0,
        help="Random seed for bootstrap resampling (default: 0)",
    )
    p.add_argument(
        "--bootstrap-cluster",
        choices=["source_group", "document"],
        default="source_group",
        help="Cluster unit for bootstrap resampling (default: source_group)",
    )
    p.add_argument(
        "--bootstrap-confidence",
        type=float,
        default=0.95,
        help="Confidence level for bootstrap intervals (default: 0.95)",
    )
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
            report = verify(
                args.lock,
                check_near_duplicates=getattr(args, "check_near_duplicates", False),
                near_duplicate_threshold=float(getattr(args, "near_duplicate_threshold", 0.8)),
                **expected,
            )
        else:
            bootstrap = None
            if getattr(args, "bootstrap_replicates", 0) != 0:
                bootstrap = {
                    "replicates": args.bootstrap_replicates,
                    "seed": args.bootstrap_seed,
                    "cluster": args.bootstrap_cluster,
                    "confidence": args.bootstrap_confidence,
                }
            elif getattr(args, "bootstrap_confidence", 0.95) != 0.95 and not (
                0.0 < args.bootstrap_confidence < 1.0
            ):
                raise ValueError(
                    f"bootstrap confidence must be a float between 0 and 1 exclusive, got {args.bootstrap_confidence!r}"
                )
            report = compare(
                args.lock,
                splits=args.split or ["test"],
                baseline=args.baseline,
                normalization=args.normalization,
                word_tokenization=args.word_tokenization,
                bootstrap=bootstrap,
                **expected,
            )
        fmt = getattr(args, "format", "json")
        if fmt == "markdown":
            output = format_comparison_markdown(report)
        elif fmt == "text":
            # Default comparison text output: formatted JSON (same as prior runs)
            output = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
        else:  # json
            output = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(output)
    return 0
