/**
 * Browser-side Stage B renderer bundled in-memory via esbuild and executed inside Chromium.
 * Supports:
 *  - Mode 'photo': Genuine Three.js WebGL 3D paper mesh + desk + props + lighting + optical post-processing
 *  - Mode 'scan': Deterministic 2D mesh-warped scan simulation (skew, bleed-through, uneven lamp, halftone, binarization, dust/scratches, low-DPI)
 * Uses the EXACT SAME captureMath & threeCapture modules as the Node polygon projector!
 */
import * as THREE from 'three';
import {
  Photo3DParams,
  projectUvPoint,
  ScanTransformParams,
} from '../synth/captureMath';
import { SeededRandom } from '../synth/prng';
import { applySpectrifyCameraOptics } from '../synth/spectrifyCanvas';
import { createThreeCaptureRig, detectSoftwareWebGL } from '../synth/threeCapture';

function loadImgFromDataUrl(dataUrl: string): Promise<HTMLImageElement> {
  return new Promise((resolve, reject) => {
    const img = new Image();
    img.onload = () => resolve(img);
    img.onerror = (err) => reject(err);
    img.src = dataUrl;
  });
}

function applyPostOpticalEffects(
  canvas: HTMLCanvasElement,
  opts: {
    blurPx: number;
    sensorNoise: number;
    wbTempShift: number;
    jpegQuality: number;
    seed: number;
  }
): Promise<string> {
  const { width, height } = canvas;
  const work = document.createElement('canvas');
  work.width = width;
  work.height = height;
  const ctx = work.getContext('2d')!;

  if (opts.blurPx > 0.1) {
    ctx.filter = `blur(${opts.blurPx.toFixed(2)}px)`;
  }
  ctx.drawImage(canvas, 0, 0);
  ctx.filter = 'none';

  // White balance shift & deterministic ISO sensor noise
  if (Math.abs(opts.wbTempShift) > 0.01 || opts.sensorNoise > 0.002) {
    const imgData = ctx.getImageData(0, 0, width, height);
    const d = imgData.data;
    const rng = new SeededRandom(opts.seed ^ 0x51a7);
    const rMul = 1 + opts.wbTempShift * 0.1;
    const bMul = 1 - opts.wbTempShift * 0.1;
    const noiseAmp = opts.sensorNoise * 255;

    for (let i = 0; i < d.length; i += 4) {
      const n = noiseAmp > 0 ? (rng.next() - 0.5) * 2 * noiseAmp : 0;
      d[i] = Math.max(0, Math.min(255, d[i] * rMul + n));
      d[i + 1] = Math.max(0, Math.min(255, d[i + 1] + n * 0.85));
      d[i + 2] = Math.max(0, Math.min(255, d[i + 2] * bMul + n));
    }
    ctx.putImageData(imgData, 0, 0);
  }

  // Round-trip through JPEG to introduce realistic DCT compression artifacts, then return PNG for lossless storage
  const jpegDataUrl = work.toDataURL('image/jpeg', Math.max(0.35, Math.min(0.95, opts.jpegQuality / 100)));
  return loadImgFromDataUrl(jpegDataUrl).then((jImg) => {
    ctx.clearRect(0, 0, width, height);
    ctx.drawImage(jImg, 0, 0, width, height);
    return work.toDataURL('image/png');
  });
}

export async function renderPhoto3D(
  cleanDataUrl: string,
  params: Photo3DParams,
  seed: number
): Promise<{ pngDataUrl: string; maxMeshCheckErrPx: number }> {
  const img = await loadImgFromDataUrl(cleanDataUrl);
  const isSoft = detectSoftwareWebGL();
  const renderer = new THREE.WebGLRenderer({
    antialias: !isSoft,
    preserveDrawingBuffer: true,
    powerPreference: 'high-performance',
  });
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NeutralToneMapping;
  renderer.toneMappingExposure = 0.96;
  renderer.setPixelRatio(1);
  renderer.setSize(params.outWidth, params.outHeight, false);

  const rig = createThreeCaptureRig(renderer, img, params, isSoft);
  renderer.render(rig.scene, rig.camera);

  // Verify exact alignment between rendered Three.js mesh vertices and analytical projectUvPoint
  let maxErr = 0;
  const posAttr = rig.paperMesh.geometry.attributes.position;
  const uvAttr = rig.paperMesh.geometry.attributes.uv;
  const vTmp = new THREE.Vector3();
  const step = Math.max(1, Math.floor(posAttr.count / 64));
  for (let i = 0; i < posAttr.count; i += step) {
    vTmp.fromBufferAttribute(posAttr, i).applyMatrix4(rig.paperMesh.matrixWorld).project(rig.camera);
    const gx = (vTmp.x * 0.5 + 0.5) * params.outWidth;
    const gy = (-vTmp.y * 0.5 + 0.5) * params.outHeight;
    const u = uvAttr.getX(i);
    const vImg = 1 - uvAttr.getY(i);
    const [ax, ay] = projectUvPoint(u, vImg, params, {
      camera: rig.camera,
      paperWorldMatrix: rig.paperWorldMatrix,
    });
    const err = Math.hypot(gx - ax, gy - ay);
    if (err > maxErr) maxErr = err;
  }

  let sourceForPost: HTMLCanvasElement = renderer.domElement;
  if (params.spectrify) {
    const optCanvas = document.createElement('canvas');
    optCanvas.width = params.outWidth;
    optCanvas.height = params.outHeight;
    // Albedo & 3D glare/folds were already rendered physically by Three.js; apply lens MTF, chromatic aberration, and sensor shot/read noise here
    applySpectrifyCameraOptics(renderer.domElement, optCanvas, params.spectrify, {
      seed,
      glareU: params.glareU,
      glareV: params.glareV,
      applyAlbedo: false,
      applyGlareAndUnevenness: false,
    });
    sourceForPost = optCanvas;
  }

  const outUrl = await applyPostOpticalEffects(sourceForPost, {
    blurPx: params.spectrify ? 0 : params.blurRadiusPx,
    sensorNoise: params.spectrify ? 0 : params.sensorNoise,
    wbTempShift: params.spectrify ? 0 : params.wbTempShift,
    jpegQuality: params.jpegQuality,
    seed,
  });

  rig.dispose();
  renderer.dispose();
  renderer.forceContextLoss();
  return { pngDataUrl: outUrl, maxMeshCheckErrPx: Number(maxErr.toFixed(3)) };
}

/**
 * Deterministic 2D Scan Simulator: draws mesh-warped triangles using exact `projectUvPoint`
 * so rendered scan pixels and projected polygons stay within < 0.5px!
 */
export async function renderScan2D(
  cleanDataUrl: string,
  params: ScanTransformParams,
  seed: number
): Promise<{ pngDataUrl: string; maxMeshCheckErrPx: number }> {
  const img = await loadImgFromDataUrl(cleanDataUrl);
  const w = params.outWidth;
  const h = params.outHeight;
  const rng = new SeededRandom(seed);

  // Prepare pre-warp clean page canvas (low-DPI, bleed-through, faded ink, yellowing, stain)
  const srcCanvas = document.createElement('canvas');
  srcCanvas.width = w;
  srcCanvas.height = h;
  const sCtx = srcCanvas.getContext('2d')!;
  sCtx.fillStyle = '#f8f8f6';
  sCtx.fillRect(0, 0, w, h);

  // Low-DPI resampling simulation (calibrated for ~150 DPI base page so thin Khmer strokes remain legible)
  if (params.dpiEffective < 170) {
    const minFactor = params.binarize ? 0.88 : 0.7;
    const scaleFactor = Math.max(minFactor, Math.min(1, params.dpiEffective / 170));
    const lw = Math.max(240, Math.round(w * scaleFactor));
    const lh = Math.max(240, Math.round(h * scaleFactor));
    const low = document.createElement('canvas');
    low.width = lw;
    low.height = lh;
    const lCtx = low.getContext('2d')!;
    lCtx.imageSmoothingEnabled = true;
    lCtx.imageSmoothingQuality = 'high';
    lCtx.drawImage(img, 0, 0, lw, lh);
    sCtx.imageSmoothingEnabled = true;
    sCtx.imageSmoothingQuality = 'high';
    sCtx.drawImage(low, 0, 0, w, h);
  } else {
    sCtx.drawImage(img, 0, 0, w, h);
  }

  // Reverse-side mirrored bleed-through (subtle multiply so foreground text remains clear)
  if (params.bleedThrough > 0.01) {
    sCtx.save();
    sCtx.globalCompositeOperation = 'multiply';
    sCtx.globalAlpha = Math.min(0.09, params.bleedThrough);
    sCtx.translate(w, 0);
    sCtx.scale(-1, 1);
    sCtx.drawImage(img, rng.float(-12, 12), rng.float(-18, 18), w, h);
    sCtx.restore();
  }

  // Subtle faded toner wash (skipped during hard binarization)
  if (!params.binarize && params.fadedInk > 0.01) {
    sCtx.fillStyle = `rgba(255, 255, 255, ${(Math.min(0.16, params.fadedInk * 0.28)).toFixed(3)})`;
    sCtx.fillRect(0, 0, w, h);
  }

  // Aged paper yellowing (multiply preserves dark ink contrast)
  if (params.agedYellowing > 0.01) {
    sCtx.save();
    sCtx.globalCompositeOperation = 'multiply';
    const a = Math.min(0.42, params.agedYellowing * 1.5);
    sCtx.fillStyle = `rgb(${Math.round(255 - a * 16)}, ${Math.round(255 - a * 32)}, ${Math.round(255 - a * 78)})`;
    sCtx.fillRect(0, 0, w, h);
    sCtx.restore();
  }

  // Optional stain (multiply preserves dark text underneath)
  if (params.stainEnabled) {
    sCtx.save();
    sCtx.globalCompositeOperation = 'multiply';
    const sx = params.stainU * w;
    const sy = params.stainV * h;
    const sr = params.stainRadius * Math.min(w, h);
    const sg = sCtx.createRadialGradient(sx, sy, sr * 0.55, sx, sy, sr);
    sg.addColorStop(0, 'rgba(246, 236, 222, 1)');
    sg.addColorStop(0.84, 'rgba(214, 186, 152, 1)');
    sg.addColorStop(1, 'rgba(255, 255, 255, 1)');
    sCtx.fillStyle = sg;
    sCtx.beginPath();
    sCtx.arc(sx, sy, sr, 0, Math.PI * 2);
    sCtx.fill();
    sCtx.restore();
  }

  // Warp mesh grid onto destination scan canvas using exact `projectUvPoint`
  const dstCanvas = document.createElement('canvas');
  dstCanvas.width = w;
  dstCanvas.height = h;
  const ctx = dstCanvas.getContext('2d')!;
  ctx.fillStyle = '#e5e7eb'; // scanner lid backing visible around skewed edges
  ctx.fillRect(0, 0, w, h);

  const gridX = 24;
  const gridY = 32;
  const drawTexturedTriangle = (
    x0: number, y0: number, u0: number, v0: number,
    x1: number, y1: number, u1: number, v1: number,
    x2: number, y2: number, u2: number, v2: number
  ) => {
    const sx0 = u0 * w, sy0 = v0 * h;
    const sx1 = u1 * w, sy1 = v1 * h;
    const sx2 = u2 * w, sy2 = v2 * h;
    const denom = sx0 * (sy1 - sy2) + sx1 * (sy2 - sy0) + sx2 * (sy0 - sy1);
    if (Math.abs(denom) < 1e-6) return;

    const a = (x0 * (sy1 - sy2) + x1 * (sy2 - sy0) + x2 * (sy0 - sy1)) / denom;
    const b = (y0 * (sy1 - sy2) + y1 * (sy2 - sy0) + y2 * (sy0 - sy1)) / denom;
    const c = (x0 * (sx2 - sx1) + x1 * (sx0 - sx2) + x2 * (sx1 - sx0)) / denom;
    const d = (y0 * (sx2 - sx1) + y1 * (sx0 - sx2) + y2 * (sx1 - sx0)) / denom;
    const e = (x0 * (sx1 * sy2 - sx2 * sy1) + x1 * (sx2 * sy0 - sx0 * sy2) + x2 * (sx0 * sy1 - sx1 * sy0)) / denom;
    const f = (y0 * (sx1 * sy2 - sx2 * sy1) + y1 * (sx2 * sy0 - sx0 * sy2) + y2 * (sx0 * sy1 - sx1 * sy0)) / denom;

    // Expand clip polygon slightly outward from centroid to prevent hairline anti-aliasing seams
    const cx = (x0 + x1 + x2) / 3;
    const cy = (y0 + y1 + y2) / 3;
    const expand = (px: number, py: number): [number, number] => {
      const dx = px - cx;
      const dy = py - cy;
      const len = Math.hypot(dx, dy) || 1;
      return [px + (dx / len) * 0.35, py + (dy / len) * 0.35];
    };
    const [ex0, ey0] = expand(x0, y0);
    const [ex1, ey1] = expand(x1, y1);
    const [ex2, ey2] = expand(x2, y2);

    ctx.save();
    ctx.beginPath();
    ctx.moveTo(ex0, ey0);
    ctx.lineTo(ex1, ey1);
    ctx.lineTo(ex2, ey2);
    ctx.closePath();
    ctx.clip();
    ctx.transform(a, b, c, d, e, f);
    ctx.drawImage(srcCanvas, 0, 0);
    ctx.restore();
  };

  let maxScanMeshErrPx = 0;
  for (let iy = 0; iy < gridY; iy++) {
    const v0 = iy / gridY;
    const v1 = (iy + 1) / gridY;
    const vMid = (v0 + v1) * 0.5;
    for (let ix = 0; ix < gridX; ix++) {
      const u0 = ix / gridX;
      const u1 = (ix + 1) / gridX;
      const uMid = (u0 + u1) * 0.5;
      const p00 = projectUvPoint(u0, v0, params);
      const p10 = projectUvPoint(u1, v0, params);
      const p11 = projectUvPoint(u1, v1, params);
      const p01 = projectUvPoint(u0, v1, params);
      drawTexturedTriangle(p00[0], p00[1], u0, v0, p10[0], p10[1], u1, v0, p11[0], p11[1], u1, v1);
      drawTexturedTriangle(p00[0], p00[1], u0, v0, p11[0], p11[1], u1, v1, p01[0], p01[1], u0, v1);

      // Measure actual piecewise-linear mesh error at cell center vs exact analytical warp
      const exactMid = projectUvPoint(uMid, vMid, params);
      const meshMidX = (p00[0] + p11[0]) * 0.5;
      const meshMidY = (p00[1] + p11[1]) * 0.5;
      const err = Math.hypot(exactMid[0] - meshMidX, exactMid[1] - meshMidY);
      if (err > maxScanMeshErrPx) maxScanMeshErrPx = err;
    }
  }

  // Uneven scanner lamp gradient
  if (params.unevenLightStrength > 0.01) {
    const ang = params.unevenLightAngle;
    const lg = ctx.createLinearGradient(
      w * (0.5 - Math.cos(ang) * 0.6),
      h * (0.5 - Math.sin(ang) * 0.6),
      w * (0.5 + Math.cos(ang) * 0.6),
      h * (0.5 + Math.sin(ang) * 0.6)
    );
    lg.addColorStop(0, `rgba(15, 23, 42, ${(params.unevenLightStrength * 0.42).toFixed(3)})`);
    lg.addColorStop(0.5, 'rgba(255, 255, 255, 0)');
    lg.addColorStop(1, `rgba(255, 252, 240, ${(params.unevenLightStrength * 0.25).toFixed(3)})`);
    ctx.fillStyle = lg;
    ctx.fillRect(0, 0, w, h);
  }

  // Edge / book-spine shadow vignette
  if (params.edgeShadow > 0.01) {
    const leftGrad = ctx.createLinearGradient(0, 0, w * 0.08, 0);
    leftGrad.addColorStop(0, `rgba(15, 18, 24, ${(params.edgeShadow * 0.72).toFixed(3)})`);
    leftGrad.addColorStop(1, 'rgba(15, 18, 24, 0)');
    ctx.fillStyle = leftGrad;
    ctx.fillRect(0, 0, w * 0.08, h);

    const topGrad = ctx.createLinearGradient(0, 0, 0, h * 0.05);
    topGrad.addColorStop(0, `rgba(15, 18, 24, ${(params.edgeShadow * 0.45).toFixed(3)})`);
    topGrad.addColorStop(1, 'rgba(15, 18, 24, 0)');
    ctx.fillStyle = topGrad;
    ctx.fillRect(0, 0, w, h * 0.05);
  }

  // Scanner glass dust & vertical ADF roller streaks
  ctx.fillStyle = 'rgba(35, 38, 44, 0.52)';
  for (let i = 0; i < params.dustCount; i++) {
    const dx = rng.float(8, w - 8);
    const dy = rng.float(8, h - 8);
    const dr = rng.float(0.6, 1.9);
    ctx.beginPath();
    ctx.arc(dx, dy, dr, 0, Math.PI * 2);
    ctx.fill();
  }
  ctx.strokeStyle = 'rgba(80, 88, 98, 0.16)';
  ctx.lineWidth = 1;
  for (let i = 0; i < params.scratchCount; i++) {
    const sx = rng.float(30, w - 30);
    ctx.beginPath();
    ctx.moveTo(sx, 0);
    ctx.lineTo(sx + rng.float(-1.5, 1.5), h);
    ctx.stroke();
  }

  // Halftone Bayer dithering or high-recall Photocopy/Fax Binarization
  if (params.binarize || params.halftoneStrength > 0.01) {
    const imgData = ctx.getImageData(0, 0, w, h);
    const d = imgData.data;
    const bayer4 = [
      [0, 8, 2, 10],
      [12, 4, 14, 6],
      [3, 11, 1, 9],
      [15, 7, 13, 5],
    ];
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        const idx = (y * w + x) * 4;
        const lum = 0.299 * d[idx] + 0.587 * d[idx + 1] + 0.114 * d[idx + 2];
        if (params.binarize) {
          // Preserve continuous strokes on dark/anti-aliased text; apply crisp photocopy edge transition
          const thr = params.binarizeThreshold;
          let v: number;
          if (lum < thr - 16) {
            v = 18;
          } else if (lum > thr + 16) {
            v = 246;
          } else {
            const bOff = (bayer4[y & 3][x & 3] - 7.5) * 1.6;
            v = lum + bOff < thr ? 24 : 244;
          }
          d[idx] = v;
          d[idx + 1] = v;
          d[idx + 2] = v;
        } else {
          const bNorm = (bayer4[y & 3][x & 3] / 16 - 0.5) * 135 * params.halftoneStrength;
          d[idx] = Math.max(0, Math.min(255, d[idx] + bNorm));
          d[idx + 1] = Math.max(0, Math.min(255, d[idx + 1] + bNorm));
          d[idx + 2] = Math.max(0, Math.min(255, d[idx + 2] + bNorm));
        }
      }
    }
    ctx.putImageData(imgData, 0, 0);
  }

  const outUrl = await applyPostOpticalEffects(dstCanvas, {
    blurPx: 0,
    sensorNoise: 0.008,
    wbTempShift: 0,
    jpegQuality: params.jpegQuality,
    seed,
  });

  return { pngDataUrl: outUrl, maxMeshCheckErrPx: Number(maxScanMeshErrPx.toFixed(3)) };
}

export async function renderOverlayPng(capturedDataUrl: string, overlaySvg: string): Promise<string> {
  const baseImg = await loadImgFromDataUrl(capturedDataUrl);
  const svgUrl = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(overlaySvg)}`;
  const svgImg = await loadImgFromDataUrl(svgUrl);

  const canvas = document.createElement('canvas');
  canvas.width = baseImg.width;
  canvas.height = baseImg.height;
  const ctx = canvas.getContext('2d')!;
  ctx.drawImage(baseImg, 0, 0);
  ctx.drawImage(svgImg, 0, 0, canvas.width, canvas.height);
  return canvas.toDataURL('image/png');
}
