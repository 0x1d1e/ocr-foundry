"""`ocr-foundry doc-synth` - generate samples for the Studio Template Gallery."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import argparse


def add_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--count", type=int, default=20, help="Number of pages to generate")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic generation seed")
    parser.add_argument(
        "--workspace",
        default="./output",
        metavar="DIR",
        help="Workspace shared with ocr-foundry web",
    )
    parser.add_argument(
        "--doc-synth-dir", metavar="DIR", help="Path to the optional Doc-Synth web/ checkout"
    )


def run(args: argparse.Namespace) -> int:
    if args.count < 1:
        print("error: --count must be at least 1", file=sys.stderr)
        return 2

    from .web import doc_synth_bridge

    try:
        workspace = Path(args.workspace).expanduser().resolve()
        destination = workspace / "doc_synth"
        if destination.is_symlink() or (
            destination.exists() and (not destination.is_dir() or any(destination.iterdir()))
        ):
            raise FileExistsError(
                f"{destination} already contains data. Use a different --workspace."
            )

        doc_dir = doc_synth_bridge.resolve_doc_synth_dir(args.doc_synth_dir)
        if doc_dir is None:
            raise FileNotFoundError(
                "Doc-Synth checkout not found. Pass --doc-synth-dir to point at web/."
            )
        script = doc_dir / "src" / "cli" / "generate.ts"
        if not script.is_file():
            raise FileNotFoundError(
                f"Doc-Synth generator not found at {script}. Check --doc-synth-dir."
            )
        if shutil.which("node") is None:
            raise FileNotFoundError("Node.js binary ('node') not found on PATH.")
        command = doc_synth_bridge._find_tsx_command(doc_dir, script)
        if command is None or not (doc_dir / "node_modules").is_dir():
            raise FileNotFoundError(
                f"Doc-Synth npm dependencies or tsx missing. Run npm install in {doc_dir}."
            )
        chromium = doc_synth_bridge.find_chromium_executable()
        if chromium is None:
            raise FileNotFoundError(
                "Playwright Chromium executable not found. Install Chromium for the web/ worker."
            )

        workspace.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(prefix=".doc-synth-", dir=workspace) as staging_dir:
            staged = Path(staging_dir) / "doc_synth"
            subprocess.run(
                [
                    *command,
                    "--count",
                    str(args.count),
                    "--seed",
                    str(args.seed),
                    "--out",
                    str(staged),
                ],
                cwd=doc_dir,
                env={**os.environ, "PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH": str(chromium.absolute())},
                check=True,
            )
            metadata = json.loads((staged / "metadata.json").read_text(encoding="utf-8"))
            pages = metadata.get("pages") if isinstance(metadata, dict) else None
            if (
                not isinstance(pages, list)
                or len(pages) != args.count
                or metadata.get("count") != args.count
            ):
                raise ValueError("Doc-Synth generator produced incomplete metadata.json.")
            # A directory rename publishes atomically and cannot replace a nonempty target.
            staged.rename(destination)
    except subprocess.CalledProcessError as exc:
        print(f"error: Doc-Synth generator exited with status {exc.returncode}", file=sys.stderr)
        return 1
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    print(f"Published {args.count} Doc-Synth pages to {destination}")
    return 0
