"""Offline scoring CLI; deliberately independent of rendering/model dependencies."""

from __future__ import annotations

import json
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import argparse

from .evaluation import evaluate_files


def add_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--reference",
        required=True,
        help="Reference UTF-8 JSONL with id/text and optional metadata.language",
    )
    parser.add_argument(
        "--predictions", required=True, help="Prediction UTF-8 JSONL with matching id/text"
    )
    parser.add_argument(
        "--normalization",
        choices=["none", "NFC"],
        default="none",
        help="Always report raw scores; NFC additionally reports Unicode NFC scores",
    )
    parser.add_argument(
        "--word-tokenization",
        choices=["whitespace"],
        default=None,
        help="Opt in to whitespace WER; not linguistic segmentation for unspaced scripts",
    )


def run(args: argparse.Namespace) -> int:
    try:
        report = evaluate_files(
            args.reference,
            args.predictions,
            normalization=args.normalization,
            word_tokenization=args.word_tokenization,
        )
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2))
    return 0
