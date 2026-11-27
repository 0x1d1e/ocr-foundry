import { LayoutClass, PageAnnotation, Point2D } from './types';

export const CATEGORY_COLORS: Record<LayoutClass, string> = {
  title: '#1d4ed8',
  section_header: '#2563eb',
  paragraph: '#0f766e',
  list: '#0d9488',
  list_item: '#14b8a6',
  table: '#b45309',
  figure: '#7c3aed',
  chart: '#6d28d9',
  caption: '#9333ea',
  footnote: '#64748b',
  page_header: '#475569',
  page_footer: '#475569',
  page_number: '#334155',
  formula: '#be123c',
  code_block: '#0369a1',
  logo: '#c2410c',
  stamp: '#dc2626',
  signature: '#9f1239',
  barcode_qr: '#15803d',
  form_field: '#0284c7',
  watermark: '#94a3b8',
  sidebar: '#4f46e5',
};

export interface OverlayOptions {
  showLayout: boolean;
  showReadingOrder: boolean;
  showTableGrid: boolean;
  showLines: boolean;
  showKie: boolean;
  showIgnore: boolean;
}

export const DEFAULT_OVERLAY_OPTIONS: OverlayOptions = {
  showLayout: true,
  showReadingOrder: true,
  showTableGrid: true,
  showLines: false,
  showKie: true,
  showIgnore: true,
};

function pointsToSvg(pts: ReadonlyArray<Point2D>): string {
  return pts.map(([x, y]) => `${x.toFixed(1)},${y.toFixed(1)}`).join(' ');
}

function centerOfBBox(bbox: [number, number, number, number]): Point2D {
  return [bbox[0] + bbox[2] * 0.5, bbox[1] + bbox[3] * 0.5];
}

function escapeXml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

/**
 * Generates a standalone vector SVG overlay matching exact pixel coordinates of a PageAnnotation.
 * Used both in the interactive web studio AND composited onto PNGs for the CLI debug overlays!
 */
export function buildOverlaySvg(
  annotation: PageAnnotation,
  options: OverlayOptions = DEFAULT_OVERLAY_OPTIONS
): string {
  const { width, height } = annotation;
  const layers: string[] = [];

  layers.push(
    `<defs><marker id="ro-arrow" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse"><path d="M 0 1 L 10 5 L 0 9 z" fill="#e11d48"/></marker></defs>`
  );

  // 1. Layout element polygons
  if (options.showLayout) {
    for (const el of annotation.elements) {
      if (el.category === 'watermark') continue;
      const color = CATEGORY_COLORS[el.category] || '#1d4ed8';
      const pts = pointsToSvg(el.polygon);
      layers.push(
        `<polygon points="${pts}" fill="${color}" fill-opacity="0.09" stroke="${color}" stroke-width="1.6" />`
      );
      const lx = Math.max(2, Math.min(width - 90, el.bbox[0]));
      const ly = Math.max(13, el.bbox[1] - 2);
      const roTag = el.reading_order !== null ? `#${el.reading_order + 1} ` : '';
      const label = `${roTag}${el.category}`;
      const labelW = Math.min(130, label.length * 6.2 + 8);
      layers.push(
        `<rect x="${lx.toFixed(1)}" y="${(ly - 11).toFixed(1)}" width="${labelW.toFixed(1)}" height="13" rx="2" fill="${color}" fill-opacity="0.88" />` +
          `<text x="${(lx + 4).toFixed(1)}" y="${(ly - 1.5).toFixed(1)}" font-family="IBM Plex Mono, monospace" font-size="9.5" font-weight="600" fill="#ffffff">${escapeXml(label)}</text>`
      );
    }
  }

  // 2. Table cell grids
  if (options.showTableGrid) {
    for (const tbl of annotation.tables) {
      for (const cell of tbl.cells) {
        const stroke = cell.is_header ? '#d97706' : '#059669';
        layers.push(
          `<polygon points="${pointsToSvg(cell.polygon)}" fill="${stroke}" fill-opacity="${cell.is_header ? '0.14' : '0.05'}" stroke="${stroke}" stroke-width="1.15" stroke-dasharray="${cell.row_span > 1 || cell.col_span > 1 ? '4 2' : 'none'}" />`
        );
      }
    }
  }

  // 3. Text line polygons
  if (options.showLines) {
    for (const ln of annotation.lines) {
      layers.push(
        `<polygon points="${pointsToSvg(ln.polygon)}" fill="none" stroke="#0284c7" stroke-width="0.9" stroke-opacity="0.72" />`
      );
    }
  }

  // 4. KIE key -> value links
  if (options.showKie && annotation.kie_links.length > 0) {
    const fieldById = new Map(annotation.kie_fields.map((f) => [f.id, f]));
    for (const f of annotation.kie_fields) {
      const col = f.role === 'key' ? '#7c3aed' : '#db2777';
      layers.push(
        `<polygon points="${pointsToSvg(f.polygon)}" fill="${col}" fill-opacity="0.14" stroke="${col}" stroke-width="1.3" />`
      );
    }
    for (const link of annotation.kie_links) {
      const k = fieldById.get(link.key_id);
      const v = fieldById.get(link.value_id);
      if (!k || !v) continue;
      const [x1, y1] = centerOfBBox(k.bbox);
      const [x2, y2] = centerOfBBox(v.bbox);
      layers.push(
        `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="#db2777" stroke-width="1.4" stroke-dasharray="3 2" />`
      );
    }
  }

  // 5. Reading order arrows
  if (options.showReadingOrder && annotation.reading_order.length > 1) {
    const elById = new Map(annotation.elements.map((e) => [e.id, e]));
    const pts: Point2D[] = [];
    for (const id of annotation.reading_order) {
      const el = elById.get(id);
      if (!el) continue;
      pts.push(centerOfBBox(el.bbox));
    }
    for (let i = 0; i < pts.length - 1; i++) {
      const [x1, y1] = pts[i];
      const [x2, y2] = pts[i + 1];
      layers.push(
        `<line x1="${x1.toFixed(1)}" y1="${y1.toFixed(1)}" x2="${x2.toFixed(1)}" y2="${y2.toFixed(1)}" stroke="#e11d48" stroke-width="1.6" stroke-opacity="0.78" marker-end="url(#ro-arrow)" />`
      );
    }
  }

  // 6. Ignore / occluded regions
  if (options.showIgnore) {
    for (const ig of annotation.quality.ignore_regions) {
      layers.push(
        `<polygon points="${pointsToSvg(ig.polygon)}" fill="#ef4444" fill-opacity="0.24" stroke="#b91c1c" stroke-width="2" stroke-dasharray="6 3" />`
      );
    }
  }

  return `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${width} ${height}" width="${width}" height="${height}">${layers.join('')}</svg>`;
}
