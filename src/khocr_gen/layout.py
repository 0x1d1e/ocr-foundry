"""Page/document layout composition (Milestone 5, bounded vertical slice).

This module composes already-rendered *line* canvases into single-column pages.
It deliberately reuses the line rasterizer (``ImageRenderer``) and the normalizer
rather than inventing a second text engine, so annotation text matches the
pixels that were drawn.

Scope and hard limits
---------------------
* One column, top-to-bottom, left-aligned. No multi-column, table or RTL page
  flow yet.
* Boxes are **line-level** axis-aligned rectangles around the full rendered
  line canvas (which includes the renderer's clean padding). No word/span,
  baseline or polygon geometry is fabricated.
* Rendering is always clean (no geometric augmentation). Augmentation would
  invalidate the box-to-pixels relationship, so it must stay disabled.
* Grouping is document-disjoint: every page belongs to exactly one document,
  and a document's pages never share a page with another document.

Plain ``.txt`` corpora have no ``source_group``. Their lines form a single
synthetic document named ``__unlabeled__``. In JSONL manifests, lines with a
``source_group`` are grouped by it; lines without one are collected into the
same ``__unlabeled__`` synthetic document, kept separate from named documents.
"""

from __future__ import annotations

import json
import logging
import random
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import TYPE_CHECKING, Any

import cv2
import numpy as np

from .augmentation import write_output_image
from .corpus import load_corpus_with_stats
from .errors import InputValidationError
from .fonts import FontManager
from .rendering import ImageRenderer

if TYPE_CHECKING:
    from .config import GenerationConfig

_log = logging.getLogger("khocr_gen.layout")

SCHEMA_VERSION = 1
SYNTHETIC_DOCUMENT = "__unlabeled__"


@dataclass
class LayoutConfig:
    """Page-composition parameters (pixels)."""

    page_width: int = 1000
    page_height: int = 1400
    margin: int = 40
    line_spacing: int = 8
    max_pages_per_doc: int = 100
    seed: int = 42
    line_height: int = 48
    line_width: int | None = None
    output_format: str = "png"

    def __post_init__(self) -> None:
        if self.page_width <= 0 or self.page_height <= 0:
            raise InputValidationError("page width and height must be positive")
        if self.margin < 0:
            raise InputValidationError("margin must be non-negative")
        if 2 * self.margin >= self.page_width:
            raise InputValidationError("margin must leave a positive content width")
        if 2 * self.margin >= self.page_height:
            raise InputValidationError("margin must leave a positive content height")
        if self.line_spacing < 0:
            raise InputValidationError("line spacing must be non-negative")
        if self.max_pages_per_doc < 1:
            raise InputValidationError("max pages per document must be at least 1")
        if self.line_height <= 0:
            raise InputValidationError("line height must be positive")
        if self.line_width is not None:
            if self.line_width <= 0:
                raise InputValidationError("line width must be positive")
            if self.line_width > self.content_width:
                raise InputValidationError(
                    f"line width {self.line_width} exceeds content width {self.content_width} "
                    "(page width minus margins)"
                )
        if not self.output_format:
            raise InputValidationError("output format must be non-empty")

    @property
    def content_width(self) -> int:
        return self.page_width - 2 * self.margin

    @property
    def content_height(self) -> int:
        return self.page_height - 2 * self.margin


@dataclass
class _RenderedLine:
    """A cleanly rendered line canvas plus its source metadata."""

    text: str
    image: np.ndarray
    source_id: str | None = None
    source_group: str | None = None
    language: str | None = None
    font: str | None = None
    font_size: int | None = None


@dataclass
class _Placement:
    line: _RenderedLine
    image: np.ndarray  # possibly width-scaled copy
    x: int
    y: int
    w: int
    h: int


@dataclass
class LayoutResult:
    """Summary returned by :func:`generate_layout`."""

    output_dir: Path
    documents: int = 0
    pages_written: int = 0
    lines_written: int = 0
    rejected_lines: int = 0
    rejected_documents: int = 0
    rejection_reasons: dict[str, int] = field(default_factory=dict)
    corpus_stats: dict[str, int] = field(default_factory=dict)


def _document_key(item: str | Any) -> str:
    """Group key for a corpus item.

    Named ``source_group`` values stay distinct. Items without one share a
    single synthetic document so plain ``.txt`` corpora still produce pages.
    """
    group = getattr(item, "source_group", None)
    return group if group is not None else SYNTHETIC_DOCUMENT


def _sanitize_line_text(text: str) -> str:
    """Replace embedded tabs (labels/composition treat them as layout noise)."""
    return text.replace("\t", " ")


def _render_document(
    items: list[str | Any],
    renderer: ImageRenderer,
    *,
    multilingual: bool,
    retry_limit: int,
) -> tuple[list[_RenderedLine], Counter[str]]:
    """Render every line in a document cleanly.

    Returns ``(rendered, reason_counts)``.
    """
    rendered: list[_RenderedLine] = []
    reasons: Counter[str] = Counter()

    for item in items:
        text = _sanitize_line_text(str(item))
        if not text:
            reasons["empty_text"] += 1
            continue
        if multilingual and not renderer.eligible_font_paths(text):
            reasons["no_eligible_font"] += 1
            continue
        result = renderer.render_clean_with_meta(text, retry_limit=retry_limit)
        if result is None:
            reasons["render_failed"] += 1
            continue
        image, _target_height, meta = result
        rendered.append(
            _RenderedLine(
                text=text,
                image=image,
                source_id=getattr(item, "source_id", None),
                source_group=getattr(item, "source_group", None),
                language=getattr(item, "language", None),
                font=meta.get("font"),
                font_size=meta.get("font_size"),
            )
        )
    return rendered, reasons


def _paginate(
    rendered: list[_RenderedLine],
    layout: LayoutConfig,
) -> tuple[list[list[_Placement]], Counter[str]]:
    """Pack rendered lines into pages without clipping or dropping.

    A line wider than the content width is uniformly scaled down to fit; a line
    taller than the content height cannot be placed and is reported. Returns
    ``(pages, reason_counts)``.
    """
    content_w = layout.content_width
    content_h = layout.content_height
    bottom = layout.page_height - layout.margin

    pages: list[list[_Placement]] = []
    current: list[_Placement] = []
    reasons: Counter[str] = Counter()
    y = layout.margin

    for line in rendered:
        image = line.image
        h, w = image.shape[:2]
        if w > content_w:
            scale = content_w / w
            new_w = max(1, content_w)
            new_h = max(1, round(h * scale))
            image = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)
            w, h = new_w, new_h
        if h > content_h:
            reasons["line_too_tall"] += 1
            continue

        if current and y + h > bottom:
            pages.append(current)
            current = []
            y = layout.margin

        current.append(_Placement(line=line, image=image, x=layout.margin, y=y, w=w, h=h))
        y += h + layout.line_spacing

    if current:
        pages.append(current)
    return pages, reasons


def _write_page(
    page: list[_Placement],
    *,
    page_index: int,
    document_id: str,
    layout: LayoutConfig,
    pages_dir: Path,
    annotations: Any,
    color_mode: int,
) -> None:
    """Rasterize one page and append its annotation record."""
    if color_mode == 1:
        canvas = np.full((layout.page_height, layout.page_width), 255, dtype=np.uint8)
    else:
        canvas = np.full((layout.page_height, layout.page_width, 3), 255, dtype=np.uint8)

    line_records: list[dict[str, Any]] = []
    for order, placement in enumerate(page):
        x, y, w, h = placement.x, placement.y, placement.w, placement.h
        canvas[y : y + h, x : x + w] = placement.image

        record: dict[str, Any] = {
            "reading_order": order,
            "text": placement.line.text,
            "box": {"x": x, "y": y, "w": w, "h": h},
            "font": placement.line.font,
            "font_size": placement.line.font_size,
        }
        if placement.line.source_id is not None:
            record["source_id"] = placement.line.source_id
        if placement.line.source_group is not None:
            record["source_group"] = placement.line.source_group
        if placement.line.language is not None:
            record["language"] = placement.line.language
        line_records.append(record)

    page_id = f"page_{page_index:06d}"
    image_rel = f"pages/{page_id}.{layout.output_format}"
    write_ok = write_output_image(
        pages_dir / f"{page_id}.{layout.output_format}",
        canvas,
        fmt=layout.output_format,
    )
    if not write_ok:
        raise RuntimeError(f"failed to write page image: {pages_dir / f'{page_id}.{layout.output_format}'}")

    annotations.write(
        json.dumps(
            {
                "schema_version": SCHEMA_VERSION,
                "page_id": page_id,
                "image": image_rel,
                "width": layout.page_width,
                "height": layout.page_height,
                "document_id": document_id,
                "lines": line_records,
            },
            ensure_ascii=False,
        )
        + "\n"
    )


def generate_layout(
    corpus_path: str | Path,
    output_dir: str | Path,
    gen_cfg: GenerationConfig,
    layout: LayoutConfig,
    *,
    min_length: int = 1,
    max_length: int = 260,
    max_lines: int = 0,
    retry_limit: int = 10,
    verbose: bool = True,
) -> LayoutResult:
    """Render a corpus and compose single-column pages with annotations.

    Determinism: the module-level ``random`` is seeded from ``layout.seed``
    before any font selection, so an identical corpus/config/seed reproduces
    identical page images and annotations.
    """
    corpus_path = Path(corpus_path)
    output_dir = Path(output_dir)

    random.seed(layout.seed)

    items, corpus_stats = load_corpus_with_stats(
        corpus_path,
        min_length=min_length,
        max_length=max_length,
        max_lines=max_lines,
        normalizer=gen_cfg.normalizer,
    )
    if verbose:
        print(f"  Layout corpus: {corpus_path} -> {len(items)} passing line(s)")
        print(
            "  Filtered: "
            f"too_short={corpus_stats['too_short']} too_long={corpus_stats['too_long']} "
            f"malformed={corpus_stats['malformed']} separator={corpus_stats['separator']} "
            f"blank={corpus_stats['blank']}"
        )

    # Group by document, deterministic order.
    groups: dict[str, list[str | Any]] = {}
    for item in items:
        groups.setdefault(_document_key(item), []).append(item)

    output_dir.mkdir(parents=True, exist_ok=True)
    pages_dir = output_dir / "pages"
    pages_dir.mkdir(exist_ok=True)
    annotations_path = output_dir / "annotations.jsonl"

    font_manager = FontManager(
        language=gen_cfg.language,
        fonts_dir=gen_cfg.fonts_dir,
        verbose=False,
        multilingual=gen_cfg.multilingual,
        font_pool=gen_cfg.font_pool,
    )
    renderer = ImageRenderer(font_manager, gen_cfg)

    result = LayoutResult(
        output_dir=output_dir,
        documents=len(groups),
        rejection_reasons={},
        corpus_stats=dict(corpus_stats),
    )
    reasons: Counter[str] = Counter()
    page_index = 0

    with annotations_path.open("w", encoding="utf-8") as annotations:
        for document_id in sorted(groups):
            doc_items = groups[document_id]
            rendered, render_reasons = _render_document(
                doc_items,
                renderer,
                multilingual=gen_cfg.multilingual,
                retry_limit=retry_limit,
            )
            reasons.update(render_reasons)

            pages, paginate_reasons = _paginate(rendered, layout)
            reasons.update(paginate_reasons)

            if len(pages) > layout.max_pages_per_doc:
                result.rejected_documents += 1
                reasons["document_too_many_pages"] += 1
                _log.warning(
                    "Skipping document %r: %d pages exceeds --max-pages-per-doc=%d",
                    document_id,
                    len(pages),
                    layout.max_pages_per_doc,
                )
                continue

            doc_lines_written = 0
            for page in pages:
                _write_page(
                    page,
                    page_index=page_index,
                    document_id=document_id,
                    layout=layout,
                    pages_dir=pages_dir,
                    annotations=annotations,
                    color_mode=int(gen_cfg.color_mode),
                )
                page_index += 1
                doc_lines_written += len(page)

            result.pages_written += len(pages)
            result.lines_written += doc_lines_written

    result.rejected_lines = len(items) - result.lines_written
    result.rejection_reasons = dict(sorted(reasons.items()))

    if verbose:
        print(
            f"  Layout: {result.documents} document(s), {result.pages_written} page(s), "
            f"{result.lines_written} line(s) placed, {result.rejected_lines} line(s) rejected, "
            f"{result.rejected_documents} document(s) rejected"
        )
        if result.rejection_reasons:
            print(f"  Rejection reasons: {result.rejection_reasons}")

    return result
