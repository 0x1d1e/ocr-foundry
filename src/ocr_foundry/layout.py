"""Page/document layout composition (Milestone 5, bounded vertical slice).

This module composes already-rendered *line* canvases into single-column pages.
It deliberately reuses the line rasterizer (``ImageRenderer``) and the normalizer
rather than inventing a second text engine, so annotation text matches the
pixels that were drawn.

Scope and hard limits
---------------------
* One or more columns, top-to-bottom. Column gap sits between columns, never in
  the outer margins. `page_direction=rtl` reverses physical column emission
  order; reading order always follows the logical column sequence
  (top-to-bottom within a column, then the next column).
* Boxes are **line-level** axis-aligned rectangles around the full rendered
  line canvas (which includes the renderer's clean padding). No word/span,
  baseline or polygon geometry is fabricated unless the corresponding flag is
  set.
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

import errno
import json
import logging
import math
import os
import random
import stat
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TYPE_CHECKING, Any

import cv2
import numpy as np

from .augmentation import write_output_image
from .corpus import load_corpus_with_stats
from .errors import InputValidationError
from .fonts import FontManager
from .layout_degradation import (
    apply_photometric,
    stream_bytes,
    stream_key,
    validate_photometric,
)
from .layout_degradation import provenance as degradation_provenance
from .layout_transform import plan_page_transform
from .layout_warp import plan_page_warp, validate_elastic_amplitude, validate_perspective
from .rendering import ImageRenderer

if TYPE_CHECKING:
    from .config import GenerationConfig

_log = logging.getLogger("ocr_foundry.layout")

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

    # Multi-column geometry
    columns: int = 1
    column_gap: int = 20
    page_direction: str = "ltr"

    # Optional per-line / page geometry annotations
    include_baseline: bool = False
    include_polygon: bool = False
    hierarchy: bool = False
    include_words: bool = False
    writing_mode: str = "horizontal-tb"
    enable_tables: bool = False
    table_rows: int = 3
    table_columns: int = 3
    table_border_width: int = 1
    table_padding: int = 6

    # Fixed page transforms; independent of line augmentation and its RNG.
    page_scale: float = 1.0
    page_rotation: float = 0.0
    page_crop: tuple[int, int, int, int] | None = None
    page_flip: str = "none"

    # Transform sampling ranges (sampled deterministically per page).
    page_scale_range: tuple[float, float] | None = None
    page_rotation_range: tuple[float, float] | None = None

    # Contract v4: perspective, seeded elastic mesh, pointwise photometric degradation.
    page_perspective: tuple[float, ...] | None = None
    page_elastic_amplitude: float = 0.0
    page_contrast: float = 1.0
    page_noise: int = 0
    def __post_init__(self) -> None:
        if self.writing_mode not in {"horizontal-tb", "vertical-rl", "vertical-lr"}:
            raise InputValidationError("invalid writing_mode; use horizontal-tb, vertical-rl, or vertical-lr")
        for name in ("table_rows", "table_columns"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise InputValidationError(f"{name} must be a positive integer")
        for name in ("table_border_width", "table_padding"):
            value = getattr(self, name)
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise InputValidationError(f"{name} must be a non-negative integer")
        if self.enable_tables:
            inset = 2 * (self.table_padding + self.table_border_width)
            if self.content_width // self.table_columns <= inset or self.content_height <= inset:
                raise InputValidationError("table borders/padding must leave positive cell content area")
        if self.include_words or self.writing_mode != "horizontal-tb":
            from .layout_shaping import require_layout_shaper
            require_layout_shaper()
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
        if self.columns < 1:
            raise InputValidationError("columns must be at least 1")
        if self.column_gap < 0:
            raise InputValidationError("column gap must be non-negative")
        if self.page_direction not in {"ltr", "rtl"}:
            raise InputValidationError("page direction must be 'ltr' or 'rtl'")
        if self.line_width is not None:
            if self.line_width <= 0:
                raise InputValidationError("line width must be positive")
            if self.line_width > self.column_width:
                raise InputValidationError(
                    f"line width {self.line_width} exceeds column width {self.column_width} "
                    "(content width minus column gaps, divided across columns)"
                )
        if not self.output_format:
            raise InputValidationError("output format must be non-empty")
        if self.page_flip not in {"none", "horizontal", "vertical", "both"}:
            raise InputValidationError(
                f"invalid page_flip {self.page_flip!r}; must be 'none', 'horizontal', 'vertical', or 'both'"
            )
        if self.page_scale_range is not None:
            if len(self.page_scale_range) != 2:
                raise InputValidationError("page_scale_range must be a tuple of (min, max)")
            s_min, s_max = self.page_scale_range
            if not (math.isfinite(s_min) and math.isfinite(s_max) and s_min > 0 and s_max >= s_min):
                raise InputValidationError("page_scale_range values must be positive, finite, and min <= max")
        if self.page_rotation_range is not None:
            if len(self.page_rotation_range) != 2:
                raise InputValidationError("page_rotation_range must be a tuple of (min, max)")
            r_min, r_max = self.page_rotation_range
            if not (math.isfinite(r_min) and math.isfinite(r_max) and r_max >= r_min):
                raise InputValidationError("page_rotation_range values must be finite and min <= max")
        self.page_perspective = validate_perspective(self.page_perspective)
        self.page_elastic_amplitude = validate_elastic_amplitude(self.page_elastic_amplitude)
        validate_photometric(self.page_contrast, self.page_noise)
        if self.v4_enabled:
            # Fixed-parameter validation (sizes, bounds, crop); mesh draws are per page.
            self.plan_transform("page_000000")
        elif self.transform_enabled:
            scale, rot = self.resolve_transform_params("page_000000")
            plan_page_transform(
                self.page_width,
                self.page_height,
                scale,
                rot,
                self.page_crop,
                flip=self.page_flip,
            )
    def resolve_transform_params(self, page_id: str) -> tuple[float, float]:
        """Resolve (scale, rotation) for a page, sampling uniformly if ranges are configured."""
        scale = self.page_scale
        rotation = self.page_rotation
        if self.page_scale_range is not None or self.page_rotation_range is not None:
            key = stream_key(self.seed, page_id, "transform_sampling")
            data = stream_bytes(key, 16)
            u1, u2 = np.frombuffer(data, "<u8")
            f1 = float(u1) / float(2**64 - 1)
            f2 = float(u2) / float(2**64 - 1)
            if self.page_scale_range is not None:
                s_min, s_max = self.page_scale_range
                scale = s_min + f1 * (s_max - s_min)
            if self.page_rotation_range is not None:
                r_min, r_max = self.page_rotation_range
                rotation = r_min + f2 * (r_max - r_min)
        return scale, rotation

    @property
    def affine_enabled(self) -> bool:
        """Keep historical output for identity defaults, including full turns."""
        return (
            self.page_scale != 1.0
            or self.page_rotation % 360 != 0
            or self.page_crop is not None
            or self.page_flip != "none"
            or self.page_scale_range is not None
            or self.page_rotation_range is not None
        )

    @property
    def v4_enabled(self) -> bool:
        """Any effective v4 option selects contract v4; affine-only output stays v3."""
        return (
            self.page_perspective is not None
            or self.page_elastic_amplitude != 0
            or self.page_contrast != 1.0
            or self.page_noise != 0
        )

    @property
    def transform_enabled(self) -> bool:
        """True for the v3 geometry conventions (affine or any v4 option)."""
        return self.affine_enabled or self.v4_enabled

    def plan_transform(self, page_id: str):
        """Plan this page's v4 geometry; the page id keys the elastic mesh stream."""
        scale, rotation = self.resolve_transform_params(page_id)
        return plan_page_warp(
            self.page_width,
            self.page_height,
            scale,
            rotation,
            self.page_crop,
            self.page_perspective,
            self.page_elastic_amplitude,
            flip=self.page_flip,
            seed=self.seed,
            page_id=page_id,
        )
    @property
    def content_width(self) -> int:
        return self.page_width - 2 * self.margin

    @property
    def content_height(self) -> int:
        return self.page_height - 2 * self.margin

    @property
    def column_width(self) -> int:
        """Usable width of a single column, gaps excluded from outer margins."""
        total_gap = self.column_gap * (self.columns - 1)
        remaining = self.content_width - total_gap
        return max(1, remaining // self.columns)

    @property
    def geometry_extended(self) -> bool:
        """True when any new geometry flag departs from the single-column LTR default."""
        return (
            self.columns > 1
            or self.page_direction == "rtl"
            or self.include_baseline
            or self.include_polygon
            or self.hierarchy
            or self.include_words
            or self.writing_mode != "horizontal-tb"
            or self.enable_tables
        )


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
    words: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class _Placement:
    line: _RenderedLine
    image: np.ndarray  # possibly width-scaled copy
    x: int
    y: int
    w: int
    h: int
    table: dict[str, Any] | None = None
    cell: dict[str, Any] | None = None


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
    layout: LayoutConfig | None = None,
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
        if multilingual and not renderer.is_line_eligible(text):
            reasons["no_eligible_font"] += 1
            continue
        if layout is not None and (layout.include_words or layout.writing_mode != "horizontal-tb"):
            from .layout_shaping import render_positioned
            result = render_positioned(renderer, text, layout.writing_mode, layout.include_words, retry_limit)
        else:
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
                words=meta.get("words", []),
            )
        )
    return rendered, reasons


def _ink_mask(image: np.ndarray, threshold: int = 128) -> np.ndarray:
    """Boolean mask of dark (ink) pixels on a clean rendered line canvas.

    Grayscale images are used directly; RGB images are reduced to their first
    channel (the clean rasterizer draws neutral dark text on a light background,
    so any channel suffices).
    """
    gray = image if image.ndim == 2 else image[..., 0]
    return gray < threshold


def _baseline_offset(mask: np.ndarray) -> int | None:
    """Row offset (relative to the canvas top) of the heaviest ink band.

    Heuristic: the horizontal projection peak of the ink mask approximates the
    line baseline on which most glyphs sit. Returns ``None`` when no ink is
    present.
    """
    if not mask.any():
        return None
    row_counts = mask.sum(axis=1)
    return int(np.argmax(row_counts))


def _polygon_from_mask(mask: np.ndarray) -> list[list[int]] | None:
    """Clockwise bounding-box polygon of the ink mask, origin top-left, y down.

    Returns the four corners ``[x0, y0], [x1, y0], [x1, y1], [x0, y1]`` of the
    ink bounding box, or ``None`` when no ink is present.
    """
    if not mask.any():
        return None
    rows = np.flatnonzero(mask.any(axis=1))
    cols = np.flatnonzero(mask.any(axis=0))
    y0, y1 = int(rows[0]), int(rows[-1])
    x0, x1 = int(cols[0]), int(cols[-1])
    return [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]


def _fit_image(image: np.ndarray, width: int, height: int) -> np.ndarray:
    h, w = image.shape[:2]
    scale = min(1.0, width / w, height / h)
    if scale == 1:
        return image
    return cv2.resize(image, (max(1, min(width, round(w * scale))),
                              max(1, min(height, round(h * scale)))), interpolation=cv2.INTER_AREA)


def _rect(x: float, y: float, w: float, h: float) -> list[list[float]]:
    return [[x, y], [x+w, y], [x+w, y+h], [x, y+h]]


def _box(polygon: list[list[float]]) -> dict[str, int]:
    x0, y0 = (math.floor(min(p[i] for p in polygon)) for i in (0, 1))
    x1, y1 = (math.ceil(max(p[i] for p in polygon)) for i in (0, 1))
    return {"x": x0, "y": y0, "w": x1-x0, "h": y1-y0}


def _paginate_vertical(rendered: list[_RenderedLine], layout: LayoutConfig) -> list[list[list[_Placement]]]:
    pages = []
    current = []
    used = 0
    for line in rendered:
        image = _fit_image(line.image, layout.content_width, layout.content_height)
        h, w = image.shape[:2]
        if current and used + w > layout.content_width:
            pages.append([current])
            current, used = [], 0
        x = (layout.page_width-layout.margin-used-w if layout.writing_mode == "vertical-rl"
             else layout.margin+used)
        current.append(_Placement(line, image, x, layout.margin, w, h))
        used += w + layout.line_spacing
    if current:
        pages.append([current])
    return pages


def _paginate_tables(rendered: list[_RenderedLine], layout: LayoutConfig) -> list[list[list[_Placement]]]:
    pages = []
    cursor = 0
    inset = layout.table_padding + layout.table_border_width
    edges = [layout.margin + c * layout.content_width // layout.table_columns
             for c in range(layout.table_columns + 1)]
    while cursor < len(rendered):
        table: dict[str, Any] = {"cells": [], "line_orders": []}
        placements = []
        y = layout.margin
        for row in range(layout.table_rows):
            chunk = rendered[cursor:cursor+layout.table_columns]
            if not chunk:
                break
            fitted = []
            for index, line in enumerate(chunk):
                col = layout.table_columns-1-index if layout.page_direction == "rtl" else index
                image = _fit_image(line.image, edges[col+1]-edges[col]-2*inset,
                                   layout.content_height-2*inset)
                fitted.append((col, line, image))
            row_h = max(image.shape[0] for _, _, image in fitted) + 2*inset
            if placements and y + row_h > layout.page_height-layout.margin:
                break
            for col in range(layout.table_columns):
                cell = {"row": row, "col": col, "row_span": 1, "col_span": 1,
                        "polygon": _rect(edges[col], y, edges[col+1]-edges[col], row_h),
                        "line_orders": []}
                cell["box"] = _box(cell["polygon"])
                table["cells"].append(cell)
            for col, line, image in fitted:
                cell = table["cells"][-layout.table_columns+col]
                h, w = image.shape[:2]
                placements.append(_Placement(line, image, edges[col]+inset, y+inset, w, h, table, cell))
            cursor += len(chunk)
            y += row_h
        table["polygon"] = _rect(layout.margin, layout.margin, layout.content_width, y-layout.margin)
        table["box"] = _box(table["polygon"])
        pages.append([placements])
    return pages


def _paginate(
    rendered: list[_RenderedLine],
    layout: LayoutConfig,
) -> tuple[list[list[list[_Placement]]], Counter[str]]:
    """Pack rendered lines into column-flowing pages without clipping or dropping.

    Lines flow top-to-bottom within a logical column; when a column is full the
    flow continues at the top of the next logical column, and when every column
    on a page is full a new page begins. Physical column emission order follows
    ``layout.page_direction`` (LTR left-to-right, RTL right-to-left) while
    reading order always follows the logical column sequence.

    A line wider than a column is uniformly scaled down to fit; a line taller
    than the content height cannot be placed and is reported. Returns
    ``(pages, reason_counts)`` where each page is a list of columns and each
    column is a list of placements in logical fill order.
    """
    if layout.enable_tables:
        return _paginate_tables(rendered, layout), Counter()
    if layout.writing_mode != "horizontal-tb":
        return _paginate_vertical(rendered, layout), Counter()
    content_h = layout.content_height
    bottom = layout.page_height - layout.margin
    col_w = layout.column_width
    gap = layout.column_gap
    columns = layout.columns

    # Physical x offset of each logical column; RTL reverses emission order.
    if layout.page_direction == "rtl":
        col_x = [layout.margin + (columns - 1 - c) * (col_w + gap) for c in range(columns)]
    else:
        col_x = [layout.margin + c * (col_w + gap) for c in range(columns)]

    pages: list[list[list[_Placement]]] = []
    current_page: list[list[_Placement]] = []
    current_column: list[_Placement] = []
    reasons: Counter[str] = Counter()
    col_index = 0
    y = layout.margin

    for line in rendered:
        image = line.image
        h, w = image.shape[:2]
        if w > col_w:
            scale = col_w / w
            new_w = max(1, col_w)
            new_h = max(1, round(h * scale))
            image = cv2.resize(image, (new_w, new_h), interpolation=cv2.INTER_AREA)
            w, h = new_w, new_h
        if h > content_h:
            reasons["line_too_tall"] += 1
            continue

        # Advance columns/pages until the line fits at the top of a column.
        while True:
            if y + h <= bottom:
                current_column.append(
                    _Placement(
                        line=line,
                        image=image,
                        x=col_x[col_index],
                        y=y,
                        w=w,
                        h=h,
                    )
                )
                y += h + layout.line_spacing
                break
            # Current column is full: close it and move to the next.
            if current_column:
                current_page.append(current_column)
            current_column = []
            col_index += 1
            y = layout.margin
            if col_index >= columns:
                # Page is full: close it and start a fresh page.
                if current_page:
                    pages.append(current_page)
                current_page = []
                col_index = 0

    if current_column:
        current_page.append(current_column)
    if current_page:
        pages.append(current_page)
    return pages, reasons


def _write_page(
    page: list[list[_Placement]],
    *,
    page_index: int,
    document_id: str,
    layout: LayoutConfig,
    pages_dir: Path,
    annotations: Any,
    color_mode: int,
) -> None:
    """Rasterize one page (list of logical columns) and append its annotation record.

    Reading order follows the logical column sequence: top-to-bottom within a
    column, then the next column. Physical x positions already encode the
    ``page_direction`` (RTL emits columns right-to-left).
    """
    if color_mode == 1:
        canvas = np.full((layout.page_height, layout.page_width), 255, dtype=np.uint8)
    else:
        canvas = np.full((layout.page_height, layout.page_width, 3), 255, dtype=np.uint8)

    line_records: list[dict[str, Any]] = []
    order = 0
    span_records: list[dict[str, Any]] = []
    block_line_orders: list[list[int]] = []
    page_id = f"page_{page_index:06d}"
    tables: list[dict[str, Any]] = []
    word_order = 0
    for column in page:
        for placement in column:
            table = placement.table
            if table is None or any(table is other for other in tables):
                continue
            table["id"] = f"{page_id}_table_{len(tables):03d}"
            table["reading_order"] = len(tables)
            cells = sorted(table["cells"], key=lambda cell: (cell["row"],
                           -cell["col"] if layout.page_direction == "rtl" else cell["col"]))
            table["cell_ids"] = []
            for cell_order, cell in enumerate(cells):
                cell["id"] = f"{table['id']}_r{cell['row']:03d}_c{cell['col']:03d}"
                cell["table_id"] = table["id"]
                cell["reading_order"] = cell_order
                cell["line_ids"] = []
                table["cell_ids"].append(cell["id"])
                if layout.table_border_width:
                    box = cell["box"]
                    left, top = box["x"], box["y"]
                    right, bottom = left+box["w"], top+box["h"]
                    thickness = layout.table_border_width
                    canvas[top:top+thickness, left:right] = 0
                    canvas[bottom-thickness:bottom, left:right] = 0
                    canvas[top:bottom, left:left+thickness] = 0
                    canvas[top:bottom, right-thickness:right] = 0
            tables.append(table)

    for column in page:
        column_orders: list[int] = []
        for placement in column:
            x, y, w, h = placement.x, placement.y, placement.w, placement.h
            canvas[y : y + h, x : x + w] = placement.image

            record: dict[str, Any] = {
                "reading_order": order,
                "text": placement.line.text,
                "box": {"x": x, "y": y, "w": w, "h": h},
                "font": placement.line.font,
                "font_size": placement.line.font_size,
            }
            if layout.include_words or layout.writing_mode != "horizontal-tb" or layout.enable_tables:
                record["id"] = f"{page_id}_line_{order:03d}"
                record["writing_mode"] = layout.writing_mode
            if layout.include_words:
                words = []
                source_h, source_w = placement.line.image.shape[:2]
                for index, source_word in enumerate(placement.line.words):
                    word = dict(source_word)
                    word["polygon"] = [[x+px*w/source_w, y+py*h/source_h]
                                       for px, py in source_word["polygon"]]
                    word["box"] = _box(word["polygon"])
                    word["id"] = f"{record['id']}_word_{index:03d}"
                    word["line_id"] = record["id"]
                    word["reading_order"] = word_order
                    word_order += 1
                    words.append(word)
                record["words"] = words
            if placement.table is not None and placement.cell is not None:
                record["table_id"] = placement.table["id"]
                record["cell_id"] = placement.cell["id"]
                placement.table["line_orders"].append(order)
                placement.cell["line_orders"].append(order)
                placement.cell["line_ids"].append(record["id"])
            if layout.include_baseline:
                mask = _ink_mask(placement.image)
                baseline = _baseline_offset(mask)
                if layout.writing_mode != "horizontal-tb":
                    record["baseline"] = {"kind": "vertical_canvas_centerline", "points":
                                          [[x+w/2, y+0.5], [x+w/2, y+h-0.5]]}
                elif layout.transform_enabled or layout.include_words or layout.enable_tables:
                    if baseline is not None:
                        record["baseline"] = {
                            "kind": "ink_projection_peak",
                            "points": [
                                [x + 0.5, y + baseline + 0.5],
                                [x + w - 0.5, y + baseline + 0.5],
                            ],
                        }
                else:
                    record["baseline"] = y + (baseline if baseline is not None else h // 2)
            if layout.include_polygon:
                mask = _ink_mask(placement.image)
                polygon = _polygon_from_mask(mask)
                if polygon is not None:
                    if layout.transform_enabled or layout.include_words or layout.enable_tables or layout.writing_mode != "horizontal-tb":
                        # Pixel cell edges for v3-v5; v2 retains last-pixel indices.
                        polygon[1][0] += 1
                        polygon[2][0] += 1
                        polygon[2][1] += 1
                        polygon[3][1] += 1
                    record["polygon"] = [[x + px, y + py] for px, py in polygon]
            if placement.line.source_id is not None:
                record["source_id"] = placement.line.source_id
            if placement.line.source_group is not None:
                record["source_group"] = placement.line.source_group
            if placement.line.language is not None:
                record["language"] = placement.line.language
            line_records.append(record)

            span_records.append(
                {
                    "reading_order": order,
                    "text": placement.line.text,
                    "box": {"x": x, "y": y, "w": w, "h": h},
                }
            )
            column_orders.append(order)
            order += 1
        block_line_orders.append(column_orders)

    transform: Any = None
    if layout.v4_enabled:
        transform = layout.plan_transform(page_id)
        transform.annotations(line_records, span_records, tables)
        canvas = transform.raster(canvas)
        canvas = apply_photometric(
            canvas,
            contrast=layout.page_contrast,
            noise=layout.page_noise,
            seed=layout.seed,
            page_id=page_id,
        )
    elif layout.transform_enabled:
        scale, rot = layout.resolve_transform_params(page_id)
        transform = plan_page_transform(
            layout.page_width,
            layout.page_height,
            scale,
            rot,
            layout.page_crop,
            flip=layout.page_flip,
        )
        # Reject unsafe geometry and raster crops before writing either artifact.
        transform.annotations(line_records, span_records, tables)
        canvas = transform.raster(canvas)

    image_rel = f"pages/{page_id}.{layout.output_format}"
    write_ok = write_output_image(
        pages_dir / f"{page_id}.{layout.output_format}",
        canvas,
        fmt=layout.output_format,
    )
    if not write_ok:
        raise RuntimeError(
            f"failed to write page image: {pages_dir / f'{page_id}.{layout.output_format}'}"
        )

    record: dict[str, Any] = {
        "schema_version": (
            4
            if layout.v4_enabled
            else 3
            if transform
            else (2 if layout.geometry_extended else SCHEMA_VERSION)
        ),
        "page_id": page_id,
        "image": image_rel,
        "width": canvas.shape[1],
        "height": canvas.shape[0],
        "document_id": document_id,
        "lines": line_records,
    }
    if layout.include_words or layout.writing_mode != "horizontal-tb" or layout.enable_tables:
        record["schema_version"] = 5
        record["writing_mode"] = layout.writing_mode
    if tables:
        record["tables"] = tables
    if transform:
        record["transform"] = transform.provenance()
    if layout.v4_enabled and (layout.page_contrast != 1.0 or layout.page_noise):
        record["degradation"] = degradation_provenance(
            contrast=layout.page_contrast,
            noise=layout.page_noise,
            seed=layout.seed,
            page_id=page_id,
        )
    if layout.hierarchy:
        record["blocks"] = [
            {"id": f"block_{b:03d}", "line_orders": orders}
            for b, orders in enumerate(block_line_orders)
        ]
        if tables:
            record["blocks"] = [{"id": f"{table['id']}_block", "kind": "table",
                                 "table_id": table["id"], "cell_ids": table["cell_ids"],
                                 "line_orders": table["line_orders"]} for table in tables]
        record["spans"] = span_records

    annotations.write(json.dumps(record, ensure_ascii=False) + "\n")


def _check_output_dir(output_dir: Path) -> None:
    """Refuse existing content and symlinks, including dangling symlinks."""
    if output_dir.is_symlink() or (
        output_dir.exists() and (not output_dir.is_dir() or any(output_dir.iterdir()))
    ):
        raise FileExistsError(
            f"Output directory must be absent or empty (refusing to overwrite): {output_dir}"
        )


@dataclass(frozen=True)
class _DirectoryAccess:
    mode: int
    uid: int
    gid: int
    xattrs: dict[str, bytes]


def _output_metadata(path: Path) -> tuple[os.stat_result, _DirectoryAccess] | None:
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISDIR(info.st_mode):
        raise FileExistsError(f"Output directory must be absent or empty: {path}")
    # Linux exposes POSIX ACLs as xattrs. Other platforms need their own ACL
    # implementation before replacing an existing directory can be supported.
    if sys.platform != "linux":
        raise OSError(errno.ENOTSUP, "Preserving existing output access metadata requires Linux", path)
    attrs = {name: os.getxattr(path, name) for name in os.listxattr(path)}
    return info, _DirectoryAccess(stat.S_IMODE(info.st_mode), info.st_uid, info.st_gid, attrs)


def _copy_output_access(path: Path, access: _DirectoryAccess) -> None:
    """Copy and verify access before children inherit group and default ACLs."""
    info = path.stat()
    if (info.st_uid, info.st_gid) != (access.uid, access.gid):
        os.chown(path, access.uid, access.gid)
    path.chmod(access.mode)
    for name in os.listxattr(path):
        if name not in access.xattrs:
            os.removexattr(path, name)
    for name, value in access.xattrs.items():
        if name not in os.listxattr(path) or os.getxattr(path, name) != value:
            os.setxattr(path, name, value)
    copied = _output_metadata(path)
    if copied is None or copied[1] != access:
        raise PermissionError(f"Cannot preserve output directory access metadata: {path}")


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
    """Render a corpus and compose pages (single- or multi-column) with annotations.

    Determinism: the module-level ``random`` is seeded from ``layout.seed``
    before any font selection, so an identical corpus/config/seed reproduces
    identical page images and annotations.

    Export into a temporary sibling directory, then publish with one directory
    rename after all writes close. Exceptions and zero-page results leave the
    destination untouched; zero-page results still return rejection statistics.
    The destination must be absent or an empty directory, never a symlink.
    """
    corpus_path = Path(corpus_path)
    requested_output = Path(output_dir)
    # Collapse '.' and '..' before deriving siblings, without following the
    # final component (a destination symlink must still be refused).
    output_dir = Path(os.path.abspath(requested_output))
    _check_output_dir(output_dir)
    original_metadata = _output_metadata(output_dir)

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

    font_manager = FontManager(
        language=gen_cfg.language,
        fonts_dir=gen_cfg.fonts_dir,
        verbose=False,
        multilingual=gen_cfg.multilingual,
        font_pool=gen_cfg.font_pool,
    )
    renderer = ImageRenderer(font_manager, gen_cfg)

    result = LayoutResult(
        output_dir=requested_output,
        documents=len(groups),
        rejection_reasons={},
        corpus_stats=dict(corpus_stats),
    )
    reasons: Counter[str] = Counter()
    page_index = 0

    output_dir.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=f".{output_dir.name}.staging-", dir=output_dir.parent) as temp:
        # The private container stays 0700. Its export child uses normal mkdir
        # umask/default ACL inheritance, and is the directory we publish.
        staging_dir = Path(temp) / "export"
        staging_dir.mkdir()
        if original_metadata is not None:
            _copy_output_access(staging_dir, original_metadata[1])
        pages_dir = staging_dir / "pages"
        pages_dir.mkdir()
        with (staging_dir / "annotations.jsonl").open("w", encoding="utf-8") as annotations:
            for document_id in sorted(groups):
                doc_items = groups[document_id]
                rendered, render_reasons = _render_document(
                    doc_items,
                    renderer,
                    multilingual=gen_cfg.multilingual,
                    retry_limit=retry_limit,
                    layout=layout,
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

                result.pages_written += len(pages)
                result.lines_written += sum(len(column) for page in pages for column in page)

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

        if result.pages_written:
            _check_output_dir(output_dir)
            current_metadata = _output_metadata(output_dir)
            if original_metadata is None:
                changed = current_metadata is not None
            else:
                changed = current_metadata is None or (
                    current_metadata[0].st_dev,
                    current_metadata[0].st_ino,
                    current_metadata[1],
                ) != (
                    original_metadata[0].st_dev,
                    original_metadata[0].st_ino,
                    original_metadata[1],
                )
            if changed:
                raise FileExistsError(f"Output directory changed during export: {output_dir}")
            try:
                # A directory rename atomically publishes the complete export.
                # It may replace an empty directory, but cannot replace content
                # another writer creates between the check and this rename.
                staging_dir.rename(output_dir)
            except OSError as exc:
                if exc.errno in {errno.EEXIST, errno.ENOTEMPTY}:
                    raise FileExistsError(
                        f"Output directory is not empty (refusing to overwrite): {output_dir}"
                    ) from exc
                raise

    return result
