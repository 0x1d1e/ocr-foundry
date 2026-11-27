import { SeededRandom } from './prng';

export type FontScript = 'khmer' | 'english' | 'mono' | 'handwriting';
export type FontRole = 'body' | 'heading' | 'display' | 'mono' | 'handwriting';

export interface FontSpec {
  id: string;
  family: string;
  pkg: string;
  script: FontScript;
  role: FontRole;
  style: 'sans' | 'serif' | 'display' | 'mono' | 'handwriting';
  license: 'OFL-1.1';
  weights: number[];
  files: Array<{ subset: 'khmer' | 'latin'; weight: number; filename: string }>;
}

/**
 * 20 bundled OFL fonts (12 Khmer + 8 English/Mono/Handwriting)
 * All WOFF2 assets are bundled locally in node_modules/@fontsource/*
 */
export const FONT_CATALOG: readonly FontSpec[] = [
  // --- 12 Khmer OFL fonts ---
  {
    id: 'noto-sans-khmer',
    family: 'Noto Sans Khmer',
    pkg: '@fontsource/noto-sans-khmer',
    script: 'khmer',
    role: 'body',
    style: 'sans',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'khmer', weight: 400, filename: 'noto-sans-khmer-khmer-400-normal.woff2' },
      { subset: 'khmer', weight: 700, filename: 'noto-sans-khmer-khmer-700-normal.woff2' },
      { subset: 'latin', weight: 400, filename: 'noto-sans-khmer-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'noto-sans-khmer-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'noto-serif-khmer',
    family: 'Noto Serif Khmer',
    pkg: '@fontsource/noto-serif-khmer',
    script: 'khmer',
    role: 'body',
    style: 'serif',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'khmer', weight: 400, filename: 'noto-serif-khmer-khmer-400-normal.woff2' },
      { subset: 'khmer', weight: 700, filename: 'noto-serif-khmer-khmer-700-normal.woff2' },
      { subset: 'latin', weight: 400, filename: 'noto-serif-khmer-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'noto-serif-khmer-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'battambang',
    family: 'Battambang',
    pkg: '@fontsource/battambang',
    script: 'khmer',
    role: 'body',
    style: 'serif',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'khmer', weight: 400, filename: 'battambang-khmer-400-normal.woff2' },
      { subset: 'khmer', weight: 700, filename: 'battambang-khmer-700-normal.woff2' },
      { subset: 'latin', weight: 400, filename: 'battambang-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'battambang-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'siemreap',
    family: 'Siemreap',
    pkg: '@fontsource/siemreap',
    script: 'khmer',
    role: 'body',
    style: 'sans',
    license: 'OFL-1.1',
    weights: [400],
    files: [
      { subset: 'khmer', weight: 400, filename: 'siemreap-khmer-400-normal.woff2' },
    ],
  },
  {
    id: 'hanuman',
    family: 'Hanuman',
    pkg: '@fontsource/hanuman',
    script: 'khmer',
    role: 'body',
    style: 'serif',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'khmer', weight: 400, filename: 'hanuman-khmer-400-normal.woff2' },
      { subset: 'khmer', weight: 700, filename: 'hanuman-khmer-700-normal.woff2' },
      { subset: 'latin', weight: 400, filename: 'hanuman-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'hanuman-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'kantumruy-pro',
    family: 'Kantumruy Pro',
    pkg: '@fontsource/kantumruy-pro',
    script: 'khmer',
    role: 'body',
    style: 'sans',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'khmer', weight: 400, filename: 'kantumruy-pro-khmer-400-normal.woff2' },
      { subset: 'khmer', weight: 700, filename: 'kantumruy-pro-khmer-700-normal.woff2' },
      { subset: 'latin', weight: 400, filename: 'kantumruy-pro-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'kantumruy-pro-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'nokora',
    family: 'Nokora',
    pkg: '@fontsource/nokora',
    script: 'khmer',
    role: 'body',
    style: 'sans',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'khmer', weight: 400, filename: 'nokora-khmer-400-normal.woff2' },
      { subset: 'khmer', weight: 700, filename: 'nokora-khmer-700-normal.woff2' },
      { subset: 'latin', weight: 400, filename: 'nokora-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'nokora-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'suwannaphum',
    family: 'Suwannaphum',
    pkg: '@fontsource/suwannaphum',
    script: 'khmer',
    role: 'body',
    style: 'serif',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'khmer', weight: 400, filename: 'suwannaphum-khmer-400-normal.woff2' },
      { subset: 'khmer', weight: 700, filename: 'suwannaphum-khmer-700-normal.woff2' },
      { subset: 'latin', weight: 400, filename: 'suwannaphum-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'suwannaphum-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'moul',
    family: 'Moul',
    pkg: '@fontsource/moul',
    script: 'khmer',
    role: 'display',
    style: 'display',
    license: 'OFL-1.1',
    weights: [400],
    files: [
      { subset: 'khmer', weight: 400, filename: 'moul-khmer-400-normal.woff2' },
      { subset: 'latin', weight: 400, filename: 'moul-latin-400-normal.woff2' },
    ],
  },
  {
    id: 'koulen',
    family: 'Koulen',
    pkg: '@fontsource/koulen',
    script: 'khmer',
    role: 'heading',
    style: 'display',
    license: 'OFL-1.1',
    weights: [400],
    files: [
      { subset: 'khmer', weight: 400, filename: 'koulen-khmer-400-normal.woff2' },
      { subset: 'latin', weight: 400, filename: 'koulen-latin-400-normal.woff2' },
    ],
  },
  {
    id: 'bayon',
    family: 'Bayon',
    pkg: '@fontsource/bayon',
    script: 'khmer',
    role: 'heading',
    style: 'display',
    license: 'OFL-1.1',
    weights: [400],
    files: [
      { subset: 'khmer', weight: 400, filename: 'bayon-khmer-400-normal.woff2' },
      { subset: 'latin', weight: 400, filename: 'bayon-latin-400-normal.woff2' },
    ],
  },
  {
    id: 'bokor',
    family: 'Bokor',
    pkg: '@fontsource/bokor',
    script: 'khmer',
    role: 'heading',
    style: 'serif',
    license: 'OFL-1.1',
    weights: [400],
    files: [
      { subset: 'khmer', weight: 400, filename: 'bokor-khmer-400-normal.woff2' },
      { subset: 'latin', weight: 400, filename: 'bokor-latin-400-normal.woff2' },
    ],
  },

  // --- 8 English / Mono / Handwriting OFL fonts ---
  {
    id: 'plus-jakarta-sans',
    family: 'Plus Jakarta Sans',
    pkg: '@fontsource/plus-jakarta-sans',
    script: 'english',
    role: 'heading',
    style: 'sans',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'latin', weight: 400, filename: 'plus-jakarta-sans-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'plus-jakarta-sans-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'public-sans',
    family: 'Public Sans',
    pkg: '@fontsource/public-sans',
    script: 'english',
    role: 'body',
    style: 'sans',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'latin', weight: 400, filename: 'public-sans-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'public-sans-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'source-serif-4',
    family: 'Source Serif 4',
    pkg: '@fontsource/source-serif-4',
    script: 'english',
    role: 'body',
    style: 'serif',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'latin', weight: 400, filename: 'source-serif-4-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'source-serif-4-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'lora',
    family: 'Lora',
    pkg: '@fontsource/lora',
    script: 'english',
    role: 'body',
    style: 'serif',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'latin', weight: 400, filename: 'lora-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'lora-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'merriweather',
    family: 'Merriweather',
    pkg: '@fontsource/merriweather',
    script: 'english',
    role: 'heading',
    style: 'serif',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'latin', weight: 400, filename: 'merriweather-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'merriweather-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'ibm-plex-mono',
    family: 'IBM Plex Mono',
    pkg: '@fontsource/ibm-plex-mono',
    script: 'mono',
    role: 'mono',
    style: 'mono',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'latin', weight: 400, filename: 'ibm-plex-mono-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'ibm-plex-mono-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'caveat',
    family: 'Caveat',
    pkg: '@fontsource/caveat',
    script: 'handwriting',
    role: 'handwriting',
    style: 'handwriting',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'latin', weight: 400, filename: 'caveat-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'caveat-latin-700-normal.woff2' },
    ],
  },
  {
    id: 'kalam',
    family: 'Kalam',
    pkg: '@fontsource/kalam',
    script: 'handwriting',
    role: 'handwriting',
    style: 'handwriting',
    license: 'OFL-1.1',
    weights: [400, 700],
    files: [
      { subset: 'latin', weight: 400, filename: 'kalam-latin-400-normal.woff2' },
      { subset: 'latin', weight: 700, filename: 'kalam-latin-700-normal.woff2' },
    ],
  },
] as const;

export const KHMER_BODY_FONTS = FONT_CATALOG.filter((f) => f.script === 'khmer' && f.role === 'body');
export const KHMER_HEADING_FONTS = FONT_CATALOG.filter(
  (f) => f.script === 'khmer' && (f.role === 'heading' || f.role === 'display')
);
export const ENGLISH_BODY_FONTS = FONT_CATALOG.filter((f) => f.script === 'english');
export const MONO_FONTS = FONT_CATALOG.filter((f) => f.script === 'mono');
export const HANDWRITING_FONTS = FONT_CATALOG.filter((f) => f.script === 'handwriting');

export interface TypographyChoice {
  khmerBody: FontSpec;
  khmerHeading: FontSpec;
  englishBody: FontSpec;
  englishHeading: FontSpec;
  mono: FontSpec;
  handwriting: FontSpec;
  baseFontSizePx: number;
  lineHeight: number;
  letterSpacingEm: number;
  textAlign: 'left' | 'justify';
  inkColor: string;
  accentColor: string;
  paperTint: string;
  fontsUsed: string[];
}

export function sampleTypography(rng: SeededRandom, forcedKhmerFontId?: string): TypographyChoice {
  const forced = forcedKhmerFontId
    ? FONT_CATALOG.find((f) => f.id === forcedKhmerFontId || f.family === forcedKhmerFontId)
    : undefined;
  const khmerBody = forced && forced.script === 'khmer' ? forced : rng.pick(KHMER_BODY_FONTS);
  const khmerHeading = rng.bool(0.7) ? rng.pick(KHMER_HEADING_FONTS) : khmerBody;
  const englishBody = rng.pick(ENGLISH_BODY_FONTS);
  const englishHeading = rng.pick(ENGLISH_BODY_FONTS);
  const mono = MONO_FONTS[0];
  const handwriting = rng.pick(HANDWRITING_FONTS);

  const inkPalette = ['#090d16', '#0f172a', '#111827', '#141414', '#171f2e', '#1c1917'];
  const accentPalette = ['#1d4ed8', '#0f766e', '#991b1b', '#1e3a5f', '#1f2937', '#7c2d12', '#166534'];
  const paperPalette = ['#ffffff', '#fdfcf9', '#fafaf8', '#f8f9fa', '#fefdf7'];

  const fontsUsed = Array.from(
    new Set([khmerBody.family, khmerHeading.family, englishBody.family, englishHeading.family, mono.family])
  );

  return {
    khmerBody,
    khmerHeading,
    englishBody,
    englishHeading,
    mono,
    handwriting,
    baseFontSizePx: Number(rng.float(12.2, 14.4).toFixed(1)),
    lineHeight: Number(rng.float(1.52, 1.82).toFixed(2)),
    letterSpacingEm: Number(rng.float(-0.005, 0.02).toFixed(3)),
    textAlign: rng.bool(0.55) ? 'justify' : 'left',
    inkColor: rng.pick(inkPalette),
    accentColor: rng.pick(accentPalette),
    paperTint: rng.pick(paperPalette),
    fontsUsed,
  };
}
