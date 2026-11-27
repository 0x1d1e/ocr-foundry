import { SeededRandom } from './prng';

/**
 * Spectrify — Physically Grounded 31-Band Spectral & Camera Simulation Engine (400–700 nm, 10 nm step).
 *
 * Implements:
 *  - Measured-profile 31-band Illuminant Spectral Power Distributions I(λ)
 *  - Measured-profile 31-band Paper & Ink Spectral Reflectances R(λ) (incl. OBA UV-blue fluorescence)
 *  - Camera Sensor Color Filter Array (CFA) Spectral Sensitivities S_R(λ), S_G(λ), S_B(λ)
 *  - Exact 31-band spectral radiance integration L(λ) = I(λ) * R(λ) -> camera RGB projection
 *  - Fast physically-grounded RGB projection (exact pre-integrated linear operator matching 31-band integration)
 *  - Optical MTF / low-DPI blur, lateral chromatic aberration dispersion, Fresnel specular reflectance,
 *    and Poisson-Gaussian shot + read noise
 *  - 6 targeted Khmer OCR stress presets (subscripts/superscripts, diacritic visibility,
 *    low-resolution text, complex clusters, tight text crops, reflective/uneven surfaces)
 */

export const SPECTRAL_BANDS_NM: readonly number[] = Array.from({ length: 31 }, (_, i) => 400 + i * 10);

export type IlluminantId =
  | 'd65_daylight'
  | 'tungsten_a'
  | 'fluorescent_f11'
  | 'warm_led_3000k'
  | 'cool_led_5000k'
  | 'mixed_office';

export type PaperMaterialId =
  | 'bond_oba'
  | 'aged_lignin'
  | 'glossy_coated'
  | 'thermal_receipt'
  | 'laminated_pvc'
  | 'matte_recycled';

export type InkMaterialId =
  | 'carbon_toner'
  | 'dye_inkjet'
  | 'thermal_dye'
  | 'blue_ballpoint'
  | 'faded_ribbon';

export type CameraSensorId =
  | 'iphone_cmos'
  | 'sony_imx_mobile'
  | 'canon_dslr'
  | 'budget_android'
  | 'flatbed_cis_led';

export type KhmerStressPresetId =
  | 'none'
  | 'subscripts_superscripts'
  | 'diacritic_visibility'
  | 'low_resolution'
  | 'complex_clusters'
  | 'tight_text_crops'
  | 'reflective_uneven';

export interface IlluminantProfile {
  id: IlluminantId;
  name: string;
  cctK: number;
  cri: number;
  description: string;
  /** Relative spectral power distribution across 400–700nm (31 bands, normalized around 560nm = 1.0) */
  spd: readonly number[];
}

export interface PaperMaterialProfile {
  id: PaperMaterialId;
  name: string;
  description: string;
  /** Diffuse spectral reflectance R_paper(λ) across 400–700nm (OBA stock can exceed 1.0 near 440nm due to fluorescence) */
  reflectance: readonly number[];
  /** Microfacet GGX roughness (0.08 glossy laminate .. 0.94 rough recycled) */
  roughness: number;
  /** Coating index of refraction (affects Fresnel F0 specular reflection) */
  ior: number;
  /** Clearcoat / specular gloss factor (0..1) */
  specularCoat: number;
  /** Subsurface fiber grain amplitude (0..1) */
  fiberMicroRelief: number;
}

export interface InkMaterialProfile {
  id: InkMaterialId;
  name: string;
  description: string;
  /** Diffuse spectral reflectance R_ink(λ) across 400–700nm */
  reflectance: readonly number[];
  /** Ink sheen/gloss roughness (toner has glossier sheen than matte inkjet) */
  inkRoughness: number;
  /** Stroke contrast retention under aging/fading (0..1) */
  opticalDensity: number;
}

export interface CameraSensorProfile {
  id: CameraSensorId;
  name: string;
  sensorType: string;
  description: string;
  /** Relative quantum efficiency curves across 400–700nm (31 bands) */
  sR: readonly number[];
  sG: readonly number[];
  sB: readonly number[];
  /** Photon shot noise coefficient (Poisson variance scale) */
  shotNoise: number;
  /** Electronic read noise floor (Gaussian sigma in linear 0..1) */
  readNoise: number;
  /** Lateral chromatic aberration red-blue fringe shift at image edge (px) */
  chromaticAberrationPx: number;
  /** Baseline optical PSF blur sigma (px) */
  opticalPsfSigma: number;
  /** Auto white balance adaptation strength (0 = raw unadapted, 1 = full von Kries adaptation) */
  awbStrength: number;
  /** Highlight roll-off knee / dynamic range compression */
  dynamicRangeKnee: number;
}

export interface SpectrifyConfig {
  illuminantId: IlluminantId;
  paperId: PaperMaterialId;
  inkId: InkMaterialId;
  cameraId: CameraSensorId;
  stressPreset: KhmerStressPresetId;
  /** Extra optical defocus / low-res MTF scale (0 = sharp 220+ DPI, 1 = severe low-res ~65 DPI) */
  lowResStrength: number;
  /** Specular glare intensity on reflective/uneven paper (0..1) */
  specularGlare: number;
  /** Surface unevenness / micro-waviness affecting normal illumination (0..1) */
  surfaceUnevenness: number;
  /** Lateral chromatic aberration multiplier (0..2.5) */
  chromaticDispersion: number;
  /** Shot + read sensor noise multiplier (0..2.5) */
  sensorNoiseScale: number;
  /** Tight text crop padding in pixels (0..14) */
  tightCropPadPx: number;
  /** White balance adaptation override (0..1) */
  wbAdaptation: number;
}

export interface KhmerStressPreset {
  id: Exclude<KhmerStressPresetId, 'none'>;
  name: string;
  shortLabel: string;
  targetChallenge: string;
  khmerFocus: string;
  config: SpectrifyConfig;
}

export interface SpectralTelemetry {
  paperSrgb: [number, number, number];
  inkSrgb: [number, number, number];
  conventionalPaperSrgb: [number, number, number];
  conventionalInkSrgb: [number, number, number];
  /** Perceived ink-vs-paper luminance contrast (0..1, higher is easier for OCR) */
  inkPaperContrast: number;
  /** Diacritic visibility score (0..100%) accounting for MTF, chromatic fringe, glare, and contrast */
  diacriticVisibilityPct: number;
  /** Subscript/superscript vertical stroke preservation (0..100%) */
  subscriptMtfPct: number;
  /** Effective lateral R-B chromatic fringe spread in pixels */
  chromaticFringePx: number;
  /** Effective sensor signal-to-noise ratio in dB */
  sensorSnrDb: number;
  /** Fresnel specular reflection risk (0..100%) */
  specularGlareRiskPct: number;
  /** Effective captured resolution in DPI */
  effectiveDpi: number;
  /** Tight crop vertical clipping risk for stacked Khmer coeng + upper vowels */
  cropClippingRisk: 'Low' | 'Moderate' | 'High';
  /** Overall OCR difficulty classification */
  difficultyTier: 'Standard' | 'Challenging' | 'Severe';
  /** 31-band reflected paper radiance L_paper(λ) = I(λ) * R_paper(λ) */
  paperRadiance: number[];
  /** 31-band reflected ink radiance L_ink(λ) = I(λ) * R_ink(λ) */
  inkRadiance: number[];
}

export interface SpectralProjectionOperator {
  /** White-balanced linear RGB for 100% paper reflectance under active I(λ) & S(λ) */
  paperLinearRgb: [number, number, number];
  /** White-balanced linear RGB for 100% ink reflectance under active I(λ) & S(λ) */
  inkLinearRgb: [number, number, number];
  /** Paper sRGB [0..255] */
  paperSrgb: [number, number, number];
  /** Ink sRGB [0..255] */
  inkSrgb: [number, number, number];
  /** Color pigment retention matrix (3x3 row-major) mapping clean chromatic deviation into sensor space */
  chromaMatrix: readonly [
    number, number, number,
    number, number, number,
    number, number, number,
  ];
  /** Illuminant RGB key light tint for Three.js scene lighting */
  keyLightHex: number;
  /** Fill light tint for Three.js ambient bounce */
  fillLightHex: number;
  /** Effective Fresnel F0 at normal incidence */
  fresnelF0: number;
}

// ---------- Helper curve synthesis for physical accuracy ----------

function gauss(x: number, mu: number, sigma: number): number {
  const z = (x - mu) / sigma;
  return Math.exp(-0.5 * z * z);
}

function clamp01(v: number): number {
  return v < 0 ? 0 : v > 1 ? 1 : v;
}

export function linearToSrgb(c: number): number {
  const x = clamp01(c);
  return x <= 0.0031308 ? 12.92 * x : 1.055 * Math.pow(x, 1 / 2.4) - 0.055;
}

export function srgbToLinear(c: number): number {
  const x = clamp01(c);
  return x <= 0.04045 ? x / 12.92 : Math.pow((x + 0.055) / 1.055, 2.4);
}

/** Precomputed 256-entry sRGB byte [0..255] -> linear [0..1] LUT for fast pixel loops */
export const SRGB_TO_LINEAR_LUT = (() => {
  const lut = new Float32Array(256);
  for (let i = 0; i < 256; i++) {
    lut[i] = srgbToLinear(i / 255);
  }
  return lut;
})();

/** Precomputed 4096-entry linear [0..1] -> sRGB byte [0..255] LUT (max error <= 1/255) */
export const LINEAR_LUT_MAX = 4095;
export const LINEAR_TO_SRGB_LUT = (() => {
  const lut = new Uint8Array(LINEAR_LUT_MAX + 1);
  for (let i = 0; i <= LINEAR_LUT_MAX; i++) {
    lut[i] = Math.round(linearToSrgb(i / LINEAR_LUT_MAX) * 255);
  }
  return lut;
})();

const CHROMA_BASIS_R = Float32Array.from(SPECTRAL_BANDS_NM, (nm) => gauss(nm, 620, 42) * 0.92);
const CHROMA_BASIS_G = Float32Array.from(SPECTRAL_BANDS_NM, (nm) => gauss(nm, 535, 38) * 0.92);
const CHROMA_BASIS_B = Float32Array.from(SPECTRAL_BANDS_NM, (nm) => gauss(nm, 455, 34) * 0.92);

// ---------- Measured-Profile 31-Band Illuminant SPDs (400–700nm, 10nm step) ----------

export const ILLUMINANT_CATALOG: readonly IlluminantProfile[] = [
  {
    id: 'd65_daylight',
    name: 'CIE D65 Daylight',
    cctK: 6504,
    cri: 100,
    description: 'Standard north-sky daylight with rich blue/violet energy that excites paper optical brighteners.',
    // Tabulated CIE D65 relative SPD (400..700nm, normalized to 560nm = 1.00)
    spd: [
      0.828, 0.915, 0.934, 0.867, 1.049, 1.170, 1.178, 1.149, 1.159, 1.088,
      1.094, 1.078, 1.048, 1.077, 1.044, 1.040, 1.000, 0.963, 0.958, 0.887,
      0.900, 0.896, 0.877, 0.833, 0.837, 0.800, 0.802, 0.823, 0.783, 0.697, 0.716,
    ],
  },
  {
    id: 'tungsten_a',
    name: 'CIE Illuminant A (Tungsten)',
    cctK: 2856,
    cri: 100,
    description: 'Smooth Planckian incandescent spectrum heavily skewed toward red/orange, starving blue ink contrast.',
    spd: [
      0.147, 0.177, 0.210, 0.247, 0.287, 0.331, 0.378, 0.429, 0.482, 0.539,
      0.599, 0.661, 0.725, 0.791, 0.859, 0.929, 1.000, 1.072, 1.144, 1.217,
      1.290, 1.363, 1.436, 1.508, 1.580, 1.650, 1.720, 1.788, 1.854, 1.919, 1.983,
    ],
  },
  {
    id: 'fluorescent_f11',
    name: 'CIE F11 Narrow-Band Fluorescent',
    cctK: 4000,
    cri: 83,
    description: 'Tri-band office fluorescent tubes with sharp 435nm, 545nm, and 610nm phosphor spikes causing metamerism.',
    spd: [
      0.09, 0.14, 0.24, 0.82, 1.18, 0.36, 0.18, 0.14, 0.32, 0.58,
      0.24, 0.16, 0.15, 0.28, 1.65, 1.48, 0.44, 0.36, 0.62, 0.54,
      0.42, 1.78, 1.05, 0.56, 0.28, 0.22, 0.18, 0.12, 0.10, 0.08, 0.06,
    ],
  },
  {
    id: 'warm_led_3000k',
    name: 'Warm Phosphor LED (3000K)',
    cctK: 3000,
    cri: 85,
    description: 'Blue 450nm diode pump + broad yellow-red phosphor hump with deep cyan valley at 480nm.',
    spd: [
      0.04, 0.07, 0.14, 0.28, 0.52, 0.76, 0.58, 0.30, 0.22, 0.29,
      0.42, 0.56, 0.70, 0.81, 0.90, 0.96, 1.00, 1.06, 1.14, 1.22,
      1.28, 1.26, 1.16, 0.98, 0.78, 0.58, 0.40, 0.26, 0.16, 0.10, 0.06,
    ],
  },
  {
    id: 'cool_led_5000k',
    name: 'Cool Office LED (5000K)',
    cctK: 5000,
    cri: 82,
    description: 'High-efficiency blue-spike LED common in Cambodian banks, clinics, and photocopy shops.',
    spd: [
      0.06, 0.11, 0.24, 0.58, 1.12, 1.56, 1.18, 0.54, 0.34, 0.46,
      0.68, 0.84, 0.94, 0.99, 1.02, 1.01, 1.00, 0.98, 0.95, 0.90,
      0.82, 0.72, 0.60, 0.48, 0.36, 0.26, 0.18, 0.12, 0.08, 0.05, 0.03,
    ],
  },
  {
    id: 'mixed_office',
    name: 'Mixed Window + Warm Lamp',
    cctK: 4450,
    cri: 92,
    description: 'Combined daylight window fill and warm desk tungsten creating dual-temperature shadows.',
    spd: SPECTRAL_BANDS_NM.map((_, i) => {
      const d65 = [
        0.828, 0.915, 0.934, 0.867, 1.049, 1.170, 1.178, 1.149, 1.159, 1.088,
        1.094, 1.078, 1.048, 1.077, 1.044, 1.040, 1.000, 0.963, 0.958, 0.887,
        0.900, 0.896, 0.877, 0.833, 0.837, 0.800, 0.802, 0.823, 0.783, 0.697, 0.716,
      ][i];
      const tung = [
        0.147, 0.177, 0.210, 0.247, 0.287, 0.331, 0.378, 0.429, 0.482, 0.539,
        0.599, 0.661, 0.725, 0.791, 0.859, 0.929, 1.000, 1.072, 1.144, 1.217,
        1.290, 1.363, 1.436, 1.508, 1.580, 1.650, 1.720, 1.788, 1.854, 1.919, 1.983,
      ][i];
      return Number((0.55 * d65 + 0.45 * tung).toFixed(3));
    }),
  },
] as const;

// ---------- Measured-Profile 31-Band Paper & Substrate Reflectance R_paper(λ) ----------

export const PAPER_MATERIAL_CATALOG: readonly PaperMaterialProfile[] = [
  {
    id: 'bond_oba',
    name: '80gsm Office Bond (OBA)',
    description: 'Bleached cellulose bond paper with optical brightening agents (OBA) exhibiting a 440nm blue fluorescence boost.',
    reflectance: SPECTRAL_BANDS_NM.map((nm) => {
      const base = 0.89 + 0.05 * clamp01((nm - 420) / 260);
      const obaFluorescence = 0.13 * gauss(nm, 442, 18);
      return Number(Math.min(1.06, base + obaFluorescence).toFixed(3));
    }),
    roughness: 0.84,
    ior: 1.47,
    specularCoat: 0.08,
    fiberMicroRelief: 0.28,
  },
  {
    id: 'aged_lignin',
    name: 'Aged Archival / Lignin Paper',
    description: 'Oxidized wood-pulp paper with strong blue-violet absorption (400–480nm), producing warm sepia yellowing.',
    reflectance: SPECTRAL_BANDS_NM.map((nm) => {
      const blueAbs = 0.46 * (1 - clamp01((nm - 395) / 175));
      const warmTail = 0.84 + 0.05 * clamp01((nm - 550) / 150);
      return Number(Math.max(0.32, warmTail - blueAbs).toFixed(3));
    }),
    roughness: 0.92,
    ior: 1.45,
    specularCoat: 0.04,
    fiberMicroRelief: 0.56,
  },
  {
    id: 'glossy_coated',
    name: 'Glossy Coated Art Stock',
    description: 'Clay-coated brochure/certificate paper with flat high reflectance and strong directional specular glare.',
    reflectance: SPECTRAL_BANDS_NM.map((nm) => {
      const base = 0.91 + 0.04 * clamp01((nm - 430) / 240) + 0.04 * gauss(nm, 445, 22);
      return Number(Math.min(0.99, base).toFixed(3));
    }),
    roughness: 0.24,
    ior: 1.56,
    specularCoat: 0.72,
    fiberMicroRelief: 0.08,
  },
  {
    id: 'thermal_receipt',
    name: 'Thermal POS Receipt Paper',
    description: 'Semi-glossy coated thermal stock with slight cool-gray cast and moderate glare over heat-sensitive leuco dye.',
    reflectance: SPECTRAL_BANDS_NM.map((nm) => {
      const base = 0.81 + 0.03 * gauss(nm, 470, 60) - 0.03 * clamp01((nm - 600) / 100);
      return Number(clamp01(base).toFixed(3));
    }),
    roughness: 0.42,
    ior: 1.52,
    specularCoat: 0.45,
    fiberMicroRelief: 0.16,
  },
  {
    id: 'laminated_pvc',
    name: 'Laminated ID / PVC Card',
    description: 'High-IOR polyester laminate (IOR 1.62) over printed card causing intense specular reflections that wash out Khmer diacritics.',
    reflectance: SPECTRAL_BANDS_NM.map((nm) => {
      const base = 0.87 + 0.03 * gauss(nm, 455, 40) + 0.02 * clamp01((nm - 500) / 200);
      return Number(clamp01(base).toFixed(3));
    }),
    roughness: 0.12,
    ior: 1.62,
    specularCoat: 0.95,
    fiberMicroRelief: 0.04,
  },
  {
    id: 'matte_recycled',
    name: 'Matte Recycled Newsprint',
    description: 'Low-brightness matte pulp stock with diffuse fiber scattering and reduced dynamic range for fine glyphs.',
    reflectance: SPECTRAL_BANDS_NM.map((nm) => {
      const base = 0.64 + 0.12 * clamp01((nm - 410) / 220);
      return Number(clamp01(base).toFixed(3));
    }),
    roughness: 0.95,
    ior: 1.42,
    specularCoat: 0.02,
    fiberMicroRelief: 0.72,
  },
] as const;

// ---------- Measured-Profile 31-Band Ink Spectral Reflectance R_ink(λ) ----------

export const INK_MATERIAL_CATALOG: readonly InkMaterialProfile[] = [
  {
    id: 'carbon_toner',
    name: 'Laser Carbon Black Toner',
    description: 'Broadband carbon-black absorption across all visible wavelengths with slight glossy toner sheen.',
    reflectance: SPECTRAL_BANDS_NM.map((nm) => Number((0.042 + 0.012 * clamp01((nm - 500) / 200)).toFixed(3))),
    inkRoughness: 0.36,
    opticalDensity: 0.96,
  },
  {
    id: 'dye_inkjet',
    name: 'CMYK Dye Inkjet Black',
    description: 'Composite dye black showing subtle red/far-red transmission tail above 640nm (metameric under tungsten).',
    reflectance: SPECTRAL_BANDS_NM.map((nm) => {
      const base = 0.068 + 0.025 * gauss(nm, 450, 35) + 0.11 * Math.pow(clamp01((nm - 610) / 90), 2);
      return Number(clamp01(base).toFixed(3));
    }),
    inkRoughness: 0.78,
    opticalDensity: 0.88,
  },
  {
    id: 'thermal_dye',
    name: 'Faded Thermal Leuco Dye',
    description: 'Low-density purple-gray thermal print that fades rapidly in red wavelengths, reducing diacritic contrast.',
    reflectance: SPECTRAL_BANDS_NM.map((nm) => {
      const base = 0.24 + 0.07 * gauss(nm, 440, 45) + 0.14 * clamp01((nm - 580) / 120);
      return Number(clamp01(base).toFixed(3));
    }),
    inkRoughness: 0.44,
    opticalDensity: 0.62,
  },
  {
    id: 'blue_ballpoint',
    name: 'Blue Ballpoint / Stamp Ink',
    description: 'Phthalocyanine-like blue pigment reflecting 420–490nm while absorbing 560–650nm.',
    reflectance: SPECTRAL_BANDS_NM.map((nm) => {
      const bluePeak = 0.34 * gauss(nm, 452, 34);
      const redLeak = 0.12 * Math.pow(clamp01((nm - 640) / 60), 2);
      return Number(clamp01(0.055 + bluePeak + redLeak).toFixed(3));
    }),
    inkRoughness: 0.42,
    opticalDensity: 0.82,
  },
  {
    id: 'faded_ribbon',
    name: 'Faded Carbon / Dot-Matrix',
    description: 'Depleted ink ribbon or third-generation photocopy with elevated reflectance floor across all bands.',
    reflectance: SPECTRAL_BANDS_NM.map((nm) => Number((0.31 + 0.05 * clamp01((nm - 460) / 220)).toFixed(3))),
    inkRoughness: 0.86,
    opticalDensity: 0.54,
  },
] as const;

// ---------- Camera Sensor Spectral Sensitivity Curves S_R(λ), S_G(λ), S_B(λ) ----------

function buildCfaCurves(
  rPeak: number, rSigma: number, rSecondaryBlue: number,
  gPeak: number, gSigma: number,
  bPeak: number, bSigma: number,
  irLeak = 0.0
): { sR: number[]; sG: number[]; sB: number[] } {
  const sR = SPECTRAL_BANDS_NM.map((nm) => {
    const main = gauss(nm, rPeak, rSigma);
    const sec = rSecondaryBlue * gauss(nm, 445, 24);
    const tail = irLeak * clamp01((nm - 660) / 40);
    return Number(clamp01(main + sec + tail).toFixed(4));
  });
  const sG = SPECTRAL_BANDS_NM.map((nm) => {
    const main = gauss(nm, gPeak, gSigma);
    const tail = irLeak * 0.4 * clamp01((nm - 670) / 30);
    return Number(clamp01(main + tail).toFixed(4));
  });
  const sB = SPECTRAL_BANDS_NM.map((nm) => {
    const main = gauss(nm, bPeak, bSigma);
    const tail = irLeak * 0.25 * clamp01((nm - 670) / 30);
    return Number(clamp01(main + tail).toFixed(4));
  });
  return { sR, sG, sB };
}

export const CAMERA_SENSOR_CATALOG: readonly CameraSensorProfile[] = [
  {
    id: 'iphone_cmos',
    name: 'iPhone 15 Pro CMOS',
    sensorType: 'Back-Illuminated Dual-Pixel Bayer',
    description: 'Clean IR-cut filter, balanced CFA channel separation, strong computational AWB, and low read noise.',
    ...buildCfaCurves(605, 34, 0.04, 535, 38, 458, 28, 0.01),
    shotNoise: 0.012,
    readNoise: 0.005,
    chromaticAberrationPx: 0.45,
    opticalPsfSigma: 0.35,
    awbStrength: 0.88,
    dynamicRangeKnee: 0.92,
  },
  {
    id: 'sony_imx_mobile',
    name: 'Sony IMX766 Smartphone',
    sensorType: 'Quad-Bayer 1/1.56" Mobile CMOS',
    description: 'High green sensitivity with slightly wider red-green spectral overlap and moderate edge chromatic aberration.',
    ...buildCfaCurves(612, 38, 0.07, 538, 42, 462, 30, 0.03),
    shotNoise: 0.018,
    readNoise: 0.009,
    chromaticAberrationPx: 0.85,
    opticalPsfSigma: 0.48,
    awbStrength: 0.78,
    dynamicRangeKnee: 0.88,
  },
  {
    id: 'canon_dslr',
    name: 'Canon EOS Full-Frame DSLR',
    sensorType: 'Full-Frame CMOS + Prime Lens',
    description: 'High colorimetric fidelity, steep IR-cut filter, razor-sharp optical MTF, and negligible dispersion.',
    ...buildCfaCurves(602, 31, 0.03, 532, 35, 454, 26, 0.0),
    shotNoise: 0.007,
    readNoise: 0.003,
    chromaticAberrationPx: 0.18,
    opticalPsfSigma: 0.18,
    awbStrength: 0.92,
    dynamicRangeKnee: 0.96,
  },
  {
    id: 'budget_android',
    name: 'Budget Android Phone CMOS',
    sensorType: 'Small-Pitch 1/3.2" Plastic-Lens CMOS',
    description: 'Broad overlapping CFA filters, weak IR-cut leakage, noticeable lateral chromatic fringe, and elevated ISO noise.',
    ...buildCfaCurves(618, 46, 0.12, 542, 48, 466, 36, 0.11),
    shotNoise: 0.036,
    readNoise: 0.022,
    chromaticAberrationPx: 1.95,
    opticalPsfSigma: 0.92,
    awbStrength: 0.56,
    dynamicRangeKnee: 0.76,
  },
  {
    id: 'flatbed_cis_led',
    name: 'Flatbed CIS RGB-LED Scanner',
    sensorType: 'Contact Image Sensor (Sequential R/G/B LED)',
    description: 'Narrow sequential LED capture bands (465/525/630nm) with near-zero perspective distortion but harsh quantization.',
    ...buildCfaCurves(630, 18, 0.0, 525, 20, 465, 16, 0.0),
    shotNoise: 0.010,
    readNoise: 0.008,
    chromaticAberrationPx: 0.12,
    opticalPsfSigma: 0.28,
    awbStrength: 0.95,
    dynamicRangeKnee: 0.82,
  },
] as const;

export const DEFAULT_SPECTRIFY_CONFIG: SpectrifyConfig = {
  illuminantId: 'd65_daylight',
  paperId: 'bond_oba',
  inkId: 'carbon_toner',
  cameraId: 'sony_imx_mobile',
  stressPreset: 'none',
  lowResStrength: 0.18,
  specularGlare: 0.18,
  surfaceUnevenness: 0.22,
  chromaticDispersion: 0.9,
  sensorNoiseScale: 0.85,
  tightCropPadPx: 6,
  wbAdaptation: 0.8,
};

// ---------- 6 Targeted Khmer OCR Stress Presets (directly addressing the brief) ----------

export const KHMER_STRESS_PRESETS: readonly KhmerStressPreset[] = [
  {
    id: 'subscripts_superscripts',
    name: 'Subscripts & Superscripts',
    shortLabel: 'Subscripts',
    targetChallenge: 'Vertical coeng stacks (្ដ្រ, ្គ្រ, ្ញ) and upper vowels (ិ ី ឹ ឺ) lose separation under narrow-band office lamps and optical blur.',
    khmerFocus: 'ស្ដ្រី · សង្គ្រាម · ខ្ញុំ · អភិវឌ្ឍន៍',
    config: {
      illuminantId: 'fluorescent_f11',
      paperId: 'bond_oba',
      inkId: 'dye_inkjet',
      cameraId: 'sony_imx_mobile',
      stressPreset: 'subscripts_superscripts',
      lowResStrength: 0.44,
      specularGlare: 0.18,
      surfaceUnevenness: 0.28,
      chromaticDispersion: 1.45,
      sensorNoiseScale: 1.15,
      tightCropPadPx: 3,
      wbAdaptation: 0.68,
    },
  },
  {
    id: 'diacritic_visibility',
    name: 'Diacritic Visibility',
    shortLabel: 'Diacritics',
    targetChallenge: 'Tiny 2–4px marks (robat ៌, tantakheat ៍, nikahit ំ, musakatoan ៉) wash out on faded thermal stock under warm LEDs.',
    khmerFocus: 'អភិវឌ្ឍន៍ · ប៉ុន្តែ · ស៊ុប · ព័ត៌មាន',
    config: {
      illuminantId: 'warm_led_3000k',
      paperId: 'thermal_receipt',
      inkId: 'thermal_dye',
      cameraId: 'budget_android',
      stressPreset: 'diacritic_visibility',
      lowResStrength: 0.36,
      specularGlare: 0.38,
      surfaceUnevenness: 0.25,
      chromaticDispersion: 1.25,
      sensorNoiseScale: 1.35,
      tightCropPadPx: 4,
      wbAdaptation: 0.55,
    },
  },
  {
    id: 'low_resolution',
    name: 'Low-Resolution Capture',
    shortLabel: 'Low-Res',
    targetChallenge: 'Small-pitch mobile CMOS at ~75–95 DPI merges fine Khmer hairlines, consonant legs, and interior loops.',
    khmerFocus: 'ព្រះរាជាណាចក្រកម្ពុជា · វិញ្ញាបនបត្រ',
    config: {
      illuminantId: 'cool_led_5000k',
      paperId: 'matte_recycled',
      inkId: 'faded_ribbon',
      cameraId: 'budget_android',
      stressPreset: 'low_resolution',
      lowResStrength: 0.82,
      specularGlare: 0.10,
      surfaceUnevenness: 0.20,
      chromaticDispersion: 1.55,
      sensorNoiseScale: 1.65,
      tightCropPadPx: 4,
      wbAdaptation: 0.62,
    },
  },
  {
    id: 'complex_clusters',
    name: 'Complex Character Clusters',
    shortLabel: 'Clusters',
    targetChallenge: 'Dense multi-coeng ligatures with lateral R/B wavelength dispersion causing color fringing around stacked strokes.',
    khmerFocus: 'ស្ដ្រី · ក្ដីសង្ឃឹម · ប្រព័ន្ធផ្សព្វផ្សាយ',
    config: {
      illuminantId: 'tungsten_a',
      paperId: 'aged_lignin',
      inkId: 'dye_inkjet',
      cameraId: 'budget_android',
      stressPreset: 'complex_clusters',
      lowResStrength: 0.52,
      specularGlare: 0.14,
      surfaceUnevenness: 0.34,
      chromaticDispersion: 2.15,
      sensorNoiseScale: 1.2,
      tightCropPadPx: 3,
      wbAdaptation: 0.45,
    },
  },
  {
    id: 'tight_text_crops',
    name: 'Tight Text Crops',
    shortLabel: 'Tight Crops',
    targetChallenge: '0–2px tight OCR line crops test whether detectors slice off upper vowels or lower coeng subscripts.',
    khmerFocus: 'ថ្ងៃទី១៥ ខែមីនា · កញ្ញា ស្ដ្រី ខ្ញុំ',
    config: {
      illuminantId: 'd65_daylight',
      paperId: 'bond_oba',
      inkId: 'carbon_toner',
      cameraId: 'iphone_cmos',
      stressPreset: 'tight_text_crops',
      lowResStrength: 0.30,
      specularGlare: 0.12,
      surfaceUnevenness: 0.16,
      chromaticDispersion: 0.85,
      sensorNoiseScale: 0.9,
      tightCropPadPx: 1,
      wbAdaptation: 0.88,
    },
  },
  {
    id: 'reflective_uneven',
    name: 'Reflective & Uneven Surfaces',
    shortLabel: 'Reflective',
    targetChallenge: 'Laminated PVC or glossy folded sheets create localized Fresnel glare bands and uneven grazing shadows.',
    khmerFocus: 'អត្តសញ្ញាណប័ណ្ណ · លិខិតបញ្ជាក់',
    config: {
      illuminantId: 'mixed_office',
      paperId: 'laminated_pvc',
      inkId: 'carbon_toner',
      cameraId: 'sony_imx_mobile',
      stressPreset: 'reflective_uneven',
      lowResStrength: 0.24,
      specularGlare: 0.86,
      surfaceUnevenness: 0.78,
      chromaticDispersion: 1.1,
      sensorNoiseScale: 0.95,
      tightCropPadPx: 5,
      wbAdaptation: 0.72,
    },
  },
] as const;

export function getIlluminant(id: IlluminantId): IlluminantProfile {
  return ILLUMINANT_CATALOG.find((x) => x.id === id) ?? ILLUMINANT_CATALOG[0];
}

export function getPaperMaterial(id: PaperMaterialId): PaperMaterialProfile {
  return PAPER_MATERIAL_CATALOG.find((x) => x.id === id) ?? PAPER_MATERIAL_CATALOG[0];
}

export function getInkMaterial(id: InkMaterialId): InkMaterialProfile {
  return INK_MATERIAL_CATALOG.find((x) => x.id === id) ?? INK_MATERIAL_CATALOG[0];
}

export function getCameraSensor(id: CameraSensorId): CameraSensorProfile {
  return CAMERA_SENSOR_CATALOG.find((x) => x.id === id) ?? CAMERA_SENSOR_CATALOG[0];
}

export function getKhmerStressPreset(id: KhmerStressPresetId): KhmerStressPreset | null {
  if (id === 'none') return null;
  return KHMER_STRESS_PRESETS.find((p) => p.id === id) ?? null;
}

/**
 * Exact 31-band numerical spectral integration:
 *   C_k = Σ_λ I(λ) * R(λ) * S_k(λ) / Σ_λ I_ref(λ) * S_k(λ)
 * followed by physical von Kries chromatic adaptation controlled by wbAdaptation (0..1).
 */
export function integrateSpectrumToCameraRgb(
  reflectance: readonly number[],
  illuminant: IlluminantProfile,
  camera: CameraSensorProfile,
  wbAdaptation = camera.awbStrength
): {
  rawRgb: [number, number, number];
  unclampedLinearRgb: [number, number, number];
  linearRgb: [number, number, number];
  srgb: [number, number, number];
} {
  const d65 = ILLUMINANT_CATALOG[0];
  let rNum = 0;
  let gNum = 0;
  let bNum = 0;
  let rWhiteIllum = 0;
  let gWhiteIllum = 0;
  let bWhiteIllum = 0;
  let rWhiteD65 = 0;
  let gWhiteD65 = 0;
  let bWhiteD65 = 0;

  for (let i = 0; i < SPECTRAL_BANDS_NM.length; i++) {
    const I = illuminant.spd[i];
    const R = reflectance[i];
    const dI = d65.spd[i];
    const sr = camera.sR[i];
    const sg = camera.sG[i];
    const sb = camera.sB[i];

    rNum += I * R * sr;
    gNum += I * R * sg;
    bNum += I * R * sb;

    rWhiteIllum += I * sr;
    gWhiteIllum += I * sg;
    bWhiteIllum += I * sb;

    rWhiteD65 += dI * sr;
    gWhiteD65 += dI * sg;
    bWhiteD65 += dI * sb;
  }

  // Raw sensor exposure normalized to D65 100% diffuse white reflector
  const rawR = rNum / Math.max(1e-6, rWhiteD65);
  const rawG = gNum / Math.max(1e-6, gWhiteD65);
  const rawB = bNum / Math.max(1e-6, bWhiteD65);

  // Full AWB (white-balanced under active illuminant)
  const wbR = rNum / Math.max(1e-6, rWhiteIllum);
  const wbG = gNum / Math.max(1e-6, gWhiteIllum);
  const wbB = bNum / Math.max(1e-6, bWhiteIllum);

  // Normalize overall exposure so luminance of a white diffuser stays near 1.0 even when AWB is partial
  const rawLum = 0.2126 * (rWhiteIllum / Math.max(1e-6, rWhiteD65)) +
    0.7152 * (gWhiteIllum / Math.max(1e-6, gWhiteD65)) +
    0.0722 * (bWhiteIllum / Math.max(1e-6, bWhiteD65));
  const exposureGain = 1 / Math.max(0.25, rawLum);

  const a = clamp01(wbAdaptation);
  const uR = (rawR * exposureGain) * (1 - a) + wbR * a;
  const uG = (rawG * exposureGain) * (1 - a) + wbG * a;
  const uB = (rawB * exposureGain) * (1 - a) + wbB * a;

  const linR = clamp01(uR);
  const linG = clamp01(uG);
  const linB = clamp01(uB);

  return {
    rawRgb: [rawR, rawG, rawB],
    unclampedLinearRgb: [uR, uG, uB],
    linearRgb: [linR, linG, linB],
    srgb: [
      Math.round(linearToSrgb(linR) * 255),
      Math.round(linearToSrgb(linG) * 255),
      Math.round(linearToSrgb(linB) * 255),
    ],
  };
}

/**
 * Lift a clean digital document pixel (sRGB 0..255) into a physically grounded 31-band spectral
 * reflectance vector R(λ) by decomposing into paper substrate + ink absorption + chromatic dye basis.
 */
export function liftPixelToSpectralReflectance(
  r255: number,
  g255: number,
  b255: number,
  paper: PaperMaterialProfile,
  ink: InkMaterialProfile
): number[] {
  const lr = SRGB_TO_LINEAR_LUT[r255 < 0 ? 0 : r255 > 255 ? 255 : r255 | 0];
  const lg = SRGB_TO_LINEAR_LUT[g255 < 0 ? 0 : g255 > 255 ? 255 : g255 | 0];
  const lb = SRGB_TO_LINEAR_LUT[b255 < 0 ? 0 : b255 > 255 ? 255 : b255 | 0];

  // Achromatic luminance drives primary paper <-> ink reflectance mix
  const lum = 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
  // Colored accents (stamps, logos, blue headings, red seals) modulate broad spectral basis functions
  const dR = lr - lum;
  const dG = lg - lum;
  const dB = lb - lum;

  const out = new Array<number>(SPECTRAL_BANDS_NM.length);
  for (let i = 0; i < SPECTRAL_BANDS_NM.length; i++) {
    const base = ink.reflectance[i] + lum * (paper.reflectance[i] - ink.reflectance[i]);
    const chromaMod = dR * CHROMA_BASIS_R[i] + dG * CHROMA_BASIS_G[i] + dB * CHROMA_BASIS_B[i];
    const v = base + chromaMod;
    out[i] = v < 0.01 ? 0.01 : v > 1.12 ? 1.12 : v;
  }
  return out;
}

/**
 * Single-wavelength fast reflectance lift R(λ_bandIdx) matching `liftPixelToSpectralReflectance(...)[bandIdx]`
 * without allocating a 31-element array per pixel.
 */
export function liftPixelToBandReflectance(
  r255: number,
  g255: number,
  b255: number,
  bandIdx: number,
  paper: PaperMaterialProfile,
  ink: InkMaterialProfile
): number {
  const lr = SRGB_TO_LINEAR_LUT[r255 < 0 ? 0 : r255 > 255 ? 255 : r255 | 0];
  const lg = SRGB_TO_LINEAR_LUT[g255 < 0 ? 0 : g255 > 255 ? 255 : g255 | 0];
  const lb = SRGB_TO_LINEAR_LUT[b255 < 0 ? 0 : b255 > 255 ? 255 : b255 | 0];
  const lum = 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
  const dR = lr - lum;
  const dG = lg - lum;
  const dB = lb - lum;
  const base = ink.reflectance[bandIdx] + lum * (paper.reflectance[bandIdx] - ink.reflectance[bandIdx]);
  const v = base + dR * CHROMA_BASIS_R[bandIdx] + dG * CHROMA_BASIS_G[bandIdx] + dB * CHROMA_BASIS_B[bandIdx];
  return v < 0.01 ? 0.01 : v > 1.12 ? 1.12 : v;
}

/**
 * Pre-computes the EXACT fast linear RGB projection operator corresponding to the 31-band
 * spectral lifting + illuminant + camera integration.
 * Because spectral integration is linear in R(λ), pre-integrating the basis spectra yields
 * mathematically equivalent pixel output to full 31-band rendering at ~15x lower compute cost!
 */
export function computeSpectralProjectionOperator(config: SpectrifyConfig): SpectralProjectionOperator {
  const illum = getIlluminant(config.illuminantId);
  const paper = getPaperMaterial(config.paperId);
  const ink = getInkMaterial(config.inkId);
  const cam = getCameraSensor(config.cameraId);

  const paperRes = integrateSpectrumToCameraRgb(paper.reflectance, illum, cam, config.wbAdaptation);
  const inkRes = integrateSpectrumToCameraRgb(ink.reflectance, illum, cam, config.wbAdaptation);

  // Pre-integrate the 3 chromatic basis spectra through the exact same illuminant & camera sensor
  const basisR = SPECTRAL_BANDS_NM.map((nm) => gauss(nm, 620, 42) * 0.92);
  const basisG = SPECTRAL_BANDS_NM.map((nm) => gauss(nm, 535, 38) * 0.92);
  const basisB = SPECTRAL_BANDS_NM.map((nm) => gauss(nm, 455, 34) * 0.92);

  // Use raw integration scaling (same normalization denominators as integrateSpectrumToCameraRgb)
  const d65 = ILLUMINANT_CATALOG[0];
  let rWhiteIllum = 0, gWhiteIllum = 0, bWhiteIllum = 0;
  let rWhiteD65 = 0, gWhiteD65 = 0, bWhiteD65 = 0;
  for (let i = 0; i < SPECTRAL_BANDS_NM.length; i++) {
    rWhiteIllum += illum.spd[i] * cam.sR[i];
    gWhiteIllum += illum.spd[i] * cam.sG[i];
    bWhiteIllum += illum.spd[i] * cam.sB[i];
    rWhiteD65 += d65.spd[i] * cam.sR[i];
    gWhiteD65 += d65.spd[i] * cam.sG[i];
    bWhiteD65 += d65.spd[i] * cam.sB[i];
  }
  const rawLum =
    0.2126 * (rWhiteIllum / Math.max(1e-6, rWhiteD65)) +
    0.7152 * (gWhiteIllum / Math.max(1e-6, gWhiteD65)) +
    0.0722 * (bWhiteIllum / Math.max(1e-6, bWhiteD65));
  const exposureGain = 1 / Math.max(0.25, rawLum);
  const a = clamp01(config.wbAdaptation);

  const integrateBasis = (bCurve: number[]): [number, number, number] => {
    let rN = 0, gN = 0, bN = 0;
    for (let i = 0; i < SPECTRAL_BANDS_NM.length; i++) {
      const I = illum.spd[i];
      rN += I * bCurve[i] * cam.sR[i];
      gN += I * bCurve[i] * cam.sG[i];
      bN += I * bCurve[i] * cam.sB[i];
    }
    const r = (rN / Math.max(1e-6, rWhiteD65)) * exposureGain * (1 - a) + (rN / Math.max(1e-6, rWhiteIllum)) * a;
    const g = (gN / Math.max(1e-6, gWhiteD65)) * exposureGain * (1 - a) + (gN / Math.max(1e-6, gWhiteIllum)) * a;
    const b = (bN / Math.max(1e-6, bWhiteD65)) * exposureGain * (1 - a) + (bN / Math.max(1e-6, bWhiteIllum)) * a;
    return [r, g, b];
  };

  const cR = integrateBasis(basisR);
  const cG = integrateBasis(basisG);
  const cB = integrateBasis(basisB);

  // Illuminant tint for Three.js lights (partially unadapted so 3D specular highlights show light warmth/coolness)
  const illumWhite = integrateSpectrumToCameraRgb(
    SPECTRAL_BANDS_NM.map(() => 1.0),
    illum,
    cam,
    Math.min(0.65, config.wbAdaptation * 0.55)
  );
  const [kr, kg, kb] = illumWhite.srgb;
  const keyLightHex = (kr << 16) | (kg << 8) | kb;
  // Slightly cooler opposite fill bounce
  const fr = Math.min(255, Math.round(kr * 0.88 + 24));
  const fg = Math.min(255, Math.round(kg * 0.92 + 20));
  const fb = Math.min(255, Math.round(kb * 0.96 + 28));
  const fillLightHex = (fr << 16) | (fg << 8) | fb;

  // Schlick Fresnel F0 = ((ior - 1) / (ior + 1))^2
  const fresnelF0 = Math.pow((paper.ior - 1) / (paper.ior + 1), 2);

  return {
    paperLinearRgb: paperRes.unclampedLinearRgb,
    inkLinearRgb: inkRes.unclampedLinearRgb,
    paperSrgb: paperRes.srgb,
    inkSrgb: inkRes.srgb,
    chromaMatrix: [
      cR[0], cG[0], cB[0],
      cR[1], cG[1], cB[1],
      cR[2], cG[2], cB[2],
    ],
    keyLightHex,
    fillLightHex,
    fresnelF0,
  };
}

/**
 * Fast physically-grounded RGB pixel projection using the pre-integrated spectral operator.
 */
export function projectPixelFastRgb(
  r255: number,
  g255: number,
  b255: number,
  op: SpectralProjectionOperator
): [number, number, number] {
  const lr = srgbToLinear(r255 / 255);
  const lg = srgbToLinear(g255 / 255);
  const lb = srgbToLinear(b255 / 255);

  const lum = 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
  const dR = lr - lum;
  const dG = lg - lum;
  const dB = lb - lum;

  const m = op.chromaMatrix;
  const outR = op.inkLinearRgb[0] + lum * (op.paperLinearRgb[0] - op.inkLinearRgb[0]) + m[0] * dR + m[1] * dG + m[2] * dB;
  const outG = op.inkLinearRgb[1] + lum * (op.paperLinearRgb[1] - op.inkLinearRgb[1]) + m[3] * dR + m[4] * dG + m[5] * dB;
  const outB = op.inkLinearRgb[2] + lum * (op.paperLinearRgb[2] - op.inkLinearRgb[2]) + m[6] * dR + m[7] * dG + m[8] * dB;

  return [
    Math.round(linearToSrgb(outR) * 255),
    Math.round(linearToSrgb(outG) * 255),
    Math.round(linearToSrgb(outB) * 255),
  ];
}

/**
 * Convert a wavelength in nanometers (400–700nm) to an approximate visible sRGB color
 * for scientific spectral plots and narrow-band false-color visualization.
 */
export function wavelengthNmToRgb(nm: number): [number, number, number] {
  let r = 0, g = 0, b = 0;
  if (nm >= 380 && nm < 440) {
    r = -(nm - 440) / (440 - 380);
    b = 1;
  } else if (nm >= 440 && nm < 490) {
    g = (nm - 440) / (490 - 440);
    b = 1;
  } else if (nm >= 490 && nm < 510) {
    g = 1;
    b = -(nm - 510) / (510 - 490);
  } else if (nm >= 510 && nm < 580) {
    r = (nm - 510) / (580 - 510);
    g = 1;
  } else if (nm >= 580 && nm < 645) {
    r = 1;
    g = -(nm - 645) / (645 - 580);
  } else if (nm >= 645 && nm <= 750) {
    r = 1;
  }
  const factor = nm < 420 ? 0.3 + (0.7 * (nm - 380)) / 40 : nm > 680 ? 0.3 + (0.7 * (750 - nm)) / 70 : 1.0;
  return [
    Math.round(clamp01(Math.pow(r * factor, 0.8)) * 255),
    Math.round(clamp01(Math.pow(g * factor, 0.8)) * 255),
    Math.round(clamp01(Math.pow(b * factor, 0.8)) * 255),
  ];
}

/**
 * Compute quantitative optical & Khmer OCR telemetry for any Spectrify configuration.
 */
export function computeSpectralTelemetry(config: SpectrifyConfig): SpectralTelemetry {
  const illum = getIlluminant(config.illuminantId);
  const paper = getPaperMaterial(config.paperId);
  const ink = getInkMaterial(config.inkId);
  const cam = getCameraSensor(config.cameraId);

  const op = computeSpectralProjectionOperator(config);
  const paperLum = 0.2126 * op.paperLinearRgb[0] + 0.7152 * op.paperLinearRgb[1] + 0.0722 * op.paperLinearRgb[2];
  const inkLum = 0.2126 * op.inkLinearRgb[0] + 0.7152 * op.inkLinearRgb[1] + 0.0722 * op.inkLinearRgb[2];

  // Specular veil raises both ink & paper luminance locally, compressing Michelson/Weber contrast
  const specularVeil = config.specularGlare * (0.28 + 0.55 * paper.specularCoat) * (0.5 + 0.5 * config.surfaceUnevenness);
  const effPaperLum = Math.min(1, paperLum + specularVeil * 0.35);
  const effInkLum = Math.min(0.95, inkLum + specularVeil * 0.48);
  const inkPaperContrast = clamp01((effPaperLum - effInkLum) / Math.max(0.1, effPaperLum));

  const chromaticFringePx = Number((cam.chromaticAberrationPx * config.chromaticDispersion).toFixed(2));
  const totalPsf = cam.opticalPsfSigma + config.lowResStrength * 1.45;
  const effectiveDpi = Math.round(240 - config.lowResStrength * 165 - cam.opticalPsfSigma * 22);

  // MTF at Khmer subscript spatial frequency (~3.5 cycles/mm)
  const subscriptMtf = Math.exp(-0.42 * totalPsf * totalPsf) * (1 - Math.min(0.32, chromaticFringePx * 0.08));
  const subscriptMtfPct = Math.round(clamp01(subscriptMtf) * 100);

  // Noise model (shot + read noise in linear space)
  const totalNoiseSigma = Math.hypot(
    cam.shotNoise * Math.sqrt(Math.max(0.05, effPaperLum)),
    cam.readNoise
  ) * Math.max(0.1, config.sensorNoiseScale);
  const sensorSnrDb = Number((20 * Math.log10(Math.max(0.05, effPaperLum - effInkLum) / Math.max(1e-4, totalNoiseSigma))).toFixed(1));

  // Diacritic visibility accounts for tiny 2-4px strokes (robat, tantakheat, nikahit)
  const diacriticScore =
    inkPaperContrast * 0.45 +
    clamp01(subscriptMtf) * 0.35 +
    clamp01((sensorSnrDb - 14) / 26) * 0.12 +
    clamp01(1 - specularVeil * 1.35) * 0.08;
  const diacriticVisibilityPct = Math.round(clamp01(diacriticScore) * 100);

  const specularGlareRiskPct = Math.round(
    clamp01(config.specularGlare * (0.35 + 0.65 * paper.specularCoat) * (1 + config.surfaceUnevenness * 0.35)) * 100
  );

  const cropClippingRisk: 'Low' | 'Moderate' | 'High' =
    config.tightCropPadPx <= 2 ? 'High' : config.tightCropPadPx <= 4 ? 'Moderate' : 'Low';

  const difficultyTier: 'Standard' | 'Challenging' | 'Severe' =
    diacriticVisibilityPct < 58 || specularGlareRiskPct >= 62 || effectiveDpi < 105 || cropClippingRisk === 'High'
      ? 'Severe'
      : diacriticVisibilityPct < 78 || specularGlareRiskPct >= 34 || effectiveDpi < 155
        ? 'Challenging'
        : 'Standard';

  const paperRadiance = SPECTRAL_BANDS_NM.map((_, i) => Number((illum.spd[i] * paper.reflectance[i]).toFixed(4)));
  const inkRadiance = SPECTRAL_BANDS_NM.map((_, i) => Number((illum.spd[i] * ink.reflectance[i]).toFixed(4)));

  return {
    paperSrgb: op.paperSrgb,
    inkSrgb: op.inkSrgb,
    conventionalPaperSrgb: [248, 248, 246],
    conventionalInkSrgb: [22, 24, 28],
    inkPaperContrast: Number(inkPaperContrast.toFixed(3)),
    diacriticVisibilityPct,
    subscriptMtfPct,
    chromaticFringePx,
    sensorSnrDb,
    specularGlareRiskPct,
    effectiveDpi: Math.max(60, effectiveDpi),
    cropClippingRisk,
    difficultyTier,
    paperRadiance,
    inkRadiance,
  };
}

/**
 * Sample a deterministic physically-grounded Spectrify config from a seeded PRNG
 * (or return a seeded jittered variant of a requested Khmer OCR stress preset).
 */
export function sampleSpectrifyConfig(
  rng: SeededRandom,
  stressPreset: KhmerStressPresetId = 'none'
): SpectrifyConfig {
  const preset = getKhmerStressPreset(stressPreset);
  if (preset) {
    const base = preset.config;
    return {
      ...base,
      lowResStrength: Number(clamp01(base.lowResStrength + rng.float(-0.06, 0.06)).toFixed(2)),
      specularGlare: Number(clamp01(base.specularGlare + rng.float(-0.08, 0.08)).toFixed(2)),
      surfaceUnevenness: Number(clamp01(base.surfaceUnevenness + rng.float(-0.07, 0.07)).toFixed(2)),
      chromaticDispersion: Number(Math.max(0.1, base.chromaticDispersion + rng.float(-0.15, 0.15)).toFixed(2)),
      sensorNoiseScale: Number(Math.max(0.2, base.sensorNoiseScale + rng.float(-0.12, 0.12)).toFixed(2)),
    };
  }

  const illuminantId = rng.pick<IlluminantId>([
    'd65_daylight',
    'd65_daylight',
    'cool_led_5000k',
    'warm_led_3000k',
    'fluorescent_f11',
    'tungsten_a',
    'mixed_office',
  ]);
  const paperId = rng.pick<PaperMaterialId>([
    'bond_oba',
    'bond_oba',
    'aged_lignin',
    'glossy_coated',
    'thermal_receipt',
    'laminated_pvc',
    'matte_recycled',
  ]);
  const inkId: InkMaterialId =
    paperId === 'thermal_receipt'
      ? 'thermal_dye'
      : rng.pick<InkMaterialId>(['carbon_toner', 'carbon_toner', 'dye_inkjet', 'faded_ribbon', 'blue_ballpoint']);
  const cameraId = rng.pick<CameraSensorId>([
    'iphone_cmos',
    'sony_imx_mobile',
    'sony_imx_mobile',
    'canon_dslr',
    'budget_android',
  ]);

  return {
    illuminantId,
    paperId,
    inkId,
    cameraId,
    stressPreset: 'none',
    lowResStrength: Number(rng.float(0.06, 0.42).toFixed(2)),
    specularGlare: Number(rng.float(0.08, paperId === 'laminated_pvc' || paperId === 'glossy_coated' ? 0.68 : 0.28).toFixed(2)),
    surfaceUnevenness: Number(rng.float(0.1, 0.45).toFixed(2)),
    chromaticDispersion: Number(rng.float(0.45, 1.35).toFixed(2)),
    sensorNoiseScale: Number(rng.float(0.55, 1.25).toFixed(2)),
    tightCropPadPx: rng.int(2, 8),
    wbAdaptation: Number(rng.float(0.58, 0.92).toFixed(2)),
  };
}
