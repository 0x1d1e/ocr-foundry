import * as THREE from 'three';
import { SeededRandom } from './prng';
import {
  computeSpectralTelemetry,
  KhmerStressPresetId,
  sampleSpectrifyConfig,
  SpectrifyConfig,
} from './spectrify';
import {
  AppliedDegradation,
  BBox,
  CaptureMode,
  DegradationType,
  IgnoreRegion,
  Point2D,
} from './types';

export interface DegradationCatalogEntry {
  type: DegradationType;
  label: string;
  mode: 'scan' | 'photo' | 'both';
  description: string;
}

export const DEGRADATION_CATALOG: readonly DegradationCatalogEntry[] = [
  { type: 'skew', label: 'Scanner Skew', mode: 'scan', description: 'Subtle rotational platen misalignment (-3.5° to +3.5°).' },
  { type: 'uneven_lighting', label: 'Uneven Scanner Lamp', mode: 'scan', description: 'Non-uniform linear/radial illumination gradient across platen.' },
  { type: 'edge_shadow', label: 'Book-Spine & Edge Shadows', mode: 'scan', description: 'Darkened page perimeter and binding gutter vignette.' },
  { type: 'bleed_through', label: 'Reverse-Side Bleed-Through', mode: 'scan', description: 'Faint mirrored ink bleed visible through thin bond paper.' },
  { type: 'halftone_dither', label: 'Halftone / Bayer Dither', mode: 'scan', description: 'Ordered screening pattern simulating office copier prints.' },
  { type: 'binarization', label: 'Fax / Photocopy Binarization', mode: 'scan', description: 'High-contrast adaptive monochrome threshold degradation.' },
  { type: 'dust_scratches', label: 'Glass Dust & Roller Streaks', mode: 'scan', description: 'Platen specks, vertical ADF roller lines, and micro-scratches.' },
  { type: 'jpeg_artifacts', label: 'JPEG Block Compression', mode: 'both', description: 'Lossy DCT quantization and chroma subsampling artifacts.' },
  { type: 'low_dpi', label: 'Low-DPI Resampling (72-200)', mode: 'scan', description: 'Downsampled optical resolution upscaled back to page grid.' },
  { type: 'page_curl_fold', label: '3D Page Curl, Folds & Creases', mode: 'photo', description: 'Three.js vertex-deformed paper mesh with corner curl, tri-fold creases, and organic wrinkles.' },
  { type: 'perspective_tilt', label: '3D Camera Perspective & Tilt', mode: 'photo', description: 'Off-axis mobile camera pitch, yaw, roll, and partial edge cropping.' },
  { type: 'desk_background', label: 'Desk Surface & Clutter Props', mode: 'photo', description: 'Wood, slate, or linen tabletop with 3D pen, coaster, and clips.' },
  { type: 'finger_occlusion', label: 'Finger / Hand Corner Occlusion', mode: 'photo', description: '3D thumb holding page margin, generating visibility & ignore masks.' },
  { type: 'photographer_shadow', label: 'Photographer & Overhead Shadows', mode: 'photo', description: 'Directional shadow cast across the sheet from phone and overhead fixtures.' },
  { type: 'glare_specular', label: 'Glossy Paper Specular Glare', mode: 'photo', description: 'Broad specular reflection bloom from overhead lamp on coated stock.' },
  { type: 'optical_blur_noise', label: 'Defocus, Motion Blur & ISO Noise', mode: 'photo', description: 'Camera lens defocus, slight hand-shake blur, and chromatic sensor grain.' },
  { type: 'white_balance_shift', label: 'White-Balance Shift', mode: 'photo', description: 'Warm tungsten or cool fluorescent camera color cast.' },
  { type: 'physical_aging', label: 'Stains, Aged Paper & Torn Corner', mode: 'both', description: 'Paper yellowing, coffee ring stain, faded ink, or dog-eared/torn corner.' },
  { type: 'spectral_material_camera', label: 'Spectrify Material & Camera CFA', mode: 'photo', description: '31-band (400–700nm) illuminant SPD × paper/ink reflectance projected through measured camera RGB sensor curves.' },
  { type: 'chromatic_aberration', label: 'Lateral Chromatic Aberration', mode: 'photo', description: 'Wavelength-dependent radial R/B lens magnification fringing around fine Khmer diacritics and strokes.' },
  { type: 'khmer_stress_optics', label: 'Khmer OCR Stress Optics', mode: 'photo', description: 'Targeted stress conditions for Khmer subscripts, diacritics, low-res text, tight crops, and laminated glare.' },
] as const;

export interface ScanTransformParams {
  mode: 'scan';
  outWidth: number;
  outHeight: number;
  skewDeg: number;
  scale: number;
  offsetX: number;
  offsetY: number;
  warpAmpX: number;
  warpAmpY: number;
  warpFreq: number;
  warpPhase: number;
  dpiEffective: number;
  bleedThrough: number;
  edgeShadow: number;
  unevenLightAngle: number;
  unevenLightStrength: number;
  halftoneStrength: number;
  binarize: boolean;
  binarizeThreshold: number;
  dustCount: number;
  scratchCount: number;
  jpegQuality: number;
  agedYellowing: number;
  fadedInk: number;
  stainEnabled: boolean;
  stainU: number;
  stainV: number;
  stainRadius: number;
}

export interface Photo3DParams {
  mode: 'photo';
  outWidth: number;
  outHeight: number;
  paperWidthWorld: number;
  paperHeightWorld: number;
  curlStrength: number;
  curlCorner: number; // 0..3
  foldCount: number; // 0, 1, or 2
  foldAngle: number; // radians
  foldPosV: number; // 0.3..0.7
  creaseSharpness: number;
  wrinkleAmp: number;
  wrinkleFreq: number;
  wrinklePhase: number;
  cameraFov: number;
  cameraDist: number;
  cameraPitchDeg: number; // tilt from top-down
  cameraYawDeg: number;
  cameraRollDeg: number;
  cameraShiftX: number;
  cameraShiftY: number;
  deskTheme: 'oak_wood' | 'dark_slate' | 'warm_linen' | 'office_mat';
  hasFingerOcclusion: boolean;
  fingerSide: 'left' | 'right';
  fingerV: number; // 0.35..0.78
  shadowAngleDeg: number;
  shadowStrength: number;
  glareStrength: number;
  glareU: number;
  glareV: number;
  blurRadiusPx: number;
  motionBlurAngle: number;
  sensorNoise: number;
  wbTempShift: number; // -1 cool to +1 warm
  jpegQuality: number;
  agedYellowing: number;
  tornCorner: boolean;
  stainEnabled: boolean;
  stainU: number;
  stainV: number;
  stainRadius: number;
  clutterSeed: number;
  /** Optional physically-grounded Spectrify 31-band illuminant/material/camera configuration */
  spectrify?: SpectrifyConfig;
}

export interface CleanCaptureParams {
  mode: 'clean';
  outWidth: number;
  outHeight: number;
}

export type CaptureParams = CleanCaptureParams | ScanTransformParams | Photo3DParams;

/**
 * Deterministic 3D paper surface point for normalized UV coordinates.
 * u in [0, 1] left -> right; v in [0, 1] top -> bottom (matching image pixel Y down).
 * Three.js PlaneGeometry uses vThree = 1 - v (bottom=0, top=1), local Y = (0.5 - v) * H.
 */
export function paperSurfacePoint(
  u: number,
  v: number,
  params: Pick<
    Photo3DParams,
    | 'paperWidthWorld'
    | 'paperHeightWorld'
    | 'curlStrength'
    | 'curlCorner'
    | 'foldCount'
    | 'foldAngle'
    | 'foldPosV'
    | 'creaseSharpness'
    | 'wrinkleAmp'
    | 'wrinkleFreq'
    | 'wrinklePhase'
  >
): THREE.Vector3 {
  const x0 = (u - 0.5) * params.paperWidthWorld;
  const y0 = (0.5 - v) * params.paperHeightWorld;
  let z = 0;

  // 1. Corner & edge page curl
  if (params.curlStrength > 0.001) {
    const cu = params.curlCorner === 1 || params.curlCorner === 3 ? 1 - u : u;
    const cv = params.curlCorner >= 2 ? 1 - v : v;
    const cornerDist = Math.max(0, 1 - Math.hypot(cu, cv) * 1.15);
    z += params.curlStrength * 0.24 * cornerDist * cornerDist;
    // Gentle cylindrical edge lift along left/right margins
    const edgeLift = Math.pow(Math.abs(u - 0.5) * 2, 2.6);
    z += params.curlStrength * 0.055 * edgeLift;
  }

  // 2. Fold / tri-fold creases (tent-like elevation along horizontal fold lines)
  if (params.foldCount >= 1 && Math.abs(params.foldAngle) > 0.001) {
    const d1 = Math.abs(v - params.foldPosV);
    const foldLift = Math.max(0, 0.26 - d1) * Math.sin(Math.abs(params.foldAngle)) * 0.55;
    const creaseRidge = Math.exp(-d1 * d1 * (35 + params.creaseSharpness * 90)) * 0.032 * params.creaseSharpness;
    z += foldLift + creaseRidge;
  }
  if (params.foldCount >= 2 && Math.abs(params.foldAngle) > 0.001) {
    const v2 = Math.min(0.82, params.foldPosV + 0.3);
    const d2 = Math.abs(v - v2);
    const crease2 = Math.exp(-d2 * d2 * (45 + params.creaseSharpness * 80)) * 0.025 * params.creaseSharpness;
    z += crease2;
  }

  // 3. Organic micro-wrinkles & waves
  if (params.wrinkleAmp > 0.0005) {
    const w1 = Math.sin(u * Math.PI * params.wrinkleFreq + params.wrinklePhase) * Math.cos(v * Math.PI * (params.wrinkleFreq * 0.8));
    const w2 = Math.sin((u + v) * Math.PI * (params.wrinkleFreq * 1.35) - params.wrinklePhase * 0.7) * 0.45;
    z += params.wrinkleAmp * 0.045 * (w1 + w2);
  }

  // Slight natural contact lift so paper sits flush above desk at y=0 (in XY plane, Z up -> rotated onto desk)
  return new THREE.Vector3(x0, y0, Math.max(0, z));
}

/**
 * Construct the exact deterministic Three.js PerspectiveCamera and paper world Matrix4
 * used by BOTH the Three.js WebGL renderer and the UV-space polygon projector.
 */
export function buildPhoto3DCameraAndMatrix(params: Photo3DParams): {
  camera: THREE.PerspectiveCamera;
  paperWorldMatrix: THREE.Matrix4;
} {
  const aspect = params.outWidth / params.outHeight;
  const camera = new THREE.PerspectiveCamera(params.cameraFov, aspect, 0.1, 100);

  const pitchRad = THREE.MathUtils.degToRad(params.cameraPitchDeg);
  const yawRad = THREE.MathUtils.degToRad(params.cameraYawDeg);
  const rollRad = THREE.MathUtils.degToRad(params.cameraRollDeg);

  // Paper lies on the XZ desk plane (local XY rotated -90° around X so local +Z points +Y up)
  const paperWorldMatrix = new THREE.Matrix4().makeRotationX(-Math.PI / 2);
  paperWorldMatrix.setPosition(0, 0.004, 0);

  // Camera orbits above the paper looking slightly offset
  const dist = params.cameraDist;
  const camX = Math.sin(yawRad) * Math.sin(pitchRad) * dist + params.cameraShiftX;
  const camY = Math.cos(pitchRad) * dist;
  const camZ = Math.cos(yawRad) * Math.sin(pitchRad) * dist + params.cameraShiftY;

  camera.position.set(camX, camY, camZ);
  camera.up.set(Math.sin(rollRad), 0, -Math.cos(rollRad)).normalize();
  camera.lookAt(params.cameraShiftX * 0.45, 0.01, params.cameraShiftY * 0.45);
  camera.updateMatrixWorld(true);
  camera.updateProjectionMatrix();

  return { camera, paperWorldMatrix };
}

/**
 * Project a single UV coordinate (u in [0,1], v in [0,1] top-down) to output image pixel [x, y]
 * for any CaptureParams (clean, scan, or 3D photo).
 */
export function projectUvPoint(
  u: number,
  v: number,
  params: CaptureParams,
  cached3D?: { camera: THREE.PerspectiveCamera; paperWorldMatrix: THREE.Matrix4 }
): Point2D {
  if (params.mode === 'clean') {
    return [u * params.outWidth, v * params.outHeight];
  }

  if (params.mode === 'scan') {
    const cx = params.outWidth * 0.5;
    const cy = params.outHeight * 0.5;
    const px0 = (u - 0.5) * params.outWidth * params.scale;
    const py0 = (v - 0.5) * params.outHeight * params.scale;

    // Gentle scanner belt/binding mesh warp
    const wx = px0 + Math.sin(v * Math.PI * params.warpFreq + params.warpPhase) * params.warpAmpX;
    const wy = py0 + Math.sin(u * Math.PI * params.warpFreq + params.warpPhase * 0.7) * params.warpAmpY;

    const rad = (params.skewDeg * Math.PI) / 180;
    const cos = Math.cos(rad);
    const sin = Math.sin(rad);
    const rx = wx * cos - wy * sin + cx + params.offsetX;
    const ry = wx * sin + wy * cos + cy + params.offsetY;
    return [Number(rx.toFixed(2)), Number(ry.toFixed(2))];
  }

  const { camera, paperWorldMatrix } = cached3D ?? buildPhoto3DCameraAndMatrix(params);
  const localPt = paperSurfacePoint(u, v, params);
  const worldPt = localPt.applyMatrix4(paperWorldMatrix);
  const ndc = worldPt.project(camera);
  const px = (ndc.x * 0.5 + 0.5) * params.outWidth;
  const py = (-ndc.y * 0.5 + 0.5) * params.outHeight;
  return [Number(px.toFixed(2)), Number(py.toFixed(2))];
}

/**
 * Project a Stage A UV-space polygon (typically 4 corners) through the exact capture transform.
 * Subdivides each edge when 3D curl/folds or 2D warp are active so curved boxes remain tight (< 1px error).
 */
export function projectUvPolygon(
  uvPolygon: ReadonlyArray<Point2D>,
  params: CaptureParams,
  subdivisions = 4,
  cached3D?: { camera: THREE.PerspectiveCamera; paperWorldMatrix: THREE.Matrix4 }
): { polygon: Point2D[]; bbox: BBox } {
  const subs = params.mode === 'clean' ? 1 : Math.max(1, subdivisions);
  const out: Point2D[] = [];

  for (let i = 0; i < uvPolygon.length; i++) {
    const a = uvPolygon[i];
    const b = uvPolygon[(i + 1) % uvPolygon.length];
    for (let s = 0; s < subs; s++) {
      const t = s / subs;
      const u = a[0] + (b[0] - a[0]) * t;
      const v = a[1] + (b[1] - a[1]) * t;
      out.push(projectUvPoint(u, v, params, cached3D));
    }
  }

  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  for (const [x, y] of out) {
    if (x < minX) minX = x;
    if (y < minY) minY = y;
    if (x > maxX) maxX = x;
    if (y > maxY) maxY = y;
  }

  const bbox: BBox = [
    Number(minX.toFixed(2)),
    Number(minY.toFixed(2)),
    Number(Math.max(0, maxX - minX).toFixed(2)),
    Number(Math.max(0, maxY - minY).toFixed(2)),
  ];

  return { polygon: out, bbox };
}

/** Compute pixel polygon & bbox of a UV rectangle [u0, v0, u1, v1] */
export function uvRectToPolygon(u0: number, v0: number, u1: number, v1: number): Point2D[] {
  return [
    [u0, v0],
    [u1, v0],
    [u1, v1],
    [u0, v1],
  ];
}

/** Compute ignore regions (e.g. finger occlusion or torn corner) in projected pixel space */
export function computeIgnoreRegions(
  params: CaptureParams,
  cached3D?: { camera: THREE.PerspectiveCamera; paperWorldMatrix: THREE.Matrix4 }
): IgnoreRegion[] {
  const regions: IgnoreRegion[] = [];
  if (params.mode === 'photo') {
    if (params.hasFingerOcclusion) {
      const u0 = params.fingerSide === 'left' ? 0.0 : 0.84;
      const u1 = params.fingerSide === 'left' ? 0.16 : 1.0;
      const v0 = Math.max(0.05, params.fingerV - 0.065);
      const v1 = Math.min(0.95, params.fingerV + 0.065);
      const proj = projectUvPolygon(uvRectToPolygon(u0, v0, u1, v1), params, 3, cached3D);
      regions.push({
        id: 'ignore_finger_1',
        reason: 'occluded_finger',
        bbox: proj.bbox,
        polygon: proj.polygon,
      });
    }
    if (params.tornCorner) {
      const proj = projectUvPolygon(uvRectToPolygon(0.86, 0.0, 1.0, 0.11), params, 2, cached3D);
      regions.push({
        id: 'ignore_torn_corner',
        reason: 'torn_corner',
        bbox: proj.bbox,
        polygon: proj.polygon,
      });
    }
  }
  return regions;
}

/** Check intersection ratio of bbox A against bbox B */
export function bboxOverlapRatio(a: BBox, b: BBox): number {
  const x0 = Math.max(a[0], b[0]);
  const y0 = Math.max(a[1], b[1]);
  const x1 = Math.min(a[0] + a[2], b[0] + b[2]);
  const y1 = Math.min(a[1] + a[3], b[1] + b[3]);
  const inter = Math.max(0, x1 - x0) * Math.max(0, y1 - y0);
  const areaA = Math.max(1e-6, a[2] * a[3]);
  return inter / areaA;
}

/** Sample deterministic Stage B capture parameters and explicit degradation records */
export function sampleCaptureConfig(
  rng: SeededRandom,
  captureMode: CaptureMode,
  cleanWidth: number,
  cleanHeight: number,
  options?: {
    spectrifyEnabled?: boolean;
    spectrifyConfig?: SpectrifyConfig;
    khmerStressPreset?: KhmerStressPresetId;
  }
): {
  params: CaptureParams;
  degradations: AppliedDegradation[];
  blurLevel: number;
  skewAngleDeg: number;
  dpiEffective: number;
} {
  if (captureMode === 'clean') {
    return {
      params: { mode: 'clean', outWidth: cleanWidth, outHeight: cleanHeight },
      degradations: [],
      blurLevel: 0,
      skewAngleDeg: 0,
      dpiEffective: 150,
    };
  }

  if (captureMode === 'scan') {
    const skewDeg = Number(rng.float(-2.5, 2.5).toFixed(2));
    const scale = Number(rng.float(0.96, 0.988).toFixed(3));
    const dpiEffective = rng.pick([110, 130, 150, 200, 300]);
    const binarize = rng.bool(0.24);
    const halftoneStrength = !binarize && rng.bool(0.4) ? Number(rng.float(0.08, 0.18).toFixed(2)) : 0;
    const bleedThrough = rng.bool(0.5) ? Number(rng.float(0.03, 0.08).toFixed(2)) : 0;
    const edgeShadow = Number(rng.float(0.10, 0.24).toFixed(2));
    const unevenLightStrength = Number(rng.float(0.06, 0.16).toFixed(2));
    const dustCount = rng.int(10, 42);
    const scratchCount = rng.int(1, 4);
    const jpegQuality = rng.int(74, 92);
    const agedYellowing = rng.bool(0.45) ? Number(rng.float(0.05, 0.18).toFixed(2)) : 0;
    const fadedInk = !binarize && rng.bool(0.32) ? Number(rng.float(0.05, 0.14).toFixed(2)) : 0;
    const stainEnabled = rng.bool(0.28);

    const params: ScanTransformParams = {
      mode: 'scan',
      outWidth: cleanWidth,
      outHeight: cleanHeight,
      skewDeg,
      scale,
      offsetX: Number(rng.float(-8, 8).toFixed(1)),
      offsetY: Number(rng.float(-8, 8).toFixed(1)),
      warpAmpX: Number(rng.float(1.2, 4.5).toFixed(2)),
      warpAmpY: Number(rng.float(1.0, 3.8).toFixed(2)),
      warpFreq: Number(rng.float(1.0, 2.2).toFixed(2)),
      warpPhase: Number(rng.float(0, Math.PI * 2).toFixed(2)),
      dpiEffective,
      bleedThrough,
      edgeShadow,
      unevenLightAngle: Number(rng.float(0, Math.PI * 2).toFixed(2)),
      unevenLightStrength,
      halftoneStrength,
      binarize,
      binarizeThreshold: rng.int(184, 204),
      dustCount,
      scratchCount,
      jpegQuality,
      agedYellowing,
      fadedInk,
      stainEnabled,
      stainU: Number(rng.float(0.15, 0.85).toFixed(2)),
      stainV: Number(rng.float(0.15, 0.85).toFixed(2)),
      stainRadius: Number(rng.float(0.06, 0.13).toFixed(2)),
    };

    const degradations: AppliedDegradation[] = [
      { type: 'skew', mode: 'scan', params: { skew_deg: skewDeg, scale } },
      { type: 'uneven_lighting', mode: 'scan', params: { strength: unevenLightStrength } },
      { type: 'edge_shadow', mode: 'scan', params: { strength: edgeShadow } },
      { type: 'dust_scratches', mode: 'scan', params: { dust_specks: dustCount, streaks: scratchCount } },
      { type: 'jpeg_artifacts', mode: 'both', params: { quality: jpegQuality } },
    ];
    if (dpiEffective < 200) {
      degradations.push({ type: 'low_dpi', mode: 'scan', params: { dpi: dpiEffective } });
    }
    if (bleedThrough > 0) {
      degradations.push({ type: 'bleed_through', mode: 'scan', params: { opacity: bleedThrough } });
    }
    if (halftoneStrength > 0) {
      degradations.push({ type: 'halftone_dither', mode: 'scan', params: { strength: halftoneStrength } });
    }
    if (binarize) {
      degradations.push({ type: 'binarization', mode: 'scan', params: { threshold: params.binarizeThreshold } });
    }
    if (agedYellowing > 0 || fadedInk > 0 || stainEnabled) {
      degradations.push({
        type: 'physical_aging',
        mode: 'both',
        params: { yellowing: agedYellowing, faded_ink: fadedInk, stain: stainEnabled },
      });
    }

    return {
      params,
      degradations,
      blurLevel: Number(((300 - dpiEffective) / 480).toFixed(3)),
      skewAngleDeg: skewDeg,
      dpiEffective,
    };
  }

  // Phone-photo mode (Three.js 3D mesh + optical camera + desk)
  const aspect = cleanWidth / cleanHeight;
  const paperHeightWorld = 2.0;
  const paperWidthWorld = Number((paperHeightWorld * aspect).toFixed(4));
  const cameraPitchDeg = Number(rng.float(4, 15.5).toFixed(1));
  const cameraYawDeg = Number(rng.float(-24, 24).toFixed(1));
  const cameraRollDeg = Number(rng.float(-4.5, 4.5).toFixed(1));
  const curlStrength = Number(rng.float(0.14, 0.56).toFixed(2));
  const foldCount = rng.pick([0, 1, 1, 2]);
  const foldAngle = foldCount > 0 ? Number(rng.float(0.1, 0.34).toFixed(2)) : 0;
  const wrinkleAmp = Number(rng.float(0.06, 0.28).toFixed(2));
  const hasFingerOcclusion = rng.bool(0.32);
  const shadowStrength = Number(rng.float(0.14, 0.32).toFixed(2));
  const glareStrength = rng.bool(0.5) ? Number(rng.float(0.08, 0.22).toFixed(2)) : 0;
  const blurRadiusPx = rng.bool(0.45) ? Number(rng.float(0.15, 0.5).toFixed(2)) : 0;
  const sensorNoise = Number(rng.float(0.008, 0.024).toFixed(3));
  const wbTempShift = Number(rng.float(-0.26, 0.32).toFixed(2));
  const jpegQuality = rng.int(76, 92);
  const agedYellowing = rng.bool(0.35) ? Number(rng.float(0.04, 0.14).toFixed(2)) : 0;
  const tornCorner = rng.bool(0.18);
  const stainEnabled = rng.bool(0.25);

  const params: Photo3DParams = {
    mode: 'photo',
    outWidth: cleanWidth,
    outHeight: cleanHeight,
    paperWidthWorld,
    paperHeightWorld,
    curlStrength,
    curlCorner: rng.int(0, 3),
    foldCount,
    foldAngle,
    foldPosV: Number(rng.float(0.34, 0.56).toFixed(2)),
    creaseSharpness: Number(rng.float(0.22, 0.72).toFixed(2)),
    wrinkleAmp,
    wrinkleFreq: Number(rng.float(2.2, 4.2).toFixed(2)),
    wrinklePhase: Number(rng.float(0, Math.PI * 2).toFixed(2)),
    cameraFov: 38,
    cameraDist: Number(rng.float(2.96, 3.32).toFixed(2)),
    cameraPitchDeg,
    cameraYawDeg,
    cameraRollDeg,
    cameraShiftX: Number(rng.float(-0.06, 0.06).toFixed(3)),
    cameraShiftY: Number(rng.float(-0.05, 0.05).toFixed(3)),
    deskTheme: rng.pick(['oak_wood', 'dark_slate', 'warm_linen', 'office_mat']),
    hasFingerOcclusion,
    fingerSide: rng.bool(0.5) ? 'left' : 'right',
    fingerV: Number(rng.float(0.36, 0.72).toFixed(2)),
    shadowAngleDeg: Number(rng.float(15, 165).toFixed(1)),
    shadowStrength,
    glareStrength,
    glareU: Number(rng.float(0.25, 0.75).toFixed(2)),
    glareV: Number(rng.float(0.2, 0.65).toFixed(2)),
    blurRadiusPx,
    motionBlurAngle: Number(rng.float(0, 180).toFixed(1)),
    sensorNoise,
    wbTempShift,
    jpegQuality,
    agedYellowing,
    tornCorner,
    stainEnabled,
    stainU: Number(rng.float(0.18, 0.82).toFixed(2)),
    stainV: Number(rng.float(0.18, 0.82).toFixed(2)),
    stainRadius: Number(rng.float(0.06, 0.13).toFixed(2)),
    clutterSeed: rng.int(1, 99999),
  };

  const degradations: AppliedDegradation[] = [
    {
      type: 'page_curl_fold',
      mode: 'photo',
      params: { curl: curlStrength, folds: foldCount, fold_angle_rad: foldAngle, wrinkle: wrinkleAmp },
    },
    {
      type: 'perspective_tilt',
      mode: 'photo',
      params: { pitch_deg: cameraPitchDeg, yaw_deg: cameraYawDeg, roll_deg: cameraRollDeg },
    },
    { type: 'desk_background', mode: 'photo', params: { surface: params.deskTheme } },
    { type: 'photographer_shadow', mode: 'photo', params: { strength: shadowStrength, angle_deg: params.shadowAngleDeg } },
    { type: 'optical_blur_noise', mode: 'photo', params: { blur_px: blurRadiusPx, iso_noise: sensorNoise } },
    { type: 'white_balance_shift', mode: 'photo', params: { temp_shift: wbTempShift } },
    { type: 'jpeg_artifacts', mode: 'both', params: { quality: jpegQuality } },
  ];

  if (hasFingerOcclusion) {
    degradations.push({
      type: 'finger_occlusion',
      mode: 'photo',
      params: { side: params.fingerSide, pos_v: params.fingerV },
    });
  }
  if (glareStrength > 0) {
    degradations.push({
      type: 'glare_specular',
      mode: 'photo',
      params: { strength: glareStrength, u: params.glareU, v: params.glareV },
    });
  }
  if (agedYellowing > 0 || tornCorner || stainEnabled) {
    degradations.push({
      type: 'physical_aging',
      mode: 'both',
      params: { yellowing: agedYellowing, torn_corner: tornCorner, stain: stainEnabled },
    });
  }

  const useSpectrify = Boolean(
    options?.spectrifyEnabled ||
    options?.spectrifyConfig ||
    (options?.khmerStressPreset && options.khmerStressPreset !== 'none')
  );
  const spectrifyCfg = useSpectrify
    ? options?.spectrifyConfig ?? sampleSpectrifyConfig(rng, options?.khmerStressPreset ?? 'none')
    : undefined;

  if (spectrifyCfg) {
    params.spectrify = spectrifyCfg;
    params.glareStrength = Math.max(params.glareStrength, Number((spectrifyCfg.specularGlare * 0.45).toFixed(2)));
    if (spectrifyCfg.stressPreset === 'reflective_uneven') {
      params.wrinkleAmp = Math.max(params.wrinkleAmp, 0.34);
      params.foldCount = Math.max(1, params.foldCount);
      params.foldAngle = Math.max(params.foldAngle, 0.28);
    }

    const tel = computeSpectralTelemetry(spectrifyCfg);
    degradations.push({
      type: 'spectral_material_camera',
      mode: 'photo',
      params: {
        illuminant: spectrifyCfg.illuminantId,
        paper: spectrifyCfg.paperId,
        ink: spectrifyCfg.inkId,
        camera: spectrifyCfg.cameraId,
        contrast: tel.inkPaperContrast,
        snr_db: tel.sensorSnrDb,
      },
    });
    if (tel.chromaticFringePx >= 0.4) {
      degradations.push({
        type: 'chromatic_aberration',
        mode: 'photo',
        params: { fringe_px: tel.chromaticFringePx, dispersion: spectrifyCfg.chromaticDispersion },
      });
    }
    if (spectrifyCfg.stressPreset !== 'none') {
      degradations.push({
        type: 'khmer_stress_optics',
        mode: 'photo',
        params: {
          preset: spectrifyCfg.stressPreset,
          diacritic_vis_pct: tel.diacriticVisibilityPct,
          subscript_mtf_pct: tel.subscriptMtfPct,
          crop_pad_px: spectrifyCfg.tightCropPadPx,
        },
      });
    }
  }

  return {
    params,
    degradations,
    blurLevel: Number(
      Math.min(1, blurRadiusPx / 2.5 + sensorNoise * 2 + (spectrifyCfg ? spectrifyCfg.lowResStrength * 0.45 : 0)).toFixed(3)
    ),
    skewAngleDeg: cameraRollDeg,
    dpiEffective: spectrifyCfg ? computeSpectralTelemetry(spectrifyCfg).effectiveDpi : Math.round(135 - blurRadiusPx * 22),
  };
}
