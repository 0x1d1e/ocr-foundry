import test from 'node:test';
import assert from 'node:assert/strict';
import * as THREE from 'three';
import {
  buildPhoto3DCameraAndMatrix,
  DEGRADATION_CATALOG,
  paperSurfacePoint,
  projectUvPoint,
  projectUvPolygon,
  sampleCaptureConfig,
  uvRectToPolygon,
} from './captureMath';
import { loadCorpusFromDisk } from './corpus';
import { FONT_CATALOG } from './fonts';
import { PNG } from 'pngjs';
import {
  detectLanguageTag,
  formatDate,
  formatRiel,
  formatUsd,
  normalizeLabelNfc,
  segmentKhmerWords,
  toKhmerDigits,
  truncateKhmerSafe,
} from './khmer';
import { buildOverlaySvg, DEFAULT_OVERLAY_OPTIONS } from './overlayRenderer';
import { derivePageSeed, SeededRandom } from './prng';
import { buildFullPageParseTargets, resolveReadingOrder } from './readingOrder';
import { buildTableRepresentations } from './tables';
import { renderTemplateDocument, TEMPLATE_CATALOG } from './templates';
import { buildDeformedPaperGeometry } from './threeCapture';
import { cropPngRegion } from '../pipeline/stageB';

test('catalog meets minimum acceptance counts (>=30 templates, >=15 fonts, >=10 degradations)', () => {
  assert.ok(TEMPLATE_CATALOG.length >= 30, `Expected >=30 templates, got ${TEMPLATE_CATALOG.length}`);
  assert.ok(FONT_CATALOG.length >= 15, `Expected >=15 fonts, got ${FONT_CATALOG.length}`);
  assert.ok(DEGRADATION_CATALOG.length >= 10, `Expected >=10 degradations, got ${DEGRADATION_CATALOG.length}`);

  const uniqueTemplateIds = new Set(TEMPLATE_CATALOG.map((t) => t.id));
  assert.equal(uniqueTemplateIds.size, TEMPLATE_CATALOG.length, 'Template IDs must be unique');
});

test('seeded PRNG and page seed derivation are strictly deterministic', () => {
  const s1 = derivePageSeed(42, 7, 'doc');
  const s2 = derivePageSeed(42, 7, 'doc');
  const s3 = derivePageSeed(42, 8, 'doc');
  assert.equal(s1, s2);
  assert.notEqual(s1, s3);

  const a = new SeededRandom(s1);
  const b = new SeededRandom(s2);
  for (let i = 0; i < 20; i++) {
    assert.equal(a.next(), b.next());
  }
});

test('Khmer utilities handle NFC, U+200B segmentation, numerals, currency, and dates', () => {
  assert.equal(toKhmerDigits('2026-09'), '២០២៦-០៩');
  assert.equal(formatRiel(26500, true), '២៦,៥០០ ៛');
  assert.equal(formatUsd(124.5), '$124.50');
  assert.equal(detectLanguageTag('សួស្តី'), 'km');
  assert.equal(detectLanguageTag('Invoice Total'), 'en');
  assert.equal(detectLanguageTag('វិក្កយបត្រ Invoice'), 'mixed');

  const seg = segmentKhmerWords('ក្រុមហ៊ុន\u200bមេគង្គ\u200bវឌ្ឍនភាព');
  assert.deepEqual(seg, ['ក្រុមហ៊ុន', 'មេគង្គ', 'វឌ្ឍនភាព']);

  const nfc = normalizeLabelNfc('ស្ដ្រី\u200bខ្មែរ  ');
  assert.equal(nfc, 'ស្ដ្រីខ្មែរ'.normalize('NFC'));

  const kmDate = formatDate(2026, 3, 15, 'km', true);
  assert.ok(kmDate.includes('មីនា') && kmDate.includes('២០២៦'));
});

test('all 66 templates render valid HTML with semantic data-el-id markers from disk corpus', () => {
  assert.ok(TEMPLATE_CATALOG.length >= 60, `Expected >= 60 templates, got ${TEMPLATE_CATALOG.length}`);
  const uniqueIds = new Set(TEMPLATE_CATALOG.map((t) => t.id));
  assert.equal(uniqueIds.size, TEMPLATE_CATALOG.length, 'Duplicate template IDs found');
  const corpus = loadCorpusFromDisk();
  for (let i = 0; i < TEMPLATE_CATALOG.length; i++) {
    const tpl = TEMPLATE_CATALOG[i];
    const doc = renderTemplateDocument({
      templateId: tpl.id,
      languageMode: i % 3 === 0 ? 'khmer' : i % 3 === 1 ? 'english' : 'mixed',
      rng: new SeededRandom(derivePageSeed(100, i)),
      corpus,
      fontCss: '',
    });
    assert.ok(doc.html.includes('data-el-id='), `Template ${tpl.id} missing data-el-id`);
    assert.ok(doc.width > 300 && doc.height > 500, `Template ${tpl.id} has invalid dimensions`);
  }
});

test('table reconstruction builds exact cell-for-cell HTML, OTSL tokens, and Markdown including rowspan & colspan', () => {
  const cells = [
    { row_start: 0, row_end: 1, col_start: 0, col_end: 0, row_span: 2, col_span: 1, is_header: true, text: 'Dept' },
    { row_start: 0, row_end: 0, col_start: 1, col_end: 2, row_span: 1, col_span: 2, is_header: true, text: 'Scores' },
    { row_start: 1, row_end: 1, col_start: 1, col_end: 1, row_span: 1, col_span: 1, is_header: true, text: 'Q1' },
    { row_start: 1, row_end: 1, col_start: 2, col_end: 2, row_span: 1, col_span: 1, is_header: true, text: 'Q2' },
    { row_start: 2, row_end: 2, col_start: 0, col_end: 0, row_span: 1, col_span: 1, is_header: false, text: 'Science' },
    { row_start: 2, row_end: 2, col_start: 1, col_end: 1, row_span: 1, col_span: 1, is_header: false, text: '92' },
    { row_start: 2, row_end: 2, col_start: 2, col_end: 2, row_span: 1, col_span: 1, is_header: false, text: '95' },
  ];

  const res = buildTableRepresentations(cells);
  assert.equal(res.n_rows, 3);
  assert.equal(res.n_cols, 3);
  assert.ok(res.html.includes('<th rowspan="2">Dept</th>'));
  assert.ok(res.html.includes('<th colspan="2">Scores</th>'));
  assert.ok(res.html.includes('<td>Science</td><td>92</td><td>95</td>'));
  assert.deepEqual(res.otsl, [
    'fcel', 'fcel', 'lcel', 'nl',
    'ucel', 'fcel', 'fcel', 'nl',
    'fcel', 'fcel', 'fcel', 'nl',
  ]);
  assert.ok(res.markdown.includes('| Science | 92 | 95 |'));
});

test('multi-column reading order reads column 0 top-to-bottom before column 1 and assigns parent-child relations', () => {
  const resolved = resolveReadingOrder([
    { id: 'ftr', category: 'page_footer', bbox: [40, 1060, 700, 20], column_index: 0 },
    { id: 'c1_p1', category: 'paragraph', bbox: [420, 200, 340, 90], column_index: 1 },
    { id: 'c0_sh', category: 'section_header', bbox: [40, 180, 340, 24], column_index: 0 },
    { id: 'c0_p1', category: 'paragraph', bbox: [40, 220, 340, 120], column_index: 0 },
    { id: 'c0_fig', category: 'figure', bbox: [40, 360, 200, 100], column_index: 0 },
    { id: 'c0_cap', category: 'caption', bbox: [40, 470, 200, 20], column_index: 0, parent_hint: 'c0_fig' },
    { id: 'title', category: 'title', bbox: [40, 80, 740, 44], column_index: 0 },
    { id: 'wm', category: 'watermark', bbox: [100, 400, 600, 100], column_index: 0 },
  ]);

  assert.deepEqual(resolved.order, ['title', 'c0_sh', 'c0_p1', 'c0_fig', 'c0_cap', 'c1_p1', 'ftr']);
  assert.equal(resolved.parentMap['c0_p1'], 'c0_sh');
  assert.equal(resolved.parentMap['c0_cap'], 'c0_fig');
  assert.ok(!resolved.order.includes('wm'), 'Watermark must be excluded from reading order');

  const parsed = buildFullPageParseTargets(
    [
      { id: 'title', category: 'title', category_id: 1, bbox: [0, 0, 100, 20], polygon: [], uv_polygon: [], area: 2000, text: 'Doc Title', language: 'en', reading_order: 0, parent_id: null, children_ids: [], column_index: 0, visibility: 1, ignore: false },
      { id: 'c0_sh', category: 'section_header', category_id: 2, bbox: [0, 30, 100, 20], polygon: [], uv_polygon: [], area: 2000, text: 'Section 1', language: 'en', reading_order: 1, parent_id: null, children_ids: ['c0_p1'], column_index: 0, visibility: 1, ignore: false },
      { id: 'c0_p1', category: 'paragraph', category_id: 3, bbox: [0, 60, 100, 40], polygon: [], uv_polygon: [], area: 4000, text: 'Body paragraph.', language: 'en', reading_order: 2, parent_id: 'c0_sh', children_ids: [], column_index: 0, visibility: 1, ignore: false },
    ],
    ['title', 'c0_sh', 'c0_p1'],
    []
  );
  assert.ok(parsed.markdown.includes('# Doc Title'));
  assert.ok(parsed.markdown.includes('## Section 1'));
  assert.ok(parsed.html.includes('<h1>Doc Title</h1>'));
});

test('3D Three.js paper mesh vertices and UV-space polygon projection align within < 0.05 px', () => {
  const rng = new SeededRandom(777);
  const cap = sampleCaptureConfig(rng, 'photo', 820, 1120);
  assert.equal(cap.params.mode, 'photo');
  const photoParams = cap.params;
  const cached = buildPhoto3DCameraAndMatrix(photoParams);
  const geo = buildDeformedPaperGeometry(photoParams, 24, 32);

  const pos = geo.attributes.position;
  const uv = geo.attributes.uv;
  let maxErrPx = 0;
  const v = new THREE.Vector3();

  for (let i = 0; i < pos.count; i++) {
    v.fromBufferAttribute(pos, i).applyMatrix4(cached.paperWorldMatrix).project(cached.camera);
    const meshPx = (v.x * 0.5 + 0.5) * photoParams.outWidth;
    const meshPy = (-v.y * 0.5 + 0.5) * photoParams.outHeight;

    const u = uv.getX(i);
    const vImg = 1 - uv.getY(i);
    const [projPx, projPy] = projectUvPoint(u, vImg, photoParams, cached);

    const err = Math.hypot(meshPx - projPx, meshPy - projPy);
    if (err > maxErrPx) maxErrPx = err;
  }

  geo.dispose();
  assert.ok(maxErrPx < 0.05, `Expected < 0.05 px discrepancy between Three.js mesh and projector, got ${maxErrPx}`);

  // Also test curved polygon subdivision
  const polyRes = projectUvPolygon(uvRectToPolygon(0.1, 0.2, 0.9, 0.4), photoParams, 5, cached);
  assert.equal(polyRes.polygon.length, 20);
  assert.ok(polyRes.bbox[2] > 100 && polyRes.bbox[3] > 50);

  // Verify paperSurfacePoint finite output
  const pt = paperSurfacePoint(0.5, 0.5, photoParams);
  assert.ok(Number.isFinite(pt.x) && Number.isFinite(pt.y) && Number.isFinite(pt.z));
});

test('truncateKhmerSafe never splits Khmer coeng clusters or leaves dangling U+17D2', () => {
  const sample = 'ព្រះរាជាណាចក្រកម្ពុជា សង្គ្រាម ស្ដ្រី ស្រ្តីខ្មែរ';
  for (let limit = 1; limit <= sample.length + 5; limit++) {
    const out = truncateKhmerSafe(sample, limit);
    assert.ok(out.length <= limit, `Output "${out}" exceeded limit ${limit}`);
    assert.ok(!out.endsWith('\u17D2'), `Dangling coeng U+17D2 at limit=${limit}: "${out}"`);
    assert.ok(sample.startsWith(out), `Truncated string must be an exact prefix at limit=${limit}`);
  }
  assert.equal(truncateKhmerSafe('ស្ដ្រី', 2), '');
  assert.equal(truncateKhmerSafe('ស្ដ្រី', 6), 'ស្ដ្រី');
  assert.equal(truncateKhmerSafe('short', 10), 'short');
});

test('buildFullPageParseTargets and buildOverlaySvg escape HTML and XML special characters', () => {
  const parsed = buildFullPageParseTargets(
    [
      {
        id: 'el"1',
        category: 'figure',
        category_id: 7,
        bbox: [10, 10, 100, 20],
        polygon: [[10, 10], [110, 10], [110, 30], [10, 30]],
        uv_polygon: [[0.01, 0.01], [0.11, 0.01], [0.11, 0.03], [0.01, 0.03]],
        area: 2000,
        text: `Tom & <Jerry> "quoted" 'single'`,
        language: 'en',
        reading_order: 0,
        parent_id: null,
        children_ids: [],
        column_index: 0,
        visibility: 1,
        ignore: false,
      },
    ],
    ['el"1'],
    []
  );
  assert.ok(parsed.html.includes('data-id="el&quot;1"'), 'Attribute quotes must be escaped');
  assert.ok(parsed.html.includes('Tom &amp; &lt;Jerry&gt; &quot;quoted&quot; &#39;single&#39;'));

  const svg = buildOverlaySvg(
    {
      id: 'test_doc',
      template_id: 't1',
      document_type: 'letter',
      language_mode: 'english',
      capture_mode: 'clean',
      split: 'train',
      seed: 1,
      width: 400,
      height: 400,
      clean_width: 400,
      clean_height: 400,
      clean_image: 'c.png',
      captured_image: 'cap.png',
      fonts_used: [],
      elements: [
        {
          id: 'e1',
          category: 'box_<1> & "tag"' as any,
          category_id: 3,
          bbox: [20, 20, 80, 20],
          polygon: [[20, 20], [100, 20], [100, 40], [20, 40]],
          uv_polygon: [[0.05, 0.05], [0.25, 0.05], [0.25, 0.1], [0.05, 0.1]],
          area: 1600,
          text: 'hello',
          language: 'en',
          reading_order: 0,
          parent_id: null,
          children_ids: [],
          column_index: 0,
          visibility: 1,
          ignore: false,
        },
      ],
      lines: [],
      words: [],
      tables: [],
      kie_fields: [],
      kie_links: [],
      reading_order: ['e1'],
      markdown: '',
      html: '',
      degradations: [],
      quality: {
        dpi_effective: 150,
        skew_angle_deg: 0,
        blur_level: 0,
        has_occlusion: false,
        visibility_score: 1,
        ignore_regions: [],
      },
    },
    { ...DEFAULT_OVERLAY_OPTIONS, showLayout: true }
  );
  assert.ok(svg.includes('#1 box_&lt;1&gt; &amp; &quot;tag&quot;'), 'XML text must be escaped');
});

test('cropPngRegion safely clamps out-of-bounds bboxes without throwing', () => {
  const png = new PNG({ width: 32, height: 24 });
  png.data.fill(255);
  const buf = PNG.sync.write(png);

  // Completely out-of-bounds bbox beyond right/bottom edge
  const outFar = cropPngRegion(buf, [500, 500, 40, 40], 4);
  const decFar = PNG.sync.read(outFar);
  assert.ok(decFar.width >= 1 && decFar.height >= 1);

  // Completely negative bbox
  const outNeg = cropPngRegion(buf, [-200, -200, 10, 10], 4);
  const decNeg = PNG.sync.read(outNeg);
  assert.ok(decNeg.width >= 1 && decNeg.height >= 1);

  // Zero/negative size bbox inside bounds
  const outZero = cropPngRegion(buf, [10, 10, 0, -5], 0);
  const decZero = PNG.sync.read(outZero);
  assert.ok(decZero.width >= 1 && decZero.height >= 1);
});
