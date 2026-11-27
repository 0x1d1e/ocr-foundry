import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import {
  buildPhoto3DCameraAndMatrix,
  paperSurfacePoint,
  Photo3DParams,
} from './captureMath';
import { SeededRandom } from './prng';
import { computeSpectralProjectionOperator, getPaperMaterial } from './spectrify';
import { applySpectrifyAlbedoToCanvas } from './spectrifyCanvas';

export function detectSoftwareWebGL(): boolean {
  try {
    const gl = document.createElement('canvas').getContext('webgl2');
    if (!gl) return true;
    const ext = gl.getExtension('WEBGL_debug_renderer_info');
    const param = ext ? ext.UNMASKED_RENDERER_WEBGL : gl.RENDERER;
    const gpu = String(gl.getParameter(param));
    gl.getExtension('WEBGL_lose_context')?.loseContext();
    return /SwiftShader|llvmpipe|softpipe|Software|Basic Render/i.test(gpu);
  } catch {
    return true;
  }
}

function disposeObject3D(root: THREE.Object3D): void {
  const disposedGeos = new Set<THREE.BufferGeometry>();
  const disposedMats = new Set<THREE.Material>();
  root.traverse((obj) => {
    if (obj instanceof THREE.Mesh) {
      if (obj.geometry && !disposedGeos.has(obj.geometry)) {
        disposedGeos.add(obj.geometry);
        obj.geometry.dispose();
      }
      const mats = Array.isArray(obj.material) ? obj.material : [obj.material];
      for (const m of mats) {
        if (m && !disposedMats.has(m)) {
          disposedMats.add(m);
          m.dispose();
        }
      }
    }
  });
}

function pageTextureSignature(p: Photo3DParams): string {
  const s = p.spectrify;
  const specPart = s
    ? `${s.illuminantId}|${s.paperId}|${s.inkId}|${s.cameraId}|${s.wbAdaptation}`
    : 'off';
  return [
    specPart,
    p.agedYellowing,
    p.stainEnabled ? `${p.stainU},${p.stainV},${p.stainRadius}` : '0',
    p.shadowStrength,
    p.shadowAngleDeg,
    p.glareStrength,
    p.glareU,
    p.glareV,
    p.tornCorner ? '1' : '0',
  ].join(';');
}

function fingerSignature(p: Photo3DParams): string {
  if (!p.hasFingerOcclusion) return 'off';
  return [
    p.fingerSide,
    p.fingerV,
    p.curlStrength,
    p.curlCorner,
    p.foldCount,
    p.foldAngle,
    p.foldPosV,
    p.creaseSharpness,
    p.wrinkleAmp,
    p.wrinkleFreq,
    p.wrinklePhase,
    p.paperWidthWorld,
    p.paperHeightWorld,
  ].join(';');
}

/**
 * Generates procedural desk albedo + bump CanvasTextures (oak wood, dark slate, warm linen, office mat).
 */
function createDeskTextures(theme: Photo3DParams['deskTheme'], seed: number): {
  map: THREE.CanvasTexture;
  bumpMap: THREE.CanvasTexture;
} {
  const rng = new SeededRandom(seed);
  const size = 512;
  const cColor = document.createElement('canvas');
  cColor.width = size;
  cColor.height = size;
  const ctx = cColor.getContext('2d')!;

  const cBump = document.createElement('canvas');
  cBump.width = size;
  cBump.height = size;
  const bCtx = cBump.getContext('2d')!;

  if (theme === 'oak_wood') {
    ctx.fillStyle = '#9c7853';
    ctx.fillRect(0, 0, size, size);
    bCtx.fillStyle = '#808080';
    bCtx.fillRect(0, 0, size, size);
    for (let y = 0; y < size; y += 2) {
      const wave = Math.sin(y * 0.045) * 14 + rng.float(-5, 5);
      const shade = Math.round(120 + wave);
      ctx.fillStyle = `rgb(${shade + 32}, ${shade + 4}, ${Math.max(40, shade - 32)})`;
      ctx.fillRect(0, y, size, 2);
      const bVal = Math.round(128 + wave * 1.4);
      bCtx.fillStyle = `rgb(${bVal},${bVal},${bVal})`;
      bCtx.fillRect(0, y, size, 2);
    }
    for (let i = 0; i < 18; i++) {
      ctx.strokeStyle = 'rgba(65, 42, 22, 0.22)';
      ctx.lineWidth = rng.float(1, 3);
      const sy = rng.float(0, size);
      ctx.beginPath();
      ctx.moveTo(0, sy);
      ctx.bezierCurveTo(size * 0.33, sy + rng.float(-12, 12), size * 0.66, sy + rng.float(-12, 12), size, sy);
      ctx.stroke();
    }
  } else if (theme === 'dark_slate') {
    ctx.fillStyle = '#2d333b';
    ctx.fillRect(0, 0, size, size);
    bCtx.fillStyle = '#7c7c7c';
    bCtx.fillRect(0, 0, size, size);
    for (let i = 0; i < 2400; i++) {
      const x = rng.float(0, size);
      const y = rng.float(0, size);
      const r = rng.float(1, 5);
      const v = rng.int(34, 62);
      ctx.fillStyle = `rgba(${v},${v + 4},${v + 9},0.4)`;
      ctx.fillRect(x, y, r, r);
      const bv = rng.int(105, 152);
      bCtx.fillStyle = `rgb(${bv},${bv},${bv})`;
      bCtx.fillRect(x, y, r, r);
    }
  } else if (theme === 'warm_linen') {
    ctx.fillStyle = '#c8bfb0';
    ctx.fillRect(0, 0, size, size);
    bCtx.fillStyle = '#808080';
    bCtx.fillRect(0, 0, size, size);
    for (let i = 0; i < size; i += 4) {
      ctx.fillStyle = i % 8 === 0 ? 'rgba(95,85,72,0.12)' : 'rgba(255,250,240,0.1)';
      ctx.fillRect(0, i, size, 2);
      ctx.fillRect(i, 0, 2, size);
      bCtx.fillStyle = i % 8 === 0 ? '#969696' : '#6a6a6a';
      bCtx.fillRect(0, i, size, 2);
      bCtx.fillRect(i, 0, 2, size);
    }
  } else {
    // office_mat (cutting/desk mat with subtle grid)
    ctx.fillStyle = '#334e4d';
    ctx.fillRect(0, 0, size, size);
    bCtx.fillStyle = '#808080';
    bCtx.fillRect(0, 0, size, size);
    ctx.strokeStyle = 'rgba(215, 238, 232, 0.22)';
    ctx.lineWidth = 1;
    for (let i = 0; i <= size; i += 32) {
      ctx.beginPath();
      ctx.moveTo(i, 0);
      ctx.lineTo(i, size);
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(0, i);
      ctx.lineTo(size, i);
      ctx.stroke();
    }
  }

  const map = new THREE.CanvasTexture(cColor);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = THREE.RepeatWrapping;
  map.wrapT = THREE.RepeatWrapping;
  map.repeat.set(3, 3);

  const bumpMap = new THREE.CanvasTexture(cBump);
  bumpMap.wrapS = THREE.RepeatWrapping;
  bumpMap.wrapT = THREE.RepeatWrapping;
  bumpMap.repeat.set(3, 3);

  return { map, bumpMap };
}

/**
 * Composite 5-part procedural ballpoint pen (barrel, grip, chrome clip, cone tip, clicker).
 */
function buildProceduralPen(accentHex: number): THREE.Group {
  const g = new THREE.Group();
  const barrelMat = new THREE.MeshStandardMaterial({ color: accentHex, roughness: 0.35, metalness: 0.12 });
  const gripMat = new THREE.MeshStandardMaterial({ color: 0x1e293b, roughness: 0.85, metalness: 0.05 });
  const chromeMat = new THREE.MeshStandardMaterial({ color: 0xd4dbe3, roughness: 0.18, metalness: 0.88 });

  const barrel = new THREE.Mesh(new THREE.CylinderGeometry(0.028, 0.028, 0.72, 16), barrelMat);
  barrel.rotation.z = Math.PI / 2;
  barrel.position.set(0, 0.028, 0);
  g.add(barrel);

  const grip = new THREE.Mesh(new THREE.CylinderGeometry(0.031, 0.03, 0.2, 16), gripMat);
  grip.rotation.z = Math.PI / 2;
  grip.position.set(0.24, 0.028, 0);
  g.add(grip);

  const cone = new THREE.Mesh(new THREE.ConeGeometry(0.028, 0.11, 16), chromeMat);
  cone.rotation.z = -Math.PI / 2;
  cone.position.set(0.4, 0.028, 0);
  g.add(cone);

  const clicker = new THREE.Mesh(new THREE.CylinderGeometry(0.018, 0.02, 0.07, 14), chromeMat);
  clicker.rotation.z = Math.PI / 2;
  clicker.position.set(-0.39, 0.028, 0);
  g.add(clicker);

  const clip = new THREE.Mesh(new THREE.BoxGeometry(0.26, 0.012, 0.018), chromeMat);
  clip.position.set(-0.2, 0.06, 0);
  g.add(clip);

  return g;
}

/**
 * Composite 4-part ceramic coffee coaster & cup rim placed near desk corner.
 */
function buildDeskCoasterCup(): THREE.Group {
  const g = new THREE.Group();
  const coaster = new THREE.Mesh(
    new THREE.CylinderGeometry(0.32, 0.33, 0.022, 24),
    new THREE.MeshStandardMaterial({ color: 0x6b4f3a, roughness: 0.88, metalness: 0.02 })
  );
  coaster.position.y = 0.011;
  g.add(coaster);

  const mugBody = new THREE.Mesh(
    new THREE.CylinderGeometry(0.24, 0.21, 0.34, 24),
    new THREE.MeshStandardMaterial({ color: 0xe7e5e4, roughness: 0.24, metalness: 0.05 })
  );
  mugBody.position.y = 0.19;
  g.add(mugBody);

  const coffee = new THREE.Mesh(
    new THREE.CircleGeometry(0.21, 24),
    new THREE.MeshStandardMaterial({ color: 0x2c1b12, roughness: 0.12, metalness: 0.08 })
  );
  coffee.rotation.x = -Math.PI / 2;
  coffee.position.y = 0.352;
  g.add(coffee);

  const handle = new THREE.Mesh(
    new THREE.TorusGeometry(0.09, 0.024, 10, 18, Math.PI),
    new THREE.MeshStandardMaterial({ color: 0xe7e5e4, roughness: 0.24, metalness: 0.05 })
  );
  handle.rotation.z = -Math.PI / 2;
  handle.position.set(0.23, 0.19, 0);
  g.add(handle);

  return g;
}

/**
 * Composite 3-part articulated thumb/finger occluding the edge of the paper.
 */
function buildFingerOccluder(params: Photo3DParams): THREE.Group {
  const g = new THREE.Group();
  const skinMat = new THREE.MeshStandardMaterial({ color: 0xc99374, roughness: 0.68, metalness: 0.02 });
  const nailMat = new THREE.MeshStandardMaterial({ color: 0xe5c1b0, roughness: 0.25, metalness: 0.05 });

  const phalanx = new THREE.Mesh(new THREE.CapsuleGeometry(0.115, 0.34, 10, 16), skinMat);
  phalanx.rotation.z = Math.PI / 2;
  phalanx.scale.set(1, 1, 0.72);
  g.add(phalanx);

  const tip = new THREE.Mesh(new THREE.SphereGeometry(0.11, 16, 14), skinMat);
  tip.position.set(0.18, 0, 0);
  tip.scale.set(1.1, 0.72, 0.92);
  g.add(tip);

  const nail = new THREE.Mesh(new THREE.CylinderGeometry(0.072, 0.078, 0.015, 16), nailMat);
  nail.position.set(0.17, 0.072, 0);
  nail.scale.set(1.1, 1, 0.85);
  g.add(nail);

  const sideSign = params.fingerSide === 'left' ? -1 : 1;
  const uEdge = params.fingerSide === 'left' ? 0.05 : 0.95;
  const pt = paperSurfacePoint(uEdge, params.fingerV, params);
  const worldZ = -pt.y; // after -90 deg X rotation, local Y -> world -Z
  const worldY = pt.z + 0.085;
  const worldX = pt.x + sideSign * 0.14;

  g.position.set(worldX, worldY, worldZ);
  g.rotation.y = params.fingerSide === 'left' ? 0.18 : Math.PI - 0.18;
  return g;
}

/**
 * Builds deformed paper BufferGeometry whose vertices EXACTLY match `paperSurfacePoint(u, v, params)`.
 */
export function buildDeformedPaperGeometry(params: Photo3DParams, segX = 48, segY = 64): THREE.PlaneGeometry {
  const geo = new THREE.PlaneGeometry(params.paperWidthWorld, params.paperHeightWorld, segX, segY);
  const pos = geo.attributes.position;
  const uvAttr = geo.attributes.uv;

  for (let i = 0; i < pos.count; i++) {
    const u = uvAttr.getX(i);
    const vThree = uvAttr.getY(i);
    const vImage = 1 - vThree; // top-down image V
    const pt = paperSurfacePoint(u, vImage, params);
    pos.setXYZ(i, pt.x, pt.y, pt.z);
  }
  pos.needsUpdate = true;
  geo.computeVertexNormals();
  return geo;
}

export interface ThreeCaptureRig {
  scene: THREE.Scene;
  camera: THREE.PerspectiveCamera;
  paperMesh: THREE.Mesh;
  paperWorldMatrix: THREE.Matrix4;
  paperTexture: THREE.Texture;
  updateParams: (nextParams: Photo3DParams) => void;
  dispose: () => void;
}

/**
 * Creates a complete PBR Three.js capture scene with desk, lighting, RoomEnvironment,
 * clutter props, optional finger occluder, and deformed UV-mapped document sheet.
 */
export function createThreeCaptureRig(
  renderer: THREE.WebGLRenderer,
  pageImage: HTMLImageElement | HTMLCanvasElement,
  initialParams: Photo3DParams,
  isSoftwareGl: boolean
): ThreeCaptureRig {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x1f242c);

  const pmrem = new THREE.PMREMGenerator(renderer);
  const envTex = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environment = envTex;
  pmrem.dispose();

  const { camera, paperWorldMatrix } = buildPhoto3DCameraAndMatrix(initialParams);

  const initSpecOp = initialParams.spectrify ? computeSpectralProjectionOperator(initialParams.spectrify) : null;

  // Calibrated natural overhead lighting (or physically-grounded Spectrify illuminant SPD tint)
  const hemi = new THREE.HemisphereLight(initSpecOp ? initSpecOp.fillLightHex : 0xf8fafc, 0x3b3228, 0.36);
  scene.add(hemi);

  const keyLight = new THREE.DirectionalLight(initSpecOp ? initSpecOp.keyLightHex : 0xfff9f0, 0.88);
  const shRad = THREE.MathUtils.degToRad(initialParams.shadowAngleDeg);
  keyLight.position.set(Math.cos(shRad) * 3.4, 4.4, Math.sin(shRad) * 3.0);
  if (!isSoftwareGl) {
    keyLight.castShadow = true;
    keyLight.shadow.mapSize.set(1024, 1024);
    keyLight.shadow.camera.left = -2.6;
    keyLight.shadow.camera.right = 2.6;
    keyLight.shadow.camera.top = 2.6;
    keyLight.shadow.camera.bottom = -2.6;
    keyLight.shadow.bias = -0.0005;
  }
  scene.add(keyLight);

  const fillLight = new THREE.DirectionalLight(initSpecOp ? initSpecOp.fillLightHex : 0xe0ecff, 0.22);
  fillLight.position.set(-2.5, 2.8, -2.0);
  scene.add(fillLight);

  // Desk surface
  const maxAniso = Math.min(8, renderer.capabilities.getMaxAnisotropy() || 1);
  let deskTex = createDeskTextures(initialParams.deskTheme, initialParams.clutterSeed);
  deskTex.map.anisotropy = maxAniso;
  const deskMat = new THREE.MeshStandardMaterial({
    color: 0xffffff,
    map: deskTex.map,
    bumpMap: deskTex.bumpMap,
    bumpScale: 0.015,
    roughness: 0.8,
    metalness: 0.04,
    envMapIntensity: 0.45,
  });
  const deskMesh = new THREE.Mesh(new THREE.PlaneGeometry(14, 14, 1, 1), deskMat);
  deskMesh.rotation.x = -Math.PI / 2;
  deskMesh.position.y = -0.002;
  deskMesh.receiveShadow = !isSoftwareGl;
  scene.add(deskMesh);

  // Contact shadow disc under paper
  const contactCanvas = document.createElement('canvas');
  contactCanvas.width = 128;
  contactCanvas.height = 128;
  const cCtx = contactCanvas.getContext('2d')!;
  const grad = cCtx.createRadialGradient(64, 64, 18, 64, 64, 64);
  grad.addColorStop(0, 'rgba(0,0,0,0.42)');
  grad.addColorStop(0.75, 'rgba(0,0,0,0.16)');
  grad.addColorStop(1, 'rgba(0,0,0,0)');
  cCtx.fillStyle = grad;
  cCtx.fillRect(0, 0, 128, 128);
  const contactTex = new THREE.CanvasTexture(contactCanvas);
  const contactPlane = new THREE.Mesh(
    new THREE.PlaneGeometry(initialParams.paperWidthWorld * 1.12, initialParams.paperHeightWorld * 1.12),
    new THREE.MeshBasicMaterial({ map: contactTex, transparent: true, depthWrite: false, opacity: 0.65 })
  );
  contactPlane.rotation.x = -Math.PI / 2;
  contactPlane.position.y = 0.001;
  scene.add(contactPlane);

  // Procedural desk clutter props
  const propRng = new SeededRandom(initialParams.clutterSeed);
  const pen = buildProceduralPen(propRng.pick([0x1d4ed8, 0xb91c1c, 0x0f766e, 0x334155]));
  pen.position.set(initialParams.paperWidthWorld * 0.5 + 0.34, 0, propRng.float(-0.45, 0.35));
  pen.rotation.y = propRng.float(-0.5, 0.5);
  scene.add(pen);

  const cup = buildDeskCoasterCup();
  cup.position.set(-initialParams.paperWidthWorld * 0.5 - 0.52, 0, -0.78);
  scene.add(cup);

  // Page texture with physical yellowing/stains/shadow composited via multiply to preserve ink contrast
  const pageCanvas = document.createElement('canvas');
  pageCanvas.width = pageImage.width || 1230;
  pageCanvas.height = pageImage.height || 1680;
  const pCtx = pageCanvas.getContext('2d')!;

  const repaintPageTexture = (p: Photo3DParams) => {
    pCtx.save();
    pCtx.globalCompositeOperation = 'source-over';
    pCtx.clearRect(0, 0, pageCanvas.width, pageCanvas.height);
    pCtx.drawImage(pageImage, 0, 0, pageCanvas.width, pageCanvas.height);

    // When Spectrify physically-grounded rendering is enabled, project clean RGB through
    // the pre-integrated 31-band illuminant × material reflectance × camera CFA operator
    if (p.spectrify) {
      applySpectrifyAlbedoToCanvas(pageCanvas, p.spectrify);
    }

    // Multiply blend preserves dark ink contrast while realistically tinting paper stock
    pCtx.globalCompositeOperation = 'multiply';

    // Aged paper yellowing tint
    if (p.agedYellowing > 0.01) {
      const a = Math.min(0.45, p.agedYellowing * 1.6);
      const r = Math.round(255 - a * 18);
      const g = Math.round(255 - a * 34);
      const b = Math.round(255 - a * 82);
      pCtx.fillStyle = `rgb(${r}, ${g}, ${b})`;
      pCtx.fillRect(0, 0, pageCanvas.width, pageCanvas.height);
    }

    // Coffee/water ring stain
    if (p.stainEnabled) {
      const sx = p.stainU * pageCanvas.width;
      const sy = p.stainV * pageCanvas.height;
      const sr = p.stainRadius * Math.min(pageCanvas.width, pageCanvas.height);
      const sg = pCtx.createRadialGradient(sx, sy, sr * 0.65, sx, sy, sr);
      sg.addColorStop(0, 'rgba(246, 236, 222, 1)');
      sg.addColorStop(0.84, 'rgba(214, 186, 152, 1)');
      sg.addColorStop(1, 'rgba(255, 255, 255, 1)');
      pCtx.fillStyle = sg;
      pCtx.beginPath();
      pCtx.arc(sx, sy, sr, 0, Math.PI * 2);
      pCtx.fill();
    }

    // Photographer shadow wedge cast across sheet (darkens paper & ink proportionally)
    if (p.shadowStrength > 0.01) {
      const rad = (p.shadowAngleDeg * Math.PI) / 180;
      const x1 = pageCanvas.width * (0.5 - Math.cos(rad) * 0.72);
      const y1 = pageCanvas.height * (0.5 - Math.sin(rad) * 0.72);
      const x2 = pageCanvas.width * (0.5 + Math.cos(rad) * 0.72);
      const y2 = pageCanvas.height * (0.5 + Math.sin(rad) * 0.72);
      const shg = pCtx.createLinearGradient(x1, y1, x2, y2);
      const dark = Math.round(255 * (1 - Math.min(0.32, p.shadowStrength * 0.72)));
      const mid = Math.round(255 * (1 - Math.min(0.12, p.shadowStrength * 0.25)));
      shg.addColorStop(0, `rgb(${dark}, ${dark + 2}, ${Math.min(255, dark + 6)})`);
      shg.addColorStop(0.45, `rgb(${mid}, ${mid + 1}, ${Math.min(255, mid + 3)})`);
      shg.addColorStop(1, 'rgb(255, 255, 255)');
      pCtx.fillStyle = shg;
      pCtx.fillRect(0, 0, pageCanvas.width, pageCanvas.height);
    }

    // Subtle localized specular glare on glossy paper (never bleaches out ink)
    pCtx.globalCompositeOperation = 'source-over';
    if (p.glareStrength > 0.01) {
      const gx = p.glareU * pageCanvas.width;
      const gy = p.glareV * pageCanvas.height;
      const gr = Math.min(pageCanvas.width, pageCanvas.height) * 0.22;
      const gg = pCtx.createRadialGradient(gx, gy, 4, gx, gy, gr);
      gg.addColorStop(0, `rgba(255, 255, 255, ${(Math.min(0.28, p.glareStrength * 0.42)).toFixed(3)})`);
      gg.addColorStop(1, 'rgba(255, 255, 255, 0)');
      pCtx.fillStyle = gg;
      pCtx.fillRect(0, 0, pageCanvas.width, pageCanvas.height);
    }

    // Torn top-right corner cutout (transparent alpha)
    if (p.tornCorner) {
      pCtx.globalCompositeOperation = 'destination-out';
      pCtx.beginPath();
      pCtx.moveTo(pageCanvas.width * 0.87, 0);
      pCtx.lineTo(pageCanvas.width, 0);
      pCtx.lineTo(pageCanvas.width, pageCanvas.height * 0.105);
      pCtx.lineTo(pageCanvas.width * 0.94, pageCanvas.height * 0.075);
      pCtx.lineTo(pageCanvas.width * 0.90, pageCanvas.height * 0.04);
      pCtx.closePath();
      pCtx.fill();
    }
    pCtx.restore();
  };

  repaintPageTexture(initialParams);
  const paperTexture = new THREE.CanvasTexture(pageCanvas);
  paperTexture.colorSpace = THREE.SRGBColorSpace;
  // Disable mipmap blur on angled paper under SwiftShader (where maxAnisotropy=1 drops tilted text to muddy mips)
  paperTexture.generateMipmaps = false;
  paperTexture.minFilter = THREE.LinearFilter;
  paperTexture.magFilter = THREE.LinearFilter;

  const paperGeo = buildDeformedPaperGeometry(initialParams);
  const initPaperMatSpec = initialParams.spectrify ? getPaperMaterial(initialParams.spectrify.paperId) : null;
  const paperMat = new THREE.MeshPhysicalMaterial({
    color: 0xffffff,
    map: paperTexture,
    roughness: initPaperMatSpec
      ? Math.max(0.08, initPaperMatSpec.roughness * (1 - (initialParams.spectrify?.specularGlare ?? 0) * 0.25))
      : initialParams.glareStrength > 0.14
        ? 0.48
        : 0.88,
    metalness: 0.0,
    clearcoat: initPaperMatSpec ? initPaperMatSpec.specularCoat : 0.0,
    clearcoatRoughness: initPaperMatSpec ? Math.max(0.06, initPaperMatSpec.roughness * 0.6) : 0.35,
    ior: initPaperMatSpec ? initPaperMatSpec.ior : 1.47,
    envMapIntensity: initPaperMatSpec ? 0.14 + initPaperMatSpec.specularCoat * 0.36 : 0.12,
    side: THREE.DoubleSide,
    transparent: initialParams.tornCorner,
    alphaTest: 0.1,
  });

  const paperMesh = new THREE.Mesh(paperGeo, paperMat);
  paperMesh.matrixAutoUpdate = false;
  paperMesh.matrix.copy(paperWorldMatrix);
  paperMesh.updateMatrixWorld(true);
  paperMesh.castShadow = !isSoftwareGl;
  paperMesh.receiveShadow = !isSoftwareGl;
  scene.add(paperMesh);

  let fingerGroup: THREE.Group | null = null;
  if (initialParams.hasFingerOcclusion) {
    fingerGroup = buildFingerOccluder(initialParams);
    scene.add(fingerGroup);
  }

  let currentDeskTheme = initialParams.deskTheme;
  let lastTexSig = pageTextureSignature(initialParams);
  let lastFingerSig = fingerSignature(initialParams);

  const updateParams = (nextParams: Photo3DParams) => {
    const next = buildPhoto3DCameraAndMatrix(nextParams);
    camera.fov = next.camera.fov;
    camera.aspect = next.camera.aspect;
    camera.position.copy(next.camera.position);
    camera.up.copy(next.camera.up);
    camera.quaternion.copy(next.camera.quaternion);
    camera.updateProjectionMatrix();
    camera.updateMatrixWorld(true);

    paperMesh.geometry.dispose();
    paperMesh.geometry = buildDeformedPaperGeometry(nextParams);
    paperMesh.matrix.copy(next.paperWorldMatrix);
    paperMesh.updateMatrixWorld(true);
    paperWorldMatrix.copy(next.paperWorldMatrix);

    const nextPaperSpec = nextParams.spectrify ? getPaperMaterial(nextParams.spectrify.paperId) : null;
    const nextSpecOp = nextParams.spectrify ? computeSpectralProjectionOperator(nextParams.spectrify) : null;
    paperMat.roughness = nextPaperSpec
      ? Math.max(0.08, nextPaperSpec.roughness * (1 - (nextParams.spectrify?.specularGlare ?? 0) * 0.25))
      : nextParams.glareStrength > 0.15
        ? 0.34
        : 0.78;
    paperMat.clearcoat = nextPaperSpec ? nextPaperSpec.specularCoat : 0.0;
    paperMat.clearcoatRoughness = nextPaperSpec ? Math.max(0.06, nextPaperSpec.roughness * 0.6) : 0.35;
    paperMat.ior = nextPaperSpec ? nextPaperSpec.ior : 1.47;
    paperMat.envMapIntensity = nextPaperSpec ? 0.14 + nextPaperSpec.specularCoat * 0.36 : 0.12;
    paperMat.transparent = nextParams.tornCorner;

    const nextTexSig = pageTextureSignature(nextParams);
    if (nextTexSig !== lastTexSig) {
      lastTexSig = nextTexSig;
      repaintPageTexture(nextParams);
      paperTexture.needsUpdate = true;
    }

    keyLight.color.setHex(nextSpecOp ? nextSpecOp.keyLightHex : 0xfff9f0);
    fillLight.color.setHex(nextSpecOp ? nextSpecOp.fillLightHex : 0xe0ecff);
    hemi.color.setHex(nextSpecOp ? nextSpecOp.fillLightHex : 0xf8fafc);

    const sRad = THREE.MathUtils.degToRad(nextParams.shadowAngleDeg);
    keyLight.position.set(Math.cos(sRad) * 3.4, 4.4, Math.sin(sRad) * 3.0);

    if (nextParams.deskTheme !== currentDeskTheme) {
      currentDeskTheme = nextParams.deskTheme;
      deskTex.map.dispose();
      deskTex.bumpMap.dispose();
      deskTex = createDeskTextures(nextParams.deskTheme, nextParams.clutterSeed);
      deskTex.map.anisotropy = maxAniso;
      deskMat.map = deskTex.map;
      deskMat.bumpMap = deskTex.bumpMap;
      deskMat.needsUpdate = true;
    }

    const nextFingerSig = fingerSignature(nextParams);
    if (nextFingerSig !== lastFingerSig) {
      lastFingerSig = nextFingerSig;
      if (fingerGroup) {
        scene.remove(fingerGroup);
        disposeObject3D(fingerGroup);
        fingerGroup = null;
      }
      if (nextParams.hasFingerOcclusion) {
        fingerGroup = buildFingerOccluder(nextParams);
        scene.add(fingerGroup);
      }
    }
  };

  const dispose = () => {
    paperMesh.geometry.dispose();
    paperMat.dispose();
    paperTexture.dispose();
    deskMesh.geometry.dispose();
    deskMat.dispose();
    deskTex.map.dispose();
    deskTex.bumpMap.dispose();
    contactPlane.geometry.dispose();
    (contactPlane.material as THREE.Material).dispose();
    contactTex.dispose();
    disposeObject3D(pen);
    disposeObject3D(cup);
    if (fingerGroup) {
      disposeObject3D(fingerGroup);
      fingerGroup = null;
    }
    envTex.dispose();
  };

  return {
    scene,
    camera,
    paperMesh,
    paperWorldMatrix,
    paperTexture,
    updateParams,
    dispose,
  };
}
