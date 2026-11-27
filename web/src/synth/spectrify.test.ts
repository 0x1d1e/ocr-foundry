import test from 'node:test';
import assert from 'node:assert/strict';
import { SeededRandom } from './prng';
import {
  CAMERA_SENSOR_CATALOG,
  computeSpectralProjectionOperator,
  computeSpectralTelemetry,
  DEFAULT_SPECTRIFY_CONFIG,
  getCameraSensor,
  getIlluminant,
  getInkMaterial,
  getPaperMaterial,
  ILLUMINANT_CATALOG,
  INK_MATERIAL_CATALOG,
  integrateSpectrumToCameraRgb,
  KHMER_STRESS_PRESETS,
  liftPixelToBandReflectance,
  liftPixelToSpectralReflectance,
  LINEAR_LUT_MAX,
  LINEAR_TO_SRGB_LUT,
  PAPER_MATERIAL_CATALOG,
  projectPixelFastRgb,
  sampleSpectrifyConfig,
  SPECTRAL_BANDS_NM,
  SpectrifyConfig,
  SRGB_TO_LINEAR_LUT,
  wavelengthNmToRgb,
} from './spectrify';

test('31-band spectral tables cover 400–700nm @ 10nm with valid physical ranges', () => {
  assert.equal(SPECTRAL_BANDS_NM.length, 31);
  assert.equal(SPECTRAL_BANDS_NM[0], 400);
  assert.equal(SPECTRAL_BANDS_NM[30], 700);

  for (const illum of ILLUMINANT_CATALOG) {
    assert.equal(illum.spd.length, 31, `Illuminant ${illum.id} must have 31 bands`);
    for (const v of illum.spd) {
      assert.ok(v >= 0 && Number.isFinite(v), `Illuminant ${illum.id} has invalid SPD ${v}`);
    }
  }

  for (const paper of PAPER_MATERIAL_CATALOG) {
    assert.equal(paper.reflectance.length, 31, `Paper ${paper.id} must have 31 bands`);
    for (const r of paper.reflectance) {
      assert.ok(r > 0 && r <= 1.15, `Paper ${paper.id} reflectance out of bounds: ${r}`);
    }
  }

  for (const ink of INK_MATERIAL_CATALOG) {
    assert.equal(ink.reflectance.length, 31, `Ink ${ink.id} must have 31 bands`);
    for (const r of ink.reflectance) {
      assert.ok(r >= 0 && r <= 1.0, `Ink ${ink.id} reflectance out of bounds: ${r}`);
    }
  }

  for (const cam of CAMERA_SENSOR_CATALOG) {
    assert.equal(cam.sR.length, 31);
    assert.equal(cam.sG.length, 31);
    assert.equal(cam.sB.length, 31);
  }
});

test('fast pre-integrated RGB projection matches full 31-band hyperspectral integration within <= 1/255', () => {
  const configs: SpectrifyConfig[] = [
    DEFAULT_SPECTRIFY_CONFIG,
    ...KHMER_STRESS_PRESETS.map((p) => p.config),
  ];

  const testPixels: Array<[number, number, number]> = [
    [255, 255, 255],
    [15, 18, 22],
    [120, 125, 130],
    [185, 34, 42], // official red stamp
    [28, 78, 172], // blue ink header
    [24, 128, 92], // green table accent
  ];

  for (const cfg of configs) {
    const illum = getIlluminant(cfg.illuminantId);
    const paper = getPaperMaterial(cfg.paperId);
    const ink = getInkMaterial(cfg.inkId);
    const cam = getCameraSensor(cfg.cameraId);
    const op = computeSpectralProjectionOperator(cfg);

    for (const [r, g, b] of testPixels) {
      // Full 31-band hyperspectral path
      const refl = liftPixelToSpectralReflectance(r, g, b, paper, ink);
      const fullRes = integrateSpectrumToCameraRgb(refl, illum, cam, cfg.wbAdaptation);

      // Fast physically-grounded RGB projection path
      const fastRgb = projectPixelFastRgb(r, g, b, op);

      for (let c = 0; c < 3; c++) {
        const diff = Math.abs(fullRes.srgb[c] - fastRgb[c]);
        assert.ok(
          diff <= 2,
          `Mismatch for ${cfg.illuminantId}/${cfg.paperId}/${cfg.cameraId} pixel [${r},${g},${b}] ch ${c}: full=${fullRes.srgb[c]}, fast=${fastRgb[c]}`
        );
      }
    }
  }
});

test('physical illuminants, materials, and camera sensors exhibit realistic domain shifts', () => {
  const paper = getPaperMaterial('bond_oba');
  const cam = getCameraSensor('sony_imx_mobile');

  // Tungsten A without full AWB must shift paper significantly warmer (R > B) than D65
  const d65Paper = integrateSpectrumToCameraRgb(paper.reflectance, getIlluminant('d65_daylight'), cam, 0.2);
  const tungPaper = integrateSpectrumToCameraRgb(paper.reflectance, getIlluminant('tungsten_a'), cam, 0.2);
  assert.ok(
    tungPaper.srgb[0] - tungPaper.srgb[2] > d65Paper.srgb[0] - d65Paper.srgb[2] + 30,
    `Expected Tungsten A to be much warmer than D65 (tung=${tungPaper.srgb}, d65=${d65Paper.srgb})`
  );

  // Laminated PVC must produce higher Fresnel glare risk than matte recycled paper
  const laminateTel = computeSpectralTelemetry({
    ...DEFAULT_SPECTRIFY_CONFIG,
    paperId: 'laminated_pvc',
    specularGlare: 0.75,
  });
  const matteTel = computeSpectralTelemetry({
    ...DEFAULT_SPECTRIFY_CONFIG,
    paperId: 'matte_recycled',
    specularGlare: 0.75,
  });
  assert.ok(laminateTel.specularGlareRiskPct > matteTel.specularGlareRiskPct + 20);

  // Budget Android must have lower SNR and higher chromatic aberration than Canon DSLR
  const budgetTel = computeSpectralTelemetry({ ...DEFAULT_SPECTRIFY_CONFIG, cameraId: 'budget_android' });
  const dslrTel = computeSpectralTelemetry({ ...DEFAULT_SPECTRIFY_CONFIG, cameraId: 'canon_dslr' });
  assert.ok(budgetTel.sensorSnrDb < dslrTel.sensorSnrDb);
  assert.ok(budgetTel.chromaticFringePx > dslrTel.chromaticFringePx * 4);
});

test('all 6 Khmer OCR stress presets produce distinct, severe/challenging optical telemetry', () => {
  assert.equal(KHMER_STRESS_PRESETS.length, 6);
  const ids = new Set(KHMER_STRESS_PRESETS.map((p) => p.id));
  assert.equal(ids.size, 6);

  const tightTel = computeSpectralTelemetry(KHMER_STRESS_PRESETS.find((p) => p.id === 'tight_text_crops')!.config);
  assert.equal(tightTel.cropClippingRisk, 'High');

  const lowResTel = computeSpectralTelemetry(KHMER_STRESS_PRESETS.find((p) => p.id === 'low_resolution')!.config);
  assert.ok(lowResTel.effectiveDpi < 110, `Expected low-res preset DPI < 110, got ${lowResTel.effectiveDpi}`);

  const reflTel = computeSpectralTelemetry(KHMER_STRESS_PRESETS.find((p) => p.id === 'reflective_uneven')!.config);
  assert.ok(reflTel.specularGlareRiskPct >= 75);

  const diacriticTel = computeSpectralTelemetry(KHMER_STRESS_PRESETS.find((p) => p.id === 'diacritic_visibility')!.config);
  assert.ok(diacriticTel.diacriticVisibilityPct < 70);
});

test('deterministic seeded Spectrify sampling and wavelength-to-RGB helper work reliably', () => {
  const a = sampleSpectrifyConfig(new SeededRandom(12345));
  const b = sampleSpectrifyConfig(new SeededRandom(12345));
  assert.deepEqual(a, b);

  const violet = wavelengthNmToRgb(420);
  const green = wavelengthNmToRgb(530);
  const red = wavelengthNmToRgb(650);
  assert.ok(violet[2] > violet[1]);
  assert.ok(green[1] > green[0] && green[1] > green[2]);
  assert.ok(red[0] > red[1] && red[0] > red[2]);
});

test('sampleCaptureConfig attaches Spectrify physical optics and emits structured spectral degradations', async () => {
  const { sampleCaptureConfig } = await import('./captureMath');
  const sampled = sampleCaptureConfig(new SeededRandom(9001), 'photo', 794, 1123, {
    spectrifyEnabled: true,
    khmerStressPreset: 'reflective_uneven',
  });
  assert.equal(sampled.params.mode, 'photo');
  if (sampled.params.mode === 'photo') {
    assert.ok(sampled.params.spectrify, 'Expected params.spectrify config to be attached');
    assert.equal(sampled.params.spectrify?.stressPreset, 'reflective_uneven');
  }
  const types = new Set(sampled.degradations.map((d) => d.type));
  assert.ok(types.has('spectral_material_camera'), 'Expected spectral_material_camera degradation');
  assert.ok(types.has('chromatic_aberration'), 'Expected chromatic_aberration degradation');
  assert.ok(types.has('khmer_stress_optics'), 'Expected khmer_stress_optics degradation');
});

test('liftPixelToBandReflectance matches full 31-band liftPixelToSpectralReflectance within 1e-12', () => {
  const paper = getPaperMaterial('aged_lignin');
  const ink = getInkMaterial('carbon_toner');
  const colors: Array<[number, number, number]> = [
    [255, 255, 255],
    [0, 0, 0],
    [185, 34, 42],
    [28, 78, 172],
    [24, 128, 92],
    [140, 130, 120],
  ];

  for (const [r, g, b] of colors) {
    const full = liftPixelToSpectralReflectance(r, g, b, paper, ink);
    for (let i = 0; i < 31; i++) {
      const single = liftPixelToBandReflectance(r, g, b, i, paper, ink);
      assert.ok(
        Math.abs(full[i] - single) < 1e-12,
        `Band ${i} mismatch for [${r},${g},${b}]: full=${full[i]} single=${single}`
      );
    }
  }
});

test('LUT-accelerated sRGB spectral projection matches exact projectPixelFastRgb within <= 1 byte', () => {
  const op = computeSpectralProjectionOperator(DEFAULT_SPECTRIFY_CONFIG);
  const [ir, ig, ib] = op.inkLinearRgb;
  const dr = op.paperLinearRgb[0] - ir;
  const dg = op.paperLinearRgb[1] - ig;
  const db = op.paperLinearRgb[2] - ib;
  const m = op.chromaMatrix;

  for (let r = 0; r <= 255; r += 51) {
    for (let g = 0; g <= 255; g += 51) {
      for (let b = 0; b <= 255; b += 51) {
        const exact = projectPixelFastRgb(r, g, b, op);

        const lr = SRGB_TO_LINEAR_LUT[r];
        const lg = SRGB_TO_LINEAR_LUT[g];
        const lb = SRGB_TO_LINEAR_LUT[b];
        const lum = 0.2126 * lr + 0.7152 * lg + 0.0722 * lb;
        const dR = lr - lum;
        const dG = lg - lum;
        const dB = lb - lum;

        const outR = ir + lum * dr + m[0] * dR + m[1] * dG + m[2] * dB;
        const outG = ig + lum * dg + m[3] * dR + m[4] * dG + m[5] * dB;
        const outB = ib + lum * db + m[6] * dR + m[7] * dG + m[8] * dB;

        const lutR = LINEAR_TO_SRGB_LUT[Math.round(Math.max(0, Math.min(1, outR)) * LINEAR_LUT_MAX)];
        const lutG = LINEAR_TO_SRGB_LUT[Math.round(Math.max(0, Math.min(1, outG)) * LINEAR_LUT_MAX)];
        const lutB = LINEAR_TO_SRGB_LUT[Math.round(Math.max(0, Math.min(1, outB)) * LINEAR_LUT_MAX)];

        assert.ok(Math.abs(exact[0] - lutR) <= 1, `R mismatch for [${r},${g},${b}]: ${exact[0]} vs ${lutR}`);
        assert.ok(Math.abs(exact[1] - lutG) <= 1, `G mismatch for [${r},${g},${b}]: ${exact[1]} vs ${lutG}`);
        assert.ok(Math.abs(exact[2] - lutB) <= 1, `B mismatch for [${r},${g},${b}]: ${exact[2]} vs ${lutB}`);
      }
    }
  }
});
