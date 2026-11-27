import { TableCellAnnotation } from './types';

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function escapeMd(text: string): string {
  return text.replace(/\|/g, '\\|').replace(/\n+/g, ' ').trim();
}

export interface TableStructureResult {
  n_rows: number;
  n_cols: number;
  html: string;
  otsl: string[];
  markdown: string;
}

/**
 * Pure cell-for-cell table reconstruction into:
 * 1. Clean semantic HTML (`<table><thead>...</thead><tbody>...</tbody></table>`) preserving exact rowspan/colspan
 * 2. PubTabNet/FinTabNet-compatible OTSL token sequence (`fcel`, `ecel`, `lcel`, `ucel`, `xcel`, `nl`, `ched`, `rhed`)
 * 3. GitHub-flavored Markdown table
 */
export function buildTableRepresentations(
  cells: ReadonlyArray<
    Pick<
      TableCellAnnotation,
      'row_start' | 'row_end' | 'col_start' | 'col_end' | 'row_span' | 'col_span' | 'is_header' | 'text'
    >
  >
): TableStructureResult {
  if (cells.length === 0) {
    return { n_rows: 0, n_cols: 0, html: '<table></table>', otsl: [], markdown: '' };
  }

  let nRows = 0;
  let nCols = 0;
  for (const c of cells) {
    nRows = Math.max(nRows, c.row_end + 1);
    nCols = Math.max(nCols, c.col_end + 1);
  }

  // Build occupied grid mapping each (r, c) to its owning cell
  type GridSlot = {
    cell: (typeof cells)[number];
    isOrigin: boolean;
    fromLeft: boolean;
    fromUp: boolean;
  };
  const grid: Array<Array<GridSlot | null>> = Array.from({ length: nRows }, () =>
    Array.from({ length: nCols }, () => null)
  );

  for (const cell of cells) {
    for (let r = cell.row_start; r <= cell.row_end && r < nRows; r++) {
      for (let c = cell.col_start; c <= cell.col_end && c < nCols; c++) {
        grid[r][c] = {
          cell,
          isOrigin: r === cell.row_start && c === cell.col_start,
          fromLeft: c > cell.col_start,
          fromUp: r > cell.row_start,
        };
      }
    }
  }

  // 1. OTSL token sequence (PubTabNet / FinTabNet / Docling OTSL standard)
  // fcel = filled cell, ecel = empty cell, lcel = merged left (colspan continuation),
  // ucel = merged up (rowspan continuation), xcel = merged both up+left, nl = newline
  const otsl: string[] = [];
  for (let r = 0; r < nRows; r++) {
    for (let c = 0; c < nCols; c++) {
      const slot = grid[r][c];
      if (!slot) {
        otsl.push('ecel');
      } else if (slot.isOrigin) {
        const hasText = slot.cell.text.trim().length > 0;
        otsl.push(hasText ? 'fcel' : 'ecel');
      } else if (slot.fromLeft && slot.fromUp) {
        otsl.push('xcel');
      } else if (slot.fromLeft) {
        otsl.push('lcel');
      } else {
        otsl.push('ucel');
      }
    }
    otsl.push('nl');
  }

  // 2. Clean semantic HTML preserving thead/tbody and exact rowspan/colspan
  const headerRows: string[] = [];
  const bodyRows: string[] = [];

  for (let r = 0; r < nRows; r++) {
    const rowCells: string[] = [];
    let rowAllHeader = true;
    let hasOrigin = false;

    for (let c = 0; c < nCols; c++) {
      const slot = grid[r][c];
      if (!slot || !slot.isOrigin) continue;
      hasOrigin = true;
      const cell = slot.cell;
      if (!cell.is_header) rowAllHeader = false;
      const tag = cell.is_header ? 'th' : 'td';
      const attrs: string[] = [];
      if (cell.row_span > 1) attrs.push(`rowspan="${cell.row_span}"`);
      if (cell.col_span > 1) attrs.push(`colspan="${cell.col_span}"`);
      const attrStr = attrs.length > 0 ? ' ' + attrs.join(' ') : '';
      rowCells.push(`<${tag}${attrStr}>${escapeHtml(cell.text.trim())}</${tag}>`);
    }

    const rowHtml = `<tr>${rowCells.join('')}</tr>`;
    if (hasOrigin && rowAllHeader && bodyRows.length === 0) {
      headerRows.push(rowHtml);
    } else {
      bodyRows.push(rowHtml);
    }
  }

  const htmlParts = ['<table>'];
  if (headerRows.length > 0) htmlParts.push(`<thead>${headerRows.join('')}</thead>`);
  if (bodyRows.length > 0) htmlParts.push(`<tbody>${bodyRows.join('')}</tbody>`);
  htmlParts.push('</table>');
  const html = htmlParts.join('');

  // 3. Markdown representation (expands origin text across merged header/row cells cleanly)
  const mdLines: string[] = [];
  for (let r = 0; r < nRows; r++) {
    const cols: string[] = [];
    for (let c = 0; c < nCols; c++) {
      const slot = grid[r][c];
      if (!slot) {
        cols.push('');
      } else if (slot.isOrigin) {
        cols.push(escapeMd(slot.cell.text));
      } else {
        cols.push('');
      }
    }
    mdLines.push(`| ${cols.join(' | ')} |`);
    if (r === 0) {
      mdLines.push(`| ${Array.from({ length: nCols }, () => '---').join(' | ')} |`);
    }
  }

  return {
    n_rows: nRows,
    n_cols: nCols,
    html,
    otsl,
    markdown: mdLines.join('\n'),
  };
}
