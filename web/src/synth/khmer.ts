import { SeededRandom } from './prng';

const KHMER_DIGITS = ['០', '១', '២', '៣', '៤', '៥', '៦', '៧', '៨', '៩'] as const;

const KHMER_MONTHS = [
  'មករា',
  'កុម្ភៈ',
  'មីនា',
  'មេសា',
  'ឧសភា',
  'មិថុនា',
  'កក្កដា',
  'សីហា',
  'កញ្ញា',
  'តុលា',
  'វិច្ឆិកា',
  'ធ្នូ',
] as const;

const ENGLISH_MONTHS = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
] as const;

export const KHMER_RANGE_RE = /[\u1780-\u17FF]/;
export const LATIN_RANGE_RE = /[A-Za-z]/;
export const ZWSP = '\u200b';

/** Normalize text to Unicode NFC and clean redundant whitespace while preserving U+200B */
export function normalizeNfc(text: string): string {
  return text.normalize('NFC').replace(/[ \t\r\n]+/g, ' ').trim();
}

/** Strip U+200B for clean human-readable transcription labels while keeping NFC */
export function normalizeLabelNfc(text: string): string {
  return text
    .normalize('NFC')
    .replace(/\u200b+/g, '')
    .replace(/[ \t\r\n]+/g, ' ')
    .trim();
}

/** Segment Khmer text using U+200B (zero-width space) and spaces into word tokens */
export function segmentKhmerWords(text: string): string[] {
  const nfc = text.normalize('NFC').trim();
  if (!nfc) return [];
  return nfc
    .split(/[\s\u200b]+/)
    .map((s) => s.trim())
    .filter((s) => s.length > 0);
}

/**
 * Truncates Khmer/English/mixed text safely on grapheme and word boundaries
 * without splitting inside a Khmer consonant+coeng+subscript/diacritic cluster.
 */
export function truncateKhmerSafe(text: string, maxChars: number): string {
  const nfc = text.normalize('NFC');
  if (maxChars <= 0) return '';
  if (nfc.length <= maxChars) return nfc;

  // Prefer Intl.Segmenter for exact Unicode grapheme cluster boundaries (protects coeng stacks)
  const SegCtor = (Intl as unknown as {
    Segmenter?: new (
      locales?: string,
      options?: { granularity: 'grapheme' | 'word' | 'sentence' }
    ) => { segment: (input: string) => Iterable<{ segment: string; index: number }> };
  }).Segmenter;

  let cut = '';
  if (SegCtor) {
    const seg = new SegCtor('km', { granularity: 'grapheme' });
    let lastBoundaryLen = 0;
    let out = '';
    for (const part of seg.segment(nfc)) {
      if (out.length + part.segment.length > maxChars) break;
      out += part.segment;
      if (part.segment === ' ' || part.segment === ZWSP || part.segment === '\t') {
        lastBoundaryLen = out.length - part.segment.length;
      }
    }
    cut = lastBoundaryLen >= Math.floor(maxChars * 0.6) ? out.slice(0, lastBoundaryLen) : out;
  } else {
    // Fallback: backtrack past combining Khmer vowels/signs/coeng so no cluster is broken
    let end = maxChars;
    while (
      end > 0 &&
      (/[\u17B4-\u17DD\u200B]/.test(nfc[end]) || nfc[end - 1] === '\u17D2')
    ) {
      end--;
    }
    const candidate = nfc.slice(0, end);
    const lastSep = Math.max(candidate.lastIndexOf(' '), candidate.lastIndexOf(ZWSP));
    cut = lastSep >= Math.floor(maxChars * 0.6) ? candidate.slice(0, lastSep) : candidate;
  }

  // Never leave a dangling coeng (U+17D2) or trailing whitespace/ZWSP
  return cut.replace(/[\u17D2\s\u200b]+$/g, '');
}

/** Detect script language tag */
export function detectLanguageTag(text: string): 'km' | 'en' | 'mixed' {
  const hasKm = KHMER_RANGE_RE.test(text);
  const hasEn = LATIN_RANGE_RE.test(text);
  if (hasKm && hasEn) return 'mixed';
  if (hasKm) return 'km';
  return 'en';
}

/** Convert ASCII digits to Khmer digits (០-៩) */
export function toKhmerDigits(input: string | number): string {
  return String(input).replace(/[0-9]/g, (d) => KHMER_DIGITS[Number(d)]);
}

/** Format currency in Khmer Riel (៛) */
export function formatRiel(amountKhr: number, useKhmerDigits = true): string {
  const rounded = Math.round(amountKhr / 100) * 100;
  const formatted = rounded.toLocaleString('en-US');
  return useKhmerDigits ? `${toKhmerDigits(formatted)} ៛` : `${formatted} ៛`;
}

/** Format currency in USD ($) */
export function formatUsd(amountUsd: number): string {
  return `$${amountUsd.toLocaleString('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

/** Format Gregorian date in Khmer or English */
export function formatDate(
  year: number,
  month1to12: number,
  day: number,
  lang: 'km' | 'en',
  useKhmerDigits = true
): string {
  const mIdx = Math.max(0, Math.min(11, month1to12 - 1));
  if (lang === 'km') {
    const dStr = useKhmerDigits ? toKhmerDigits(String(day).padStart(2, '0')) : String(day).padStart(2, '0');
    const yStr = useKhmerDigits ? toKhmerDigits(year) : String(year);
    return `ថ្ងៃទី${ZWSP}${dStr}${ZWSP}ខែ${ZWSP}${KHMER_MONTHS[mIdx]}${ZWSP}ឆ្នាំ${ZWSP}${yStr}`.normalize('NFC');
  }
  return `${String(day).padStart(2, '0')} ${ENGLISH_MONTHS[mIdx]} ${year}`;
}

/** Generate a fictional Cambodian-style phone number (+855 12/23/92 ...) */
export function generateFictionalPhone(rng: SeededRandom, khmerStyle = false): string {
  const prefixes = ['012', '015', '023', '069', '077', '089', '092', '096'];
  const p = rng.pick(prefixes);
  // Use 555-style synthetic central exchange to ensure zero real identifiers
  const mid = `55${rng.int(0, 9)}`;
  const tail = String(rng.int(100, 999));
  const raw = khmerStyle ? `${p} ${mid} ${tail}` : `+855 ${p.slice(1)} ${mid} ${tail}`;
  return khmerStyle ? toKhmerDigits(raw) : raw;
}

/** Generate fictional document / invoice / tax reference ID */
export function generateFictionalId(rng: SeededRandom, prefix: string): string {
  const yr = rng.int(2024, 2026);
  const seq = String(rng.int(10000, 99999));
  return `${prefix}-${yr}-${seq}`;
}

/**
 * Tricky Khmer shaping test clusters for the startup self-test.
 * Includes coeng subscripts (U+17D2), double subscripts, stacked vowels, and robat/diacritics.
 */
export const KHMER_SHAPING_TEST_CLUSTERS: ReadonlyArray<{
  cluster: string;
  decomposed: string;
  label: string;
  expectVerticalStack: boolean;
}> = [
  {
    cluster: 'ស្ដ្រី',
    decomposed: 'ស ដ រ ី',
    label: 'Double coeng subscript + upper vowel (s-d-r-ii)',
    expectVerticalStack: true,
  },
  {
    cluster: 'សង្គ្រាម',
    decomposed: 'ស ង គ រ ា ម',
    label: 'Coeng + coeng ro wrap + vowel (sangkream)',
    expectVerticalStack: true,
  },
  {
    cluster: 'ក្ដី',
    decomposed: 'ក ដ ី',
    label: 'Coeng da subscript + vowel ii (kdey)',
    expectVerticalStack: true,
  },
  {
    cluster: 'ខ្ញុំ',
    decomposed: 'ខ ញ ុ ំ',
    label: 'Coeng nyo + lower vowel + nikahit (khnhom)',
    expectVerticalStack: true,
  },
  {
    cluster: 'ប្រទេស',
    decomposed: 'ប រ ទ េ ស',
    label: 'Coeng ro prefix ligature + pre-vowel (prates)',
    expectVerticalStack: false,
  },
  {
    cluster: 'អភិវឌ្ឍន៍',
    decomposed: 'អ ភ ិ វ ឌ ឍ ន ៍',
    label: 'Subscript tho + tantakheat diacritic (aphivoat)',
    expectVerticalStack: true,
  },
];
