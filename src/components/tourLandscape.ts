import * as THREE from 'three';

function createCachedTextureLoader(loader: THREE.TextureLoader, onLoad: () => void, mobile: boolean) {
  const baseCache = new Map<string, THREE.Texture>();
  const getBase = (url: string, srgb: boolean) => {
    let base = baseCache.get(url);
    if (!base) {
      base = loader.load(url, onLoad);
      base.wrapS = base.wrapT = THREE.RepeatWrapping;
      base.anisotropy = mobile ? 2 : 4;
      base.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      baseCache.set(url, base);
    }
    return base;
  };
  return (baseName: string, repeatX: number, repeatY: number, withRough = true) => {
    const instance = (suffix: string, srgb: boolean) => {
      const url = `/media/textures/${baseName}_${suffix}.webp`;
      const root = getBase(url, srgb);
      const tex = root.repeat.x === 1 && root.repeat.y === 1 ? root : root.clone();
      tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
      tex.repeat.set(repeatX, repeatY);
      tex.anisotropy = mobile ? 2 : 4;
      tex.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
      if (tex !== root) tex.needsUpdate = true;
      return tex;
    };
    const maps: { map: THREE.Texture; normalMap?: THREE.Texture; roughnessMap?: THREE.Texture } = {
      map: instance('diff', true),
    };
    if (!mobile || baseName !== 'ground') maps.normalMap = instance('nor', false);
    if (withRough && !mobile) maps.roughnessMap = instance('rough', false);
    return maps;
  };
}

function makeSkylineFacadeTexture(wallHex: string, frameHex: string, glassHex: string, cols: number, rows: number, mobile: boolean) {
  const cw = mobile ? 128 : 256;
  const ch = mobile ? 256 : 512;
  const canvas = document.createElement('canvas');
  canvas.width = cw;
  canvas.height = ch;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = wallHex;
  ctx.fillRect(0, 0, cw, ch);

  const cellW = cw / cols;
  const cellH = ch / rows;
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const x = c * cellW;
      const y = r * cellH;
      // Subtle floor slab band
      ctx.fillStyle = frameHex;
      ctx.fillRect(x, y, cellW, cellH * 0.22);
      // Glazing pane with sky reflection gradient
      const gx = x + cellW * 0.1;
      const gy = y + cellH * 0.24;
      const gw = cellW * 0.8;
      const gh = cellH * 0.68;
      const grad = ctx.createLinearGradient(gx, gy, gx, gy + gh);
      grad.addColorStop(0, glassHex);
      grad.addColorStop(0.55, '#46677a');
      grad.addColorStop(1, '#263844');
      ctx.fillStyle = grad;
      ctx.fillRect(gx, gy, gw, gh);
      // Warm occasional lit apartment bay
      if (((r * 7 + c * 13) % 11) === 0) {
        ctx.fillStyle = 'rgba(255, 214, 152, 0.35)';
        ctx.fillRect(gx + 1, gy + 1, Math.max(1, gw - 2), Math.max(1, gh - 2));
      }
    }
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  return tex;
}

// Photorealistic sunlit parkland, unobstructed 6-lane boulevard, gridded skyline towers, and PBR ground.
export function makeLandscape(onLoad: () => void, mobile = false) {
  let seed = 24218;
  const random = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  const group = new THREE.Group();
  const loader = new THREE.TextureLoader();
  const loadPbr = createCachedTextureLoader(loader, onLoad, mobile);

  const size = 1800;
  const groundMaps = loadPbr('ground', 260, 260, false);
  const terrain = new THREE.Mesh(
    new THREE.PlaneGeometry(size, size),
    new THREE.MeshStandardMaterial({
      ...groundMaps,
      color: 0x4b632f,
      roughness: 1.0,
      metalness: 0.0,
      envMapIntensity: 0.12,
      normalScale: new THREE.Vector2(1.0, 1.0),
    }),
  );
  terrain.rotation.x = -Math.PI / 2;
  terrain.position.y = -0.20;
  terrain.receiveShadow = !mobile;
  group.add(terrain);

  const pavingMaps = loadPbr('paving', 28, 22, true);
  const pavingMat = new THREE.MeshStandardMaterial({
    ...pavingMaps,
    roughness: 0.74,
    normalScale: new THREE.Vector2(0.75, 0.75),
  });
  const compoundApron = new THREE.Mesh(new THREE.PlaneGeometry(104, 78), pavingMat);
  compoundApron.rotation.x = -Math.PI / 2;
  compoundApron.position.set(0, -0.185, -2.5);
  compoundApron.receiveShadow = !mobile;
  group.add(compoundApron);

  const asphaltMaps = loadPbr('asphalt', 190, 2.2, true);
  const roadMat = new THREE.MeshStandardMaterial({
    ...asphaltMaps,
    color: 0x73757a,
    roughness: 0.80,
    normalScale: new THREE.Vector2(0.7, 0.7),
  });
  const walkMat = new THREE.MeshStandardMaterial({
    ...loadPbr('paving', 120, 3, true),
    roughness: 0.72,
    normalScale: new THREE.Vector2(0.65, 0.65),
  });
  const dashMat = new THREE.MeshStandardMaterial({ color: 0xebe6da, roughness: 0.48 });
  const darkCurbMat = new THREE.MeshStandardMaterial({ color: 0x262628, roughness: 0.68 });
  const dashGeo = new THREE.PlaneGeometry(3.2, 0.16);
  const curbGeo = new THREE.BoxGeometry(2.0, 0.26, 0.55);
  const sidewalkGeo = new THREE.PlaneGeometry(size, 15.5);
  const roadGeo = new THREE.PlaneGeometry(size, 11.7);

  const streets = [41.65, -92, 138];
  const dashPositions: [number, number, number][] = [];
  const lightCurbs: [number, number, number][] = [];
  const darkCurbs: [number, number, number][] = [];

  for (const z of streets) {
    const sidewalk = new THREE.Mesh(sidewalkGeo, walkMat);
    sidewalk.rotation.x = -Math.PI / 2;
    sidewalk.position.set(0, -0.182, z);
    sidewalk.receiveShadow = !mobile;
    group.add(sidewalk);

    const road = new THREE.Mesh(roadGeo, roadMat);
    road.rotation.x = -Math.PI / 2;
    road.position.set(0, -0.168, z);
    road.receiveShadow = !mobile;
    group.add(road);

    for (let x = -440; x < 440; x += 7) {
      dashPositions.push([x, -0.16, z - 2.7], [x, -0.16, z + 3.0]);
    }
    if (Math.abs(z - 41.65) < 1) {
      for (let x = -440; x < 440; x += 2) {
        if (Math.abs(x) < 51) continue;
        const target = (Math.floor(x / 2) & 1) === 0 ? lightCurbs : darkCurbs;
        target.push([x + 1, -0.05, 35.9], [x + 1, -0.08, 41.65]);
      }
    }
  }

  const dummy = new THREE.Object3D();
  const buildInstanced = (geo: THREE.BufferGeometry, mat: THREE.Material, pts: [number, number, number][], rx = 0, shadows = false) => {
    if (!pts.length) return;
    const inst = new THREE.InstancedMesh(geo, mat, pts.length);
    inst.receiveShadow = shadows;
    dummy.rotation.set(rx, 0, 0);
    dummy.scale.set(1, 1, 1);
    for (let i = 0; i < pts.length; i++) {
      dummy.position.set(pts[i][0], pts[i][1], pts[i][2]);
      dummy.updateMatrix();
      inst.setMatrixAt(i, dummy.matrix);
    }
    inst.instanceMatrix.needsUpdate = true;
    group.add(inst);
  };
  buildInstanced(dashGeo, dashMat, dashPositions, -Math.PI / 2, false);
  buildInstanced(curbGeo, dashMat, lightCurbs, 0, !mobile);
  buildInstanced(curbGeo, darkCurbMat, darkCurbs, 0, !mobile);

  const crossAsphalt = new THREE.MeshStandardMaterial({
    ...loadPbr('asphalt', 1.6, 110, true),
    color: 0xbcbcbd,
    roughness: 0.76,
    normalScale: new THREE.Vector2(0.7, 0.7),
  });
  const crossWalk = new THREE.MeshStandardMaterial({
    ...loadPbr('paving', 2, 120, true),
    roughness: 0.72,
  });
  const crossSwGeo = new THREE.PlaneGeometry(8.5, size);
  const crossRdGeo = new THREE.PlaneGeometry(6.2, size);
  for (const x of [-110, 110]) {
    const sw = new THREE.Mesh(crossSwGeo, crossWalk);
    sw.rotation.x = -Math.PI / 2;
    sw.position.set(x, -0.184, 0);
    sw.receiveShadow = !mobile;
    group.add(sw);

    const rd = new THREE.Mesh(crossRdGeo, crossAsphalt);
    rd.rotation.x = -Math.PI / 2;
    rd.position.set(x, -0.17, 0);
    rd.receiveShadow = !mobile;
    group.add(rd);
  }

  // Detailed multi-bay neighboring skyline architecture (white contemporary tower + terracotta block + mid-rises).
  const texWhiteGrid = makeSkylineFacadeTexture('#ece9e2', '#dad5cc', '#6d94aa', 10, 22, mobile);
  const texTerraGrid = makeSkylineFacadeTexture('#c87645', '#a95b31', '#49687a', 8, 15, mobile);
  const texStoneGrid = makeSkylineFacadeTexture('#b7bcc2', '#8f969e', '#517184', 9, 14, mobile);
  let skylineNormal: THREE.Texture | null = null;
  if (!mobile) {
    skylineNormal = loader.load('/media/textures/facade_nor.webp', onLoad);
    skylineNormal.wrapS = skylineNormal.wrapT = THREE.RepeatWrapping;
    skylineNormal.repeat.set(4, 10);
  }
  const skylineMats = [
    new THREE.MeshStandardMaterial({ map: texWhiteGrid, ...(skylineNormal ? { normalMap: skylineNormal, normalScale: new THREE.Vector2(0.45, 0.45) } : {}), roughness: 0.34, metalness: 0.18 }),
    new THREE.MeshStandardMaterial({ map: texTerraGrid, ...(skylineNormal ? { normalMap: skylineNormal, normalScale: new THREE.Vector2(0.55, 0.55) } : {}), roughness: 0.44, metalness: 0.12 }),
    new THREE.MeshStandardMaterial({ map: texStoneGrid, ...(skylineNormal ? { normalMap: skylineNormal, normalScale: new THREE.Vector2(0.50, 0.50) } : {}), roughness: 0.38, metalness: 0.20 }),
  ];
  const crownCapMat = new THREE.MeshStandardMaterial({ color: 0xd8d3c9, roughness: 0.55 });
  const skyline: [number, number, number, number, number, number][] = [
    [152, -165, 28, 62, 22, 0],
    [126, -130, 22, 42, 18, 1],
    [182, -172, 24, 40, 20, 2],
    [214, -150, 20, 32, 18, 0],
    [-156, -155, 24, 26, 18, 0],
    [-196, -168, 26, 22, 18, 1],
    [-122, -182, 22, 28, 16, 2],
    [-238, -145, 28, 20, 18, 0],
  ];
  for (const [bx, bz, bw, bh, bd, mi] of skyline) {
    const bldg = new THREE.Mesh(new THREE.BoxGeometry(bw, bh, bd), skylineMats[mi]);
    bldg.position.set(bx, bh / 2 - 0.2, bz);
    bldg.castShadow = bldg.receiveShadow = !mobile;
    group.add(bldg);

    const parapet = new THREE.Mesh(new THREE.BoxGeometry(bw + 0.6, 1.4, bd + 0.6), crownCapMat);
    parapet.position.set(bx, bh - 0.5, bz);
    group.add(parapet);
  }

  // Dense lush golden-green botanical canopy across flanks, rear, and outer foreground; keep hero camera corridor open.
  const treeBudget = mobile ? 1150 : 2850;
  const planesPerTree = mobile ? 2 : 3;
  const trees: { x: number; z: number; h: number }[] = [];
  for (let i = 0; i < treeBudget; i++) {
    const x = (random() - 0.5) * (mobile ? 760 : 900);
    const z = (random() - 0.5) * (mobile ? 720 : 860);
    if (Math.abs(x) < 56 && z > -48 && z < 49) continue;
    // Keep only the front camera corridor open while framing bottom edge and populating all flanks when orbiting.
    if (z > 47 && Math.abs(x) < 74 && z < 265) {
      if (!(z > 51 && z < 59 && Math.abs(x) < 62 && random() < 0.45)) continue;
    }
    if (streets.some(line => Math.abs(z - line) < 10.0) || [-110, 110].some(line => Math.abs(x - line) < 7.0)) continue;
    if (skyline.some(([bx, bz, bw, , bd]) => Math.abs(x - bx) < bw * 0.72 && Math.abs(z - bz) < bd * 0.72)) continue;
    const isForeground = z > 50 && Math.abs(x) < 66;
    const baseH = mobile ? 8.8 + random() * 11.2 : 7.8 + random() * 11.0;
    trees.push({ x, z, h: isForeground ? 2.4 + random() * 1.8 : baseH });
  }

  const foliage = loader.load('/media/park-tree.png', onLoad);
  foliage.colorSpace = THREE.SRGBColorSpace;
  const material = new THREE.MeshStandardMaterial({
    map: foliage,
    alphaTest: 0.38,
    side: THREE.DoubleSide,
    roughness: 0.82,
    metalness: 0.0,
    emissive: 0x2e4014,
    emissiveMap: foliage,
    emissiveIntensity: 0.28,
  });
  const canopy = new THREE.InstancedMesh(new THREE.PlaneGeometry(1, 1), material, trees.length * planesPerTree);
  canopy.receiveShadow = !mobile;
  const matrix = new THREE.Object3D();
  const color = new THREE.Color();
  for (const [i, { x, z, h }] of trees.entries()) {
    const rotation = random() * Math.PI;
    const width = h * ((mobile ? 1.32 : 1.18) + random() * 0.34);
    const warm = 0.78 + random() * 0.30;
    color.setRGB(warm * 0.90, warm * 1.00, warm * 0.56);
    for (let side = 0; side < planesPerTree; side++) {
      matrix.position.set(x, h * 0.47 - 0.2, z);
      matrix.rotation.set(0, rotation + (side * Math.PI) / planesPerTree, 0);
      matrix.scale.set(width, h, 1);
      matrix.updateMatrix();
      canopy.setMatrixAt(planesPerTree * i + side, matrix.matrix);
      canopy.setColorAt(planesPerTree * i + side, color);
    }
  }
  group.add(canopy);
  return group;
}
