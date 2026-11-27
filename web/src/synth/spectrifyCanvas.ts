import { SeededRandom } from './prng';
import {
  computeSpectralProjectionOperator,
  getCameraSensor,
  getIlluminant,
  getInkMaterial,
  getPaperMaterial,
  liftPixelToBandReflectance,
  LINEAR_LUT_MAX,
  LINEAR_TO_SRGB_LUT,
  SPECTRAL_BANDS_NM,
  SpectralProjectionOperator,
  SpectrifyConfig,
  SRGB_TO_LINEAR_LUT,
  wavelengthNmToRgb,
} from './spectrify';

export type SpectrifyRenderMode = 'spectrify_rgb' | 'conventional_rgb' | 'hyperspectral_band';

export interface SpectrifyCanvasOptions {
  mode: SpectrifyRenderMode;
  /** Wavelength in nm (400..700) when mode === 'hyperspectral_band' */
  wavelengthNm?: number;
  /** False-color tinted by wavelength vs radiometric monochrome grayscale */
  bandFalseColor?: boolean;
  /** Deterministic seed for sensor shot/read noise and surface waviness */
  seed?: number;
  /** Optional glare hotspot UV (default 0.62, 0.36) */
  glareU?: number;
  glareV?: number;
}

function projectBufferInPlace(d: Uint8ClampedArray, op: SpectralProjectionOperator): void {
  const ir = op.inkLinearRgb[0];
  const ig = op.inkLinearRgb[1];
  const ib = op.inkLinearRgb[2];
  const drP = op.paperLinearRgb[0] - ir;
  const dgP = op.paperLinearRgb[1] - ig;
  const dbP = op.paperLinearRgb[2] - ib;
  const m = op.chromaMatrix;
  const m0 = m[0], m1 = m[1], m2 = m[2];
  const m3 = m[3], m4 = m[4], m5 = m[5];
  const m6 = m[6], m7 = m[7], m8 = m[8];

  for (let i = 0; i < d.length; i += 4) {
    if (d[i + 3] < 8) continue;
    const lr = SRGB_TO_LINEAR_LUT[d[i]];
    const lg = SRGB_TO_LINEAR_LUT[d[i + 1]];
    const lb = SRGB_TO_LINEAR_LUT[d[i + 2]];
    const lum = 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
    const dR = lr - lum;
    const dG = lg - lum;
    const dB = lb - lum;

    const outR = ir + lum * drP + m0 * dR + m1 * dG + m2 * dB;
    const outG = ig + lum * dgP + m3 * dR + m4 * dG + m5 * dB;
    const outB = ib + lum * dbP + m6 * dR + m7 * dG + m8 * dB;

    const idxR = outR <= 0 ? 0 : outR >= 1 ? LINEAR_LUT_MAX : (outR * LINEAR_LUT_MAX + 0.5) | 0;
    const idxG = outG <= 0 ? 0 : outG >= 1 ? LINEAR_LUT_MAX : (outG * LINEAR_LUT_MAX + 0.5) | 0;
    const idxB = outB <= 0 ? 0 : outB >= 1 ? LINEAR_LUT_MAX : (outB * LINEAR_LUT_MAX + 0.5) | 0;

    d[i] = LINEAR_TO_SRGB_LUT[idxR];
    d[i + 1] = LINEAR_TO_SRGB_LUT[idxG];
    d[i + 2] = LINEAR_TO_SRGB_LUT[idxB];
  }
}

/**
 * Applies physically-grounded Spectrify spectral material + illuminant + camera CFA albedo mapping
 * to an HTMLCanvasElement in-place (used by Three.js paper texture and Stage B pipeline).
 */
export function applySpectrifyAlbedoToCanvas(
  canvas: HTMLCanvasElement,
  config: SpectrifyConfig
): void {
  const ctx = canvas.getContext('2d', { willReadFrequently: true });
  if (!ctx) return;
  const { width, height } = canvas;
  const imgData = ctx.getImageData(0, 0, width, height);
  const op = computeSpectralProjectionOperator(config);
  projectBufferInPlace(imgData.data, op);
  ctx.putImageData(imgData, 0, 0);
}

/**
 * Applies physically-grounded camera optics post-processing (optical MTF / low-DPI resampling,
 * lateral chromatic aberration R/B wavelength dispersion, Fresnel specular veil + uneven surface
 * shading, and Poisson-Gaussian shot + read sensor noise) to an existing canvas.
 */
export function applySpectrifyCameraOptics(
  source: HTMLCanvasElement,
  target: HTMLCanvasElement,
  config: SpectrifyConfig,
  opts: {
    seed?: number;
    glareU?: number;
    glareV?: number;
    applyAlbedo?: boolean;
    applyGlareAndUnevenness?: boolean;
  } = {}
): void {
  const w = target.width;
  const h = target.height;
  const ctx = target.getContext('2d', { willReadFrequently: true });
  if (!ctx) return;

  const cam = getCameraSensor(config.cameraId);
  const paper = getPaperMaterial(config.paperId);
  const op = computeSpectralProjectionOperator(config);
  const rng = new SeededRandom((opts.seed ?? 2026) ^ 0x6f1a);

  // Step 1: Optical MTF / Low-Resolution downsampling (keep high-DPI Standard mode sharp; apply MTF softening under low-res or soft lenses)
  const lensSoftness = Math.max(0, (cam.opticalPsfSigma - 0.85) * 0.28);
  const effLowRes = Math.min(0.95, Math.max(0, config.lowResStrength - 0.14) * 1.15 + lensSoftness);
  if (effLowRes > 0.04) {
    const scale = Math.max(0.32, 1 - effLowRes * 0.64);
    const lw = Math.max(120, Math.round(w * scale));
    const lh = Math.max(120, Math.round(h * scale));
    const tmp = document.createElement('canvas');
    tmp.width = lw;
    tmp.height = lh;
    const tCtx = tmp.getContext('2d', { willReadFrequently: true })!;
    tCtx.imageSmoothingEnabled = true;
    tCtx.imageSmoothingQuality = 'high';
    tCtx.drawImage(source, 0, 0, lw, lh);

    ctx.clearRect(0, 0, w, h);
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(tmp, 0, 0, w, h);
  } else {
    ctx.clearRect(0, 0, w, h);
    ctx.drawImage(source, 0, 0, w, h);
  }

  const imgData = ctx.getImageData(0, 0, w, h);
  const srcBytes = new Uint8ClampedArray(imgData.data);
  const outBytes = imgData.data;

  const applyAlbedo = opts.applyAlbedo ?? true;
  const applySurface = opts.applyGlareAndUnevenness ?? true;

  // Step 2: Optional spectral albedo projection first (into srcBytes so CA shifts projected channels)
  if (applyAlbedo) {
    projectBufferInPlace(srcBytes, op);
  }

  // Step 3: Combined per-pixel lateral chromatic aberration + uneven grazing illumination + Fresnel glare + Poisson-Gaussian noise
  const caPx = cam.chromaticAberrationPx * config.chromaticDispersion;
  const glareStrength = applySurface ? config.specularGlare * (0.35 + 0.65 * paper.specularCoat) : 0;
  const unevenAmp = applySurface ? config.surfaceUnevenness : 0;
  const glareU = opts.glareU ?? 0.62;
  const glareV = opts.glareV ?? 0.36;
  const shotAmp = cam.shotNoise * config.sensorNoiseScale;
  const readAmp = cam.readNoise * config.sensorNoiseScale;
  const illumR = ((op.keyLightHex >> 16) & 255);
  const illumG = ((op.keyLightHex >> 8) & 255);
  const illumB = (op.keyLightHex & 255);

  const cx = w * 0.5;
  const cy = h * 0.5;
  const invMaxR = 1 / Math.max(1, Math.hypot(cx, cy));

  for (let y = 0; y < h; y++) {
    const v = y / Math.max(1, h - 1);
    const dy = y - cy;
    for (let x = 0; x < w; x++) {
      const u = x / Math.max(1, w - 1);
      const dx = x - cx;
      const idx = (y * w + x) * 4;

      let r = srcBytes[idx];
      let g = srcBytes[idx + 1];
      let b = srcBytes[idx + 2];

      // Lateral chromatic aberration (wavelength-dependent radial magnification: red shifts outward, blue inward)
      if (caPx > 0.15) {
        const radial = Math.hypot(dx, dy) * invMaxR;
        const shift = caPx * radial * 1.15;
        const ux = dx * invMaxR;
        const uy = dy * invMaxR;

        const rx = Math.max(0, Math.min(w - 1, Math.round(x + ux * shift)));
        const ry = Math.max(0, Math.min(h - 1, Math.round(y + uy * shift)));
        const bx = Math.max(0, Math.min(w - 1, Math.round(x - ux * shift)));
        const by = Math.max(0, Math.min(h - 1, Math.round(y - uy * shift)));

        r = srcBytes[(ry * w + rx) * 4];
        b = srcBytes[(by * w + bx) * 4 + 2];
      }

      // Uneven surface micro-normal shading (smooth C1 paper wave + gentle fold ridge grazing illumination)
      let surfaceShade = 1.0;
      if (unevenAmp > 0.02) {
        const wave =
          Math.sin(u * Math.PI * 2.4 + 0.4) * Math.cos(v * Math.PI * 1.9 - 0.3) * 0.65 +
          Math.sin((u * 1.3 - v * 1.6) * Math.PI * 2.5) * 0.35;
        // Smooth first-derivative Gaussian fold ridge near v = 0.48 (continuous shading, no harsh seam)
        const creaseDelta = v - 0.48;
        const creaseShade = -creaseDelta * 14 * Math.exp(-creaseDelta * creaseDelta * 95) * 0.24;
        surfaceShade = 1.0 + unevenAmp * (wave * 0.13 + creaseShade);
      }

      r *= surfaceShade;
      g *= surfaceShade;
      b *= surfaceShade;

      // Fresnel directional specular glare band (laminated PVC / glossy coated sheen)
      if (glareStrength > 0.02) {
        // Diagonal glossy reflection stripe + radial specular lobe
        const du = u - glareU;
        const dv = v - glareV;
        const rotU = du * 0.82 - dv * 0.57;
        const rotV = du * 0.57 + dv * 0.82;
        const lobe = Math.exp(-(rotU * rotU * 9.5 + rotV * rotV * 32.0));
        // Secondary uneven specular streak along paper fold ridge
        const ridgeLobe = unevenAmp > 0.15
          ? Math.exp(-Math.pow((v - 0.46) * 12, 2)) * Math.exp(-Math.pow((u - 0.52) * 2.5, 2)) * unevenAmp * 0.45
          : 0;
        const spec = Math.min(0.68, glareStrength * (lobe * 0.84 + ridgeLobe) * (0.72 + op.fresnelF0 * 7.5));
        r = r * (1 - spec * 0.38) + illumR * spec;
        g = g * (1 - spec * 0.38) + illumG * spec;
        b = b * (1 - spec * 0.38) + illumB * spec;
      }

      // Poisson-Gaussian photon shot noise + electronic read noise
      if (shotAmp > 0.001 || readAmp > 0.001) {
        const lum01 = (0.299 * r + 0.587 * g + 0.114 * b) / 255;
        const sigma = Math.hypot(shotAmp * Math.sqrt(Math.max(0.02, lum01)), readAmp) * 255;
        // Fast approximate Gaussian via sum of 2 uniform samples (triangular distribution)
        const nR = (rng.next() + rng.next() - 1) * sigma * 1.25;
        const nG = (rng.next() + rng.next() - 1) * sigma * 1.05;
        const nB = (rng.next() + rng.next() - 1) * sigma * 1.35;
        r += nR;
        g += nG;
        b += nB;
      }

      // Subtle paper fiber micro-grain on matte/recycled/aged stock
      if (paper.fiberMicroRelief > 0.2 && applySurface) {
        const fiber = ((rng.next() - 0.5) * paper.fiberMicroRelief * 16);
        r += fiber;
        g += fiber * 0.95;
        b += fiber * 0.9;
      }

      outBytes[idx] = r < 0 ? 0 : r > 255 ? 255 : r;
      outBytes[idx + 1] = g < 0 ? 0 : g > 255 ? 255 : g;
      outBytes[idx + 2] = b < 0 ? 0 : b > 255 ? 255 : b;
      outBytes[idx + 3] = srcBytes[idx + 3];
    }
  }

  ctx.putImageData(imgData, 0, 0);
}

/**
 * Renders a source document image onto `targetCanvas` using either:
 *  - 'spectrify_rgb' (physically-grounded fast RGB projection + camera optics)
 *  - 'conventional_rgb' (naive 3-channel RGB approximation for side-by-side domain-gap comparison)
 *  - 'hyperspectral_band' (single wavelength slice L(x,y,λ) across 400–700nm)
 */
export function renderSpectrifyDocumentCanvas(
  sourceImg: HTMLImageElement | HTMLCanvasElement,
  targetCanvas: HTMLCanvasElement,
  config: SpectrifyConfig,
  options: SpectrifyCanvasOptions
): void {
  const w = targetCanvas.width;
  const h = targetCanvas.height;
  const ctx = targetCanvas.getContext('2d', { willReadFrequently: true });
  if (!ctx) return;

  const base = document.createElement('canvas');
  base.width = w;
  base.height = h;
  const bCtx = base.getContext('2d', { willReadFrequently: true })!;
  bCtx.fillStyle = '#ffffff';
  bCtx.fillRect(0, 0, w, h);
  bCtx.drawImage(sourceImg, 0, 0, w, h);

  if (options.mode === 'spectrify_rgb') {
    applySpectrifyCameraOptics(base, targetCanvas, config, {
      seed: options.seed,
      glareU: options.glareU,
      glareV: options.glareV,
      applyAlbedo: true,
      applyGlareAndUnevenness: true,
    });
    return;
  }

  if (options.mode === 'conventional_rgb') {
    // Naive conventional RGB pipeline: flat approximate white-balance multiply + uniform white radial glow
    ctx.clearRect(0, 0, w, h);
    ctx.drawImage(base, 0, 0, w, h);
    const illum = getIlluminant(config.illuminantId);
    const warmFactor = (5500 - illum.cctK) / 3000;
    const imgData = ctx.getImageData(0, 0, w, h);
    const d = imgData.data;
    const rMul = 1 + warmFactor * 0.06;
    const bMul = 1 - warmFactor * 0.06;
    for (let i = 0; i < d.length; i += 4) {
      d[i] = Math.min(255, Math.max(0, d[i] * rMul));
      d[i + 2] = Math.min(255, Math.max(0, d[i + 2] * bMul));
    }
    ctx.putImageData(imgData, 0, 0);

    if (config.specularGlare > 0.05) {
      const gx = (options.glareU ?? 0.62) * w;
      const gy = (options.glareV ?? 0.36) * h;
      const gr = Math.min(w, h) * 0.28;
      const g = ctx.createRadialGradient(gx, gy, 4, gx, gy, gr);
      g.addColorStop(0, `rgba(255,255,255,${(config.specularGlare * 0.26).toFixed(2)})`);
      g.addColorStop(1, 'rgba(255,255,255,0)');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, w, h);
    }
    return;
  }

  // 'hyperspectral_band': True narrow-band spectral radiance slice L(x,y,λ) = I(λ) * R(x,y,λ)
  const nm = options.wavelengthNm ?? 550;
  const bandIdx = Math.max(0, Math.min(SPECTRAL_BANDS_NM.length - 1, Math.round((nm - 400) / 10)));
  const illum = getIlluminant(config.illuminantId);
  const paper = getPaperMaterial(config.paperId);
  const ink = getInkMaterial(config.inkId);
  const bandSpd = illum.spd[bandIdx];
  const maxSpd = Math.max(...illum.spd, 1.0);
  const normSpd = bandSpd / maxSpd;
  const [wr, wg, wb] = wavelengthNmToRgb(SPECTRAL_BANDS_NM[bandIdx]);
  const falseColor = options.bandFalseColor ?? true;

  const imgData = bCtx.getImageData(0, 0, w, h);
  const d = imgData.data;

  const radGain = 0.28 + 0.85 * normSpd;
  const fcR = (wr * 0.72 + 255 * 0.28) / 255;
  const fcG = (wg * 0.72 + 255 * 0.28) / 255;
  const fcB = (wb * 0.72 + 255 * 0.28) / 255;

  for (let i = 0; i < d.length; i += 4) {
    const refl = liftPixelToBandReflectance(d[i], d[i + 1], d[i + 2], bandIdx, paper, ink);
    const rad = refl * radGain;
    const lutIdx = rad <= 0 ? 0 : rad >= 1 ? LINEAR_LUT_MAX : (rad * LINEAR_LUT_MAX + 0.5) | 0;
    const displayByte = LINEAR_TO_SRGB_LUT[lutIdx];
    if (falseColor) {
      d[i] = (displayByte * fcR + 0.5) | 0;
      d[i + 1] = (displayByte * fcG + 0.5) | 0;
      d[i + 2] = (displayByte * fcB + 0.5) | 0;
    } else {
      d[i] = displayByte;
      d[i + 1] = displayByte;
      d[i + 2] = displayByte;
    }
  }
  ctx.putImageData(imgData, 0, 0);
}

export interface KhmerProbeLine {
  id: string;
  label: string;
  category: string;
  text: string;
  bbox: [number, number, number, number];
}

/**
 * Generates an in-memory high-contrast Khmer OCR Stress-Test Sheet featuring all 6 difficult
 * Khmer optical phenomena (double coeng subscripts, tiny diacritics, low-res fine lines,
 * complex consonant clusters, red/blue stamp inks, and tight-crop benchmarks).
 */
export function buildKhmerStressSheetCanvas(width = 760, height = 980): {
  canvas: HTMLCanvasElement;
  lines: KhmerProbeLine[];
} {
  const canvas = document.createElement('canvas');
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext('2d', { willReadFrequently: true })!;

  ctx.fillStyle = '#ffffff';
  ctx.fillRect(0, 0, width, height);

  // Subtle header rule and official blue/red ink elements to reveal spectral metamerism
  ctx.strokeStyle = '#1e3a8a';
  ctx.lineWidth = 2;
  ctx.strokeRect(28, 24, width - 56, height - 48);

  ctx.fillStyle = '#1e3a8a';
  ctx.font = '700 24px "Kantumruy Pro", "Noto Sans Khmer", sans-serif';
  ctx.fillText('ព្រះរាជាណាចក្រកម្ពុជា — តេស្តអុបទិកអក្សរខ្មែរ', 52, 74);

  ctx.fillStyle = '#475569';
  ctx.font = '500 13px "Public Sans", sans-serif';
  ctx.fillText('Spectrify Optical & Khmer Diacritic Stress Chart (Subscripts · Superscripts · Clusters · Stamps)', 52, 100);

  ctx.strokeStyle = '#cbd5e1';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(52, 114);
  ctx.lineTo(width - 52, 114);
  ctx.stroke();

  const specs: Array<{
    id: string;
    label: string;
    category: string;
    text: string;
    font: string;
    color: string;
    y: number;
    boxH: number;
  }> = [
    {
      id: 'probe_subscripts',
      label: 'Double Coeng Subscripts',
      category: 'Subscripts & Superscripts',
      text: 'ស្ដ្រី សង្គ្រាម ក្ដីសង្ឃឹម ខ្ញុំ ប្រទេស ក្រុមហ៊ុន',
      font: '600 26px "Noto Serif Khmer", "Battambang", serif',
      color: '#111827',
      y: 175,
      boxH: 48,
    },
    {
      id: 'probe_diacritics',
      label: 'Fine Diacritics (៌ ៍ ៉ ៊ ំ ់)',
      category: 'Diacritic Visibility',
      text: 'អភិវឌ្ឍន៍ ព័ត៌មាន ប៉ុន្តែ ស៊ុប កញ្ញា សម្បត្តិ',
      font: '500 22px "Kantumruy Pro", "Noto Sans Khmer", sans-serif',
      color: '#111827',
      y: 262,
      boxH: 42,
    },
    {
      id: 'probe_clusters',
      label: 'Complex Multi-Glyph Clusters',
      category: 'Complex Clusters',
      text: 'ប្រព័ន្ធផ្សព្វផ្សាយ វិញ្ញាបនបត្របញ្ជាក់ការសិក្សា',
      font: '500 21px "Battambang", "Noto Sans Khmer", sans-serif',
      color: '#0f172a',
      y: 344,
      boxH: 40,
    },
    {
      id: 'probe_small_res',
      label: 'Small 12px Thermal / Receipt Line',
      category: 'Low-Resolution Text',
      text: 'លេខវិក្កយបត្រ៖ INV-២០២៦-៨៤៩២ · សរុប៖ ១២៦,៥០០ ៛ ($31.20)',
      font: '500 14px "Kantumruy Pro", "Noto Sans Khmer", sans-serif',
      color: '#1e293b',
      y: 422,
      boxH: 28,
    },
    {
      id: 'probe_tight_dates',
      label: 'Stacked Khmer Date & Numerals',
      category: 'Tight Text Crops',
      text: 'ថ្ងៃទី១៥ ខែមីនា ឆ្នាំ២០២៦ · ភ្នំពេញ កម្ពុជា',
      font: '600 22px "Hanuman", "Noto Serif Khmer", serif',
      color: '#111827',
      y: 500,
      boxH: 42,
    },
    {
      id: 'probe_blue_ink',
      label: 'Blue Ballpoint / Ledger Entry',
      category: 'Metameric Ink',
      text: 'ហត្ថលេខាអ្នកត្រួតពិនិត្យ៖ សុខ ដារ៉ា · ០១២ ៥៥៤ ៨៩២',
      font: '500 20px "Siemreap", "Noto Sans Khmer", sans-serif',
      color: '#1d4ed8',
      y: 582,
      boxH: 38,
    },
  ];

  const lines: KhmerProbeLine[] = [];

  for (const s of specs) {
    // Section micro-caption above probe line
    ctx.fillStyle = '#64748b';
    ctx.font = '600 11px "IBM Plex Mono", monospace';
    ctx.fillText(`${s.category.toUpperCase()} — ${s.label}`, 54, s.y - s.boxH * 0.65);

    ctx.fillStyle = s.color;
    ctx.font = s.font;
    ctx.fillText(s.text, 54, s.y);
    const metrics = ctx.measureText(s.text);
    const wBox = Math.min(width - 108, Math.ceil(metrics.width) + 12);
    const topY = Math.round(s.y - s.boxH * 0.6);

    lines.push({
      id: s.id,
      label: s.label,
      category: s.category,
      text: s.text,
      bbox: [50, topY, wBox, s.boxH],
    });
  }

  // Add a compact bilingual ledger table + official red stamp at bottom to highlight glare & color fidelity
  const tblTop = 640;
  ctx.strokeStyle = '#94a3b8';
  ctx.lineWidth = 1;
  ctx.strokeRect(52, tblTop, width - 104, 156);
  ctx.fillStyle = '#f1f5f9';
  ctx.fillRect(52, tblTop, width - 104, 34);
  ctx.fillStyle = '#0f172a';
  ctx.font = '600 14px "Kantumruy Pro", sans-serif';
  ctx.fillText('បរិយាយមុខទំនិញ (Description)', 64, tblTop + 22);
  ctx.fillText('បរិមាណ', 420, tblTop + 22);
  ctx.fillText('តម្លៃសរុប (KHR)', 540, tblTop + 22);

  const rows = [
    ['សេវាកម្មបោះពុម្ពឯកសារផ្លូវការ', '១២', '៤៨,០០០ ៛'],
    ['ក្រដាសប័ណ្ណសម្គាល់ស្រោបប្លាស្ទិក', '០៥', '៣៥,០០០ ៛'],
    ['ត្រាបញ្ជាក់ភាពត្រឹមត្រូវ (Official Seal)', '០១', '២០,០០០ ៛'],
  ];
  rows.forEach((r, idx) => {
    const ry = tblTop + 34 + idx * 40;
    ctx.beginPath();
    ctx.moveTo(52, ry);
    ctx.lineTo(width - 52, ry);
    ctx.stroke();
    ctx.fillStyle = '#111827';
    ctx.font = '400 14px "Kantumruy Pro", sans-serif';
    ctx.fillText(r[0], 64, ry + 26);
    ctx.fillText(r[1], 430, ry + 26);
    ctx.fillText(r[2], 545, ry + 26);
  });

  // Official circular red stamp (great test for spectral red channel & F11/Tungsten metamerism)
  ctx.save();
  ctx.translate(width - 140, 875);
  ctx.rotate(-0.14);
  ctx.strokeStyle = '#b91c1c';
  ctx.lineWidth = 2.5;
  ctx.beginPath();
  ctx.arc(0, 0, 48, 0, Math.PI * 2);
  ctx.stroke();
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.arc(0, 0, 40, 0, Math.PI * 2);
  ctx.stroke();
  ctx.fillStyle = '#b91c1c';
  ctx.font = '700 12px "Kantumruy Pro", sans-serif';
  ctx.textAlign = 'center';
  ctx.fillText('បានត្រួតពិនិត្យ', 0, -4);
  ctx.font = '700 10px "IBM Plex Mono", monospace';
  ctx.fillText('APPROVED 2026', 0, 14);
  ctx.restore();

  // Signature block on bottom-left
  ctx.fillStyle = '#334155';
  ctx.font = '500 14px "Kantumruy Pro", sans-serif';
  ctx.fillText('ប្រធាននាយកដ្ឋានបច្ចេកទេស · Technical Director', 54, 865);
  ctx.strokeStyle = '#1e3a8a';
  ctx.lineWidth = 1.8;
  ctx.beginPath();
  ctx.moveTo(64, 905);
  ctx.bezierCurveTo(105, 872, 130, 922, 178, 888);
  ctx.bezierCurveTo(205, 870, 230, 910, 265, 892);
  ctx.stroke();

  return { canvas, lines };
}
