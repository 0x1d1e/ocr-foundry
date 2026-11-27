import { Browser } from 'playwright-core';
import { CorpusBundle } from '../synth/corpus';
import { detectLanguageTag, normalizeLabelNfc, segmentKhmerWords } from '../synth/khmer';
import { SeededRandom } from '../synth/prng';
import { buildFullPageParseTargets, resolveReadingOrder } from '../synth/readingOrder';
import { buildTableRepresentations } from '../synth/tables';
import { renderTemplateDocument } from '../synth/templates';
import {
  BBox,
  KieEntityType,
  KieFieldAnnotation,
  KieLink,
  LanguageMode,
  LAYOUT_CLASS_ID,
  LayoutClass,
  LayoutElementAnnotation,
  Point2D,
  TableAnnotation,
  TableCellAnnotation,
  TextLineAnnotation,
  TextWordAnnotation,
} from '../synth/types';
import { createSafePage } from './browser';
import { buildEmbeddedFontCss } from './fontCss';

export interface StageAResult {
  templateId: string;
  docType: string;
  languageMode: LanguageMode;
  fontsUsed: string[];
  width: number;
  height: number;
  cleanPng: Buffer;
  elements: LayoutElementAnnotation[];
  readingOrder: string[];
  lines: TextLineAnnotation[];
  words: TextWordAnnotation[];
  tables: TableAnnotation[];
  kieFields: KieFieldAnnotation[];
  kieLinks: KieLink[];
  markdown: string;
  html: string;
}

function rectToUvPoly(rect: BBox, w: number, h: number): Point2D[] {
  const u0 = Math.max(0, Math.min(1, rect[0] / w));
  const v0 = Math.max(0, Math.min(1, rect[1] / h));
  const u1 = Math.max(0, Math.min(1, (rect[0] + rect[2]) / w));
  const v1 = Math.max(0, Math.min(1, (rect[1] + rect[3]) / h));
  return [
    [u0, v0],
    [u1, v0],
    [u1, v1],
    [u0, v1],
  ];
}

function rectToPoly(rect: BBox): Point2D[] {
  const [x, y, w, h] = rect;
  return [
    [Number(x.toFixed(2)), Number(y.toFixed(2))],
    [Number((x + w).toFixed(2)), Number(y.toFixed(2))],
    [Number((x + w).toFixed(2)), Number((y + h).toFixed(2))],
    [Number(x.toFixed(2)), Number((y + h).toFixed(2))],
  ];
}

/**
 * Stage A: Synthesizes HTML/CSS document, renders in Chromium with bundled OFL fonts,
 * captures clean PNG, and extracts exact DOM ground truth via getBoundingClientRect & Range.getClientRects.
 */
export async function runStageA(
  browser: Browser,
  options: {
    templateId: string;
    languageMode: LanguageMode;
    rng: SeededRandom;
    corpus: CorpusBundle;
    forcedKhmerFontId?: string;
    rootDir?: string;
  }
): Promise<StageAResult> {
  const FONT_PLACEHOLDER = '/*__EMBEDDED_FONT_CSS__*/';
  const rendered = renderTemplateDocument({
    templateId: options.templateId,
    languageMode: options.languageMode,
    rng: options.rng,
    corpus: options.corpus,
    fontCss: FONT_PLACEHOLDER,
    forcedKhmerFontId: options.forcedKhmerFontId,
  });

  // Embed only the font families actually referenced by this rendered page
  const neededFamilies = new Set<string>([
    ...rendered.typography.fontsUsed,
    rendered.typography.handwriting.family,
  ]);
  if (rendered.html.includes("'Moul'")) {
    neededFamilies.add('Moul');
  }
  const fontCss = buildEmbeddedFontCss(Array.from(neededFamilies), options.rootDir);
  const pageHtml = rendered.html.replace(FONT_PLACEHOLDER, fontCss);

  const RENDER_DPR = 1.5;
  const outWidth = Math.round(rendered.width * RENDER_DPR);
  const outHeight = Math.round(rendered.height * RENDER_DPR);

  const page = await createSafePage(
    browser,
    {
      width: rendered.width,
      height: rendered.height,
    },
    RENDER_DPR
  );

  try {
    await page.setContent(pageHtml, { waitUntil: 'load' });
    await page.evaluate('window.__name = function(f) { return f; };');
    await page.evaluate(() => document.fonts.ready);
    // Allow layout settling for rotated headers / floats
    await page.evaluate(() => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))));

    const cleanPng = await page.screenshot({
      type: 'png',
      clip: { x: 0, y: 0, width: rendered.width, height: rendered.height },
    });

    // Extract exact DOM boxes in browser context, scaled to exact output pixel space
    const rawDom = await page.evaluate((dpr) => {
      const pageW = document.documentElement.clientWidth;
      const pageH = document.documentElement.clientHeight;

      function clampRect(r: DOMRect): [number, number, number, number] {
        const x0 = Math.max(0, Math.min(pageW, r.left)) * dpr;
        const y0 = Math.max(0, Math.min(pageH, r.top)) * dpr;
        const x1 = Math.max(x0 / dpr, Math.min(pageW, r.right)) * dpr;
        const y1 = Math.max(y0 / dpr, Math.min(pageH, r.bottom)) * dpr;
        return [
          Number(x0.toFixed(2)),
          Number(y0.toFixed(2)),
          Number((x1 - x0).toFixed(2)),
          Number((y1 - y0).toFixed(2)),
        ];
      }

      // 1. Layout elements
      const elNodes = Array.from(document.querySelectorAll<HTMLElement>('[data-el-id]'));
      const rawElements = elNodes.map((node) => {
        const rect = clampRect(node.getBoundingClientRect());
        const id = node.dataset.elId || '';
        const category = node.dataset.category || 'paragraph';
        const col = Number(node.dataset.col || '0');
        const roBand = node.dataset.roBand !== undefined ? Number(node.dataset.roBand) : undefined;
        const parentHint = node.dataset.parentId || null;
        const rotated = node.dataset.rotated ? Number(node.dataset.rotated) : undefined;
        const borderless = node.dataset.borderless === '1';
        const contPrev = node.dataset.continuesPrev === '1';
        const contNext = node.dataset.continuesNext === '1';
        const rawText = (node.innerText || node.textContent || '').trim();
        return {
          id,
          category,
          bbox: rect,
          col,
          roBand,
          parentHint,
          rotated,
          borderless,
          contPrev,
          contNext,
          rawText,
        };
      });

      // 2. Exact line & word boxes via Range.getClientRects()
      type RawWord = {
        elementId: string;
        groupKey: string;
        text: string;
        bbox: [number, number, number, number];
      };
      const rawWords: RawWord[] = [];
      const textLeafSkip = new Set(['SCRIPT', 'STYLE', 'SVG']);
      const cellKeyMap = new WeakMap<Element, number>();
      let cellKeySeq = 0;

      for (const node of elNodes) {
        const cat = node.dataset.category || '';
        if (cat === 'watermark' || cat === 'list' || cat === 'logo' || cat === 'figure' || cat === 'chart' || cat === 'barcode_qr' || cat === 'signature' || cat === 'stamp') {
          continue;
        }
        const elId = node.dataset.elId || '';
        const walker = document.createTreeWalker(node, NodeFilter.SHOW_TEXT);
        let tNode: Node | null;
        while ((tNode = walker.nextNode())) {
          const parentEl = tNode.parentElement;
          if (!parentEl || textLeafSkip.has(parentEl.tagName)) continue;
          // Avoid duplicating child data-el-id text
          const closestAnnotated = parentEl.closest('[data-el-id]');
          if (closestAnnotated && closestAnnotated !== node) continue;

          // Isolate table cell text so words from separate columns are never merged into one line
          let groupKey = elId;
          if (cat === 'table') {
            const cellEl = parentEl.closest('td, th');
            if (cellEl) {
              let cid = cellKeyMap.get(cellEl);
              if (cid === undefined) {
                cid = ++cellKeySeq;
                cellKeyMap.set(cellEl, cid);
              }
              groupKey = `${elId}::c${cid}`;
            }
          }

          const str = tNode.textContent || '';
          if (!str.trim()) continue;

          // Tokenize by whitespace & U+200B zero-width space
          const regex = /[^\s\u200b]+/g;
          let m: RegExpExecArray | null;
          while ((m = regex.exec(str)) !== null) {
            const range = document.createRange();
            range.setStart(tNode, m.index);
            range.setEnd(tNode, m.index + m[0].length);
            const rects = Array.from(range.getClientRects()).filter((r) => r.width >= 0.5 && r.height >= 0.5);
            if (rects.length === 0) continue;

            // Group rects by visual line so a wrapped token never creates a giant multi-line union box
            const lineBands: Array<{ cy: number; h: number; minX: number; minY: number; maxX: number; maxY: number; area: number }> = [];
            for (const r of rects) {
              const rCy = r.top + r.height * 0.5;
              let matched = false;
              for (const band of lineBands) {
                if (Math.abs(rCy - band.cy) <= Math.max(band.h, r.height) * 0.55) {
                  band.minX = Math.min(band.minX, r.left);
                  band.minY = Math.min(band.minY, r.top);
                  band.maxX = Math.max(band.maxX, r.right);
                  band.maxY = Math.max(band.maxY, r.bottom);
                  band.area += r.width * r.height;
                  matched = true;
                  break;
                }
              }
              if (!matched) {
                lineBands.push({
                  cy: rCy,
                  h: r.height,
                  minX: r.left,
                  minY: r.top,
                  maxX: r.right,
                  maxY: r.bottom,
                  area: r.width * r.height,
                });
              }
            }
            lineBands.sort((a, b) => b.area - a.area);
            const dominant = lineBands[0];
            const bbox = clampRect(
              new DOMRect(dominant.minX, dominant.minY, dominant.maxX - dominant.minX, dominant.maxY - dominant.minY)
            );
            if (bbox[2] >= 1 && bbox[3] >= 2) {
              rawWords.push({ elementId: elId, groupKey, text: m[0], bbox });
            }
          }
        }
      }

      // 3. Exact table cell matrix extraction
      const rawTables: Array<{
        elementId: string;
        bbox: [number, number, number, number];
        borderless: boolean;
        contPrev: boolean;
        contNext: boolean;
        cells: Array<{
          rowStart: number;
          rowEnd: number;
          colStart: number;
          colEnd: number;
          rowSpan: number;
          colSpan: number;
          isHeader: boolean;
          text: string;
          bbox: [number, number, number, number];
          rotatedDeg?: number;
        }>;
      }> = [];

      for (const wrap of elNodes) {
        if (wrap.dataset.category !== 'table') continue;
        const tbl = wrap.querySelector('table');
        if (!tbl) continue;
        const tBbox = clampRect(tbl.getBoundingClientRect());
        const rows = Array.from(tbl.querySelectorAll('tr'));
        const occupied: boolean[][] = [];
        const cellsOut: (typeof rawTables)[number]['cells'] = [];

        rows.forEach((tr, rIdx) => {
          if (!occupied[rIdx]) occupied[rIdx] = [];
          let cIdx = 0;
          const cellEls = Array.from(tr.children).filter(
            (c): c is HTMLTableCellElement => c.tagName === 'TD' || c.tagName === 'TH'
          );
          for (const td of cellEls) {
            while (occupied[rIdx][cIdx]) cIdx++;
            const rs = Math.max(1, td.rowSpan || 1);
            const cs = Math.max(1, td.colSpan || 1);
            for (let dr = 0; dr < rs; dr++) {
              if (!occupied[rIdx + dr]) occupied[rIdx + dr] = [];
              for (let dc = 0; dc < cs; dc++) {
                occupied[rIdx + dr][cIdx + dc] = true;
              }
            }
            const cRect = clampRect(td.getBoundingClientRect());
            const isRot = td.classList.contains('rot-th');
            cellsOut.push({
              rowStart: rIdx,
              rowEnd: rIdx + rs - 1,
              colStart: cIdx,
              colEnd: cIdx + cs - 1,
              rowSpan: rs,
              colSpan: cs,
              isHeader: td.tagName === 'TH' || td.closest('thead') !== null,
              text: (td.innerText || td.textContent || '').trim(),
              bbox: cRect,
              rotatedDeg: isRot ? -90 : undefined,
            });
            cIdx += cs;
          }
        });

        rawTables.push({
          elementId: wrap.dataset.elId || '',
          bbox: tBbox,
          borderless: wrap.dataset.borderless === '1',
          contPrev: wrap.dataset.continuesPrev === '1',
          contNext: wrap.dataset.continuesNext === '1',
          cells: cellsOut,
        });
      }

      // 4. Exact KIE key/value fields
      const kieNodes = Array.from(document.querySelectorAll<HTMLElement>('[data-kie-id]'));
      const rawKie = kieNodes.map((node) => ({
        id: node.dataset.kieId || '',
        role: (node.dataset.kieRole || 'value') as 'key' | 'value',
        entityType: (node.dataset.kieEntity || 'other') as string,
        linkedId: node.dataset.kieLink || null,
        text: (node.innerText || node.textContent || '').replace(/:$/, '').trim(),
        bbox: clampRect(node.getBoundingClientRect()),
      }));

      return { rawElements, rawWords, rawTables, rawKie };
    }, RENDER_DPR);

    // Post-process in Node with strict Unicode NFC normalization & reading-order solver
    const validRawEls = rawDom.rawElements.filter((e) => e.bbox[2] >= 2 && e.bbox[3] >= 2);
    const roResolved = resolveReadingOrder(
      validRawEls.map((e) => ({
        id: e.id,
        category: e.category as LayoutClass,
        bbox: e.bbox,
        column_index: e.col,
        ro_band: e.roBand,
        parent_hint: e.parentHint,
      }))
    );

    const roIndexMap = new Map(roResolved.order.map((id, idx) => [id, idx]));

    const elements: LayoutElementAnnotation[] = validRawEls.map((e) => {
      const cat = e.category as LayoutClass;
      const text = normalizeLabelNfc(e.rawText);
      return {
        id: e.id,
        category: cat,
        category_id: LAYOUT_CLASS_ID[cat] ?? 3,
        bbox: e.bbox,
        polygon: rectToPoly(e.bbox),
        uv_polygon: rectToUvPoly(e.bbox, outWidth, outHeight),
        area: Number((e.bbox[2] * e.bbox[3]).toFixed(1)),
        text,
        language: detectLanguageTag(text),
        reading_order: roIndexMap.has(e.id) ? roIndexMap.get(e.id)! : null,
        parent_id: roResolved.parentMap[e.id] ?? null,
        children_ids: roResolved.childrenMap[e.id] ?? [],
        column_index: e.col,
        rotated_deg: e.rotated,
        visibility: 1.0,
        ignore: false,
      };
    });

    // Group raw words into line-level annotations (primary Khmer unit) & word-level boxes
    const lines: TextLineAnnotation[] = [];
    const words: TextWordAnnotation[] = [];
    const wordsByGroup = new Map<string, typeof rawDom.rawWords>();
    for (const w of rawDom.rawWords) {
      const list = wordsByGroup.get(w.groupKey) ?? [];
      list.push(w);
      wordsByGroup.set(w.groupKey, list);
    }

    let lineSeq = 0;
    let wordSeq = 0;
    for (const elWords of wordsByGroup.values()) {
      const elId = elWords[0]?.elementId || '';
      // Cluster words by vertical center Y into visual text lines
      const sorted = [...elWords].sort((a, b) => {
        const ya = a.bbox[1] + a.bbox[3] * 0.5;
        const yb = b.bbox[1] + b.bbox[3] * 0.5;
        if (Math.abs(ya - yb) > Math.max(a.bbox[3], b.bbox[3]) * 0.48) return ya - yb;
        return a.bbox[0] - b.bbox[0];
      });

      const lineGroups: Array<typeof rawDom.rawWords> = [];
      for (const w of sorted) {
        const cy = w.bbox[1] + w.bbox[3] * 0.5;
        let placed = false;
        for (const grp of lineGroups) {
          const ref = grp[0];
          const refCy = ref.bbox[1] + ref.bbox[3] * 0.5;
          const tol = Math.max(ref.bbox[3], w.bbox[3]) * 0.52;
          if (Math.abs(cy - refCy) <= tol) {
            grp.push(w);
            placed = true;
            break;
          }
        }
        if (!placed) lineGroups.push([w]);
      }

      for (const grp of lineGroups) {
        grp.sort((a, b) => a.bbox[0] - b.bbox[0]);
        let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
        for (const w of grp) {
          minX = Math.min(minX, w.bbox[0]);
          minY = Math.min(minY, w.bbox[1]);
          maxX = Math.max(maxX, w.bbox[0] + w.bbox[2]);
          maxY = Math.max(maxY, w.bbox[1] + w.bbox[3]);
        }
        const lineBbox: BBox = [
          Number(minX.toFixed(2)),
          Number(minY.toFixed(2)),
          Number((maxX - minX).toFixed(2)),
          Number((maxY - minY).toFixed(2)),
        ];
        // Join tokens while preserving real visual spaces in Khmer lines and keeping ZWSP-contiguous words joined
        const joinedSpaced = grp.map((w) => w.text).join(' ');
        const lang = detectLanguageTag(joinedSpaced);
        const lineH = Math.max(8, lineBbox[3]);
        const spaceGapThresh = Math.max(2.5, lineH * 0.16);
        let assembled = '';
        for (let i = 0; i < grp.length; i++) {
          if (i > 0) {
            const prev = grp[i - 1];
            const curr = grp[i];
            const gap = curr.bbox[0] - (prev.bbox[0] + prev.bbox[2]);
            if (lang === 'km') {
              assembled += gap > spaceGapThresh ? ' ' : '';
            } else {
              assembled += gap > 0.5 || detectLanguageTag(prev.text) !== 'km' || detectLanguageTag(curr.text) !== 'km' ? ' ' : '';
            }
          }
          assembled += grp[i].text;
        }
        const lineText = normalizeLabelNfc(assembled);
        const lineId = `ln_${++lineSeq}`;

        lines.push({
          id: lineId,
          element_id: elId,
          text: lineText,
          language: lang,
          bbox: lineBbox,
          polygon: rectToPoly(lineBbox),
          uv_polygon: rectToUvPoly(lineBbox, outWidth, outHeight),
          visible: true,
        });

        for (const w of grp) {
          const cleanWord = normalizeLabelNfc(segmentKhmerWords(w.text).join('') || w.text);
          if (!cleanWord) continue;
          words.push({
            id: `wd_${++wordSeq}`,
            line_id: lineId,
            element_id: elId,
            text: cleanWord,
            language: detectLanguageTag(cleanWord),
            bbox: w.bbox,
            polygon: rectToPoly(w.bbox),
            uv_polygon: rectToUvPoly(w.bbox, outWidth, outHeight),
          });
        }
      }
    }

    // Build exact tables with HTML, OTSL & Markdown
    const tables: TableAnnotation[] = rawDom.rawTables.map((rt, idx) => {
      const cells: TableCellAnnotation[] = rt.cells.map((c, cIdx) => {
        const txt = normalizeLabelNfc(c.text);
        return {
          id: `t${idx + 1}_c${cIdx + 1}`,
          row_start: c.rowStart,
          row_end: c.rowEnd,
          col_start: c.colStart,
          col_end: c.colEnd,
          row_span: c.rowSpan,
          col_span: c.colSpan,
          is_header: c.isHeader,
          text: txt,
          language: detectLanguageTag(txt),
          bbox: c.bbox,
          polygon: rectToPoly(c.bbox),
          uv_polygon: rectToUvPoly(c.bbox, outWidth, outHeight),
          rotated_deg: c.rotatedDeg,
        };
      });
      const repr = buildTableRepresentations(cells);
      return {
        id: `tbl_${idx + 1}`,
        element_id: rt.elementId,
        bbox: rt.bbox,
        polygon: rectToPoly(rt.bbox),
        uv_polygon: rectToUvPoly(rt.bbox, outWidth, outHeight),
        n_rows: repr.n_rows,
        n_cols: repr.n_cols,
        borderless: rt.borderless,
        continues_from_prev: rt.contPrev || undefined,
        continues_to_next: rt.contNext || undefined,
        cells,
        html: repr.html,
        otsl: repr.otsl,
        markdown: repr.markdown,
      };
    });

    // Build KIE fields & links
    const kieFields: KieFieldAnnotation[] = rawDom.rawKie
      .filter((k) => k.bbox[2] >= 2 && k.bbox[3] >= 2)
      .map((k) => {
        const txt = normalizeLabelNfc(k.text);
        return {
          id: k.id,
          role: k.role,
          entity_type: k.entityType as KieEntityType,
          text: txt,
          language: detectLanguageTag(txt),
          bbox: k.bbox,
          polygon: rectToPoly(k.bbox),
          uv_polygon: rectToUvPoly(k.bbox, outWidth, outHeight),
          linked_id: k.linkedId,
        };
      });

    const kieMap = new Map(kieFields.map((f) => [f.id, f]));
    const kieLinks: KieLink[] = [];
    for (const f of kieFields) {
      if (f.role === 'key' && f.linked_id) {
        const val = kieMap.get(f.linked_id);
        if (val) {
          kieLinks.push({
            key_id: f.id,
            value_id: val.id,
            entity_type: f.entity_type,
            key_text: f.text,
            value_text: val.text,
          });
        }
      }
    }

    const parsedTargets = buildFullPageParseTargets(elements, roResolved.order, tables);

    return {
      templateId: rendered.template.id,
      docType: rendered.template.docType,
      languageMode: rendered.languageMode,
      fontsUsed: rendered.typography.fontsUsed,
      width: outWidth,
      height: outHeight,
      cleanPng,
      elements,
      readingOrder: roResolved.order,
      lines,
      words,
      tables,
      kieFields,
      kieLinks,
      markdown: parsedTargets.markdown,
      html: parsedTargets.html,
    };
  } finally {
    await page.close();
  }
}
