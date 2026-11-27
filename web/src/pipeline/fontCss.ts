import fs from 'node:fs';
import path from 'node:path';
import { FONT_CATALOG, FontSpec } from '../synth/fonts';
import { WEB_ROOT_DIR } from './webRoot';

const cssCache = new Map<string, string>();

function resolveFontFilePath(rootDir: string, pkg: string, filename: string): string | null {
  const candidates = [
    path.resolve(rootDir, 'node_modules', pkg, 'files', filename),
    path.resolve(WEB_ROOT_DIR, 'node_modules', pkg, 'files', filename),
  ];
  for (const candidate of candidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }
  return null;
}

function buildSingleFontCss(font: FontSpec, rootDir: string): string {
  const rules: string[] = [];
  for (const f of font.files) {
    const filePath = resolveFontFilePath(rootDir, font.pkg, f.filename);
    if (!filePath) continue;
    const b64 = fs.readFileSync(filePath).toString('base64');
    const unicodeRange =
      f.subset === 'khmer'
        ? 'U+1780-17FF, U+19E0-19FF, U+200C-200D, U+25CC'
        : 'U+0000-00FF, U+0131, U+0152-0153, U+02BB-02BC, U+02C6, U+02DA, U+02DC, U+2000-206F, U+2074, U+20AC, U+2122, U+2191, U+2193, U+2212, U+2215, U+FEFF, U+FFFD';
    rules.push(`@font-face {
  font-family: '${font.family}';
  font-style: normal;
  font-weight: ${f.weight};
  font-display: block;
  src: url('data:font/woff2;base64,${b64}') format('woff2');
  unicode-range: ${unicodeRange};
}`);
  }
  return rules.join('\n');
}

/**
 * Builds self-contained @font-face CSS embedding only the required local WOFF2 fonts
 * as base64 data URIs so Playwright/Chromium renders offline and deterministically.
 */
export function buildEmbeddedFontCss(
  fontFamilies: ReadonlyArray<string>,
  rootDir = WEB_ROOT_DIR
): string {
  const resolvedRoot = path.resolve(rootDir);
  const unique = Array.from(new Set(fontFamilies)).sort();
  const key = `${resolvedRoot}::${unique.join('|')}`;
  const cached = cssCache.get(key);
  if (cached) return cached;

  const chunks: string[] = [];
  for (const fam of unique) {
    const spec = FONT_CATALOG.find((f) => f.family === fam || f.id === fam);
    if (spec) {
      chunks.push(buildSingleFontCss(spec, resolvedRoot));
    }
  }
  const out = chunks.join('\n');
  cssCache.set(key, out);
  return out;
}
