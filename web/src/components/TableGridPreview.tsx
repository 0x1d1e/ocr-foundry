import React, { useMemo } from 'react';
import { TableAnnotation, TableCellAnnotation } from '../synth/types';

interface TableGridPreviewProps {
  table: TableAnnotation;
  className?: string;
}

/**
 * Safely renders a reconstructed ground-truth table directly from structured
 * `TableAnnotation['cells']` with exact `rowSpan`/`colSpan` and `<th>`/`<td>`
 * semantics — completely avoiding raw HTML injection (`dangerouslySetInnerHTML`).
 */
export const TableGridPreview: React.FC<TableGridPreviewProps> = ({ table, className = '' }) => {
  const { headerRows, bodyRows } = useMemo(() => {
    const byRow = new Map<number, TableCellAnnotation[]>();
    for (const cell of table.cells) {
      const list = byRow.get(cell.row_start) ?? [];
      list.push(cell);
      byRow.set(cell.row_start, list);
    }

    const sortedRowIndices = Array.from(byRow.keys()).sort((a, b) => a - b);
    const hdr: Array<{ rowIdx: number; cells: TableCellAnnotation[] }> = [];
    const bdy: Array<{ rowIdx: number; cells: TableCellAnnotation[] }> = [];

    for (const rIdx of sortedRowIndices) {
      const cells = [...(byRow.get(rIdx) ?? [])].sort((a, b) => a.col_start - b.col_start);
      const isHeaderRow = cells.length > 0 && cells.every((c) => c.is_header);
      if (isHeaderRow && bdy.length === 0) {
        hdr.push({ rowIdx: rIdx, cells });
      } else {
        bdy.push({ rowIdx: rIdx, cells });
      }
    }

    return { headerRows: hdr, bodyRows: bdy };
  }, [table.cells]);

  const renderCell = (cell: TableCellAnnotation) => {
    const rowSpan = cell.row_span > 1 ? cell.row_span : undefined;
    const colSpan = cell.col_span > 1 ? cell.col_span : undefined;
    if (cell.is_header) {
      return (
        <th
          key={cell.id}
          rowSpan={rowSpan}
          colSpan={colSpan}
          className="border border-slate-200 bg-slate-50 px-1.5 py-1 text-left align-top font-semibold text-slate-900"
        >
          {cell.text}
        </th>
      );
    }
    return (
      <td
        key={cell.id}
        rowSpan={rowSpan}
        colSpan={colSpan}
        className="border border-slate-200 px-1.5 py-1 text-left align-top text-slate-700"
      >
        {cell.text}
      </td>
    );
  };

  return (
    <div className={`gt-html-table overflow-auto ${className}`.trim()}>
      <table className="w-full border-collapse text-[11px] leading-snug">
        {headerRows.length > 0 && (
          <thead>
            {headerRows.map((row) => (
              <tr key={`h_${row.rowIdx}`}>{row.cells.map(renderCell)}</tr>
            ))}
          </thead>
        )}
        <tbody>
          {bodyRows.map((row) => (
            <tr key={`b_${row.rowIdx}`}>{row.cells.map(renderCell)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  );
};
