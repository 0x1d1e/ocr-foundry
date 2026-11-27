import { CorpusBundle } from './corpus';
import { sampleTypography, TypographyChoice } from './fonts';
import {
  formatDate,
  formatRiel,
  formatUsd,
  generateFictionalId,
  generateFictionalPhone,
  toKhmerDigits,
  truncateKhmerSafe,
} from './khmer';
import { SeededRandom } from './prng';
import { LanguageMode } from './types';

export interface TemplateMetadata {
  id: string;
  name: string;
  docType: string;
  category:
    | 'letter_notice'
    | 'legal'
    | 'form'
    | 'invoice_receipt'
    | 'payroll'
    | 'logistics'
    | 'statement'
    | 'contract'
    | 'academic'
    | 'exam'
    | 'report'
    | 'editorial'
    | 'textbook'
    | 'menu_pricelist'
    | 'table_complex'
    | 'travel'
    | 'slide';
  orientation: 'portrait' | 'landscape' | 'narrow';
  difficultCases: string[];
  hasTable: boolean;
  hasKie: boolean;
  columns: number;
}

/**
 * 66 distinct document templates covering all requested document types,
 * 22 layout element classes, and every difficult OCR/structure case.
 */
export const TEMPLATE_CATALOG: readonly TemplateMetadata[] = [
  // --- Letters, Official Notices & Legal (9) ---
  { id: 'letter_corporate_letterhead', name: 'Corporate Letterhead Letter', docType: 'letter', category: 'letter_notice', orientation: 'portrait', difficultCases: ['overlapping_stamp', 'signature'], hasTable: false, hasKie: true, columns: 1 },
  { id: 'letter_khmer_official', name: 'Official Administrative Notice', docType: 'official_notice', category: 'letter_notice', orientation: 'portrait', difficultCases: ['overlapping_stamp', 'moul_heading'], hasTable: false, hasKie: true, columns: 1 },
  { id: 'notice_public_announcement', name: 'Public Circular & Watermark Notice', docType: 'notice', category: 'letter_notice', orientation: 'portrait', difficultCases: ['watermark', 'overlapping_stamp'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'memo_internal_stamped', name: 'Stamped Internal Memorandum', docType: 'memo', category: 'letter_notice', orientation: 'portrait', difficultCases: ['overlapping_stamp', 'handwritten_fillins'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'official_prakas_directive', name: 'Official Ministerial Directive (Prakas)', docType: 'official_notice', category: 'letter_notice', orientation: 'portrait', difficultCases: ['moul_heading', 'overlapping_stamp', 'numbered_clauses'], hasTable: false, hasKie: true, columns: 1 },
  { id: 'letter_recommendation_academic', name: 'Academic Recommendation Letter', docType: 'letter', category: 'letter_notice', orientation: 'portrait', difficultCases: ['signature', 'seal'], hasTable: false, hasKie: true, columns: 1 },
  { id: 'letter_hr_offer', name: 'Employment Offer & Compensation Letter', docType: 'letter', category: 'letter_notice', orientation: 'portrait', difficultCases: ['dual_currency', 'signature', 'borderless_table'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'press_release_corporate', name: 'Corporate Press Release & Media Brief', docType: 'press_release', category: 'letter_notice', orientation: 'portrait', difficultCases: ['multi_column', 'sidebar', 'tiny_footnotes'], hasTable: false, hasKie: true, columns: 2 },
  { id: 'legal_affidavit_sworn', name: 'Sworn Statutory Declaration & Affidavit', docType: 'legal_filing', category: 'legal', orientation: 'portrait', difficultCases: ['numbered_clauses', 'overlapping_stamp', 'dual_signature'], hasTable: false, hasKie: true, columns: 1 },
  { id: 'legal_power_of_attorney', name: 'Bilingual Power of Attorney Instrument', docType: 'legal_filing', category: 'legal', orientation: 'portrait', difficultCases: ['multi_column', 'dual_signature', 'seal'], hasTable: false, hasKie: true, columns: 2 },

  // --- Forms, Declarations & Checklists (9) ---
  { id: 'form_registration_handwritten', name: 'Registration Form (Handwritten Fill-ins)', docType: 'form', category: 'form', orientation: 'portrait', difficultCases: ['handwritten_fillins', 'checkboxes'], hasTable: false, hasKie: true, columns: 1 },
  { id: 'form_application_bilingual', name: 'Bilingual Permit Application Form', docType: 'form', category: 'form', orientation: 'portrait', difficultCases: ['handwritten_fillins', 'checkboxes', 'overlapping_stamp'], hasTable: true, hasKie: true, columns: 2 },
  { id: 'form_tax_declaration', name: 'Official Declaration & Voucher Form', docType: 'form', category: 'form', orientation: 'portrait', difficultCases: ['boxed_fields', 'tiny_footnotes', 'barcode_qr'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'form_visa_entry_card', name: 'Border Entry & Travel Declaration Card', docType: 'form', category: 'form', orientation: 'landscape', difficultCases: ['boxed_fields', 'handwritten_fillins', 'checkboxes', 'barcode_qr'], hasTable: false, hasKie: true, columns: 2 },
  { id: 'form_medical_intake', name: 'Patient Clinical Intake Questionnaire', docType: 'form', category: 'form', orientation: 'portrait', difficultCases: ['checkboxes', 'handwritten_fillins', 'tiny_footnotes'], hasTable: true, hasKie: true, columns: 2 },
  { id: 'form_insurance_claim', name: 'General Insurance Claim Filing Form', docType: 'form', category: 'form', orientation: 'portrait', difficultCases: ['checkboxes', 'handwritten_fillins', 'dual_currency'], hasTable: true, hasKie: true, columns: 2 },
  { id: 'form_customs_declaration', name: 'Customs Import/Export Declaration Form', docType: 'form', category: 'form', orientation: 'portrait', difficultCases: ['boxed_fields', 'merged_cells', 'overlapping_stamp', 'barcode_qr'], hasTable: true, hasKie: true, columns: 2 },
  { id: 'form_bank_wire_transfer', name: 'International Bank Wire Transfer Slip', docType: 'form', category: 'form', orientation: 'landscape', difficultCases: ['boxed_fields', 'handwritten_fillins', 'overlapping_stamp', 'dual_currency'], hasTable: false, hasKie: true, columns: 2 },
  { id: 'form_site_inspection_checklist', name: 'Engineering Safety Inspection Checklist', docType: 'checklist', category: 'form', orientation: 'portrait', difficultCases: ['checkboxes', 'handwritten_fillins', 'signature'], hasTable: true, hasKie: true, columns: 1 },

  // --- Invoices, Receipts, Payroll & Logistics (12) ---
  { id: 'invoice_commercial_vat', name: 'Commercial VAT Invoice', docType: 'invoice', category: 'invoice_receipt', orientation: 'portrait', difficultCases: ['dual_currency', 'barcode_qr', 'overlapping_stamp'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'invoice_bilingual_services', name: 'Bilingual Services Invoice', docType: 'invoice', category: 'invoice_receipt', orientation: 'portrait', difficultCases: ['dual_currency', 'merged_cells'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'invoice_proforma_export', name: 'Export Proforma Invoice & Packing Summary', docType: 'invoice', category: 'logistics', orientation: 'portrait', difficultCases: ['dual_currency', 'merged_cells', 'barcode_qr'], hasTable: true, hasKie: true, columns: 2 },
  { id: 'procurement_purchase_order', name: 'Corporate Purchase Order (PO)', docType: 'purchase_order', category: 'logistics', orientation: 'portrait', difficultCases: ['dual_currency', 'overlapping_stamp', 'signature'], hasTable: true, hasKie: true, columns: 2 },
  { id: 'construction_boq_estimate', name: 'Construction Bill of Quantities (BOQ)', docType: 'boq_estimate', category: 'logistics', orientation: 'portrait', difficultCases: ['merged_cells', 'dual_currency', 'nested_headers'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'receipt_pos_thermal', name: 'POS Retail Thermal Receipt', docType: 'receipt', category: 'invoice_receipt', orientation: 'narrow', difficultCases: ['borderless_table', 'barcode_qr', 'dual_currency'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'receipt_pharmacy_clinic', name: 'Clinic & Pharmacy Dispensing Receipt', docType: 'receipt', category: 'invoice_receipt', orientation: 'narrow', difficultCases: ['borderless_table', 'barcode_qr', 'dual_currency'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'receipt_official_payment', name: 'Official Payment Voucher Receipt', docType: 'receipt', category: 'invoice_receipt', orientation: 'portrait', difficultCases: ['overlapping_stamp', 'handwritten_fillins', 'signature'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'receipt_hotel_folio', name: 'Hotel Guest Folio & Stay Statement', docType: 'receipt', category: 'invoice_receipt', orientation: 'portrait', difficultCases: ['borderless_table', 'dual_currency', 'signature'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'payroll_monthly_payslip', name: 'Employee Monthly Salary Payslip', docType: 'payslip', category: 'payroll', orientation: 'landscape', difficultCases: ['multi_column', 'dual_currency', 'overlapping_stamp'], hasTable: true, hasKie: true, columns: 2 },
  { id: 'logistics_bill_of_lading', name: 'Freight Bill of Lading (B/L)', docType: 'bill_of_lading', category: 'logistics', orientation: 'portrait', difficultCases: ['boxed_fields', 'barcode_qr', 'overlapping_stamp', 'tiny_footnotes'], hasTable: true, hasKie: true, columns: 2 },
  { id: 'logistics_delivery_note', name: 'Warehouse Goods Delivery Note', docType: 'delivery_note', category: 'logistics', orientation: 'portrait', difficultCases: ['checkboxes', 'handwritten_fillins', 'barcode_qr'], hasTable: true, hasKie: true, columns: 2 },

  // --- Statements & Contracts (4) ---
  { id: 'statement_bank_monthly', name: 'Monthly Bank Account Statement', docType: 'bank_statement', category: 'statement', orientation: 'portrait', difficultCases: ['borderless_table', 'tiny_footnotes'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'statement_utility_bill', name: 'Electricity & Water Utility Statement', docType: 'utility_statement', category: 'statement', orientation: 'portrait', difficultCases: ['embedded_chart', 'barcode_qr', 'dual_currency'], hasTable: true, hasKie: true, columns: 2 },
  { id: 'contract_employment', name: 'Employment Service Contract', docType: 'contract', category: 'contract', orientation: 'portrait', difficultCases: ['numbered_clauses', 'dual_signature', 'tiny_footnotes'], hasTable: false, hasKie: true, columns: 1 },
  { id: 'contract_lease_bilingual', name: 'Parallel Bilingual Lease Agreement', docType: 'contract', category: 'contract', orientation: 'portrait', difficultCases: ['multi_column', 'overlapping_stamp'], hasTable: true, hasKie: true, columns: 2 },

  // --- Academic, Exams & Textbooks (9) ---
  { id: 'academic_transcript', name: 'University Academic Transcript', docType: 'transcript', category: 'academic', orientation: 'portrait', difficultCases: ['merged_cells', 'nested_headers', 'overlapping_stamp'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'academic_certificate', name: 'Certificate of Achievement', docType: 'certificate', category: 'academic', orientation: 'landscape', difficultCases: ['moul_heading', 'watermark', 'signature', 'seal'], hasTable: false, hasKie: true, columns: 1 },
  { id: 'academic_research_2col', name: '2-Column Academic Research Paper', docType: 'research_paper', category: 'academic', orientation: 'portrait', difficultCases: ['multi_column', 'formulas', 'embedded_chart', 'tiny_footnotes'], hasTable: false, hasKie: false, columns: 2 },
  { id: 'academic_syllabus_course', name: 'University Course Syllabus & Schedule', docType: 'syllabus', category: 'academic', orientation: 'portrait', difficultCases: ['numbered_lists', 'borderless_table'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'exam_multiple_choice_sheet', name: 'University Multiple-Choice Exam Sheet', docType: 'exam_paper', category: 'exam', orientation: 'portrait', difficultCases: ['checkboxes', 'formulas', 'boxed_fields'], hasTable: false, hasKie: true, columns: 1 },
  { id: 'textbook_math_science', name: 'STEM Textbook Chapter Page', docType: 'textbook', category: 'textbook', orientation: 'portrait', difficultCases: ['formulas', 'tiny_footnotes', 'numbered_lists'], hasTable: true, hasKie: false, columns: 1 },
  { id: 'textbook_programming_guide', name: 'Technical Programming Manual', docType: 'textbook', category: 'textbook', orientation: 'portrait', difficultCases: ['code_block', 'formulas', 'sidebar'], hasTable: false, hasKie: false, columns: 1 },
  { id: 'textbook_bilingual_glossary', name: 'Bilingual Technical Glossary & Lexicon', docType: 'glossary', category: 'textbook', orientation: 'portrait', difficultCases: ['multi_column', 'sidebar', 'tiny_footnotes'], hasTable: false, hasKie: false, columns: 2 },
  { id: 'textbook_biology_diagram', name: 'Illustrated Science Textbook Spread', docType: 'textbook', category: 'textbook', orientation: 'portrait', difficultCases: ['text_wrap_figure', 'sidebar', 'numbered_lists'], hasTable: false, hasKie: false, columns: 1 },

  // --- Reports, Editorial, Menus & Travel (11) ---
  { id: 'report_annual_figures', name: 'Annual Operations Report with Chart', docType: 'report', category: 'report', orientation: 'portrait', difficultCases: ['sidebar', 'embedded_chart', 'tiny_footnotes'], hasTable: true, hasKie: false, columns: 2 },
  { id: 'report_financial_brief', name: 'Executive Financial Brief', docType: 'report', category: 'report', orientation: 'portrait', difficultCases: ['borderless_table', 'embedded_chart', 'sidebar'], hasTable: true, hasKie: false, columns: 2 },
  { id: 'medical_lab_report', name: 'Clinical Diagnostic Lab Sheet', docType: 'lab_report', category: 'report', orientation: 'portrait', difficultCases: ['borderless_table', 'tiny_footnotes', 'signature', 'barcode_qr'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'report_lab_certificate_analysis', name: 'Quality Certificate of Analysis (COA)', docType: 'lab_report', category: 'report', orientation: 'portrait', difficultCases: ['overlapping_stamp', 'barcode_qr', 'signature'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'report_product_datasheet', name: 'Industrial Product Technical Datasheet', docType: 'datasheet', category: 'report', orientation: 'portrait', difficultCases: ['multi_column', 'text_wrap_figure', 'barcode_qr'], hasTable: true, hasKie: true, columns: 2 },
  { id: 'newspaper_3col_broadsheet', name: '3-Column Newspaper Broadsheet', docType: 'newspaper', category: 'editorial', orientation: 'portrait', difficultCases: ['multi_column', 'text_wrap_figure', 'sidebar'], hasTable: false, hasKie: false, columns: 3 },
  { id: 'magazine_2col_feature', name: '2-Column Magazine Feature', docType: 'magazine', category: 'editorial', orientation: 'portrait', difficultCases: ['multi_column', 'text_wrap_figure', 'rotated_text'], hasTable: false, hasKie: false, columns: 2 },
  { id: 'newsletter_community_digest', name: '3-Column Economic & Policy Digest', docType: 'newsletter', category: 'editorial', orientation: 'portrait', difficultCases: ['multi_column', 'sidebar', 'borderless_table'], hasTable: true, hasKie: false, columns: 3 },
  { id: 'menu_restaurant_bilingual', name: 'Bilingual Restaurant Menu', docType: 'menu', category: 'menu_pricelist', orientation: 'portrait', difficultCases: ['multi_column', 'dual_currency', 'borderless_table'], hasTable: true, hasKie: false, columns: 2 },
  { id: 'menu_cafe_beverage_board', name: 'Cafe & Bakery Dual-Column Menu Board', docType: 'menu', category: 'menu_pricelist', orientation: 'portrait', difficultCases: ['multi_column', 'dual_currency', 'sidebar'], hasTable: true, hasKie: false, columns: 2 },
  { id: 'pricelist_wholesale_catalog', name: 'Wholesale Catalog & Price List', docType: 'price_list', category: 'menu_pricelist', orientation: 'portrait', difficultCases: ['merged_cells', 'barcode_qr', 'dual_currency'], hasTable: true, hasKie: true, columns: 1 },
  { id: 'travel_boarding_itinerary', name: 'Flight & Coach E-Ticket Travel Itinerary', docType: 'itinerary', category: 'travel', orientation: 'portrait', difficultCases: ['barcode_qr', 'boxed_fields', 'borderless_table'], hasTable: true, hasKie: true, columns: 2 },

  // --- Complex Tables & Slides (10) ---
  { id: 'table_financial_balance', name: 'Nested Financial Balance Sheet', docType: 'financial_table', category: 'table_complex', orientation: 'portrait', difficultCases: ['nested_headers', 'merged_cells', 'borderless_table'], hasTable: true, hasKie: false, columns: 1 },
  { id: 'table_cashflow_quarterly', name: 'Multi-Quarter Cash Flow Statement', docType: 'financial_table', category: 'table_complex', orientation: 'landscape', difficultCases: ['nested_headers', 'borderless_table', 'dual_currency'], hasTable: true, hasKie: false, columns: 1 },
  { id: 'table_schedule_timetable', name: 'Academic Schedule with Rotated Headers', docType: 'schedule_table', category: 'table_complex', orientation: 'landscape', difficultCases: ['rotated_table_headers', 'merged_cells'], hasTable: true, hasKie: false, columns: 1 },
  { id: 'table_matrix_nested', name: 'Engineering Parameter Matrix', docType: 'nested_table', category: 'table_complex', orientation: 'landscape', difficultCases: ['nested_headers', 'rotated_table_headers', 'merged_cells'], hasTable: true, hasKie: false, columns: 1 },
  { id: 'table_project_gantt_matrix', name: 'Project Milestone & Department Matrix', docType: 'schedule_table', category: 'table_complex', orientation: 'landscape', difficultCases: ['rotated_table_headers', 'merged_cells', 'nested_headers'], hasTable: true, hasKie: false, columns: 1 },
  { id: 'table_multipage_continuation', name: 'Page-Break Continued Table Sheet', docType: 'continuation_table', category: 'table_complex', orientation: 'portrait', difficultCases: ['table_page_break', 'merged_cells', 'tiny_footnotes'], hasTable: true, hasKie: false, columns: 1 },
  { id: 'slide_executive_deck', name: 'Executive Deck Slide-as-Page', docType: 'slide', category: 'slide', orientation: 'landscape', difficultCases: ['embedded_chart', 'multi_column'], hasTable: false, hasKie: false, columns: 2 },
  { id: 'slide_comparison_matrix', name: 'Comparison Matrix Slide-as-Page', docType: 'slide', category: 'slide', orientation: 'landscape', difficultCases: ['merged_cells', 'rotated_text'], hasTable: true, hasKie: false, columns: 2 },
  { id: 'slide_kpi_metrics_grid', name: 'Executive KPI Metrics Dashboard Slide', docType: 'slide', category: 'slide', orientation: 'landscape', difficultCases: ['embedded_chart', 'multi_column', 'dual_currency'], hasTable: false, hasKie: false, columns: 2 },
  { id: 'slide_project_roadmap', name: 'Quarterly Roadmap & Timeline Slide', docType: 'slide', category: 'slide', orientation: 'landscape', difficultCases: ['multi_column', 'borderless_table'], hasTable: true, hasKie: false, columns: 3 },
] as const;

export interface RenderedTemplateHtml {
  template: TemplateMetadata;
  languageMode: LanguageMode;
  typography: TypographyChoice;
  width: number;
  height: number;
  html: string;
}

function esc(s: string): string {
  return s
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function makeLogoSvg(accent: string, initials: string): string {
  return `<svg width="46" height="46" viewBox="0 0 46 46" xmlns="http://www.w3.org/2000/svg">
    <rect x="2" y="2" width="42" height="42" rx="6" fill="${accent}" fill-opacity="0.12" stroke="${accent}" stroke-width="2"/>
    <path d="M12 32 L23 11 L34 32 Z" fill="none" stroke="${accent}" stroke-width="2.2"/>
    <text x="23" y="30" text-anchor="middle" font-size="10" font-weight="700" fill="${accent}">${esc(initials)}</text>
  </svg>`;
}

function makeQrSvg(rng: SeededRandom, size = 66): string {
  const n = 15;
  const cell = size / n;
  const rects: string[] = [`<rect width="${size}" height="${size}" fill="#fff"/>`];
  const drawFinder = (ox: number, oy: number) => {
    rects.push(`<rect x="${ox * cell}" y="${oy * cell}" width="${5 * cell}" height="${5 * cell}" fill="#111"/>`);
    rects.push(`<rect x="${(ox + 1) * cell}" y="${(oy + 1) * cell}" width="${3 * cell}" height="${3 * cell}" fill="#fff"/>`);
    rects.push(`<rect x="${(ox + 2) * cell}" y="${(oy + 2) * cell}" width="${cell}" height="${cell}" fill="#111"/>`);
  };
  drawFinder(0, 0);
  drawFinder(n - 5, 0);
  drawFinder(0, n - 5);
  for (let r = 0; r < n; r++) {
    for (let c = 0; c < n; c++) {
      const inFinder = (r < 6 && c < 6) || (r < 6 && c >= n - 6) || (r >= n - 6 && c < 6);
      if (!inFinder && rng.bool(0.46)) {
        rects.push(`<rect x="${(c * cell).toFixed(1)}" y="${(r * cell).toFixed(1)}" width="${cell.toFixed(1)}" height="${cell.toFixed(1)}" fill="#111"/>`);
      }
    }
  }
  return `<svg width="${size}" height="${size}" viewBox="0 0 ${size} ${size}" xmlns="http://www.w3.org/2000/svg">${rects.join('')}</svg>`;
}

function makeBarcodeSvg(rng: SeededRandom, code: string, w = 150, h = 42): string {
  let x = 6;
  const bars: string[] = [`<rect width="${w}" height="${h}" fill="#fff"/>`];
  while (x < w - 10) {
    const bw = rng.pick([1.2, 2.0, 3.0]);
    if (rng.bool(0.55)) {
      bars.push(`<rect x="${x.toFixed(1)}" y="3" width="${bw}" height="${h - 15}" fill="#111"/>`);
    }
    x += bw + rng.pick([1.2, 2.0]);
  }
  bars.push(`<text x="${w / 2}" y="${h - 2}" text-anchor="middle" font-size="8.5" font-family="IBM Plex Mono, monospace" fill="#111">${esc(code)}</text>`);
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" xmlns="http://www.w3.org/2000/svg">${bars.join('')}</svg>`;
}

function makeStampSvg(textTop: string, textBot: string, color: string, rotateDeg: number): string {
  return `<svg width="118" height="118" viewBox="0 0 118 118" style="transform:rotate(${rotateDeg}deg);" xmlns="http://www.w3.org/2000/svg">
    <circle cx="59" cy="59" r="53" fill="none" stroke="${color}" stroke-width="2.6" stroke-opacity="0.72"/>
    <circle cx="59" cy="59" r="46" fill="none" stroke="${color}" stroke-width="1.2" stroke-dasharray="3 2" stroke-opacity="0.7"/>
    <line x1="16" y1="59" x2="102" y2="59" stroke="${color}" stroke-width="1.2" stroke-opacity="0.65"/>
    <text x="59" y="48" text-anchor="middle" font-size="10.5" font-weight="700" fill="${color}" fill-opacity="0.78">${esc(textTop)}</text>
    <text x="59" y="75" text-anchor="middle" font-size="9.5" font-weight="600" fill="${color}" fill-opacity="0.78">${esc(textBot)}</text>
  </svg>`;
}

function makeSignatureSvg(rng: SeededRandom, ink = '#1e3a8a'): string {
  const y0 = rng.int(24, 34);
  const c1 = rng.int(18, 40);
  const c2 = rng.int(65, 95);
  return `<svg width="136" height="44" viewBox="0 0 136 44" xmlns="http://www.w3.org/2000/svg">
    <path d="M 8 ${y0} C ${c1} 6, ${c1 + 14} 38, ${c2} 16 C ${c2 + 12} 4, 108 36, 128 20" fill="none" stroke="${ink}" stroke-width="1.8" stroke-linecap="round"/>
    <path d="M 18 35 Q 68 28 118 33" fill="none" stroke="${ink}" stroke-width="1.1" stroke-opacity="0.7"/>
  </svg>`;
}

function makeBarChartSvg(rng: SeededRandom, accent: string, labels: string[], width = 320, height = 165): string {
  const vals = labels.map(() => rng.int(28, 95));
  const barW = Math.floor((width - 54) / labels.length) - 10;
  const parts: string[] = [
    `<rect width="${width}" height="${height}" fill="#f8fafc" stroke="#e2e8f0"/>`,
    `<line x1="36" y1="16" x2="36" y2="${height - 26}" stroke="#64748b" stroke-width="1"/>`,
    `<line x1="36" y1="${height - 26}" x2="${width - 12}" y2="${height - 26}" stroke="#64748b" stroke-width="1"/>`,
  ];
  for (let g = 1; g <= 4; g++) {
    const gy = height - 26 - ((height - 46) * g) / 4;
    parts.push(`<line x1="36" y1="${gy.toFixed(1)}" x2="${width - 12}" y2="${gy.toFixed(1)}" stroke="#e2e8f0" stroke-dasharray="2 2"/>`);
  }
  vals.forEach((v, i) => {
    const bh = ((height - 48) * v) / 100;
    const x = 44 + i * (barW + 10);
    const y = height - 26 - bh;
    parts.push(`<rect x="${x}" y="${y.toFixed(1)}" width="${barW}" height="${bh.toFixed(1)}" rx="2" fill="${accent}" fill-opacity="${(0.65 + (i % 3) * 0.12).toFixed(2)}"/>`);
    parts.push(`<text x="${x + barW / 2}" y="${(y - 4).toFixed(1)}" text-anchor="middle" font-size="8.5" fill="#334155">${v}</text>`);
    parts.push(`<text x="${x + barW / 2}" y="${height - 11}" text-anchor="middle" font-size="8.5" fill="#475569">${esc(labels[i])}</text>`);
  });
  return `<svg width="${width}" height="${height}" viewBox="0 0 ${width} ${height}" xmlns="http://www.w3.org/2000/svg">${parts.join('')}</svg>`;
}

function makeDiagramFigureSvg(rng: SeededRandom, accent: string, w = 220, h = 138): string {
  const shift = rng.int(0, 14);
  return `<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" xmlns="http://www.w3.org/2000/svg">
    <rect width="${w}" height="${h}" fill="#f1f5f9" stroke="#cbd5e1"/>
    <path d="M0 ${h - 24} Q ${w * 0.3} ${h - 58 - shift}, ${w * 0.6} ${h - 34} T ${w} ${h - 46} L ${w} ${h} L 0 ${h} Z" fill="${accent}" fill-opacity="0.22"/>
    <circle cx="${w * 0.72}" cy="${34 + shift * 0.4}" r="18" fill="${accent}" fill-opacity="0.35"/>
    <rect x="22" y="28" width="58" height="34" rx="4" fill="#fff" stroke="${accent}" stroke-width="1.5"/>
    <rect x="116" y="42" width="66" height="34" rx="4" fill="#fff" stroke="#475569" stroke-width="1.5"/>
    <line x1="80" y1="45" x2="116" y2="59" stroke="#334155" stroke-width="1.5" stroke-dasharray="3 2"/>
    <text x="51" y="49" text-anchor="middle" font-size="9" fill="#0f172a">Node A</text>
    <text x="149" y="63" text-anchor="middle" font-size="9" fill="#0f172a">Node B</text>
  </svg>`;
}

/**
 * Generates deterministic HTML + CSS for any of the 32 templates.
 * Every layout block carries semantic `data-*` attributes for exact DOM extraction in Stage A.
 */
export function renderTemplateDocument(options: {
  templateId: string;
  languageMode: LanguageMode;
  rng: SeededRandom;
  corpus: CorpusBundle;
  fontCss: string;
  forcedKhmerFontId?: string;
}): RenderedTemplateHtml {
  const template =
    TEMPLATE_CATALOG.find((t) => t.id === options.templateId) ??
    options.rng.pick(TEMPLATE_CATALOG);
  const { rng, corpus, languageMode } = options;
  const typo = sampleTypography(rng, options.forcedKhmerFontId);

  const width =
    template.orientation === 'landscape'
      ? 1060
      : template.orientation === 'narrow'
        ? 460
        : 820;
  const height =
    template.orientation === 'landscape'
      ? 750
      : template.orientation === 'narrow'
        ? 920
        : 1120;

  let elSeq = 0;
  const nextId = (prefix = 'el') => `${prefix}_${++elSeq}`;

  // Language picker helpers
  const pickLang = (prefer?: 'km' | 'en'): 'km' | 'en' => {
    if (languageMode === 'khmer') return 'km';
    if (languageMode === 'english') return 'en';
    if (prefer) return prefer;
    return rng.bool(0.55) ? 'km' : 'en';
  };

  const tText = (km: string, en: string, prefer?: 'km' | 'en'): string => {
    if (languageMode === 'khmer') return km;
    if (languageMode === 'english') return en;
    if (prefer === 'km') return km;
    if (prefer === 'en') return en;
    return rng.bool(0.5) ? `${km} / ${en}` : rng.bool(0.55) ? km : en;
  };

  const pickTitle = () => {
    const km = rng.pick(corpus.khmer.titles);
    const en = rng.pick(corpus.english.titles);
    return languageMode === 'mixed'
      ? `${esc(km)}<br/><span style="font-size:0.74em;font-weight:500;opacity:0.86;">${esc(en)}</span>`
      : esc(tText(km, en));
  };

  const pickSec = (idx: number) => {
    const km = corpus.khmer.sectionHeaders[idx % corpus.khmer.sectionHeaders.length];
    const en = corpus.english.sectionHeaders[idx % corpus.english.sectionHeaders.length];
    return esc(tText(km, en));
  };

  const pickPara = (prefer?: 'km' | 'en', maxChars?: number) => {
    const l = pickLang(prefer);
    const raw = l === 'km' ? rng.pick(corpus.khmer.paragraphs) : rng.pick(corpus.english.paragraphs);
    return esc(typeof maxChars === 'number' ? truncateKhmerSafe(raw, maxChars) : raw);
  };

  const pickList = (count: number) => {
    const items: string[] = [];
    for (let i = 0; i < count; i++) {
      const l = pickLang();
      items.push(esc(l === 'km' ? rng.pick(corpus.khmer.listItems) : rng.pick(corpus.english.listItems)));
    }
    return items;
  };

  const orgName = tText(rng.pick(corpus.entities.khmerCompanies), rng.pick(corpus.entities.englishCompanies));
  const personName = tText(rng.pick(corpus.entities.khmerNames), rng.pick(corpus.entities.englishNames));
  const addressStr = tText(rng.pick(corpus.entities.khmerAddresses), rng.pick(corpus.entities.englishAddresses));
  const year = rng.int(2024, 2026);
  const month = rng.int(1, 12);
  const day = rng.int(1, 28);
  const dateStr = formatDate(year, month, day, pickLang(), rng.bool(0.75));
  const phoneStr = generateFictionalPhone(rng, pickLang() === 'km');
  const docCode = generateFictionalId(rng, template.category.slice(0, 3).toUpperCase());
  const pageNum = rng.int(1, 24);
  const totalPages = pageNum + rng.int(0, 12);

  const fontStackBody = `'${typo.khmerBody.family}', '${typo.englishBody.family}', sans-serif`;
  const fontStackHeading = `'${typo.khmerHeading.family}', '${typo.englishHeading.family}', sans-serif`;
  const fontStackMono = `'${typo.mono.family}', monospace`;
  const fontStackHand = `'${typo.handwriting.family}', '${typo.khmerBody.family}', cursive`;

  const marginX = template.orientation === 'narrow' ? 24 : rng.int(38, 54);
  const marginY = template.orientation === 'narrow' ? 22 : rng.int(34, 48);

  const kiePairHtml = (
    keyText: string,
    valText: string,
    entityType: string,
    opts?: { handwritten?: boolean; col?: number; roBand?: number }
  ) => {
    const kId = nextId('kie_k');
    const vId = nextId('kie_v');
    const col = opts?.col ?? 0;
    const band = opts?.roBand ?? 2;
    const hwStyle = opts?.handwritten
      ? `font-family:${fontStackHand};font-size:${(typo.baseFontSizePx * 1.28).toFixed(1)}px;color:#1d4ed8;border-bottom:1px dotted #64748b;padding:0 6px;`
      : '';
    return `<div class="kie-row" data-el-id="${nextId('fld')}" data-category="form_field" data-col="${col}" data-ro-band="${band}">
      <span class="kie-key" data-kie-id="${kId}" data-kie-role="key" data-kie-entity="${entityType}" data-kie-link="${vId}">${esc(keyText)}:</span>
      <span class="kie-val" style="${hwStyle}" data-kie-id="${vId}" data-kie-role="value" data-kie-entity="${entityType}" data-kie-link="${kId}">${esc(valText)}</span>
    </div>`;
  };

  // Build reusable realistic tables
  const buildInvoiceTable = (borderless = false, mergedSummary = true) => {
    const rows = rng.sample(corpus.entities.lineItems, rng.int(4, 6));
    let subUsd = 0;
    const bodyRows = rows
      .map((item, idx) => {
        const qty = rng.int(1, 8);
        const lineUsd = item.unitPriceUsd * qty;
        subUsd += lineUsd;
        const desc = tText(item.km, item.en);
        const qtyDisp = languageMode === 'khmer' ? toKhmerDigits(qty) : String(qty);
        return `<tr>
          <td style="text-align:center;">${languageMode === 'khmer' ? toKhmerDigits(idx + 1) : idx + 1}</td>
          <td>${esc(item.sku)}</td>
          <td>${esc(desc)}</td>
          <td style="text-align:right;">${qtyDisp}</td>
          <td style="text-align:right;">${formatUsd(item.unitPriceUsd)}</td>
          <td style="text-align:right;">${formatUsd(lineUsd)}</td>
        </tr>`;
      })
      .join('');
    const vatUsd = subUsd * 0.1;
    const totalUsd = subUsd + vatUsd;
    const totalKhr = totalUsd * 4080;
    const summaryRows = mergedSummary
      ? `<tr><td colspan="4" rowspan="3" style="vertical-align:middle;font-size:0.88em;color:#475569;">${esc(tText('អត្រា\u200bប្តូរប្រាក់៖ ១ ដុល្លារ = ៤,០៨០ រៀល', 'Exchange Rate: 1 USD = 4,080 KHR'))}</td><td style="font-weight:600;text-align:right;">${esc(tText('សរុបរង', 'Subtotal'))}</td><td style="text-align:right;">${formatUsd(subUsd)}</td></tr>
         <tr><td style="font-weight:600;text-align:right;">VAT 10%</td><td style="text-align:right;">${formatUsd(vatUsd)}</td></tr>
         <tr style="background:${typo.accentColor}14;"><td style="font-weight:700;text-align:right;">${esc(tText('សរុប', 'Grand Total'))}</td><td style="font-weight:700;text-align:right;" data-kie-id="${nextId('kie_v')}" data-kie-role="value" data-kie-entity="amount">${formatUsd(totalUsd)} / ${formatRiel(totalKhr, languageMode === 'khmer')}</td></tr>`
      : `<tr><td colspan="5" style="text-align:right;font-weight:700;">${esc(tText('ទឹកប្រាក់\u200bសរុប', 'Total Due'))}</td><td style="text-align:right;font-weight:700;">${formatUsd(totalUsd)}</td></tr>`;

    return {
      totalUsd,
      totalKhr,
      html: `<div class="tbl-wrap" data-el-id="${nextId('tbl')}" data-category="table" data-col="0" data-ro-band="2" data-borderless="${borderless ? '1' : '0'}">
        <table class="doc-table ${borderless ? 'borderless' : ''}">
          <thead><tr>
            <th>#</th>
            <th>${esc(tText('កូដ', 'SKU'))}</th>
            <th>${esc(tText('បរិយាយ\u200bទំនិញ\u200bឬ\u200bសេវា', 'Description'))}</th>
            <th>${esc(tText('ចំនួន', 'Qty'))}</th>
            <th>${esc(tText('តម្លៃ\u200bឯកតា', 'Unit'))}</th>
            <th>${esc(tText('សរុប', 'Amount'))}</th>
          </tr></thead>
          <tbody>${bodyRows}${summaryRows}</tbody>
        </table>
      </div>`,
    };
  };

  const buildNestedComplexTable = (rotatedHeaders = false, borderless = false, continued = false) => {
    const courses = rng.sample(corpus.entities.courses, continued ? 7 : 5);
    const hRot = rotatedHeaders ? 'class="rot-th"' : '';
    const rowsHtml = courses
      .map((c, idx) => {
        const s1 = rng.int(72, 98);
        const s2 = rng.int(70, 99);
        const avg = ((s1 + s2) / 2).toFixed(1);
        const grade = Number(avg) >= 90 ? 'A' : Number(avg) >= 82 ? 'B+' : 'B';
        const deptCell =
          idx === 0
            ? `<td rowspan="2" style="font-weight:600;vertical-align:middle;">${esc(tText('មហាវិទ្យាល័យ\u200bវិទ្យាសាស្ត្រ', 'Faculty of Science'))}</td>`
            : idx === 2
              ? `<td rowspan="${courses.length - 2}" style="font-weight:600;vertical-align:middle;">${esc(tText('នាយកដ្ឋាន\u200bវិស្វកម្ម', 'Engineering Dept.'))}</td>`
              : '';
        return `<tr>
          ${deptCell}
          <td>${esc(c.code)}</td>
          <td>${esc(tText(c.km, c.en))}</td>
          <td style="text-align:center;">${languageMode === 'khmer' ? toKhmerDigits(c.credits) : c.credits}</td>
          <td style="text-align:right;">${s1}</td>
          <td style="text-align:right;">${s2}</td>
          <td style="text-align:right;font-weight:600;">${avg}</td>
          <td style="text-align:center;font-weight:700;">${grade}</td>
        </tr>`;
      })
      .join('');

    return `<div class="tbl-wrap" data-el-id="${nextId('tbl')}" data-category="table" data-col="0" data-ro-band="2" data-borderless="${borderless ? '1' : '0'}" data-continues-prev="${continued ? '1' : '0'}" data-continues-next="${continued ? '1' : '0'}">
      <table class="doc-table ${borderless ? 'borderless' : ''}">
        <thead>
          <tr>
            <th rowspan="2">${esc(tText('អង្គភាព', 'Division'))}</th>
            <th rowspan="2">${esc(tText('កូដ', 'Code'))}</th>
            <th rowspan="2">${esc(tText('មុខវិជ្ជា / កម្មវត្ថុ', 'Subject / Specification'))}</th>
            <th rowspan="2" ${hRot}><span>${esc(tText('ក្រេឌីត', 'Credits'))}</span></th>
            <th colspan="2">${esc(tText('ពិន្ទុ\u200bវាយតម្លៃ', 'Assessment Scores'))}</th>
            <th colspan="2">${esc(tText('លទ្ធផល\u200bសរុប', 'Final Standing'))}</th>
          </tr>
          <tr>
            <th ${hRot}><span>${esc(tText('ពាក់កណ្តាល', 'Midterm'))}</span></th>
            <th ${hRot}><span>${esc(tText('បញ្ចប់', 'Final'))}</span></th>
            <th ${hRot}><span>${esc(tText('មធ្យម', 'Avg'))}</span></th>
            <th ${hRot}><span>${esc(tText('និទ្ទេស', 'Grade'))}</span></th>
          </tr>
        </thead>
        <tbody>${rowsHtml}</tbody>
      </table>
    </div>`;
  };

  // Optional overlapping stamp or watermark
  const hasStamp = template.difficultCases.includes('overlapping_stamp') || template.difficultCases.includes('seal') || rng.bool(0.28);
  const stampHtml = hasStamp
    ? `<div class="floating-stamp" style="right:${rng.int(44, 140)}px;bottom:${rng.int(110, 260)}px;" data-el-id="${nextId('stamp')}" data-category="stamp" data-col="0" data-ro-band="3" data-rotated="${rng.int(-18, 16)}">${makeStampSvg(
        tText('បាន\u200bត្រួតពិនិត្យ', 'VERIFIED'),
        docCode,
        rng.pick(['#b91c1c', '#1d4ed8', '#991b1b']),
        rng.int(-18, 14)
      )}</div>`
    : '';

  const hasWatermark = template.difficultCases.includes('watermark') || rng.bool(0.18);
  const watermarkHtml = hasWatermark
    ? `<div class="doc-watermark" data-el-id="${nextId('wm')}" data-category="watermark" data-col="0" data-ro-band="6">${esc(tText('ឯកសារ\u200bគំរូ\u200bសំយោគ', 'SYNTHETIC SAMPLE'))}</div>`
    : '';

  // Page header & footer (common across most templates except thermal receipt & slide)
  const showHeaderFooter = template.orientation !== 'narrow' && template.category !== 'slide';
  const pageHeaderHtml = showHeaderFooter
    ? `<div class="page-header-bar">
        <div class="logo-box" data-el-id="${nextId('logo')}" data-category="logo" data-col="0" data-ro-band="0">${makeLogoSvg(typo.accentColor, docCode.slice(0, 2))}</div>
        <div class="header-text" data-el-id="${nextId('hdr')}" data-category="page_header" data-col="0" data-ro-band="0">
          <div style="font-weight:700;font-family:${fontStackHeading};font-size:1.05em;color:${typo.accentColor};">${esc(orgName)}</div>
          <div style="font-size:0.82em;color:#475569;">${esc(addressStr)} · ${esc(phoneStr)}</div>
        </div>
      </div>`
    : '';

  const footnoteHtml = `<div class="footnote-block" data-el-id="${nextId('fn')}" data-category="footnote" data-col="0" data-ro-band="5">${esc(
    tText(rng.pick(corpus.khmer.footnotes), rng.pick(corpus.english.footnotes))
  )}</div>`;

  const pageFooterHtml = showHeaderFooter
    ? `<div class="page-footer-bar">
        <div data-el-id="${nextId('ftr')}" data-category="page_footer" data-col="0" data-ro-band="6">${esc(orgName)} · Ref ${esc(docCode)}</div>
        <div data-el-id="${nextId('pgn')}" data-category="page_number" data-col="0" data-ro-band="6">${esc(
          languageMode === 'khmer'
            ? `ទំព័រ ${toKhmerDigits(pageNum)} / ${toKhmerDigits(totalPages)}`
            : `Page ${pageNum} of ${totalPages}`
        )}</div>
      </div>`
    : '';

  // Compose body per template category/id for true 66-template structural diversity!
  let bodyHtml = '';

  if (template.id === 'receipt_pos_thermal' || template.id === 'receipt_pharmacy_clinic') {
    const isPharm = template.id === 'receipt_pharmacy_clinic';
    const inv = buildInvoiceTable(true, false);
    bodyHtml = `
      <div style="text-align:center;margin-bottom:10px;" data-el-id="${nextId('logo')}" data-category="logo" data-col="0" data-ro-band="0">${makeLogoSvg(typo.accentColor, isPharm ? 'RX' : 'POS')}</div>
      <h1 class="doc-title" style="text-align:center;font-size:1.35em;" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(orgName)}</h1>
      <div class="kie-grid one-col">
        ${kiePairHtml(tText(isPharm ? 'លេខ\u200bវេជ្ជបញ្ជា' : 'លេខ\u200bវិក្កយបត្រ', isPharm ? 'Prescription No' : 'Receipt No'), docCode, 'id_number', { roBand: 2 })}
        ${kiePairHtml(tText('កាលបរិច្ឆេទ', 'Date'), dateStr, 'date', { roBand: 2 })}
        ${kiePairHtml(tText(isPharm ? 'អ្នកជំងឺ' : 'អ្នក\u200bគិត\u200bលុយ', isPharm ? 'Patient' : 'Cashier'), personName, 'name', { roBand: 2 })}
        ${kiePairHtml(tText('ទូរស័ព្ទ', 'Tel'), phoneStr, 'phone', { roBand: 2 })}
      </div>
      <hr class="dashed-hr"/>
      ${inv.html}
      ${
        isPharm
          ? `<aside class="sidebar-strip" data-el-id="${nextId('sb')}" data-category="sidebar" data-col="0" data-ro-band="3"><strong>${esc(tText('ការណែនាំ\u200bប្រើប្រាស់៖', 'Dosage Guidance:'))}</strong> ${esc(tText('ពិសា\u200bក្រោយ\u200bអាហារ\u200bព្រឹក\u200bនិង\u200bល្ងាច ១ គ្រាប់។', 'Take 1 tablet twice daily after meals. Store below 25°C.'))}</aside>`
          : ''
      }
      <hr class="dashed-hr"/>
      <div class="kie-grid one-col">
        ${kiePairHtml(tText('ទឹកប្រាក់\u200bសរុប (USD)', 'Total USD'), formatUsd(inv.totalUsd), 'amount', { roBand: 3 })}
        ${kiePairHtml(tText('ទឹកប្រាក់\u200bសរុប (រៀល)', 'Total KHR'), formatRiel(inv.totalKhr, languageMode === 'khmer'), 'amount', { roBand: 3 })}
      </div>
      <div style="display:flex;justify-content:center;gap:14px;margin-top:14px;">
        <div data-el-id="${nextId('qr')}" data-category="barcode_qr" data-col="0" data-ro-band="3">${makeBarcodeSvg(rng, docCode, 180, 44)}</div>
        <div data-el-id="${nextId('qr')}" data-category="barcode_qr" data-col="0" data-ro-band="3">${makeQrSvg(rng, 52)}</div>
      </div>
      <p class="doc-para" style="text-align:center;font-size:0.82em;margin-top:10px;" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="5">${esc(tText('សូម\u200bអរគុណ\u200bដែល\u200bបាន\u200bគាំទ្រ!', 'Thank you for your patronage!'))}</p>
    `;
  } else if (template.id === 'official_prakas_directive') {
    // Authentic centered Khmer Moul administrative directive / Prakas layout
    const articles = [1, 2, 3].map((n) => ({
      hdr: tText(`ប្រការ ${toKhmerDigits(n)}៖`, `Article ${n}:`),
      body: pickPara(),
    }));
    bodyHtml = `
      <div style="text-align:center;margin-bottom:10px;">
        <div style="font-family:'Moul','${typo.englishHeading.family}',serif;font-size:1.15em;color:${typo.inkColor};" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="1">${esc(tText('អាជ្ញាធរ\u200bរដ្ឋបាល\u200bគំរូ\u200bសំយោគ', 'SYNTHETIC ADMINISTRATIVE AUTHORITY'))}</div>
        <div style="font-size:0.9em;letter-spacing:0.08em;color:#334155;">❖ ═══════ ❖</div>
      </div>
      <h1 class="doc-title" style="text-align:center;font-family:'Moul','${typo.englishHeading.family}',serif;font-size:1.38em;color:${typo.accentColor};" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText('ប្រកាស\u200bស្តីពី\u200bនីតិវិធី\u200bគ្រប់គ្រង\u200bឯកសារ\u200bឌីជីថល', 'OFFICIAL DIRECTIVE ON DIGITAL RECORD STANDARDS'))}</h1>
      <div class="kie-grid two-col">
        ${kiePairHtml(tText('លេខ\u200bប្រកាស', 'Directive No'), docCode, 'id_number')}
        ${kiePairHtml(tText('កាលបរិច្ឆេទ', 'Effective Date'), dateStr, 'date')}
        ${kiePairHtml(tText('ស្ថាប័ន\u200bចេញ\u200bផ្សាយ', 'Issuing Office'), orgName, 'organization')}
        ${kiePairHtml(tText('អ្នក\u200bចុះ\u200bហត្ថលេខា', 'Signatory'), personName, 'name')}
      </div>
      <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p>
      ${articles
        .map(
          (a) => `<h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${esc(a.hdr)}</h2>
          <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${a.body}</p>`
        )
        .join('')}
      <div class="sig-row" style="justify-content:flex-end;margin-top:16px;">
        <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
          ${makeSignatureSvg(rng, '#1e3a8a')}
          <div class="sig-cap">${esc(personName)} · ${esc(tText('ប្រធាន\u200bនាយកដ្ឋាន', 'Director General'))}</div>
        </div>
      </div>
      ${footnoteHtml}
    `;
  } else if (template.category === 'legal') {
    const isParallel = template.columns === 2;
    const clauses = [1, 2, 3, 4].map((idx) => ({
      num: languageMode === 'khmer' ? toKhmerDigits(idx) : String(idx),
      text: pickPara(),
    }));
    bodyHtml = `
      <div class="legal-caption-box">
        <div style="font-weight:700;text-transform:uppercase;letter-spacing:0.06em;" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="1">${esc(tText('សំណុំ\u200bឯកសារ\u200bគតិយុត្ត\u200bគំរូ', 'INSTRUMENT OF STATUTORY RECORD'))}</div>
        <h1 class="doc-title" style="margin:4px 0 6px;" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText(rng.pick(corpus.khmer.titles), template.name))}</h1>
        <div class="kie-grid two-col" style="margin-bottom:0;background:transparent;border:none;padding:0;">
          ${kiePairHtml(tText('លេខ\u200bសំណុំរឿង', 'Docket / Instrument ID'), docCode, 'id_number')}
          ${kiePairHtml(tText('កាលបរិច្ឆេទ', 'Execution Date'), dateStr, 'date')}
          ${kiePairHtml(tText('ភាគី\u200bប្រកាស', 'Declarant / Principal'), personName, 'name')}
          ${kiePairHtml(tText('អង្គភាព\u200bពាក់ព័ន្ធ', 'Entity'), orgName, 'organization')}
        </div>
      </div>
      ${
        isParallel
          ? `<div class="multi-col cols-2">
              <div class="col-pane">
                <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${esc(corpus.khmer.sectionHeaders[3])}</h2>
                <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${esc(rng.pick(corpus.khmer.paragraphs))}</p>
                <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${esc(rng.pick(corpus.khmer.paragraphs))}</p>
              </div>
              <div class="col-pane">
                <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="1" data-ro-band="2">${esc(corpus.english.sectionHeaders[3])}</h2>
                <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="1" data-ro-band="2">${esc(rng.pick(corpus.english.paragraphs))}</p>
                <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="1" data-ro-band="2">${esc(rng.pick(corpus.english.paragraphs))}</p>
              </div>
            </div>`
          : `<ol class="doc-list legal-clauses" data-el-id="${nextId('lst')}" data-category="list" data-col="0" data-ro-band="2">
              ${clauses.map((c) => `<li data-el-id="${nextId('li')}" data-category="list_item" data-col="0" data-ro-band="2"><strong>(${esc(c.num)})</strong> ${c.text}</li>`).join('')}
            </ol>`
      }
      <div class="sig-row">
        <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
          ${makeSignatureSvg(rng)}
          <div class="sig-cap">${esc(personName)} · ${esc(tText('អ្នក\u200bប្រកាស', 'Declarant'))}</div>
        </div>
        <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
          ${makeSignatureSvg(rng, '#1e3a8a')}
          <div class="sig-cap">${esc(tText('សាក្សី / សារការី', 'Witness / Notary Public'))}</div>
        </div>
      </div>
      ${footnoteHtml}
    `;
  } else if (template.id === 'press_release_corporate') {
    bodyHtml = `
      <div class="press-banner" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="1">${esc(tText('សេចក្តី\u200bប្រកាស\u200bព័ត៌មាន — សម្រាប់\u200bផ្សព្វផ្សាយ\u200bជា\u200bសាធារណៈ', 'FOR IMMEDIATE RELEASE · CORPORATE COMMUNICATIONS'))}</div>
      <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${pickTitle()}</h1>
      <div class="textbook-split">
        <div class="tb-main">
          <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2"><strong>${esc(dateStr)} — </strong>${pickPara()}</p>
          <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p>
          <blockquote class="pull-quote" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">“${pickPara()}” — ${esc(personName)}</blockquote>
          <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p>
        </div>
        <aside class="tb-sidebar" data-el-id="${nextId('sb')}" data-category="sidebar" data-col="1" data-ro-band="4">
          <div style="font-weight:700;color:${typo.accentColor};margin-bottom:6px;">${esc(tText('ទំនាក់ទំនង\u200bសារព័ត៌មាន', 'Media Contact'))}</div>
          ${kiePairHtml(tText('អ្នក\u200bនាំពាក្យ', 'Spokesperson'), personName, 'name', { col: 1, roBand: 4 })}
          ${kiePairHtml(tText('ស្ថាប័ន', 'Organization'), orgName, 'organization', { col: 1, roBand: 4 })}
          ${kiePairHtml(tText('ទូរស័ព្ទ', 'Phone'), phoneStr, 'phone', { col: 1, roBand: 4 })}
          ${kiePairHtml(tText('លេខ\u200bសេចក្តី\u200bប្រកាស', 'Release ID'), docCode, 'id_number', { col: 1, roBand: 4 })}
          <div style="margin-top:10px;" data-el-id="${nextId('qr')}" data-category="barcode_qr" data-col="1" data-ro-band="4">${makeQrSvg(rng, 64)}</div>
        </aside>
      </div>
      ${footnoteHtml}
    `;
  } else if (template.category === 'payroll') {
    const baseUsd = rng.int(650, 2200);
    const allowUsd = rng.int(60, 280);
    const bonusUsd = rng.int(40, 180);
    const grossUsd = baseUsd + allowUsd + bonusUsd;
    const taxUsd = Number((grossUsd * 0.08).toFixed(2));
    const nssfUsd = Number((grossUsd * 0.02).toFixed(2));
    const netUsd = grossUsd - taxUsd - nssfUsd;
    const netKhr = netUsd * 4080;
    bodyHtml = `
      <div class="title-row">
        <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText('ប័ណ្ណ\u200bបើក\u200bប្រាក់បៀវត្ស\u200bប្រចាំ\u200bខែ', 'EMPLOYEE MONTHLY SALARY PAYSLIP'))}</h1>
        <div class="net-pay-pill" data-el-id="${nextId('fld')}" data-category="form_field" data-col="0" data-ro-band="1">
          <span class="kie-key" data-kie-id="kie_net_k" data-kie-role="key" data-kie-entity="amount" data-kie-link="kie_net_v">${esc(tText('ប្រាក់\u200bសុទ្ធ', 'Net Pay'))}:</span>
          <span class="kie-val" style="font-weight:700;color:${typo.accentColor};" data-kie-id="kie_net_v" data-kie-role="value" data-kie-entity="amount" data-kie-link="kie_net_k">${formatUsd(netUsd)} (${formatRiel(netKhr, languageMode === 'khmer')})</span>
        </div>
      </div>
      <div class="kie-grid two-col">
        ${kiePairHtml(tText('ឈ្មោះ\u200bបុគ្គលិក', 'Employee Name'), personName, 'name')}
        ${kiePairHtml(tText('លេខ\u200bសម្គាល់\u200bបុគ្គលិក', 'Employee ID'), docCode, 'id_number')}
        ${kiePairHtml(tText('កាលបរិច្ឆេទ\u200bបើក\u200bប្រាក់', 'Pay Date'), dateStr, 'date')}
        ${kiePairHtml(tText('ក្រុមហ៊ុន', 'Employer'), orgName, 'organization')}
      </div>
      <div class="multi-col cols-2">
        <div class="col-pane">
          <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${esc(tText('ប្រាក់\u200bចំណូល', 'Earnings'))}</h2>
          <div class="tbl-wrap" data-el-id="${nextId('tbl')}" data-category="table" data-col="0" data-ro-band="2" data-borderless="0">
            <table class="doc-table">
              <thead><tr><th>${esc(tText('បរិយាយ', 'Component'))}</th><th>USD ($)</th><th>${esc(tText('រៀល (៛)', 'KHR (៛)'))}</th></tr></thead>
              <tbody>
                <tr><td>${esc(tText('ប្រាក់ខែ\u200bគោល', 'Basic Salary'))}</td><td style="text-align:right;">${formatUsd(baseUsd)}</td><td style="text-align:right;">${formatRiel(baseUsd * 4080, languageMode === 'khmer')}</td></tr>
                <tr><td>${esc(tText('ប្រាក់\u200bឧបត្ថម្ភ', 'Transport & Meal'))}</td><td style="text-align:right;">${formatUsd(allowUsd)}</td><td style="text-align:right;">${formatRiel(allowUsd * 4080, languageMode === 'khmer')}</td></tr>
                <tr><td>${esc(tText('ប្រាក់\u200bលើកទឹកចិត្ត', 'Performance Bonus'))}</td><td style="text-align:right;">${formatUsd(bonusUsd)}</td><td style="text-align:right;">${formatRiel(bonusUsd * 4080, languageMode === 'khmer')}</td></tr>
                <tr style="font-weight:700;background:${typo.accentColor}12;"><td>${esc(tText('សរុប\u200bចំណូល', 'Gross Earnings'))}</td><td style="text-align:right;">${formatUsd(grossUsd)}</td><td style="text-align:right;">${formatRiel(grossUsd * 4080, languageMode === 'khmer')}</td></tr>
              </tbody>
            </table>
          </div>
        </div>
        <div class="col-pane">
          <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="1" data-ro-band="2">${esc(tText('ការ\u200bកាត់\u200bប្រាក់', 'Deductions'))}</h2>
          <div class="tbl-wrap" data-el-id="${nextId('tbl')}" data-category="table" data-col="1" data-ro-band="2" data-borderless="0">
            <table class="doc-table">
              <thead><tr><th>${esc(tText('បរិយាយ', 'Deduction'))}</th><th>USD ($)</th><th>${esc(tText('រៀល (៛)', 'KHR (៛)'))}</th></tr></thead>
              <tbody>
                <tr><td>${esc(tText('ពន្ធ\u200bលើ\u200bប្រាក់បៀវត្ស', 'Salary Tax (ToS)'))}</td><td style="text-align:right;">${formatUsd(taxUsd)}</td><td style="text-align:right;">${formatRiel(taxUsd * 4080, languageMode === 'khmer')}</td></tr>
                <tr><td>${esc(tText('បេឡា\u200bសន្តិសុខ\u200bសង្គម', 'Social Security'))}</td><td style="text-align:right;">${formatUsd(nssfUsd)}</td><td style="text-align:right;">${formatRiel(nssfUsd * 4080, languageMode === 'khmer')}</td></tr>
                <tr style="font-weight:700;background:${typo.accentColor}12;"><td>${esc(tText('សរុប\u200bការ\u200bកាត់\u200bប្រាក់', 'Total Deductions'))}</td><td style="text-align:right;">${formatUsd(taxUsd + nssfUsd)}</td><td style="text-align:right;">${formatRiel((taxUsd + nssfUsd) * 4080, languageMode === 'khmer')}</td></tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
      ${footnoteHtml}
    `;
  } else if (template.category === 'logistics') {
    const isBoq = template.id === 'construction_boq_estimate';
    const isDelivery = template.id === 'logistics_delivery_note';
    const inv = buildInvoiceTable(false, !isDelivery);
    const consignee = tText(rng.pick(corpus.entities.khmerCompanies), rng.pick(corpus.entities.englishCompanies));
    const boqTable = `<div class="tbl-wrap" data-el-id="${nextId('tbl')}" data-category="table" data-col="0" data-ro-band="2" data-borderless="0">
      <table class="doc-table">
        <thead>
          <tr>
            <th>${esc(tText('ល.រ', 'Item'))}</th>
            <th>${esc(tText('បរិយាយ\u200bការងារ', 'Work Package Description'))}</th>
            <th>${esc(tText('ឯកតា', 'Unit'))}</th>
            <th>${esc(tText('បរិមាណ', 'Qty'))}</th>
            <th>${esc(tText('តម្លៃ\u200bឯកតា', 'Rate'))}</th>
            <th>${esc(tText('ទឹកប្រាក់', 'Total'))}</th>
          </tr>
        </thead>
        <tbody>
          <tr style="background:${typo.accentColor}18;font-weight:700;"><td colspan="6">${esc(tText('ផ្នែក\u200bទី ១៖ ការងារ\u200bគ្រឹះ\u200bនិង\u200bរចនាសម្ព័ន្ធ', 'SECTION A: STRUCTURAL & CIVIL WORKS'))}</td></tr>
          <tr><td>A.1</td><td>${esc(tText('ការងារ\u200bបេតុង\u200bអាមេ\u200bកម្លាំង\u200bខ្ពស់', 'Reinforced Concrete Slab (Grade C30)'))}</td><td>m³</td><td style="text-align:right;">42</td><td style="text-align:right;">$118.00</td><td style="text-align:right;">$4,956.00</td></tr>
          <tr><td>A.2</td><td>${esc(tText('ដែក\u200bសំណង់\u200bនិង\u200bការ\u200bដំឡើង', 'Deformed Steel Rebar Fabrication'))}</td><td>ton</td><td style="text-align:right;">6.5</td><td style="text-align:right;">$890.00</td><td style="text-align:right;">$5,785.00</td></tr>
          <tr style="background:${typo.accentColor}18;font-weight:700;"><td colspan="6">${esc(tText('ផ្នែក\u200bទី ២៖ ប្រព័ន្ធ\u200bអគ្គិសនី\u200bនិង\u200bមេកានិក', 'SECTION B: MEP & INSTRUMENTATION'))}</td></tr>
          <tr><td>B.1</td><td>${esc(tText('ទូ\u200bចែកចាយ\u200bអគ្គិសនី\u200bមេ', 'Main Distribution Switchboard Panel'))}</td><td>set</td><td style="text-align:right;">2</td><td style="text-align:right;">$1,450.00</td><td style="text-align:right;">$2,900.00</td></tr>
          <tr><td>B.2</td><td>${esc(tText('ការ\u200bតេស្ត\u200bនិង\u200bដាក់\u200bឱ្យ\u200bដំណើរការ', 'Commissioning & Safety Inspection'))}</td><td>lot</td><td style="text-align:right;">1</td><td style="text-align:right;">$1,120.00</td><td style="text-align:right;">$1,120.00</td></tr>
          <tr style="font-weight:700;"><td colspan="5" style="text-align:right;">${esc(tText('សរុប\u200bតម្លៃ\u200bប៉ាន់ស្មាន', 'GRAND TOTAL ESTIMATE'))}</td><td style="text-align:right;">$14,761.00</td></tr>
        </tbody>
      </table>
    </div>`;
    bodyHtml = `
      <div class="title-row">
        <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText(rng.pick(corpus.khmer.titles), template.name))}</h1>
        <div data-el-id="${nextId('bc')}" data-category="barcode_qr" data-col="0" data-ro-band="1">${makeBarcodeSvg(rng, docCode, 165, 42)}</div>
      </div>
      <div class="quad-box-grid">
        <div class="quad-cell">
          <div class="quad-lbl">${esc(tText('អ្នក\u200bផ្ញើ / អ្នក\u200bផ្គត់ផ្គង់', 'Shipper / Supplier'))}</div>
          ${kiePairHtml(tText('ក្រុមហ៊ុន', 'Company'), orgName, 'organization', { col: 0 })}
          ${kiePairHtml(tText('អាសយដ្ឋាន', 'Address'), addressStr, 'address', { col: 0 })}
        </div>
        <div class="quad-cell">
          <div class="quad-lbl">${esc(tText('អ្នក\u200bទទួល / គម្រោង', 'Consignee / Buyer'))}</div>
          ${kiePairHtml(tText('ក្រុមហ៊ុន', 'Consignee'), consignee, 'organization', { col: 1 })}
          ${kiePairHtml(tText('អ្នក\u200bទំនាក់ទំនង', 'Attention'), personName, 'name', { col: 1 })}
        </div>
        <div class="quad-cell">
          ${kiePairHtml(tText('លេខ\u200bឯកសារ', 'Document No'), docCode, 'id_number', { col: 0 })}
          ${kiePairHtml(tText('កាលបរិច្ឆេទ', 'Dispatch Date'), dateStr, 'date', { col: 0 })}
        </div>
        <div class="quad-cell">
          ${kiePairHtml(tText('ទូរស័ព្ទ', 'Contact Phone'), phoneStr, 'phone', { col: 1 })}
          ${kiePairHtml(tText('លក្ខខណ្ឌ', 'Incoterms'), 'CIF / DDP Phnom Penh', 'other', { col: 1 })}
        </div>
      </div>
      ${isBoq ? boqTable : inv.html}
      <div class="sig-row">
        <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
          ${makeSignatureSvg(rng)}
          <div class="sig-cap">${esc(tText('ហត្ថលេខា\u200bអ្នក\u200bប្រគល់', 'Dispatched By'))}</div>
        </div>
        <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
          ${makeSignatureSvg(rng, '#1e40af')}
          <div class="sig-cap">${esc(tText('ហត្ថលេខា\u200bអ្នក\u200bទទួល', 'Received In Good Order'))}</div>
        </div>
        <div data-el-id="${nextId('qr')}" data-category="barcode_qr" data-col="0" data-ro-band="3">${makeQrSvg(rng, 58)}</div>
      </div>
      ${footnoteHtml}
    `;
  } else if (template.category === 'exam') {
    const qItems = [1, 2, 3].map((qIdx) => ({
      num: languageMode === 'khmer' ? toKhmerDigits(qIdx) : String(qIdx),
      prompt: pickPara(),
      opts: pickList(4),
    }));
    bodyHtml = `
      <div class="legal-caption-box">
        <h1 class="doc-title" style="margin:0 0 6px;text-align:center;" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText('វិញ្ញាសា\u200bប្រឡង\u200bបញ្ចប់\u200bឆមាស', 'UNIVERSITY SEMESTER EXAMINATION PAPER'))}</h1>
        <div class="kie-grid two-col" style="margin-bottom:0;background:transparent;border:none;padding:0;">
          ${kiePairHtml(tText('ឈ្មោះ\u200bបេក្ខជន', 'Candidate Name'), personName, 'name', { handwritten: true })}
          ${kiePairHtml(tText('លេខ\u200bតុ / កូដ', 'Seat / Exam ID'), docCode, 'id_number', { handwritten: true })}
          ${kiePairHtml(tText('កាលបរិច្ឆេទ', 'Exam Date'), dateStr, 'date')}
          ${kiePairHtml(tText('រយៈពេល', 'Duration'), tText('៩០ នាទី', '90 Minutes'), 'other')}
        </div>
      </div>
      <div class="formula-block" data-el-id="${nextId('eq')}" data-category="formula" data-col="0" data-ro-band="2">${esc(rng.pick(corpus.english.formulas))}</div>
      ${qItems
        .map(
          (q) => `<div style="margin-bottom:10px;">
            <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${esc(tText(`សំណួរ\u200bទី ${q.num}`, `Question ${q.num}`))}</h2>
            <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${q.prompt}</p>
            <div class="checkbox-row" data-el-id="${nextId('chk')}" data-category="form_field" data-col="0" data-ro-band="2">
              ${q.opts
                .slice(0, 4)
                .map((opt, oi) => `<span class="chk-item"><span class="chk-box">${oi === (qItems.indexOf(q) % 4) ? '✓' : '&nbsp;'}</span> <strong>${String.fromCharCode(65 + oi)}.</strong> ${opt.slice(0, 46)}</span>`)
                .join('')}
            </div>
          </div>`
        )
        .join('')}
      ${footnoteHtml}
    `;
  } else if (template.id === 'academic_research_2col') {
    const chartId = nextId('cht');
    bodyHtml = `
      <h1 class="doc-title" style="text-align:center;font-size:1.42em;margin-bottom:4px;" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${pickTitle()}</h1>
      <p class="doc-para" style="text-align:center;font-size:0.88em;color:#334155;margin-bottom:10px;" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="1">${esc(personName)} · ${esc(orgName)} · ${esc(dateStr)}</p>
      <div class="abstract-box" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="1"><strong>${esc(tText('សេចក្តី\u200bសង្ខេប៖', 'Abstract —'))}</strong> ${pickPara()}</div>
      <div class="multi-col cols-2">
        <div class="col-pane">
          <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">1. ${pickSec(0)}</h2>
          <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p>
          <div class="formula-block" data-el-id="${nextId('eq')}" data-category="formula" data-col="0" data-ro-band="2">${esc(rng.pick(corpus.english.formulas))}</div>
          <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p>
        </div>
        <div class="col-pane">
          <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="1" data-ro-band="2">2. ${pickSec(1)}</h2>
          <div data-el-id="${chartId}" data-category="chart" data-col="1" data-ro-band="2">${makeBarChartSvg(rng, typo.accentColor, ['M1', 'M2', 'M3', 'M4', 'Ours'], 330, 155)}</div>
          <div class="fig-caption" data-el-id="${nextId('cap')}" data-category="caption" data-parent-id="${chartId}" data-col="1" data-ro-band="2">${esc(tText(rng.pick(corpus.khmer.captions), rng.pick(corpus.english.captions)))}</div>
          <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="1" data-ro-band="2">${pickPara()}</p>
          <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="1" data-ro-band="2">${esc(tText('ឯកសារ\u200bយោង', 'References'))}</h2>
          <ol class="doc-list" style="font-size:0.84em;" data-el-id="${nextId('lst')}" data-category="list" data-col="1" data-ro-band="2">
            ${pickList(3).map((li) => `<li data-el-id="${nextId('li')}" data-category="list_item" data-col="1" data-ro-band="2">${li}</li>`).join('')}
          </ol>
        </div>
      </div>
      ${footnoteHtml}
    `;
  } else if (template.id === 'academic_syllabus_course') {
    bodyHtml = `
      <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText('កម្មវិធី\u200bសិក្សា\u200bនិង\u200bកាលវិភាគ\u200bមុខវិជ្ជា', 'UNIVERSITY COURSE SYLLABUS & WEEKLY SCHEDULE'))}</h1>
      <div class="kie-grid two-col">
        ${kiePairHtml(tText('សាស្ត្រាចារ្យ', 'Instructor'), personName, 'name')}
        ${kiePairHtml(tText('កូដ\u200bមុខវិជ្ជា', 'Course Code'), docCode, 'id_number')}
        ${kiePairHtml(tText('ឆមាស', 'Term'), dateStr, 'date')}
        ${kiePairHtml(tText('មហាវិទ្យាល័យ', 'Faculty'), orgName, 'organization')}
      </div>
      <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${esc(tText('ការ\u200bបែងចែក\u200bពិន្ទុ', 'Grading Breakdown'))}</h2>
      <div class="tbl-wrap" data-el-id="${nextId('tbl')}" data-category="table" data-col="0" data-ro-band="2" data-borderless="1">
        <table class="doc-table borderless">
          <thead><tr><th>${esc(tText('ផ្នែក\u200bវាយតម្លៃ', 'Component'))}</th><th>${esc(tText('ទម្ងន់', 'Weight'))}</th><th>${esc(tText('សប្តាហ៍', 'Schedule'))}</th></tr></thead>
          <tbody>
            <tr><td>${esc(tText('កិច្ចការ\u200bស្រាវជ្រាវ\u200bប្រចាំ\u200bសប្តាហ៍', 'Weekly Lab Assignments'))}</td><td>30%</td><td>Weeks 2–12</td></tr>
            <tr><td>${esc(tText('ប្រឡង\u200bពាក់កណ្តាល\u200bឆមាស', 'Midterm Examination'))}</td><td>30%</td><td>Week 7</td></tr>
            <tr><td>${esc(tText('គម្រោង\u200bបញ្ចប់\u200bនិង\u200bការ\u200bប្រឡង', 'Final Project & Exam'))}</td><td>40%</td><td>Week 15</td></tr>
          </tbody>
        </table>
      </div>
      <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${esc(tText('ផែនការ\u200bបង្រៀន\u200bប្រចាំ\u200bសប្តាហ៍', 'Weekly Topics'))}</h2>
      <ol class="doc-list" data-el-id="${nextId('lst')}" data-category="list" data-col="0" data-ro-band="2">
        ${pickList(5).map((li) => `<li data-el-id="${nextId('li')}" data-category="list_item" data-col="0" data-ro-band="2">${li}</li>`).join('')}
      </ol>
      ${footnoteHtml}
    `;
  } else if (template.id === 'textbook_bilingual_glossary') {
    const entries = corpus.entities.courses.slice(0, 6);
    const half = Math.ceil(entries.length / 2);
    const renderGloss = (list: typeof entries, colIdx: number) =>
      list
        .map(
          (item) => `<div style="margin-bottom:10px;" data-el-id="${nextId('p')}" data-category="paragraph" data-col="${colIdx}" data-ro-band="2">
            <div><strong style="color:${typo.accentColor};">${esc(item.km)}</strong> · <span style="font-family:${fontStackMono};font-size:0.86em;">[${esc(item.code)}]</span></div>
            <div style="font-weight:600;">${esc(item.en)}</div>
            <div>${pickPara(undefined, 150)}</div>
          </div>`
        )
        .join('');
    bodyHtml = `
      <h1 class="doc-title" style="border-bottom:2px solid ${typo.accentColor};padding-bottom:6px;" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText('សទ្ទានុក្រម\u200bបច្ចេកទេស\u200bខ្មែរ–អង់គ្លេស', 'BILINGUAL TECHNICAL GLOSSARY & LEXICON'))}</h1>
      <div class="multi-col cols-2">
        <div class="col-pane">${renderGloss(entries.slice(0, half), 0)}</div>
        <div class="col-pane">${renderGloss(entries.slice(half), 1)}</div>
      </div>
      <aside class="sidebar-strip" data-el-id="${nextId('sb')}" data-category="sidebar" data-col="0" data-ro-band="4"><strong>${esc(tText('កំណត់\u200bសម្គាល់\u200bសទ្ទានុក្រម៖', 'Lexicon Usage Note:'))}</strong> ${pickPara()}</aside>
      ${footnoteHtml}
    `;
  } else if (template.category === 'travel') {
    bodyHtml = `
      <div class="title-row">
        <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText('សំបុត្រ\u200bធ្វើដំណើរ\u200bអេឡិចត្រូនិក', 'ELECTRONIC TICKET & TRAVEL ITINERARY'))}</h1>
        <div data-el-id="${nextId('qr')}" data-category="barcode_qr" data-col="0" data-ro-band="1">${makeQrSvg(rng, 66)}</div>
      </div>
      <div class="route-strip" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="1">
        <span>PNH (${esc(tText('ភ្នំពេញ', 'Phnom Penh'))})</span>
        <span>→</span>
        <span>SAI (${esc(tText('សៀមរាប', 'Siem Reap'))})</span>
        <span style="margin-left:auto;font-family:${fontStackMono};">${esc(docCode)}</span>
      </div>
      <div class="kie-grid two-col">
        ${kiePairHtml(tText('ឈ្មោះ\u200bអ្នកដំណើរ', 'Passenger Name'), personName, 'name')}
        ${kiePairHtml(tText('លេខ\u200bកក់ (PNR)', 'Booking Ref'), docCode, 'id_number')}
        ${kiePairHtml(tText('ថ្ងៃ\u200bចេញដំណើរ', 'Departure Date'), dateStr, 'date')}
        ${kiePairHtml(tText('ក្រុមហ៊ុន\u200bដឹកជញ្ជូន', 'Carrier'), orgName, 'organization')}
      </div>
      <div class="tbl-wrap" data-el-id="${nextId('tbl')}" data-category="table" data-col="0" data-ro-band="2" data-borderless="1">
        <table class="doc-table borderless">
          <thead><tr><th>${esc(tText('ជើង\u200bហោះហើរ', 'Segment'))}</th><th>${esc(tText('ចេញ\u200bពី', 'Origin'))}</th><th>${esc(tText('ទៅ\u200bកាន់', 'Destination'))}</th><th>${esc(tText('ម៉ោង', 'Time'))}</th><th>${esc(tText('កៅអី', 'Seat'))}</th></tr></thead>
          <tbody>
            <tr><td>KH-204</td><td>Phnom Penh (PNH)</td><td>Siem Reap (SAI)</td><td>08:15 – 09:10</td><td>14A</td></tr>
            <tr><td>KH-209</td><td>Siem Reap (SAI)</td><td>Phnom Penh (PNH)</td><td>17:40 – 18:35</td><td>12C</td></tr>
          </tbody>
        </table>
      </div>
      <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="3">${pickPara()}</p>
      <div style="margin-top:8px;" data-el-id="${nextId('bc')}" data-category="barcode_qr" data-col="0" data-ro-band="3">${makeBarcodeSvg(rng, docCode, 220, 48)}</div>
      ${footnoteHtml}
    `;
  } else if (template.id === 'table_cashflow_quarterly') {
    const items = [
      { km: 'ចំណូល\u200bប្រតិបត្តិការ', en: 'Operating Revenue' },
      { km: 'ចំណាយ\u200bផ្ទាល់\u200bលើ\u200bសេវា', en: 'Direct Cost of Services' },
      { km: 'ចំណាយ\u200bរដ្ឋបាល\u200bទូទៅ', en: 'General & Admin Expense' },
      { km: 'ការ\u200bវិនិយោគ\u200bឧបករណ៍', en: 'Capital Expenditure (CapEx)' },
      { km: 'លំហូរ\u200bសាច់ប្រាក់\u200bសុទ្ធ', en: 'Net Cash Flow' },
    ];
    const rows = items
      .map((it, idx) => {
        const vals = [rng.int(120, 420), rng.int(140, 450), rng.int(150, 480), rng.int(170, 520)];
        const ytd = vals.reduce((a, b) => a + b, 0);
        const yoy = `+${rng.float(4.2, 18.5).toFixed(1)}%`;
        const bold = idx === items.length - 1 ? 'style="font-weight:700;border-top:2px solid #0f172a;"' : '';
        return `<tr ${bold}><td>${esc(tText(it.km, it.en))}</td>${vals.map((v) => `<td style="text-align:right;">$${v},000</td>`).join('')}<td style="text-align:right;font-weight:600;">$${ytd},000</td><td style="text-align:right;">${yoy}</td></tr>`;
      })
      .join('');
    bodyHtml = `
      <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText('របាយការណ៍\u200bលំហូរ\u200bសាច់ប្រាក់\u200bប្រចាំ\u200bត្រីមាស', 'MULTI-QUARTER CASH FLOW STATEMENT'))}</h1>
      <div class="tbl-wrap" data-el-id="${nextId('tbl')}" data-category="table" data-col="0" data-ro-band="2" data-borderless="1">
        <table class="doc-table borderless">
          <thead>
            <tr>
              <th rowspan="2">${esc(tText('គណនី / ប្រភេទ', 'Line Account'))}</th>
              <th colspan="4" style="text-align:center;">${esc(tText(`ឆ្នាំ\u200bសារពើពន្ធ ${year}`, `Fiscal Year ${year}`))}</th>
              <th colspan="2" style="text-align:center;">${esc(tText('សង្ខេប', 'Summary'))}</th>
            </tr>
            <tr><th>Q1</th><th>Q2</th><th>Q3</th><th>Q4</th><th>YTD</th><th>YoY</th></tr>
          </thead>
          <tbody>${rows}</tbody>
        </table>
      </div>
      <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="3">${pickPara()}</p>
      ${footnoteHtml}
    `;
  } else if (template.id === 'report_lab_certificate_analysis' || template.id === 'report_product_datasheet') {
    const isCoa = template.id === 'report_lab_certificate_analysis';
    const figId = nextId('fig');
    bodyHtml = `
      <div class="title-row">
        <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText(isCoa ? 'វិញ្ញាបនបត្រ\u200bវិភាគ\u200bគុណភាព\u200bមន្ទីរពិសោធន៍' : 'សន្លឹក\u200bទិន្នន័យ\u200bបច្ចេកទេស\u200bផលិតផល', template.name))}</h1>
        <div data-el-id="${nextId('qr')}" data-category="barcode_qr" data-col="0" data-ro-band="1">${makeQrSvg(rng, 60)}</div>
      </div>
      <div class="kie-grid two-col">
        ${kiePairHtml(tText(isCoa ? 'លេខ\u200bឡូតិ៍\u200bគំរូ' : 'ម៉ូដែល\u200bផលិតផល', isCoa ? 'Batch / Sample ID' : 'Model Number'), docCode, 'id_number')}
        ${kiePairHtml(tText('កាលបរិច្ឆេទ', 'Date'), dateStr, 'date')}
        ${kiePairHtml(tText('អ្នក\u200bផលិត / មន្ទីរពិសោធន៍', 'Origin Facility'), orgName, 'organization')}
        ${kiePairHtml(tText('អ្នក\u200bត្រួតពិនិត្យ', 'Lead Engineer'), personName, 'name')}
      </div>
      ${
        !isCoa
          ? `<div class="multi-col cols-2" style="margin-bottom:10px;">
              <div class="col-pane"><p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p></div>
              <div class="col-pane">
                <div data-el-id="${figId}" data-category="figure" data-col="1" data-ro-band="2">${makeDiagramFigureSvg(rng, typo.accentColor, 260, 118)}</div>
                <div class="fig-caption" data-el-id="${nextId('cap')}" data-category="caption" data-parent-id="${figId}" data-col="1" data-ro-band="2">${esc(tText(rng.pick(corpus.khmer.captions), rng.pick(corpus.english.captions)))}</div>
              </div>
            </div>`
          : ''
      }
      <div class="tbl-wrap" data-el-id="${nextId('tbl')}" data-category="table" data-col="0" data-ro-band="2" data-borderless="0">
        <table class="doc-table">
          <thead><tr><th>${esc(tText('ប៉ារ៉ាម៉ែត្រ', 'Parameter'))}</th><th>${esc(tText('វិធីសាស្ត្រ', 'Method / Std'))}</th><th>${esc(tText('លក្ខខណ្ឌ\u200bកំណត់', 'Specification'))}</th><th>${esc(tText('លទ្ធផល', 'Measured'))}</th><th>${esc(tText('ស្ថានភាព', 'Status'))}</th></tr></thead>
          <tbody>
            <tr><td>${esc(tText('កម្រិត\u200bសំណើម', 'Moisture Content'))}</td><td>ISO-712</td><td>≤ 12.5%</td><td>10.8%</td><td style="font-weight:700;color:#166534;">PASS</td></tr>
            <tr><td>${esc(tText('ភាព\u200bសុទ្ធ\u200bសារធាតុ', 'Purity Assay'))}</td><td>HPLC-04</td><td>≥ 98.0%</td><td>99.2%</td><td style="font-weight:700;color:#166534;">PASS</td></tr>
            <tr><td>${esc(tText('តង់ស្យុង / pH', 'Nominal Rating'))}</td><td>IEC-609</td><td>6.5 – 7.4</td><td>7.02</td><td style="font-weight:700;color:#166534;">PASS</td></tr>
            <tr><td>${esc(tText('ភាព\u200bធន់\u200bសីតុណ្ហភាព', 'Thermal Stability'))}</td><td>ASTM-D4</td><td>-10°C to +65°C</td><td>+70°C</td><td style="font-weight:700;color:#166534;">PASS</td></tr>
          </tbody>
        </table>
      </div>
      <div class="sig-row">
        <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
          ${makeSignatureSvg(rng)}
          <div class="sig-cap">${esc(personName)} · ${esc(tText('ប្រធាន\u200bធានា\u200bគុណភាព', 'QA Director'))}</div>
        </div>
        <div data-el-id="${nextId('bc')}" data-category="barcode_qr" data-col="0" data-ro-band="3">${makeBarcodeSvg(rng, docCode, 160, 42)}</div>
      </div>
      ${footnoteHtml}
    `;
  } else if (template.id === 'form_visa_entry_card' || template.id === 'form_bank_wire_transfer') {
    const isWire = template.id === 'form_bank_wire_transfer';
    bodyHtml = `
      <div class="title-row">
        <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText(isWire ? 'ប័ណ្ណ\u200bផ្ទេរ\u200bប្រាក់\u200bអន្តរជាតិ' : 'ប័ណ្ណ\u200bប្រកាស\u200bចេញ–ចូល\u200bព្រំដែន', template.name))}</h1>
        <div data-el-id="${nextId('bc')}" data-category="barcode_qr" data-col="0" data-ro-band="1">${makeBarcodeSvg(rng, docCode, 170, 40)}</div>
      </div>
      <div class="boxed-form-grid">
        ${kiePairHtml(tText(isWire ? 'អ្នក\u200bផ្ទេរ\u200bប្រាក់' : 'នាម\u200bនិង\u200bគោត្តនាម', isWire ? 'Ordering Customer' : 'Full Name'), personName, 'name', { handwritten: true })}
        ${kiePairHtml(tText(isWire ? 'លេខ\u200bគណនី / SWIFT' : 'លេខ\u200bលិខិតឆ្លងដែន', isWire ? 'Account / SWIFT' : 'Passport / Ref ID'), docCode, 'id_number', { handwritten: true })}
        ${kiePairHtml(tText('កាលបរិច្ឆេទ', 'Date'), dateStr, 'date', { handwritten: true })}
        ${kiePairHtml(tText(isWire ? 'ធនាគារ\u200bទទួល' : 'អាសយដ្ឋាន\u200bស្នាក់នៅ', isWire ? 'Beneficiary Bank' : 'Stay Address'), isWire ? orgName : addressStr, isWire ? 'organization' : 'address')}
        ${kiePairHtml(tText('ទូរស័ព្ទ', 'Telephone'), phoneStr, 'phone', { handwritten: true })}
        ${kiePairHtml(tText(isWire ? 'ចំនួន\u200bទឹកប្រាក់' : 'គោលបំណង', isWire ? 'Transfer Amount' : 'Purpose'), isWire ? `${formatUsd(rng.int(400, 9500))} (${formatRiel(rng.int(1600000, 38000000), languageMode === 'khmer')})` : tText('ធុរកិច្ច / សន្និសីទ', 'Business / Conference'), isWire ? 'amount' : 'other', { handwritten: true })}
      </div>
      <div class="checkbox-row" data-el-id="${nextId('chk')}" data-category="form_field" data-col="0" data-ro-band="2">
        <span class="chk-item"><span class="chk-box">✓</span> ${esc(tText(isWire ? 'ថ្លៃ\u200bសេវា OUR' : 'ធុរកិច្ច', isWire ? 'Charges: OUR' : 'Business'))}</span>
        <span class="chk-item"><span class="chk-box">&nbsp;</span> ${esc(tText(isWire ? 'ថ្លៃ\u200bសេវា SHA' : 'ទេសចរណ៍', isWire ? 'Charges: SHA' : 'Tourism'))}</span>
        <span class="chk-item"><span class="chk-box">&nbsp;</span> ${esc(tText(isWire ? 'ថ្លៃ\u200bសេវា BEN' : 'សិក្សា', isWire ? 'Charges: BEN' : 'Academic'))}</span>
      </div>
      <div class="sig-row">
        <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
          ${makeSignatureSvg(rng, '#1e40af')}
          <div class="sig-cap">${esc(tText('ហត្ថលេខា\u200bអ្នក\u200bប្រកាស', 'Authorized Signature'))}</div>
        </div>
        <div data-el-id="${nextId('qr')}" data-category="barcode_qr" data-col="0" data-ro-band="3">${makeQrSvg(rng, 54)}</div>
      </div>
    `;
  } else if (template.id === 'form_site_inspection_checklist') {
    const checkItems = [
      { km: 'ឧបករណ៍\u200bការពារ\u200bសុវត្ថិភាព (PPE)', en: 'Personal Protective Equipment (PPE)', status: 'PASS' },
      { km: 'ប្រព័ន្ធ\u200bការពារ\u200bអគ្គិភ័យ', en: 'Fire Extinguishers & Exit Clearance', status: 'PASS' },
      { km: 'ការ\u200bតភ្ជាប់\u200bខ្សែដី\u200bអគ្គិសនី', en: 'Electrical Grounding & Lockout Tags', status: 'PASS' },
      { km: 'របាំង\u200bសុវត្ថិភាព\u200bរន្ទា', en: 'Scaffolding Guardrails & Toe-Boards', status: 'FIX' },
      { km: 'ស្លាក\u200bសញ្ញា\u200bព្រមាន\u200bគ្រោះថ្នាក់', en: 'Hazard Signage & First-Aid Kit', status: 'PASS' },
    ];
    bodyHtml = `
      <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText('បញ្ជី\u200bត្រួតពិនិត្យ\u200bសុវត្ថិភាព\u200bការដ្ឋាន', 'ENGINEERING SITE SAFETY INSPECTION CHECKLIST'))}</h1>
      <div class="kie-grid two-col">
        ${kiePairHtml(tText('អធិការ\u200bត្រួតពិនិត្យ', 'Inspector'), personName, 'name', { handwritten: true })}
        ${kiePairHtml(tText('លេខ\u200bរបាយការណ៍', 'Report ID'), docCode, 'id_number')}
        ${kiePairHtml(tText('កាលបរិច្ឆេទ', 'Inspection Date'), dateStr, 'date')}
        ${kiePairHtml(tText('ទីតាំង\u200bការដ្ឋាន', 'Site Location'), addressStr, 'address')}
      </div>
      <div class="tbl-wrap" data-el-id="${nextId('tbl')}" data-category="table" data-col="0" data-ro-band="2" data-borderless="0">
        <table class="doc-table">
          <thead><tr><th>#</th><th>${esc(tText('ចំណុច\u200bត្រួតពិនិត្យ', 'Inspection Criterion'))}</th><th>Pass</th><th>Action</th><th>${esc(tText('កំណត់\u200bសម្គាល់', 'Notes'))}</th></tr></thead>
          <tbody>
            ${checkItems
              .map(
                (ci, i) => `<tr>
                  <td style="text-align:center;">${i + 1}</td>
                  <td>${esc(tText(ci.km, ci.en))}</td>
                  <td style="text-align:center;font-weight:700;color:#166534;">${ci.status === 'PASS' ? '☑' : '☐'}</td>
                  <td style="text-align:center;font-weight:700;color:#b91c1c;">${ci.status === 'FIX' ? '☑' : '☐'}</td>
                  <td style="font-family:${fontStackHand};color:#1d4ed8;">${ci.status === 'PASS' ? 'OK' : 'Recheck tomorrow'}</td>
                </tr>`
              )
              .join('')}
          </tbody>
        </table>
      </div>
      <div class="sig-row">
        <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
          ${makeSignatureSvg(rng)}
          <div class="sig-cap">${esc(tText('ហត្ថលេខា\u200bអធិការ', 'Site Safety Officer'))}</div>
        </div>
      </div>
      ${footnoteHtml}
    `;
  } else if (template.id === 'slide_kpi_metrics_grid' || template.id === 'slide_project_roadmap') {
    const isKpi = template.id === 'slide_kpi_metrics_grid';
    const chartId = nextId('cht');
    bodyHtml = `
      <div class="slide-canvas">
        <div class="slide-top">
          <h1 class="doc-title" style="color:${typo.accentColor};font-size:1.62em;margin:0;" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${pickTitle()}</h1>
          <div data-el-id="${nextId('logo')}" data-category="logo" data-col="0" data-ro-band="0">${makeLogoSvg(typo.accentColor, isKpi ? 'KPI' : 'MAP')}</div>
        </div>
        ${
          isKpi
            ? `<div class="kpi-row">
                <div class="kpi-card" data-el-id="${nextId('sb')}" data-category="sidebar" data-col="0" data-ro-band="2"><div class="kpi-lbl">${esc(tText('ចំណូល\u200bសរុប', 'Quarterly Revenue'))}</div><div class="kpi-val">${formatUsd(rng.int(180000, 540000))}</div></div>
                <div class="kpi-card" data-el-id="${nextId('sb')}" data-category="sidebar" data-col="0" data-ro-band="2"><div class="kpi-lbl">${esc(tText('អត្រា\u200bកំណើន', 'YoY Growth'))}</div><div class="kpi-val">+${rng.float(11, 29).toFixed(1)}%</div></div>
                <div class="kpi-card" data-el-id="${nextId('sb')}" data-category="sidebar" data-col="1" data-ro-band="2"><div class="kpi-lbl">${esc(tText('អតិថិជន\u200bសកម្ម', 'Active Accounts'))}</div><div class="kpi-val">${rng.int(1400, 9200).toLocaleString('en-US')}</div></div>
                <div class="kpi-card" data-el-id="${nextId('sb')}" data-category="sidebar" data-col="1" data-ro-band="2"><div class="kpi-lbl">${esc(tText('ភាព\u200bត្រឹមត្រូវ OCR', 'Parse Accuracy'))}</div><div class="kpi-val">98.${rng.int(1, 9)}%</div></div>
              </div>
              <div class="multi-col cols-2" style="margin-top:14px;align-items:start;">
                <div class="col-pane">
                  <div data-el-id="${chartId}" data-category="chart" data-col="0" data-ro-band="2">${makeBarChartSvg(rng, typo.accentColor, ['Q1', 'Q2', 'Q3', 'Q4', 'Target'], 430, 210)}</div>
                  <div class="fig-caption" data-el-id="${nextId('cap')}" data-category="caption" data-parent-id="${chartId}" data-col="0" data-ro-band="2">${esc(tText(rng.pick(corpus.khmer.captions), rng.pick(corpus.english.captions)))}</div>
                </div>
                <div class="col-pane">
                  <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="1" data-ro-band="2">${pickSec(0)}</h2>
                  <ul class="doc-list" data-el-id="${nextId('lst')}" data-category="list" data-col="1" data-ro-band="2">
                    ${pickList(4).map((li) => `<li data-el-id="${nextId('li')}" data-category="list_item" data-col="1" data-ro-band="2">${li}</li>`).join('')}
                  </ul>
                </div>
              </div>`
            : `<div class="multi-col cols-3" style="margin-top:16px;">
                ${[1, 2, 3]
                  .map(
                    (ph, pi) => `<div class="col-pane kpi-card">
                      <h2 class="sec-hdr" style="margin-top:0;" data-el-id="${nextId('sh')}" data-category="section_header" data-col="${pi}" data-ro-band="2">${esc(tText(`ដំណាក់កាល\u200bទី ${toKhmerDigits(ph)}`, `Phase ${ph} · Q${ph}`))}</h2>
                      <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="${pi}" data-ro-band="2">${pickPara(undefined, 175)}</p>
                    </div>`
                  )
                  .join('')}
              </div>
              <div class="tbl-wrap" style="margin-top:14px;" data-el-id="${nextId('tbl')}" data-category="table" data-col="0" data-ro-band="3" data-borderless="1">
                <table class="doc-table borderless">
                  <thead><tr><th>${esc(tText('គោលដៅ', 'Milestone'))}</th><th>${esc(tText('ម្ចាស់\u200bគម្រោង', 'Owner'))}</th><th>${esc(tText('ត្រីមាស', 'Target'))}</th><th>${esc(tText('ស្ថានភាព', 'Status'))}</th></tr></thead>
                  <tbody>
                    <tr><td>${esc(tText('ប្រមូល\u200bសំណុំ\u200bទិន្នន័យ\u200bខ្មែរ', 'Khmer Corpus Expansion'))}</td><td>Data Team</td><td>Q1 ${year}</td><td>Completed</td></tr>
                    <tr><td>${esc(tText('បណ្តុះបណ្តាល\u200bម៉ូដែល\u200bតារាង', 'Table OTSL Model v2'))}</td><td>ML Eng</td><td>Q2 ${year}</td><td>In Progress</td></tr>
                    <tr><td>${esc(tText('ដាក់\u200bឱ្យ\u200bប្រើប្រាស់\u200bផលិតកម្ម', 'Production Deployment'))}</td><td>Platform</td><td>Q3 ${year}</td><td>Planned</td></tr>
                  </tbody>
                </table>
              </div>`
        }
        <div class="page-footer-bar" style="margin-top:auto;">
          <div data-el-id="${nextId('ftr')}" data-category="page_footer" data-col="0" data-ro-band="6">${esc(orgName)} · ${esc(dateStr)}</div>
          <div data-el-id="${nextId('pgn')}" data-category="page_number" data-col="0" data-ro-band="6">${pageNum} / ${totalPages}</div>
        </div>
      </div>
    `;
  } else if (template.category === 'invoice_receipt') {
    const inv = buildInvoiceTable(false, true);
    const handwritten = template.difficultCases.includes('handwritten_fillins');
    bodyHtml = `
      <div class="title-row">
        <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText('វិក្កយបត្រ\u200bអាករ / បង្កាន់ដៃ', template.name))}</h1>
        <div data-el-id="${nextId('qr')}" data-category="barcode_qr" data-col="0" data-ro-band="1">${makeQrSvg(rng, 64)}</div>
      </div>
      <div class="kie-grid two-col">
        ${kiePairHtml(tText('លេខ\u200bឯកសារ', 'Invoice ID'), docCode, 'id_number', { handwritten })}
        ${kiePairHtml(tText('កាលបរិច្ឆេទ', 'Issue Date'), dateStr, 'date', { handwritten })}
        ${kiePairHtml(tText('អតិថិជន', 'Bill To'), personName, 'name', { handwritten })}
        ${kiePairHtml(tText('អាសយដ្ឋាន', 'Address'), addressStr, 'address')}
        ${kiePairHtml(tText('លេខ\u200bទូរស័ព្ទ', 'Phone'), phoneStr, 'phone')}
        ${kiePairHtml(tText('ទឹកប្រាក់\u200bត្រូវ\u200bបង់', 'Amount Due'), `${formatUsd(inv.totalUsd)} (${formatRiel(inv.totalKhr, languageMode === 'khmer')})`, 'amount', { handwritten })}
      </div>
      <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${pickSec(5)}</h2>
      ${inv.html}
      <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="3">${pickPara()}</p>
      <div class="sig-row">
        <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
          ${makeSignatureSvg(rng)}
          <div class="sig-cap">${esc(tText('ហត្ថលេខា\u200bអ្នក\u200bទទួល', 'Authorized Signature'))}</div>
        </div>
        <div data-el-id="${nextId('bc')}" data-category="barcode_qr" data-col="0" data-ro-band="3">${makeBarcodeSvg(rng, docCode, 155, 42)}</div>
      </div>
      ${footnoteHtml}
    `;
  } else if (template.category === 'form') {
    const hw = template.difficultCases.includes('handwritten_fillins');
    const checks = [
      { label: tText('ការ\u200bចុះឈ្មោះ\u200bថ្មី', 'New Registration'), checked: rng.bool(0.7) },
      { label: tText('ការ\u200bបន្ត\u200bសុពលភាព', 'Annual Renewal'), checked: rng.bool(0.4) },
      { label: tText('កែប្រែ\u200bព័ត៌មាន', 'Amendment'), checked: rng.bool(0.3) },
    ];
    const optTable = template.hasTable ? buildInvoiceTable(false, false).html : '';
    bodyHtml = `
      <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText('ពាក្យ\u200bស្នើសុំ\u200bនិង\u200bទម្រង់\u200bប្រកាស\u200bព័ត៌មាន', template.name))}</h1>
      <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${pickSec(6)}</h2>
      <div class="kie-grid ${template.columns === 2 ? 'two-col' : 'one-col'}">
        ${kiePairHtml(tText('ឈ្មោះ\u200bអ្នក\u200bដាក់\u200bពាក្យ', 'Applicant Full Name'), personName, 'name', { handwritten: hw })}
        ${kiePairHtml(tText('អង្គភាព / ក្រុមហ៊ុន', 'Organization'), orgName, 'organization', { handwritten: hw })}
        ${kiePairHtml(tText('លេខ\u200bសម្គាល់\u200bគំរូ', 'Reference ID'), docCode, 'id_number', { handwritten: hw })}
        ${kiePairHtml(tText('កាលបរិច្ឆេទ\u200bដាក់\u200bពាក្យ', 'Filing Date'), dateStr, 'date', { handwritten: hw })}
        ${kiePairHtml(tText('អាសយដ្ឋាន\u200bបច្ចុប្បន្ន', 'Current Address'), addressStr, 'address')}
        ${kiePairHtml(tText('ទូរស័ព្ទ\u200bទំនាក់ទំនង', 'Telephone'), phoneStr, 'phone', { handwritten: hw })}
      </div>
      <div class="checkbox-row" data-el-id="${nextId('chk')}" data-category="form_field" data-col="0" data-ro-band="2">
        ${checks.map((c) => `<span class="chk-item"><span class="chk-box">${c.checked ? '✓' : '&nbsp;'}</span> ${esc(c.label)}</span>`).join('')}
      </div>
      <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p>
      ${optTable}
      <div class="sig-row">
        <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
          ${makeSignatureSvg(rng, '#1e40af')}
          <div class="sig-cap">${esc(tText('ហត្ថលេខា\u200bអ្នក\u200bស្នើសុំ', 'Applicant Signature'))}</div>
        </div>
        <div data-el-id="${nextId('qr')}" data-category="barcode_qr" data-col="0" data-ro-band="3">${makeQrSvg(rng, 58)}</div>
      </div>
      ${footnoteHtml}
    `;
  } else if (template.category === 'editorial') {
    // 2-column magazine or 3-column newspaper with wrapped figure, caption, rotated kicker & sidebar!
    const colCount = template.columns;
    const figId = nextId('fig');
    const colHtmls: string[] = [];
    for (let c = 0; c < colCount; c++) {
      const wrapFig =
        c === 0
          ? `<div class="float-fig" data-el-id="${figId}" data-category="figure" data-col="${c}" data-ro-band="2">${makeDiagramFigureSvg(rng, typo.accentColor, 178, 114)}</div>
             <div class="fig-caption" data-el-id="${nextId('cap')}" data-category="caption" data-parent-id="${figId}" data-col="${c}" data-ro-band="2">${esc(tText(rng.pick(corpus.khmer.captions), rng.pick(corpus.english.captions)))}</div>`
          : '';
      const listItems =
        c === colCount - 1
          ? `<ul class="doc-list" data-el-id="${nextId('lst')}" data-category="list" data-col="${c}" data-ro-band="2">${pickList(3)
              .map((li) => `<li data-el-id="${nextId('li')}" data-category="list_item" data-col="${c}" data-ro-band="2">${li}</li>`)
              .join('')}</ul>`
          : '';
      colHtmls.push(`<div class="col-pane">
        <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="${c}" data-ro-band="2">${pickSec(c)}</h2>
        ${wrapFig}
        <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="${c}" data-ro-band="2">${pickPara()}</p>
        <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="${c}" data-ro-band="2">${pickPara()}</p>
        ${listItems}
      </div>`);
    }
    const rotKicker = template.difficultCases.includes('rotated_text')
      ? `<div class="rot-kicker" data-el-id="${nextId('rot')}" data-category="sidebar" data-col="0" data-ro-band="4" data-rotated="-90">${esc(tText('ទស្សនាវដ្តី\u200bពិសេស', 'SPECIAL EDITION'))} · ${year}</div>`
      : '';
    bodyHtml = `
      <div style="position:relative;">
        ${rotKicker}
        <h1 class="doc-title" style="border-bottom:2px solid ${typo.inkColor};padding-bottom:8px;" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${pickTitle()}</h1>
        <div class="multi-col cols-${colCount}">${colHtmls.join('')}</div>
        <aside class="sidebar-strip" data-el-id="${nextId('sb')}" data-category="sidebar" data-col="${colCount}" data-ro-band="4">
          <strong>${esc(tText('ចំណុច\u200bគួរ\u200bកត់សម្គាល់៖', 'Editorial Highlight:'))}</strong> ${pickPara()}
        </aside>
      </div>
      ${footnoteHtml}
    `;
  } else if (template.category === 'textbook') {
    const isProg = template.id === 'textbook_programming_guide';
    const figId = nextId('fig');
    const codeOrFormula = isProg
      ? `<pre class="code-block" data-el-id="${nextId('code')}" data-category="code_block" data-col="0" data-ro-band="2">${esc(rng.pick(corpus.english.codeSnippets))}</pre>`
      : `<div class="formula-block" data-el-id="${nextId('eq')}" data-category="formula" data-col="0" data-ro-band="2">${esc(rng.pick(corpus.english.formulas))}</div>`;
    const listItems = pickList(4);
    bodyHtml = `
      <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${pickTitle()}</h1>
      <div class="textbook-split">
        <div class="tb-main">
          <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${pickSec(0)}</h2>
          <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p>
          ${codeOrFormula}
          <div class="formula-block" data-el-id="${nextId('eq')}" data-category="formula" data-col="0" data-ro-band="2">${esc(rng.pick(corpus.english.formulas))}</div>
          <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${pickSec(1)}</h2>
          <ol class="doc-list" data-el-id="${nextId('lst')}" data-category="list" data-col="0" data-ro-band="2">
            ${listItems.map((li) => `<li data-el-id="${nextId('li')}" data-category="list_item" data-col="0" data-ro-band="2">${li}</li>`).join('')}
          </ol>
          ${template.hasTable ? buildNestedComplexTable(false, false, false) : ''}
        </div>
        <aside class="tb-sidebar" data-el-id="${nextId('sb')}" data-category="sidebar" data-col="1" data-ro-band="4">
          <div style="font-weight:700;margin-bottom:6px;color:${typo.accentColor};">${esc(tText('កំណត់\u200bសម្គាល់\u200bបន្ថែម', 'Key Concept Box'))}</div>
          <p style="margin:0 0 10px 0;">${pickPara()}</p>
          <div data-el-id="${figId}" data-category="figure" data-col="1" data-ro-band="4">${makeDiagramFigureSvg(rng, typo.accentColor, 180, 118)}</div>
          <div class="fig-caption" data-el-id="${nextId('cap')}" data-category="caption" data-parent-id="${figId}" data-col="1" data-ro-band="4">${esc(tText(rng.pick(corpus.khmer.captions), rng.pick(corpus.english.captions)))}</div>
        </aside>
      </div>
      ${footnoteHtml}
    `;
  } else if (template.category === 'table_complex' || template.id === 'academic_transcript') {
    const rot = template.difficultCases.includes('rotated_table_headers');
    const borderless = template.difficultCases.includes('borderless_table');
    const continued = template.difficultCases.includes('table_page_break');
    const tblHtml = buildNestedComplexTable(rot, borderless, continued);
    const kiePart = template.hasKie
      ? `<div class="kie-grid two-col">
          ${kiePairHtml(tText('ឈ្មោះ\u200bនិស្សិត', 'Student Name'), personName, 'name')}
          ${kiePairHtml(tText('លេខ\u200bសម្គាល់', 'Record ID'), docCode, 'id_number')}
          ${kiePairHtml(tText('កាលបរិច្ឆេទ', 'Issued On'), dateStr, 'date')}
          ${kiePairHtml(tText('ស្ថាប័ន', 'Institution'), orgName, 'organization')}
        </div>`
      : '';
    const contBanner = continued
      ? `<p class="doc-para" style="font-style:italic;color:#475569;" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${esc(tText('(ត\u200bពី\u200bទំព័រ\u200bមុន — តារាង\u200bបន្ត)', '(Continued from previous page — Table 2B)'))}</p>`
      : '';
    bodyHtml = `
      <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText(rng.pick(corpus.khmer.titles), template.name))}</h1>
      ${kiePart}
      ${contBanner}
      <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${pickSec(2)}</h2>
      ${tblHtml}
      <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="3">${pickPara()}</p>
      ${continued ? `<p class="doc-para" style="text-align:right;font-style:italic;color:#475569;" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="3">${esc(tText('សូម\u200bមើល\u200bតារាង\u200bបន្ត\u200bនៅ\u200bទំព័រ\u200bបន្ទាប់ →', 'Table continues on next page →'))}</p>` : ''}
      ${footnoteHtml}
    `;
  } else if (template.id === 'academic_certificate') {
    bodyHtml = `
      <div class="cert-frame">
        <div style="text-align:center;" data-el-id="${nextId('logo')}" data-category="logo" data-col="0" data-ro-band="0">${makeLogoSvg(typo.accentColor, 'AU')}</div>
        <h1 class="doc-title" style="text-align:center;font-family:'Moul','${typo.englishHeading.family}',serif;font-size:1.85em;color:${typo.accentColor};margin:14px 0 8px;" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText('វិញ្ញាបនបត្រ\u200bបញ្ជាក់\u200bការ\u200bសិក្សា', 'CERTIFICATE OF ACHIEVEMENT'))}</h1>
        <p class="doc-para" style="text-align:center;max-width:640px;margin:10px auto;" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${esc(tText('សូម\u200bបញ្ជាក់\u200bថា\u200bបេក្ខជន\u200bដូច\u200bមាន\u200bឈ្មោះ\u200bខាងក្រោម\u200bបាន\u200bបញ្ចប់\u200bកម្មវិធី\u200bបណ្តុះបណ្តាល\u200bដោយ\u200bជោគជ័យ៖', 'This certifies that the recipient named below has successfully completed all requirements with distinction:'))}</p>
        <div class="kie-grid two-col" style="max-width:680px;margin:16px auto;">
          ${kiePairHtml(tText('ឈ្មោះ\u200bអ្នក\u200bទទួល', 'Awarded To'), personName, 'name')}
          ${kiePairHtml(tText('លេខ\u200bវិញ្ញាបនបត្រ', 'Certificate ID'), docCode, 'id_number')}
          ${kiePairHtml(tText('កាលបរិច្ឆេទ', 'Date Issued'), dateStr, 'date')}
          ${kiePairHtml(tText('ស្ថាប័ន', 'Conferred By'), orgName, 'organization')}
        </div>
        <div class="sig-row" style="max-width:680px;margin:26px auto 0;">
          <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
            ${makeSignatureSvg(rng)}
            <div class="sig-cap">${esc(tText('សាកលវិទ្យាធិការ', 'Dean of Academic Affairs'))}</div>
          </div>
          <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
            ${makeSignatureSvg(rng, '#0f172a')}
            <div class="sig-cap">${esc(tText('ប្រធាន\u200bគណៈកម្មការ', 'Chair of Examination Board'))}</div>
          </div>
        </div>
      </div>
    `;
  } else if (template.category === 'slide') {
    const chartId = nextId('cht');
    const isMatrix = template.id === 'slide_comparison_matrix';
    bodyHtml = `
      <div class="slide-canvas">
        <div class="slide-top">
          <h1 class="doc-title" style="color:${typo.accentColor};font-size:1.7em;margin:0;" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${pickTitle()}</h1>
          <div data-el-id="${nextId('logo')}" data-category="logo" data-col="0" data-ro-band="0">${makeLogoSvg(typo.accentColor, 'SL')}</div>
        </div>
        <div class="multi-col cols-2" style="margin-top:22px;align-items:start;">
          <div class="col-pane">
            <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${pickSec(0)}</h2>
            <ul class="doc-list" data-el-id="${nextId('lst')}" data-category="list" data-col="0" data-ro-band="2">
              ${pickList(4).map((li) => `<li data-el-id="${nextId('li')}" data-category="list_item" data-col="0" data-ro-band="2">${li}</li>`).join('')}
            </ul>
            <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p>
          </div>
          <div class="col-pane">
            ${
              isMatrix
                ? buildNestedComplexTable(false, false, false)
                : `<div data-el-id="${chartId}" data-category="chart" data-col="1" data-ro-band="2">${makeBarChartSvg(rng, typo.accentColor, ['Q1', 'Q2', 'Q3', 'Q4', 'YTD'], 420, 230)}</div>
                   <div class="fig-caption" data-el-id="${nextId('cap')}" data-category="caption" data-parent-id="${chartId}" data-col="1" data-ro-band="2">${esc(tText(rng.pick(corpus.khmer.captions), rng.pick(corpus.english.captions)))}</div>`
            }
          </div>
        </div>
        <div class="page-footer-bar" style="margin-top:auto;">
          <div data-el-id="${nextId('ftr')}" data-category="page_footer" data-col="0" data-ro-band="6">${esc(orgName)} · ${esc(dateStr)}</div>
          <div data-el-id="${nextId('pgn')}" data-category="page_number" data-col="0" data-ro-band="6">${pageNum} / ${totalPages}</div>
        </div>
      </div>
    `;
  } else if (template.category === 'menu_pricelist') {
    const items = corpus.entities.menuItems;
    const rowsHtml = items
      .map(
        (m, idx) => `<tr>
          <td>${idx + 1}</td>
          <td>${esc(tText(m.km, m.en))}</td>
          <td style="text-align:right;font-weight:600;">${formatUsd(m.usd)}</td>
          <td style="text-align:right;">${formatRiel(m.khr, languageMode === 'khmer')}</td>
        </tr>`
      )
      .join('');
    bodyHtml = `
      <h1 class="doc-title" style="text-align:center;" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${esc(tText('បញ្ជី\u200bមុខ\u200bម្ហូប\u200bនិង\u200bតម្លៃ\u200bទំនិញ', template.name))}</h1>
      <div class="multi-col cols-2">
        <div class="col-pane">
          <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${esc(tText('មុខ\u200bម្ហូប\u200bពិសេស', 'House Specialties'))}</h2>
          <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p>
        </div>
        <div class="col-pane">
          <div style="display:flex;justify-content:flex-end;gap:12px;">
            <div data-el-id="${nextId('qr')}" data-category="barcode_qr" data-col="1" data-ro-band="2">${makeQrSvg(rng, 60)}</div>
            <div data-el-id="${nextId('bc')}" data-category="barcode_qr" data-col="1" data-ro-band="2">${makeBarcodeSvg(rng, docCode, 140, 44)}</div>
          </div>
        </div>
      </div>
      <div class="tbl-wrap" data-el-id="${nextId('tbl')}" data-category="table" data-col="0" data-ro-band="2" data-borderless="1">
        <table class="doc-table borderless">
          <thead><tr><th>#</th><th>${esc(tText('មុខ\u200bទំនិញ / អាហារ', 'Item Name'))}</th><th>USD ($)</th><th>${esc(tText('ប្រាក់\u200bរៀល (៛)', 'Riel (៛)'))}</th></tr></thead>
          <tbody>${rowsHtml}</tbody>
        </table>
      </div>
      ${footnoteHtml}
    `;
  } else if (template.category === 'report' || template.category === 'statement') {
    const chartId = nextId('cht');
    const isBorderless = template.difficultCases.includes('borderless_table');
    const inv = buildInvoiceTable(isBorderless, false);
    bodyHtml = `
      <h1 class="doc-title" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${pickTitle()}</h1>
      ${
        template.hasKie
          ? `<div class="kie-grid two-col">
              ${kiePairHtml(tText('ម្ចាស់\u200bគណនី', 'Account Holder'), personName, 'name')}
              ${kiePairHtml(tText('លេខ\u200bគណនី', 'Account No'), docCode, 'id_number')}
              ${kiePairHtml(tText('កាលបរិច្ឆេទ', 'Statement Date'), dateStr, 'date')}
              ${kiePairHtml(tText('សមតុល្យ\u200bសរុប', 'Balance Due'), formatUsd(inv.totalUsd), 'amount')}
            </div>`
          : ''
      }
      <div class="multi-col cols-2">
        <div class="col-pane">
          <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${pickSec(0)}</h2>
          <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p>
          <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p>
        </div>
        <div class="col-pane">
          <div data-el-id="${chartId}" data-category="chart" data-col="1" data-ro-band="2">${makeBarChartSvg(rng, typo.accentColor, ['Jan', 'Feb', 'Mar', 'Apr', 'May'], 320, 152)}</div>
          <div class="fig-caption" data-el-id="${nextId('cap')}" data-category="caption" data-parent-id="${chartId}" data-col="1" data-ro-band="2">${esc(tText(rng.pick(corpus.khmer.captions), rng.pick(corpus.english.captions)))}</div>
          <aside class="sidebar-strip" data-el-id="${nextId('sb')}" data-category="sidebar" data-col="1" data-ro-band="4">${pickPara()}</aside>
        </div>
      </div>
      <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="3">${pickSec(5)}</h2>
      ${inv.html}
      ${footnoteHtml}
    `;
  } else {
    // Letters, official notices, contracts, memos
    const isParallel = template.columns === 2;
    const bodyCols = isParallel
      ? `<div class="multi-col cols-2">
          <div class="col-pane">
            <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${esc(corpus.khmer.sectionHeaders[3])}</h2>
            <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${esc(rng.pick(corpus.khmer.paragraphs))}</p>
            <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${esc(rng.pick(corpus.khmer.paragraphs))}</p>
          </div>
          <div class="col-pane">
            <h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="1" data-ro-band="2">${esc(corpus.english.sectionHeaders[3])}</h2>
            <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="1" data-ro-band="2">${esc(rng.pick(corpus.english.paragraphs))}</p>
            <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="1" data-ro-band="2">${esc(rng.pick(corpus.english.paragraphs))}</p>
          </div>
        </div>`
      : `<h2 class="sec-hdr" data-el-id="${nextId('sh')}" data-category="section_header" data-col="0" data-ro-band="2">${pickSec(0)}</h2>
         <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p>
         <p class="doc-para" data-el-id="${nextId('p')}" data-category="paragraph" data-col="0" data-ro-band="2">${pickPara()}</p>
         <ol class="doc-list" data-el-id="${nextId('lst')}" data-category="list" data-col="0" data-ro-band="2">
           ${pickList(3).map((li) => `<li data-el-id="${nextId('li')}" data-category="list_item" data-col="0" data-ro-band="2">${li}</li>`).join('')}
         </ol>`;

    bodyHtml = `
      <h1 class="doc-title" style="${template.difficultCases.includes('moul_heading') ? `font-family:'Moul','${typo.englishHeading.family}',serif;` : ''}" data-el-id="${nextId('title')}" data-category="title" data-col="0" data-ro-band="1">${pickTitle()}</h1>
      <div class="kie-grid two-col">
        ${kiePairHtml(tText('លេខ\u200bយោង', 'Ref No'), docCode, 'id_number')}
        ${kiePairHtml(tText('កាលបរិច្ឆេទ', 'Date'), dateStr, 'date')}
        ${kiePairHtml(tText('ជូន\u200bចំពោះ', 'Recipient'), personName, 'name')}
        ${kiePairHtml(tText('អាសយដ្ឋាន', 'Address'), addressStr, 'address')}
      </div>
      ${bodyCols}
      ${template.hasTable ? buildInvoiceTable(false, false).html : ''}
      <div class="sig-row">
        <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
          ${makeSignatureSvg(rng)}
          <div class="sig-cap">${esc(personName)} · ${esc(tText('ភាគី\u200bទី\u200b១', 'Party A'))}</div>
        </div>
        <div class="sig-block" data-el-id="${nextId('sig')}" data-category="signature" data-col="0" data-ro-band="3">
          ${makeSignatureSvg(rng, '#0f172a')}
          <div class="sig-cap">${esc(orgName)} · ${esc(tText('ភាគី\u200bទី\u200b២', 'Party B'))}</div>
        </div>
      </div>
      ${footnoteHtml}
    `;
  }

  const html = `<!doctype html>
<html lang="${languageMode === 'khmer' ? 'km' : 'en'}">
<head>
<meta charset="UTF-8" />
<style>
${options.fontCss}
* { box-sizing: border-box; }
html, body {
  margin: 0;
  padding: 0;
  width: ${width}px;
  height: ${height}px;
  overflow: hidden;
  background: ${typo.paperTint};
  color: ${typo.inkColor};
  font-family: ${fontStackBody};
  font-size: ${typo.baseFontSizePx}px;
  line-height: ${typo.lineHeight};
  letter-spacing: ${typo.letterSpacingEm}em;
  -webkit-font-smoothing: antialiased;
}
.page {
  position: relative;
  width: ${width}px;
  height: ${height}px;
  padding: ${marginY}px ${marginX}px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}
.page-header-bar {
  display: flex;
  align-items: center;
  gap: 12px;
  padding-bottom: 10px;
  margin-bottom: 12px;
  border-bottom: 1.5px solid ${typo.accentColor};
}
.header-text { flex: 1; }
.doc-title {
  font-family: ${fontStackHeading};
  font-size: 1.48em;
  line-height: 1.38;
  margin: 4px 0 12px 0;
  color: ${typo.inkColor};
}
.title-row {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: 16px;
}
.sec-hdr {
  font-family: ${fontStackHeading};
  font-size: 1.12em;
  line-height: 1.4;
  color: ${typo.accentColor};
  margin: 12px 0 6px 0;
  border-bottom: 1px solid #e2e8f0;
  padding-bottom: 2px;
}
.doc-para {
  margin: 0 0 8px 0;
  text-align: ${typo.textAlign};
  word-break: break-word;
}
.doc-list {
  margin: 4px 0 10px 0;
  padding-left: 20px;
}
.doc-list li { margin-bottom: 4px; }
.kie-grid {
  display: grid;
  gap: 6px 18px;
  margin-bottom: 10px;
  padding: 8px 10px;
  background: rgba(15, 23, 42, 0.025);
  border: 1px solid #e2e8f0;
}
.kie-grid.two-col { grid-template-columns: 1fr 1fr; }
.kie-grid.one-col { grid-template-columns: 1fr; }
.kie-row { display: flex; gap: 6px; align-items: baseline; flex-wrap: wrap; }
.kie-key { font-weight: 700; color: #334155; white-space: nowrap; }
.kie-val { color: ${typo.inkColor}; }
.checkbox-row { display: flex; gap: 18px; margin: 8px 0 10px; flex-wrap: wrap; }
.chk-item { display: inline-flex; align-items: center; gap: 6px; }
.chk-box { display: inline-flex; align-items: center; justify-content: center; width: 15px; height: 15px; border: 1.5px solid #334155; font-size: 11px; font-weight: 700; color: #1d4ed8; }
.multi-col { display: grid; gap: 18px; }
.multi-col.cols-2 { grid-template-columns: 1fr 1fr; }
.multi-col.cols-3 { grid-template-columns: 1fr 1fr 1fr; }
.col-pane { min-width: 0; }
.textbook-split { display: grid; grid-template-columns: 1.65fr 1fr; gap: 18px; }
.tb-sidebar {
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  padding: 10px 12px;
  font-size: 0.9em;
  align-self: start;
}
.sidebar-strip {
  margin-top: 10px;
  padding: 8px 10px;
  background: #f8fafc;
  border: 1px solid #cbd5e1;
  font-size: 0.88em;
}
.float-fig { float: left; margin: 0 10px 6px 0; }
.fig-caption { font-size: 0.82em; color: #475569; margin: 4px 0 8px 0; font-style: italic; }
.formula-block {
  font-family: ${fontStackMono};
  background: #f8fafc;
  border: 1px solid #e2e8f0;
  padding: 8px 12px;
  margin: 8px 0;
  text-align: center;
  font-size: 0.96em;
}
.code-block {
  font-family: ${fontStackMono};
  background: #0f172a;
  color: #f8fafc;
  padding: 10px 12px;
  margin: 8px 0;
  font-size: 0.82em;
  line-height: 1.45;
  white-space: pre-wrap;
  border-radius: 3px;
}
.tbl-wrap { margin: 8px 0 10px 0; }
.doc-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.88em;
}
.doc-table th, .doc-table td {
  border: 1px solid #94a3b8;
  padding: 5px 6px;
  vertical-align: middle;
}
.doc-table th {
  background: ${typo.accentColor}16;
  font-weight: 700;
  color: ${typo.inkColor};
}
.doc-table.borderless th, .doc-table.borderless td {
  border: none;
  border-bottom: 1px solid #e2e8f0;
}
.doc-table.borderless thead th {
  border-top: 1.5px solid #334155;
  border-bottom: 1.5px solid #334155;
  background: transparent;
}
.rot-th { height: 78px; vertical-align: bottom; padding: 4px 2px; }
.rot-th span {
  display: inline-block;
  writing-mode: vertical-rl;
  transform: rotate(180deg);
  white-space: nowrap;
  font-size: 0.9em;
}
.rot-kicker {
  position: absolute;
  left: -26px;
  top: 140px;
  transform: rotate(-90deg);
  transform-origin: left top;
  font-size: 0.78em;
  letter-spacing: 0.12em;
  color: ${typo.accentColor};
  font-weight: 700;
}
.sig-row {
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  margin-top: 14px;
  gap: 20px;
}
.sig-block { text-align: center; }
.sig-cap { font-size: 0.82em; border-top: 1px solid #475569; padding-top: 3px; color: #1e293b; }
.footnote-block {
  margin-top: auto;
  padding-top: 8px;
  font-size: 9px;
  line-height: 1.42;
  color: #1e293b;
  border-top: 1px solid #94a3b8;
}
.page-footer-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding-top: 6px;
  margin-top: 6px;
  font-size: 0.8em;
  color: #334155;
  border-top: 1px solid #cbd5e1;
}
.dashed-hr { border: none; border-top: 1px dashed #64748b; margin: 8px 0; }
.floating-stamp {
  position: absolute;
  pointer-events: none;
  z-index: 10;
  opacity: 0.82;
}
.doc-watermark {
  position: absolute;
  left: 50%;
  top: 50%;
  transform: translate(-50%, -50%) rotate(-32deg);
  font-size: 46px;
  font-weight: 700;
  color: rgba(100, 116, 139, 0.085);
  white-space: nowrap;
  pointer-events: none;
  z-index: 0;
}
.cert-frame {
  flex: 1;
  border: 4px double ${typo.accentColor};
  padding: 26px 34px;
  display: flex;
  flex-direction: column;
  justify-content: center;
}
.slide-canvas {
  flex: 1;
  display: flex;
  flex-direction: column;
}
.slide-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  border-bottom: 2px solid ${typo.accentColor};
  padding-bottom: 10px;
}
.legal-caption-box {
  border: 1.5px solid #334155;
  padding: 10px 14px;
  margin-bottom: 12px;
  background: rgba(15, 23, 42, 0.02);
}
.legal-clauses li { margin-bottom: 8px; }
.press-banner {
  background: ${typo.accentColor};
  color: #ffffff;
  font-weight: 700;
  font-size: 0.8em;
  letter-spacing: 0.08em;
  padding: 4px 10px;
  margin-bottom: 8px;
}
.pull-quote {
  margin: 10px 0;
  padding: 8px 12px;
  border-left: 3px solid ${typo.accentColor};
  background: #f8fafc;
  font-style: italic;
}
.net-pay-pill {
  border: 1.5px solid ${typo.accentColor};
  background: ${typo.accentColor}10;
  padding: 6px 12px;
  display: flex;
  gap: 8px;
  align-items: baseline;
}
.quad-box-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  border: 1px solid #64748b;
  margin-bottom: 10px;
}
.quad-cell {
  border: 0.5px solid #94a3b8;
  padding: 7px 10px;
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.quad-lbl {
  font-size: 0.78em;
  font-weight: 700;
  text-transform: uppercase;
  color: ${typo.accentColor};
  margin-bottom: 2px;
}
.abstract-box {
  border-top: 1px solid #94a3b8;
  border-bottom: 1px solid #94a3b8;
  padding: 7px 10px;
  margin-bottom: 12px;
  font-size: 0.92em;
  background: #f8fafc;
}
.route-strip {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 8px 12px;
  margin-bottom: 10px;
  background: ${typo.accentColor}14;
  border: 1px solid ${typo.accentColor}55;
  font-weight: 700;
  font-size: 1.05em;
}
.boxed-form-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 8px;
  margin-bottom: 10px;
}
.boxed-form-grid .kie-row {
  border: 1px solid #64748b;
  padding: 7px 10px;
  background: #ffffff;
}
.kpi-row {
  display: grid;
  grid-template-columns: repeat(4, 1fr);
  gap: 12px;
  margin-top: 14px;
}
.kpi-card {
  border: 1px solid #cbd5e1;
  background: #f8fafc;
  padding: 10px 12px;
}
.kpi-lbl {
  font-size: 0.8em;
  color: #475569;
  font-weight: 600;
}
.kpi-val {
  font-size: 1.4em;
  font-weight: 700;
  color: ${typo.accentColor};
  margin-top: 4px;
}
</style>
</head>
<body>
  <div class="page" id="doc-page">
    ${watermarkHtml}
    ${pageHeaderHtml}
    ${bodyHtml}
    ${stampHtml}
    ${pageFooterHtml}
  </div>
</body>
</html>`;

  return {
    template,
    languageMode,
    typography: typo,
    width,
    height,
    html,
  };
}
