export interface CapabilitiesResponse {
  version: string;
  workspace: string;
  static_built?: boolean;
  foundry: {
    available: boolean;
    rust_accel: boolean;
    commands: string[];
  };
  doc_synth: {
    available: boolean;
    reason?: string;
    node_found?: boolean;
    deps_installed?: boolean;
    chromium_found?: boolean;
    doc_synth_dir?: string | null;
    worker_running?: boolean;
  };
}

export interface FoundryAugMeta {
  name: string;
  description: string;
  default_prob: number;
  default_min: number;
  default_max: number;
  range_unit?: 'fraction' | 'px' | string;
  rgb_preferred?: boolean;
  rust_accelerated?: boolean;
  extra_fields?: Record<string, unknown>;
}

export interface FoundryDecoEffectMeta {
  name: string;
  flag: string;
  default_prob: number;
  description: string;
}

export interface FontEntry {
  path: string;
  name: string;
  stem?: string;
  pool?: string;
  styles?: string[];
}

export interface FoundryInfoResponse {
  fonts_dir?: string;
  fonts_dir_exists?: boolean;
  fonts: {
    khmer: FontEntry[];
    english: FontEntry[];
    all: FontEntry[];
    pools: string[];
    by_pool?: Record<string, FontEntry[]>;
  };
  augmentations: FoundryAugMeta[];
  text_decorations: FoundryDecoEffectMeta[];
  text_effects: FoundryDecoEffectMeta[];
  normalizers: Array<{ id: string; label: string; default?: boolean }>;
  bg_color_modes: string[];
  configs: Array<{ name: string; path: string; content: string }>;
}

export interface ScriptProfile {
  char_count: number;
  token_count: number;
  cluster_count: number;
  coeng_stacks: number;
  multiple_coeng_stacks: number;
  marks_diacritics: number;
  independent_vowels: number;
  khmer_digits: number;
  latin_digits: number;
  khmer_punct: number;
  latin_punct: number;
  script_transitions: number;
  ctc_min_frames: number;
}

export interface CtcFeasibility {
  ctc_min_frames: number;
  available_frames: number;
  headroom: number;
  feasible: boolean;
  stride?: number;
}

export interface LinePreviewResponse {
  input_text: string;
  normalized_text: string;
  label: string;
  clean_data_url: string;
  augmented_data_url: string;
  width: number;
  height: number;
  clean_width?: number;
  clean_height?: number;
  applied_augmentation?: string | null;
  augmentation_intensity?: number | null;
  font?: string | null;
  font_size?: number | null;
  decorations?: string[] | Record<string, unknown>;
  diagnostics: {
    profile: ScriptProfile;
    ctc: CtcFeasibility;
  };
}

export interface VerifyMethodResult {
  method: string;
  kind: 'aug' | 'text_deco' | 'text_effect' | string;
  local_min: number;
  local_max: number;
  comparison_data_url: string;
  min_data_url?: string;
  max_data_url?: string;
  width?: number;
  height?: number;
}

export interface VerifyResponse {
  min_intensity: number;
  max_intensity: number;
  results: VerifyMethodResult[];
  errors?: Array<{ method: string; error: string }>;
}

export interface LayoutPreviewResponse {
  image_data_url: string;
  annotation: Record<string, unknown>;
  pages_written: number;
  lines_written: number;
  rejected_lines: number;
  rejection_reasons?: Record<string, number>;
}

export interface JobStatusResponse {
  id: string;
  kind: string;
  status: 'queued' | 'running' | 'completed' | 'failed';
  created_at?: string;
  started_at?: string | null;
  finished_at?: string | null;
  progress?: number | Record<string, unknown>;
  result?: Record<string, unknown>;
  error?: string | null;
}

export interface JobLaunchResponse {
  job_id: string;
  job: JobStatusResponse;
}

export interface WorkspaceDatasetsResponse {
  workspace: string;
  datasets?: Array<{
    name: string;
    path: string;
    type?: string;
    has_lmdb?: boolean;
    splits?: string[];
  }>;
  lmdbs?: string[];
  lmdb_dirs?: string[];
  doc_synth_dirs?: string[];
}

export interface LmdbBrowseResponse {
  path: string;
  total: number;
  offset: number;
  limit: number;
  samples: Array<{
    index: number;
    label: string;
    data_url: string;
    width?: number;
    height?: number;
    channels?: number;
    byte_size?: number;
  }>;
}

export interface EvaluationMetrics {
  samples: number;
  exact_lines: number;
  line_accuracy: number;
  empty_reference_lines: number;
  character_edits: number;
  reference_characters: number;
  cer: number | null;
  word_edits?: number;
  reference_words?: number;
  wer?: number | null;
}

export interface EvaluationScoreBlock {
  overall: EvaluationMetrics;
  by_language: Record<string, EvaluationMetrics>;
}

export interface EvaluateResponse {
  report: {
    schema_version?: number;
    normalization?: string;
    word_tokenization?: string | null;
    raw?: EvaluationScoreBlock;
    normalized?: EvaluationScoreBlock;
    overall?: EvaluationMetrics;
    by_language?: Record<string, EvaluationMetrics>;
  };
  diagnostics?: {
    strata?: Record<string, unknown>;
    samples?: Array<Record<string, unknown>>;
  } | null;
}

export interface BenchmarkSuiteInfo {
  id?: string;
  name: string;
  origin?: string;
  path: string;
  lock_path?: string;
  has_lock?: boolean;
  has_manifest?: boolean;
  release_id?: string | null;
  data_kind?: string;
  runs?: string[];
  splits?: string[];
  reference_count?: number;
  lock_exists?: boolean;
  manifest?: Record<string, unknown>;
}

export interface BenchmarksListResponse {
  suites: BenchmarkSuiteInfo[];
}

export interface BenchmarkCompareResponse {
  report: Record<string, unknown>;
  markdown?: string;
}

export interface ExportFoundryResponse {
  output_dir: string;
  exported_count: number;
  skipped_count: number;
  splits?: Record<string, number>;
  sample_labels?: Array<{ image: string; label: string }>;
}

export const DEFAULT_AUG_METHODS: FoundryAugMeta[] = [
  { name: 'sauvola', description: 'Sauvola threshold degradation', default_prob: 0.2, default_min: 0.1, default_max: 0.9 },
  { name: 'geo_warp', description: 'Geometric (4-point) perspective warp', default_prob: 0.2, default_min: 0.1, default_max: 0.9 },
  { name: 'vertical_crop', description: 'Random vertical crop', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'blur', description: 'Albumentations blur', default_prob: 0.4, default_min: 0.1, default_max: 0.9 },
  { name: 'distortion', description: 'Albumentations distortion', default_prob: 0.3, default_min: 0.1, default_max: 0.9 },
  { name: 'albu_noise', description: 'Albumentations noise', default_prob: 0.4, default_min: 0.1, default_max: 0.9 },
  { name: 'jpeg_compression', description: 'JPEG compression artifacts', default_prob: 0.4, default_min: 0.1, default_max: 0.9 },
  { name: 'rotation', description: 'Random rotation', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'salt_pepper', description: 'Salt-and-pepper noise', default_prob: 0.15, default_min: 0.1, default_max: 0.9 },
  { name: 'background_texture', description: 'Background texture overlay', default_prob: 0.35, default_min: 0.1, default_max: 0.9 },
  { name: 'lowdpi', description: 'Low-DPI rendering simulation', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'oversample', description: 'Oversample rendering', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'extreme_resize', description: 'Extreme source-resolution simulation (px)', default_prob: 0.0, default_min: 8, default_max: 1920, range_unit: 'px' },
  { name: 'low_contrast_caption', description: 'Low-contrast small caption text', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'perspective', description: 'Perspective warp', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'elastic', description: 'Elastic distortion', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'random_crop', description: 'Random height crop', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'online_blur', description: 'Gaussian/Motion blur', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'online_noise', description: 'Gaussian noise', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'hsv', description: 'HSV color jitter', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'reverse', description: 'Color reversal', default_prob: 0.0, default_min: 0.0, default_max: 1.0 },
  { name: 'brightness_contrast', description: 'Brightness/contrast jitter', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'pixelation', description: 'Pixelation', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'gradient_illumination', description: 'Gradient illumination overlay', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'morphological', description: 'Morphological erode/dilate', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'anisotropic_dilation', description: 'Anisotropic dilation', default_prob: 0.0, default_min: 0.1, default_max: 0.9 },
  { name: 'luminous_halo', description: 'Luminous halo (RGB)', default_prob: 0.0, default_min: 0.1, default_max: 0.75 },
  {
    name: 'extrusion',
    description: '3D raised extrusion',
    default_prob: 0.0,
    default_min: 0.3,
    default_max: 0.9,
    extra_fields: { depth: 0.12, yaw: 26, pitch: 18, shadow: 0.55, face_color: 'auto', pose_fit: 'damp' },
  },
];

export const DEFAULT_TEXT_DECOS: FoundryDecoEffectMeta[] = [
  { name: 'color', flag: '--text-deco-color-prob', default_prob: 0.0, description: 'Random line text color (RGB)' },
  { name: 'underline', flag: '--text-deco-underline-prob', default_prob: 0.0, description: 'Underline the whole line' },
  { name: 'subscript', flag: '--text-deco-subscript-prob', default_prob: 0.0, description: 'Lower 1-2 random ASCII chars' },
  { name: 'superscript', flag: '--text-deco-superscript-prob', default_prob: 0.0, description: 'Raise 1-2 random ASCII chars' },
  { name: 'italic', flag: '--text-deco-italic-prob', default_prob: 0.0, description: 'Italic variant font' },
  { name: 'bold', flag: '--text-deco-bold-prob', default_prob: 0.0, description: 'Bold variant font' },
];

export const DEFAULT_TEXT_EFFECTS: FoundryDecoEffectMeta[] = [
  'background',
  'echo',
  'glitch',
  'glow',
  'hollow',
  'huge',
  'neon',
  'outline',
  'pixel',
  'shadow',
  'tiny',
  'transparent',
].map((name) => ({
  name,
  flag: `--text-effect-${name}-prob`,
  default_prob: 0.0,
  description: `${name} text effect`,
}));
