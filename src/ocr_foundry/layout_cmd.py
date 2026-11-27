"""`ocr-foundry layout` - compose pages with geometry-preserving affine transforms."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from .config import GenerationConfig
from .errors import InputValidationError, OcrFoundryError
from .layout import LayoutConfig, generate_layout
from .normalizer import NormalizerConfig

if TYPE_CHECKING:
    import argparse


def add_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("-c", "--config", default=None, metavar="FILE", help="Layout YAML configuration")
    g_corpus = parser.add_argument_group("Corpus")
    g_corpus.add_argument(
        "--corpus",
        default="corpus/corpus.txt",
        metavar="FILE",
        help="UTF-8 plain-text corpus or .jsonl manifest (auto-detected by extension)",
    )
    g_corpus.add_argument(
        "--fonts",
        default="fonts/",
        metavar="DIR",
        help="Root fonts directory (same layout as the generate command)",
    )
    g_corpus.add_argument(
        "--min-length",
        type=int,
        default=1,
        metavar="N",
        help="Drop lines shorter than N characters after normalization",
    )
    g_corpus.add_argument(
        "--max-length",
        type=int,
        default=260,
        metavar="N",
        help="Drop lines longer than N characters after normalization",
    )
    g_corpus.add_argument(
        "--lines",
        type=int,
        default=0,
        metavar="N",
        help="Use at most N lines (0 = all)",
    )

    g_page = parser.add_argument_group("Page composition")
    g_page.add_argument(
        "--output",
        default="layout",
        metavar="DIR",
        help="Output directory (pages/ and annotations.jsonl). Must be absent or empty",
    )
    g_page.add_argument("--page-width", type=int, default=1000, metavar="PX")
    g_page.add_argument("--page-height", type=int, default=1400, metavar="PX")
    g_page.add_argument(
        "--page-scale",
        type=float,
        default=1.0,
        metavar="FACTOR",
        help="Positive finite page scale, applied before rotation (default: 1)",
    )
    g_page.add_argument(
        "--page-rotation",
        type=float,
        default=0.0,
        metavar="DEGREES",
        help="Finite signed page rotation; positive is visually counterclockwise (default: 0)",
    )
    g_page.add_argument(
        "--page-flip",
        choices=["none", "horizontal", "vertical", "both"],
        default="none",
        help="Page flip mode applied after rotation and crop (default: none)",
    )
    g_page.add_argument(
        "--page-scale-range",
        type=float,
        nargs=2,
        metavar=("MIN", "MAX"),
        default=None,
        help="Sample page scale uniformly in [MIN, MAX] per page",
    )
    g_page.add_argument(
        "--page-rotation-range",
        type=float,
        nargs=2,
        metavar=("MIN", "MAX"),
        default=None,
        help="Sample page rotation uniformly in [MIN, MAX] degrees per page",
    )
    g_page.add_argument(
        "--page-crop",
        type=int,
        nargs=4,
        metavar=("X", "Y", "W", "H"),
        help="Integer crop inside the expanded rotated page; must retain all line canvases and ink",
    )
    g_page.add_argument(
        "--page-perspective",
        type=float,
        nargs=8,
        metavar=("TLX", "TLY", "TRX", "TRY", "BRX", "BRY", "BLX", "BLY"),
        help="Eight corner offsets (px) of the expanded rotated page, TL TR BR BL; each within 10%% of "
        "the smaller expanded page dimension; absent or all zeros is a no-op",
    )
    g_page.add_argument(
        "--page-elastic-amplitude",
        type=float,
        default=0.0,
        metavar="PX",
        help="Seeded 5x5 piecewise-affine mesh displacement bound in px (default: 0 = off; "
        "at most 10%% of the smaller mesh cell)",
    )
    g_page.add_argument(
        "--page-contrast",
        type=float,
        default=1.0,
        metavar="FACTOR",
        help="Photometric contrast 255-FACTOR*(255-pixel), within [0.75, 1] (default: 1 = off)",
    )
    g_page.add_argument(
        "--page-noise",
        type=int,
        default=0,
        metavar="N",
        help="Seeded per-pixel uniform integer noise in [-N, N], N within 0..8 (default: 0 = off)",
    )
    g_page.add_argument(
        "--margin",
        type=int,
        default=40,
        metavar="PX",
        help="Content margin on every side",
    )
    g_page.add_argument(
        "--line-spacing",
        type=int,
        default=8,
        metavar="PX",
        help="Vertical gap between successive line boxes",
    )
    g_page.add_argument(
        "--columns",
        type=int,
        default=1,
        metavar="N",
        help="Number of page columns; content width is split across them with --column-gap between (default: 1)",
    )
    g_page.add_argument(
        "--column-gap",
        type=int,
        default=20,
        metavar="PX",
        help="Gap in pixels between adjacent columns (never part of the outer margins) (default: 20)",
    )
    g_page.add_argument(
        "--page-direction",
        choices=["ltr", "rtl"],
        default="ltr",
        help="Physical column emission order: left-to-right or right-to-left; reading order always follows logical columns (default: ltr)",
    )
    g_page.add_argument("--include-words", action="store_true",
                        help="Annotate explicit Unicode-whitespace tokens from positioned RAQM glyphs")
    g_page.add_argument("--writing-mode", choices=["horizontal-tb", "vertical-rl", "vertical-lr"],
                        default="horizontal-tb", help="Native text shaping and line flow direction")
    g_page.add_argument("--enable-tables", action="store_true", help="Fill a table with corpus lines")
    g_page.add_argument("--table-rows", type=int, default=3, help="Maximum rows per table page")
    g_page.add_argument("--table-columns", "--table-cols", dest="table_columns", type=int, default=3)
    g_page.add_argument("--table-border-width", type=int, default=1)
    g_page.add_argument("--table-padding", type=int, default=6)
    g_page.add_argument(
        "--include-baseline",
        action="store_true",
        help="Add a heuristic per-line baseline (row of heaviest ink) to each line annotation",
    )
    g_page.add_argument(
        "--include-polygon",
        action="store_true",
        help="Add a heuristic per-line ink bounding-box polygon to each line annotation",
    )
    g_page.add_argument(
        "--hierarchy",
        action="store_true",
        help="Add page-level blocks/spans hierarchy (blocks group spans by column via line_orders indices)",
    )
    g_page.add_argument(
        "--max-pages-per-doc",
        type=int,
        default=100,
        metavar="N",
        help="Safety cap; a document needing more pages is skipped and reported",
    )
    g_page.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Seed for font selection; identical seed/config reproduces annotations",
    )
    g_page.add_argument(
        "--width",
        type=int,
        default=None,
        metavar="PX",
        help="Optional fixed rendered line width (must fit the content width)",
    )
    g_page.add_argument(
        "--line-height",
        type=int,
        default=48,
        metavar="PX",
        help="Rendered line canvas height before page composition",
    )
    g_page.add_argument(
        "--color-mode",
        type=int,
        choices=[1, 3],
        default=1,
        metavar="{1,3}",
        help="1 = grayscale, 3 = RGB page/line images",
    )

    g_render = parser.add_argument_group("Rendering / multilingual")
    g_render.add_argument(
        "--multilingual",
        action="store_true",
        help="Use RAQM whole-line shaping and exhaustive font coverage selection",
    )
    g_render.add_argument(
        "--language",
        default="mixed",
        help="Corpus language tag and legacy font-pool alias",
    )
    g_render.add_argument(
        "--font-pool",
        default=None,
        help="Restrict to a named fonts subdirectory",
    )
    g_render.add_argument(
        "--direction",
        choices=["auto", "ltr", "rtl"],
        default="auto",
        help="Horizontal base direction in multilingual mode",
    )
    g_render.add_argument(
        "--shaping-language",
        default=None,
        help="Optional BCP-47 shaping language in multilingual mode",
    )
    g_render.add_argument("--cluster-font-fallback", action="store_true",
                          help="Shape with font ranges when no single font covers the line")

    NormalizerConfig.add_args(parser)


def _build_generation_config(args: argparse.Namespace) -> GenerationConfig:
    """Build a clean (no-augmentation) renderer config from layout flags."""
    return GenerationConfig(
        image_height=args.line_height,
        image_width=args.width,
        color_mode=args.color_mode,
        fonts_dir=str(args.fonts),
        language=args.language,
        multilingual=args.multilingual,
        font_pool=args.font_pool,
        direction=args.direction,
        shaping_language=args.shaping_language,
        cluster_font_fallback=args.cluster_font_fallback,
        normalizer=NormalizerConfig.from_args(args),
        mixed_font_prob=0.0,
        clean_prob=0.0,
        line_height_mode="fixed",
        font_size_mode="fixed",
        vertical_padding_mode="fixed",
        bg_color_mode="default",
    )


def run(args: argparse.Namespace) -> int:
    corpus_path = Path(args.corpus)
    fonts_dir = Path(args.fonts)
    output_dir = Path(args.output)

    if not corpus_path.exists():
        print(f"Corpus file not found: {corpus_path}")
        return 2
    if not fonts_dir.exists():
        print(f"Fonts directory not found: {fonts_dir}")
        return 2

    try:
        gen_cfg = _build_generation_config(args)
        layout_cfg = LayoutConfig(
            page_width=args.page_width,
            page_height=args.page_height,
            margin=args.margin,
            line_spacing=args.line_spacing,
            max_pages_per_doc=args.max_pages_per_doc,
            seed=args.seed,
            line_height=args.line_height,
            line_width=args.width,
            columns=args.columns,
            column_gap=args.column_gap,
            page_direction=args.page_direction,
            include_baseline=args.include_baseline,
            include_polygon=args.include_polygon,
            hierarchy=args.hierarchy,
            include_words=args.include_words,
            writing_mode=args.writing_mode,
            enable_tables=args.enable_tables,
            table_rows=args.table_rows,
            table_columns=args.table_columns,
            table_border_width=args.table_border_width,
            table_padding=args.table_padding,
            page_scale=args.page_scale,
            page_rotation=args.page_rotation,
            page_flip=args.page_flip,
            page_scale_range=tuple(args.page_scale_range) if args.page_scale_range is not None else None,
            page_rotation_range=tuple(args.page_rotation_range) if args.page_rotation_range is not None else None,
            page_crop=tuple(args.page_crop) if args.page_crop is not None else None,
            page_perspective=tuple(args.page_perspective)
            if args.page_perspective is not None
            else None,
            page_elastic_amplitude=args.page_elastic_amplitude,
            page_contrast=args.page_contrast,
            page_noise=args.page_noise,
        )
    except (TypeError, ValueError, InputValidationError) as exc:
        print(f"error: {exc}")
        return 2

    print("\n" + "=" * 70)
    print("  Page Layout Composition")
    print("=" * 70)

    try:
        result = generate_layout(
            corpus_path=corpus_path,
            output_dir=output_dir,
            gen_cfg=gen_cfg,
            layout=layout_cfg,
            min_length=args.min_length,
            max_length=args.max_length,
            max_lines=args.lines,
        )
    except FileExistsError as exc:
        print(f"error: {exc}")
        return 1
    except (OSError, ValueError, RuntimeError, OcrFoundryError) as exc:
        print(f"error: {exc}")
        return 2

    if result.pages_written == 0:
        print(
            "error: no pages were generated "
            f"(loaded {result.corpus_stats.get('passing', 0)} line(s), "
            f"{result.rejected_lines} rejected, {result.rejected_documents} document(s) rejected)"
        )
        return 2

    print(f"\n  Output: {output_dir}")
    print(f"  Annotations: {output_dir / 'annotations.jsonl'}")
    print("=" * 70 + "\n")
    return 0
