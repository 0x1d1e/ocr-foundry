"""Text normalization policies for corpus generation and rendering."""

from __future__ import annotations

import re
import unicodedata
from argparse import BooleanOptionalAction
from dataclasses import asdict, dataclass, fields
from functools import cache
from typing import TYPE_CHECKING, Any, cast

from ._rust_accel import normalize_khmer as _normalize_khmer

if TYPE_CHECKING:
    from typing import Literal

_REMOVE_ZWSP = re.compile(r"[\u200b\u200a\u2028]")
_ELLIPSIS = re.compile(r"\.{3,}")
_SPACE_BEFORE_PUNCT = re.compile(r" +([៙៚៖!?។៕\u17d8])")
_SPACE_BEFORE_REPEAT = re.compile(r"[^\S\r\n]+ៗ")


@cache
def _load_cleanup() -> Any:
    try:
        from khmernormalizer import normalizer
    except ImportError as exc:
        raise ImportError(
            "khmernormalizer is required for text normalization. "
            "Install with: pip install khmernormalizer"
        ) from exc
    return normalizer


def _parse_fold_coeng_da(value: object) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        match value.strip().casefold():
            case "true":
                return True
            case "false":
                return False
    raise ValueError("fold_coeng_da must be true or false")


@dataclass
class NormalizerConfig:
    """Text policy and options for cleanup and Khmer syllable normalization."""

    policy: str = "legacy-khmer"  # legacy-khmer | nfc | none
    unicode_norm: str = ""
    emoji_replacement: str | None = ""
    url_replacement: str | None = ""
    remove_zwsp: bool = True

    # ftfy TextFixerConfig fields
    unescape_html: str = "auto"
    remove_terminal_escapes: bool = True
    fix_encoding: bool = True
    restore_byte_a0: bool = True
    replace_lossy_sequences: bool = True
    decode_inconsistent_utf8: bool = True
    fix_c1_controls: bool = True
    fix_latin_ligatures: bool = True
    fix_character_width: bool = True
    uncurl_quotes: bool = True
    fix_line_breaks: bool = True
    fix_surrogates: bool = True
    remove_control_chars: bool = True
    normalization: str = "NFC"
    max_decode_length: int = 1_000_000
    explain: bool = False

    # Shorthand for "apply no normalization at all"
    passthrough: bool = False

    khmer_language: str = "km"
    fold_coeng_da: bool = False

    def __post_init__(self) -> None:
        if self.policy not in {"legacy-khmer", "nfc", "none"}:
            raise ValueError("normalization policy must be legacy-khmer, nfc, or none")
        if self.khmer_language not in {"km", "xhm"}:
            raise ValueError("Khmer normalization language must be km or xhm")
        self.fold_coeng_da = _parse_fold_coeng_da(self.fold_coeng_da)

    def to_fix_text_config(self) -> Any:
        """Build a `TextFixerConfig` from this config."""
        return _load_cleanup().TextFixerConfig(
            unescape_html=self.unescape_html,
            remove_terminal_escapes=self.remove_terminal_escapes,
            fix_encoding=self.fix_encoding,
            restore_byte_a0=self.restore_byte_a0,
            replace_lossy_sequences=self.replace_lossy_sequences,
            decode_inconsistent_utf8=self.decode_inconsistent_utf8,
            fix_c1_controls=self.fix_c1_controls,
            fix_latin_ligatures=self.fix_latin_ligatures,
            fix_character_width=self.fix_character_width,
            uncurl_quotes=self.uncurl_quotes,
            fix_line_breaks=self.fix_line_breaks,
            fix_surrogates=self.fix_surrogates,
            remove_control_chars=self.remove_control_chars,
            normalization=self.normalization,
            max_decode_length=self.max_decode_length,
            explain=self.explain,
        )

    @staticmethod
    def add_args(parser: Any, *, prefix: str = "--norm-") -> None:
        """Register normalizer flags on an argparse parser.

        Args:
            parser: An `argparse.ArgumentParser` or argument group.
            prefix: Prefix for flag names (default ``--norm-``).
        """
        g = parser.add_argument_group("Text normalization")
        g.add_argument(
            f"{prefix}policy",
            choices=["legacy-khmer", "nfc", "none"],
            default=None,
            help="Normalization policy (default: legacy-khmer, or nfc with --multilingual)",
        )
        g.add_argument(
            f"{prefix}unicode-norm",
            default="",
            choices=["NFKC", "NFC", "NFD", "NFKD", "none"],
            help="Unicode normalization form. 'none' uses the cleanup default (NFKC).",
        )
        g.add_argument(
            f"{prefix}khmer-language",
            choices=["km", "xhm"],
            default="km",
            help="Khmer syllable rules: Modern Khmer (km) or Middle Khmer (xhm)",
        )
        g.add_argument(
            f"{prefix}fold-coeng-da",
            action=BooleanOptionalAction,
            default=False,
            help="Fold coeng da to coeng ta in Modern Khmer",
        )
        g.add_argument(
            f"{prefix}emoji-replacement",
            default="",
            metavar="STR",
            help="Replacement string for emoji characters (default: '' = remove)",
        )
        g.add_argument(
            f"{prefix}url-replacement",
            default="",
            metavar="STR",
            help="Replacement string for URLs (default: '' = remove)",
        )
        g.add_argument(
            f"{prefix}no-remove-zwsp",
            action="store_true",
            help="Keep zero-width spaces instead of removing them",
        )
        g.add_argument(
            f"{prefix}no-fix-encoding",
            action="store_true",
            help="Disable ftfy encoding fixes",
        )
        g.add_argument(
            f"{prefix}no-uncurl-quotes",
            action="store_true",
            help="Disable quote uncurling",
        )
        g.add_argument(
            f"{prefix}no-fix-line-breaks",
            action="store_true",
            help="Disable line break normalization",
        )
        g.add_argument(
            f"{prefix}passthrough",
            action="store_true",
            help="Skip all normalization (text passes through unchanged)",
        )

    @classmethod
    def from_args(cls, args: Any, *, prefix: str = "norm_") -> NormalizerConfig:
        """Build a `NormalizerConfig` from parsed CLI args."""

        def _get(name: str) -> Any:
            return getattr(args, f"{prefix}{name}", None)

        unicode_norm_val = _get("unicode_norm")
        if unicode_norm_val and str(unicode_norm_val).lower() == "none":
            unicode_norm_val = ""

        return cls(
            policy=_get("policy")
            or ("nfc" if getattr(args, "multilingual", False) else "legacy-khmer"),
            unicode_norm=unicode_norm_val if unicode_norm_val else "",
            emoji_replacement=_get("emoji_replacement"),
            url_replacement=_get("url_replacement"),
            remove_zwsp=not bool(_get("no_remove_zwsp")),
            fix_encoding=not bool(_get("no_fix_encoding")),
            uncurl_quotes=not bool(_get("no_uncurl_quotes")),
            fix_line_breaks=not bool(_get("no_fix_line_breaks")),
            passthrough=bool(_get("passthrough")),
            khmer_language=_get("khmer_language") or "km",
            fold_coeng_da=getattr(args, f"{prefix}fold_coeng_da", False),
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialise to a plain dict for IPC."""
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> NormalizerConfig:
        """Reconstruct from a dict."""
        known = {f.name for f in fields(cls)}
        return cls(**{key: value for key, value in d.items() if key in known})


def normalize(text: str, cfg: NormalizerConfig | None = None) -> str:
    """Normalize Khmer text.

    Args:
        text: Raw input text.
        cfg: Normalizer config. If *None*, a default `NormalizerConfig` is used.

    Returns:
        Normalized text, or the original text if `cfg.passthrough` is `True`.
    """
    if cfg is None:
        cfg = NormalizerConfig()

    if cfg.passthrough or cfg.policy == "none":
        return text
    if cfg.policy == "nfc":
        return unicodedata.normalize("NFC", text)

    # Cleanup adapted from khmernormalizer (Copyright (c) 2023 Seanghay, MIT).
    backend = _load_cleanup()
    mappings = backend.mappings
    if cfg.remove_zwsp:
        text = _REMOVE_ZWSP.sub("", text)
    text = backend.fix_text(text, config=cfg.to_fix_text_config())
    text = backend.fix_quotes(text)
    text = mappings.MULTIPLE_PUNCT_REGEX.sub(r"\1", text)
    text = backend.clean_khmer_trailing_vowels(text)
    form = cast('Literal["NFC", "NFD", "NFKC", "NFKD"]', cfg.unicode_norm or "NFKC")
    text = unicodedata.normalize(form, text)
    if cfg.emoji_replacement is not None:
        text = backend.replace_emoji(text, cfg.emoji_replacement)
    if cfg.url_replacement is not None:
        text = mappings.URL_HANDLER_REGEX.sub(cfg.url_replacement, text)
    text = text.translate(mappings.CHAR_REPLACEMENTS)
    text = mappings.UNICODE_REPLACEMENTS_REGEX.sub(
        lambda match: mappings.UNICODE_REPLACEMENTS.get(match[0], f"{match[1]}\u09cc"),
        text,
    )
    text = mappings.WHITESPACES_HANDLER_REGEX.sub(" ", text)
    text = _ELLIPSIS.sub("\u2026", text)
    text = _SPACE_BEFORE_PUNCT.sub(r"\1", text)
    text = _SPACE_BEFORE_REPEAT.sub("ៗ", text)
    return _normalize_khmer(text.strip(), cfg.khmer_language, cfg.fold_coeng_da)
