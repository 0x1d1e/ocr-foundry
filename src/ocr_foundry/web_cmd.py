"""`ocr-foundry web` - launch the OCR Foundry Studio web server."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import argparse


def add_args(parser: argparse.ArgumentParser) -> None:
    """Register all web subcommand arguments onto *parser*."""
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        metavar="HOST",
        help="Host interface to bind (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        metavar="PORT",
        help="Port to listen on (default: 8000; 0 selects an ephemeral port)",
    )
    parser.add_argument(
        "--workspace",
        default="./output",
        metavar="DIR",
        help="Workspace directory for generated datasets, LMDBs, and doc-synth output",
    )
    parser.add_argument(
        "--doc-synth-dir",
        default=None,
        metavar="DIR",
        help="Optional path to the web/ directory containing doc_synth_worker.ts",
    )
    parser.add_argument(
        "--open",
        dest="open_browser",
        action="store_true",
        help="Open the Web UI in your default browser once the server is listening",
    )


def run(args: argparse.Namespace) -> int:
    """Entry point called by cli.py."""
    from .web.server import serve

    if args.port < 0 or args.port > 65535:
        print(f"error: invalid port {args.port}; expected 0..65535")
        return 2

    workspace = Path(args.workspace).expanduser().resolve()
    doc_synth_dir = Path(args.doc_synth_dir).expanduser().resolve() if args.doc_synth_dir else None
    if doc_synth_dir is not None and not doc_synth_dir.is_dir():
        print(f"error: doc-synth directory not found: {doc_synth_dir}")
        return 2

    from .web.frontend import prepare_frontend

    with prepare_frontend() as static_dir:
        return serve(
            static_dir=static_dir,
            host=args.host,
            port=args.port,
            workspace=workspace,
            doc_synth_dir=doc_synth_dir,
            open_browser=bool(args.open_browser),
        )
