import { LayoutElementAnnotation, TableAnnotation } from './types';

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}

export interface ReadingOrderInput {
  id: string;
  category: LayoutElementAnnotation['category'];
  bbox: [number, number, number, number];
  column_index: number;
  ro_band?: number; // 0 = header, 1 = title/top full-width, 2 = body columns, 3 = bottom full-width, 4 = sidebar, 5 = footnote/footer
  ro_hint?: number;
  parent_hint?: string | null;
}

/**
 * Deterministic multi-column reading order resolver.
 * Orders page_header -> top full-width elements -> column-by-column top-to-bottom -> bottom full-width -> sidebar -> footnote -> page_footer/page_number.
 * Excludes purely decorative watermarks from reading order (reading_order = null).
 */
export function resolveReadingOrder(items: ReadonlyArray<ReadingOrderInput>): {
  order: string[];
  parentMap: Record<string, string | null>;
  childrenMap: Record<string, string[]>;
} {
  const decorative = new Set(['watermark']);
  const orderedCandidates = items.filter((it) => !decorative.has(it.category));

  const getBand = (it: ReadingOrderInput): number => {
    if (typeof it.ro_band === 'number') return it.ro_band;
    if (it.category === 'page_header' || it.category === 'logo') return 0;
    if (it.category === 'title') return 1;
    if (it.category === 'sidebar') return 4;
    if (it.category === 'footnote') return 5;
    if (it.category === 'page_footer' || it.category === 'page_number') return 6;
    return 2;
  };

  const sorted = [...orderedCandidates].sort((a, b) => {
    const ba = getBand(a);
    const bb = getBand(b);
    if (ba !== bb) return ba - bb;

    // Within main body (band 2), read column-by-column left-to-right, then top-to-bottom within column
    if (ba === 2 && a.column_index !== b.column_index) {
      return a.column_index - b.column_index;
    }

    if (typeof a.ro_hint === 'number' && typeof b.ro_hint === 'number' && a.ro_hint !== b.ro_hint) {
      return a.ro_hint - b.ro_hint;
    }

    const dy = a.bbox[1] - b.bbox[1];
    if (Math.abs(dy) > 8) return dy;
    return a.bbox[0] - b.bbox[0];
  });

  const order = sorted.map((s) => s.id);
  const parentMap: Record<string, string | null> = {};
  const childrenMap: Record<string, string[]> = {};
  for (const it of items) {
    parentMap[it.id] = null;
    childrenMap[it.id] = [];
  }

  let currentSectionId: string | null = null;
  let lastVisualId: string | null = null;
  let currentListId: string | null = null;

  for (const item of sorted) {
    if (item.parent_hint && parentMap[item.parent_hint] !== undefined) {
      parentMap[item.id] = item.parent_hint;
      childrenMap[item.parent_hint].push(item.id);
      continue;
    }

    if (item.category === 'section_header') {
      currentSectionId = item.id;
      currentListId = null;
    } else if (item.category === 'list') {
      currentListId = item.id;
      if (currentSectionId) {
        parentMap[item.id] = currentSectionId;
        childrenMap[currentSectionId].push(item.id);
      }
    } else if (item.category === 'list_item') {
      const parent = currentListId ?? currentSectionId;
      if (parent) {
        parentMap[item.id] = parent;
        childrenMap[parent].push(item.id);
      }
    } else if (item.category === 'caption') {
      if (lastVisualId) {
        parentMap[item.id] = lastVisualId;
        childrenMap[lastVisualId].push(item.id);
      } else if (currentSectionId) {
        parentMap[item.id] = currentSectionId;
        childrenMap[currentSectionId].push(item.id);
      }
    } else if (
      item.category === 'figure' ||
      item.category === 'chart' ||
      item.category === 'table'
    ) {
      lastVisualId = item.id;
      if (currentSectionId) {
        parentMap[item.id] = currentSectionId;
        childrenMap[currentSectionId].push(item.id);
      }
    } else if (
      item.category === 'paragraph' ||
      item.category === 'formula' ||
      item.category === 'code_block' ||
      item.category === 'form_field'
    ) {
      if (currentSectionId) {
        parentMap[item.id] = currentSectionId;
        childrenMap[currentSectionId].push(item.id);
      }
    }
  }

  return { order, parentMap, childrenMap };
}

/**
 * Generates full-page Markdown and semantic HTML parse targets in exact reading order,
 * suitable for training end-to-end VLM document parsers.
 */
export function buildFullPageParseTargets(
  elements: ReadonlyArray<LayoutElementAnnotation>,
  readingOrder: ReadonlyArray<string>,
  tables: ReadonlyArray<TableAnnotation>
): { markdown: string; html: string } {
  const elById = new Map(elements.map((e) => [e.id, e]));
  const tableByElId = new Map(tables.map((t) => [t.element_id, t]));

  const mdParts: string[] = [];
  const htmlParts: string[] = ['<article class="document-page">'];

  for (const id of readingOrder) {
    const el = elById.get(id);
    if (!el) continue;
    const text = el.text.trim();

    switch (el.category) {
      case 'page_header':
        if (text) {
          mdParts.push(`<!-- header: ${text} -->`);
          htmlParts.push(`<header>${escapeHtml(text)}</header>`);
        }
        break;
      case 'title':
        if (text) {
          mdParts.push(`# ${text}`);
          htmlParts.push(`<h1>${escapeHtml(text)}</h1>`);
        }
        break;
      case 'section_header':
        if (text) {
          mdParts.push(`## ${text}`);
          htmlParts.push(`<h2>${escapeHtml(text)}</h2>`);
        }
        break;
      case 'paragraph':
      case 'form_field':
        if (text) {
          mdParts.push(text);
          htmlParts.push(`<p>${escapeHtml(text)}</p>`);
        }
        break;
      case 'list_item':
        if (text) {
          mdParts.push(`- ${text}`);
          htmlParts.push(`<li>${escapeHtml(text)}</li>`);
        }
        break;
      case 'table': {
        const tbl = tableByElId.get(el.id);
        if (tbl) {
          mdParts.push(tbl.markdown);
          htmlParts.push(tbl.html);
        }
        break;
      }
      case 'formula':
        if (text) {
          mdParts.push(`$$\n${text}\n$$`);
          htmlParts.push(`<div class="formula">${escapeHtml(text)}</div>`);
        }
        break;
      case 'code_block':
        if (text) {
          mdParts.push(`\`\`\`\n${text}\n\`\`\``);
          htmlParts.push(`<pre><code>${escapeHtml(text)}</code></pre>`);
        }
        break;
      case 'caption':
        if (text) {
          mdParts.push(`*${text}*`);
          htmlParts.push(`<figcaption>${escapeHtml(text)}</figcaption>`);
        }
        break;
      case 'figure':
        mdParts.push(`![Figure](figure_${el.id})`);
        htmlParts.push(`<figure data-id="${escapeHtml(el.id)}">${escapeHtml(text || 'Figure')}</figure>`);
        break;
      case 'chart':
        mdParts.push(`![Chart](chart_${el.id})`);
        htmlParts.push(`<figure data-type="chart" data-id="${escapeHtml(el.id)}">${escapeHtml(text || 'Chart')}</figure>`);
        break;
      case 'sidebar':
        if (text) {
          mdParts.push(`> ${text}`);
          htmlParts.push(`<aside>${escapeHtml(text)}</aside>`);
        }
        break;
      case 'footnote':
        if (text) {
          mdParts.push(`[^fn]: ${text}`);
          htmlParts.push(`<p class="footnote">${escapeHtml(text)}</p>`);
        }
        break;
      case 'stamp':
      case 'signature':
      case 'logo':
      case 'barcode_qr':
        if (text) {
          mdParts.push(`[${el.category}: ${text}]`);
          htmlParts.push(`<div data-type="${escapeHtml(el.category)}">${escapeHtml(text)}</div>`);
        }
        break;
      case 'page_footer':
      case 'page_number':
        if (text) {
          mdParts.push(`<!-- ${el.category}: ${text} -->`);
          htmlParts.push(`<footer>${escapeHtml(text)}</footer>`);
        }
        break;
      default:
        break;
    }
  }

  htmlParts.push('</article>');
  return {
    markdown: mdParts.join('\n\n'),
    html: htmlParts.join('\n'),
  };
}
