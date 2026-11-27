"""OCR Foundry - CLI entrypoint shared by `ocr-foundry` and `khocr-gen`.

Supports generate, combine, verify, view, and offline evaluate.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

from . import __version__
from .config_loader import (
    apply_config_defaults,
    load_yaml_config,
    resolve_config_path,
    validate_config_keys,
)

if TYPE_CHECKING:
    from collections.abc import Callable


CommandModule = Any  # duck-typed: has add_args(parser) and run(args) -> int


class _SubParser(argparse.ArgumentParser):
    """Subcommand parser that tracks whether its args have been lazily configured."""

    _lazy_loaded: bool = False


def _load_generate() -> CommandModule:
    from . import generate

    return generate


def _load_combine() -> CommandModule:
    from . import combine_cmd

    return combine_cmd


def _load_verify() -> CommandModule:
    from . import verify

    return verify


def _load_view() -> CommandModule:
    from . import viewer

    return viewer


def _load_evaluate() -> CommandModule:
    from . import evaluate_cmd

    return evaluate_cmd


def _load_benchmark() -> CommandModule:
    from . import benchmark_cmd

    return benchmark_cmd


def _load_layout() -> CommandModule:
    from . import layout_cmd

    return layout_cmd


def _load_web() -> CommandModule:
    from . import web_cmd

    return web_cmd


_COMMAND_LOADERS: dict[str, Callable[[], CommandModule]] = {
    "benchmark": _load_benchmark,
    "evaluate": _load_evaluate,
    "generate": _load_generate,
    "combine": _load_combine,
    "layout": _load_layout,
    "verify": _load_verify,
    "view": _load_view,
    "web": _load_web,
}

_LEAF_HELP: dict[str, str] = {
    "benchmark": "Freeze, verify and compare OCR benchmark suites from supplied predictions",
    "evaluate": "Score supplied OCR predictions against reference JSONL (offline CER/line accuracy)",
    "generate": "Generate synthetic training images from a text corpus",
    "combine": "Combine multiple generated datasets into one merged LMDB dataset",
    "layout": "Compose corpus lines into single-column page images with line annotations",
    "verify": "Visual verification of augmentation methods at fixed MIN/MAX intensity (settable via --min/--max)",
    "view": "Preview and extract images from an LMDB (.mdb) database",
    "web": "Launch the OCR Foundry Studio web UI and local API server",
}

# Commands that support -c / --config YAML loading
_CONFIG_COMMANDS: frozenset[str] = frozenset({"generate", "combine", "layout"})


def _first_positional(tokens: list[str]) -> tuple[str | None, bool]:
    """Return (first non-flag token, whether a help/version flag preceded it)."""
    help_seen = False
    for token in tokens:
        if token == "--":
            return None, help_seen
        if token in {"-h", "--help", "-v", "--version"}:
            help_seen = True
            continue
        if token.startswith("-"):
            continue
        return token, help_seen
    return None, help_seen


def _extract_command(argv: list[str]) -> str | None:
    command, _ = _first_positional(argv)
    if command is None or command not in _COMMAND_LOADERS:
        return None
    return command


def _configure_subcommand(
    command: str,
    subparser: _SubParser,
) -> None:
    if subparser._lazy_loaded:
        return

    module = _COMMAND_LOADERS[command]()
    module.add_args(subparser)
    subparser.set_defaults(func=module.run)
    subparser._lazy_loaded = True


def _pre_config(argv: list[str]) -> str | None:
    """Extract the -c/--config value from *argv* without a full parse."""
    i = 0
    while i < len(argv):
        token = argv[i]
        if token == "--":
            break
        if token in ("-c", "--config") and i + 1 < len(argv):
            return argv[i + 1]
        if token.startswith("--config="):
            return token[len("--config=") :]
        if token.startswith("-c="):
            return token[3:]
        i += 1
    return None


def _apply_config_defaults(
    command: str,
    subparser: argparse.ArgumentParser,
    argv: list[str],
) -> None:
    """Load YAML config (if any) and push values as argparse defaults."""
    if command not in _CONFIG_COMMANDS:
        return

    explicit_config = _pre_config(argv)
    # Layout historically has no automatic recipe; explicit YAML is opt-in.
    if command == "layout" and explicit_config is None:
        return
    config_path = resolve_config_path(explicit_config, command)
    if config_path is None:
        return

    try:
        cfg = load_yaml_config(config_path)
    except FileNotFoundError as exc:
        if explicit_config is not None:
            print(f"error: {exc}")
            sys.exit(2)
        return
    except Exception as exc:
        print(f"error: failed to load config {config_path}: {exc}")
        sys.exit(2)

    cfg.pop("config", None)

    if cfg:
        validate_config_keys(subparser, cfg, command)
        apply_config_defaults(subparser, cfg)
        print(f"[config] loaded: {config_path}")


def _make_parser() -> tuple[argparse.ArgumentParser, dict[str, _SubParser]]:
    # Preserve the invoked alias in usage/errors, including Windows console scripts.
    executable = Path(sys.argv[0]).name.removesuffix(".exe")
    prog = "khocr-gen" if executable == "khocr-gen" else "ocr-foundry"
    parser = argparse.ArgumentParser(
        prog=prog,
        description=(
            "OCR Foundry - synthetic OCR line generation with legacy Khmer/English "
            "and opt-in multilingual RAQM rendering, isolated augmentation, "
            "and offline evaluation."
        ),
        epilog="ocr-foundry and khocr-gen run the same CLI; install the ocr-foundry distribution (with khocr-gen alias).",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    # Existing scripts may parse the legacy command's exact version output.
    version = (
        f"khocr-gen {__version__}"
        if prog == "khocr-gen"
        else f"OCR Foundry {__version__} (ocr-foundry {__version__})"
    )
    parser.add_argument("-v", "--version", action="version", version=version)

    subparsers = parser.add_subparsers(
        dest="command", metavar="COMMAND", title="Commands", parser_class=_SubParser
    )
    subparsers.required = True

    command_parsers: dict[str, _SubParser] = {}
    for cmd_name in _COMMAND_LOADERS:
        command_parsers[cmd_name] = subparsers.add_parser(
            cmd_name,
            help=_LEAF_HELP[cmd_name],
            formatter_class=argparse.ArgumentDefaultsHelpFormatter,
        )

    return parser, command_parsers


def main(argv: list[str] | None = None) -> None:
    argv = list(sys.argv[1:] if argv is None else argv)

    parser, command_parsers = _make_parser()

    extracted = _extract_command(argv)
    if extracted is not None:
        command = extracted
        subparser = command_parsers[command]
        _configure_subcommand(command, subparser)
        _apply_config_defaults(command, subparser, argv)

    args = parser.parse_args(argv)
    if not hasattr(args, "func"):
        parser.error(f"Command '{getattr(args, 'command', None)}' was not configured.")
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
