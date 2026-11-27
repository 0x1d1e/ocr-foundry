export type LanguageMode = 'khmer' | 'english' | 'mixed';
export type CaptureMode = 'clean' | 'scan' | 'photo';
export type CaptureCliMode = CaptureMode | 'mixed';
export type DatasetSplit = 'train' | 'val' | 'test';

export type LayoutClass =
  | 'title'
  | 'section_header'
  | 'paragraph'
  | 'list'
  | 'list_item'
  | 'table'
  | 'figure'
  | 'chart'
  | 'caption'
  | 'footnote'
  | 'page_header'
  | 'page_footer'
  | 'page_number'
  | 'formula'
  | 'code_block'
  | 'logo'
  | 'stamp'
  | 'signature'
  | 'barcode_qr'
  | 'form_field'
  | 'watermark'
  | 'sidebar';

export const LAYOUT_CLASSES: readonly LayoutClass[] = [
  'title',
  'section_header',
  'paragraph',
  'list',
  'list_item',
  'table',
  'figure',
  'chart',
  'caption',
  'footnote',
  'page_header',
  'page_footer',
  'page_number',
  'formula',
  'code_block',
  'logo',
  'stamp',
  'signature',
  'barcode_qr',
  'form_field',
  'watermark',
  'sidebar',
] as const;

export const LAYOUT_CLASS_ID: Record<LayoutClass, number> = Object.fromEntries(
  LAYOUT_CLASSES.map((c, idx) => [c, idx + 1])
) as Record<LayoutClass, number>;

export type Point2D = [number, number]; // [x, y] in pixels
export type BBox = [number, number, number, number]; // [x, y, width, height]

export type KieEntityType =
  | 'date'
  | 'amount'
  | 'name'
  | 'address'
  | 'id_number'
  | 'phone'
  | 'organization'
  | 'other';

export interface TextLineAnnotation {
  id: string;
  element_id: string;
  text: string;
  language: 'km' | 'en' | 'mixed';
  bbox: BBox;
  polygon: Point2D[];
  uv_polygon?: Point2D[];
  visible: boolean;
  ignore?: boolean;
}

export interface TextWordAnnotation {
  id: string;
  line_id: string;
  element_id: string;
  text: string;
  language: 'km' | 'en' | 'mixed';
  bbox: BBox;
  polygon: Point2D[];
  uv_polygon?: Point2D[];
}

export interface LayoutElementAnnotation {
  id: string;
  category: LayoutClass;
  category_id: number;
  bbox: BBox;
  polygon: Point2D[];
  uv_polygon: Point2D[];
  area: number;
  text: string;
  language: 'km' | 'en' | 'mixed';
  reading_order: number | null;
  parent_id: string | null;
  children_ids: string[];
  column_index: number;
  rotated_deg?: number;
  visibility: number; // 0..1
  ignore: boolean;
}

export interface TableCellAnnotation {
  id: string;
  row_start: number;
  row_end: number;
  col_start: number;
  col_end: number;
  row_span: number;
  col_span: number;
  is_header: boolean;
  text: string;
  language: 'km' | 'en' | 'mixed';
  bbox: BBox;
  polygon: Point2D[];
  uv_polygon: Point2D[];
  rotated_deg?: number;
}

export interface TableAnnotation {
  id: string;
  element_id: string;
  bbox: BBox;
  polygon: Point2D[];
  uv_polygon: Point2D[];
  n_rows: number;
  n_cols: number;
  borderless: boolean;
  continues_from_prev?: boolean;
  continues_to_next?: boolean;
  cells: TableCellAnnotation[];
  html: string;
  otsl: string[];
  markdown: string;
  crop_path?: string;
}

export interface KieFieldAnnotation {
  id: string;
  role: 'key' | 'value';
  entity_type: KieEntityType;
  text: string;
  language: 'km' | 'en' | 'mixed';
  bbox: BBox;
  polygon: Point2D[];
  uv_polygon: Point2D[];
  linked_id: string | null;
}

export interface KieLink {
  key_id: string;
  value_id: string;
  entity_type: KieEntityType;
  key_text: string;
  value_text: string;
}

export interface IgnoreRegion {
  id: string;
  reason: 'occluded_finger' | 'torn_corner' | 'severe_glare' | 'heavy_stain' | 'cropped_out' | 'unreadable_blur';
  bbox: BBox;
  polygon: Point2D[];
}

export interface QualityFlags {
  visibility_score: number; // 0..1
  blur_level: number; // 0..1
  skew_angle_deg: number;
  dpi_effective: number;
  has_occlusion: boolean;
  ignore_regions: IgnoreRegion[];
  max_projection_error_px?: number;
}

export type DegradationType =
  | 'skew'
  | 'uneven_lighting'
  | 'edge_shadow'
  | 'bleed_through'
  | 'halftone_dither'
  | 'binarization'
  | 'dust_scratches'
  | 'jpeg_artifacts'
  | 'low_dpi'
  | 'page_curl_fold'
  | 'perspective_tilt'
  | 'desk_background'
  | 'finger_occlusion'
  | 'photographer_shadow'
  | 'glare_specular'
  | 'optical_blur_noise'
  | 'white_balance_shift'
  | 'physical_aging'
  | 'spectral_material_camera'
  | 'chromatic_aberration'
  | 'khmer_stress_optics';

export interface AppliedDegradation {
  type: DegradationType;
  mode: 'scan' | 'photo' | 'both';
  params: Record<string, number | string | boolean>;
}

export interface PageAnnotation {
  id: string;
  seed: number;
  split: DatasetSplit;
  template_id: string;
  document_type: string;
  language_mode: LanguageMode;
  capture_mode: CaptureMode;
  fonts_used: string[];
  clean_image: string;
  captured_image: string;
  overlay_image?: string;
  width: number;
  height: number;
  clean_width: number;
  clean_height: number;
  elements: LayoutElementAnnotation[];
  reading_order: string[]; // ordered element IDs
  lines: TextLineAnnotation[];
  words: TextWordAnnotation[];
  tables: TableAnnotation[];
  kie_fields: KieFieldAnnotation[];
  kie_links: KieLink[];
  markdown: string;
  html: string;
  quality: QualityFlags;
  degradations: AppliedDegradation[];
  capture_params?: Record<string, unknown>;
}

export interface CocoDataset {
  info: {
    description: string;
    version: string;
    seed: number;
    generated_at: string;
  };
  categories: Array<{ id: number; name: LayoutClass; supercategory: string }>;
  images: Array<{
    id: number;
    file_name: string;
    clean_file_name: string;
    width: number;
    height: number;
    doc_id: string;
    split: DatasetSplit;
    capture_mode: CaptureMode;
    language_mode: LanguageMode;
    template_id: string;
  }>;
  annotations: Array<{
    id: number;
    image_id: number;
    category_id: number;
    bbox: BBox;
    segmentation: number[][];
    area: number;
    iscrowd: 0;
    reading_order: number | null;
    parent_id: string | null;
    language: 'km' | 'en' | 'mixed';
    ignore: 0 | 1;
  }>;
}

export interface SelfTestClusterResult {
  cluster: string;
  label: string;
  font: string;
  passed: boolean;
  inkPixels: number;
  shapedWidth: number;
  decomposedWidth: number;
  widthRatio: number;
  inkHeight: number;
  reason?: string;
}

export interface KhmerSelfTestReport {
  passed: boolean;
  checkedAt: string;
  chromiumVersion: string;
  clusters: SelfTestClusterResult[];
}

export interface DatasetMetadata {
  generator: string;
  version: string;
  seed: number;
  count: number;
  capture_mode: CaptureCliMode;
  language_weights: Record<LanguageMode, number>;
  splits: Record<DatasetSplit, number>;
  templates_used: string[];
  fonts_used: string[];
  degradations_used: DegradationType[];
  self_test: KhmerSelfTestReport;
  pages: Array<{
    id: string;
    seed: number;
    split: DatasetSplit;
    template_id: string;
    document_type: string;
    language_mode: LanguageMode;
    capture_mode: CaptureMode;
    clean_image: string;
    captured_image: string;
    overlay_image?: string;
    annotation_path: string;
    markdown_path: string;
    element_count: number;
    table_count: number;
    kie_link_count: number;
    line_count: number;
    degradation_count: number;
    max_projection_error_px: number;
  }>;
}
