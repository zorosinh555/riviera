import * as THREE from 'three';

function loadTiledPbr(
  loader: THREE.TextureLoader,
  base: string,
  repeatX: number,
  repeatY: number,
  onLoad: () => void,
  withRough = true,
) {
  const prep = (suffix: string, srgb: boolean) => {
    const tex = loader.load(`/media/textures/${base}_${suffix}.jpg`, onLoad);
    tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
    tex.repeat.set(repeatX, repeatY);
    tex.anisotropy = 8;
    tex.colorSpace = srgb ? THREE.SRGBColorSpace : THREE.NoColorSpace;
    return tex;
  };
  return withRough
    ? {
        map: prep('diff', true),
        normalMap: prep('nor', false),
        roughnessMap: prep('rough', false),
      }
    : {
        map: prep('diff', true),
        normalMap: prep('nor', false),
      };
}

function makeSkylineFacadeTexture(wallHex: string, frameHex: string, glassHex: string, cols: number, rows: number) {
  const canvas = document.createElement('canvas');
  canvas.width = 512;
  canvas.height = 1024;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = wallHex;
  ctx.fillRect(0, 0, 512, 1024);

  const cw = 512 / cols;
  const rh = 1024 / rows;
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const x = c * cw;
      const y = r * rh;
      // Subtle floor slab band
      ctx.fillStyle = frameHex;
      ctx.fillRect(x, y, cw, rh * 0.22);
      // Glazing pane with sky reflection gradient
      const gx = x + cw * 0.1;
      const gy = y + rh * 0.24;
      const gw = cw * 0.8;
      const gh = rh * 0.68;
      const grad = ctx.createLinearGradient(gx, gy, gx, gy + gh);
      grad.addColorStop(0, glassHex);
      grad.addColorStop(0.55, '#46677a');
      grad.addColorStop(1, '#263844');
      ctx.fillStyle = grad;
      ctx.fillRect(gx, gy, gw, gh);
      // Warm occasional lit apartment bay
      if (((r * 7 + c * 13) % 11) === 0) {
        ctx.fillStyle = 'rgba(255, 214, 152, 0.35)';
        ctx.fillRect(gx + 2, gy + 2, gw - 4, gh - 4);
      }
    }
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  return tex;
}

// Photorealistic sunlit parkland, unobstructed 6-lane boulevard, gridded skyline towers, and PBR ground.
export function makeLandscape(onLoad: () => void) {
  let seed = 24218;
  const random = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  const group = new THREE.Group();
  const loader = new THREE.TextureLoader();

  const size = 960;
  const groundMaps = loadTiledPbr(loader, 'ground', 150, 150, onLoad);
  const terrain = new THREE.Mesh(
    new THREE.PlaneGeometry(size, size),
    new THREE.MeshStandardMaterial({
      ...groundMaps,
      color: 0x718846,
      roughness: 0.94,
      normalScale: new THREE.Vector2(1.0, 1.0),
    }),
  );
  terrain.rotation.x = -Math.PI / 2;
  terrain.position.y = -0.20;
  terrain.receiveShadow = true;
  group.add(terrain);

  const pavingMaps = loadTiledPbr(loader, 'paving', 28, 22, onLoad);
  const pavingMat = new THREE.MeshStandardMaterial({
    ...pavingMaps,
    roughness: 0.72,
    normalScale: new THREE.Vector2(0.75, 0.75),
  });
  const compoundApron = new THREE.Mesh(new THREE.PlaneGeometry(104, 78), pavingMat);
  compoundApron.rotation.x = -Math.PI / 2;
  compoundApron.position.set(0, -0.185, -2.5);
  compoundApron.receiveShadow = true;
  group.add(compoundApron);

  const asphaltMaps = loadTiledPbr(loader, 'asphalt', 110, 2.2, onLoad);
  const roadMat = new THREE.MeshStandardMaterial({
    ...asphaltMaps,
    color: 0xbcbcbd,
    roughness: 0.76,
    normalScale: new THREE.Vector2(0.7, 0.7),
  });
  const walkMat = new THREE.MeshStandardMaterial({
    ...loadTiledPbr(loader, 'paving', 120, 3, onLoad),
    roughness: 0.72,
    normalScale: new THREE.Vector2(0.65, 0.65),
  });
  const dashMat = new THREE.MeshStandardMaterial({ color: 0xebe6da, roughness: 0.48 });
  const darkCurbMat = new THREE.MeshStandardMaterial({ color: 0x262628, roughness: 0.68 });
  const dashGeo = new THREE.PlaneGeometry(3.2, 0.16);
  const curbGeo = new THREE.BoxGeometry(2.0, 0.26, 0.55);

  const streets = [41.65, -92, 138];
  for (const z of streets) {
    const sidewalk = new THREE.Mesh(new THREE.PlaneGeometry(size, 15.5), walkMat);
    sidewalk.rotation.x = -Math.PI / 2;
    sidewalk.position.set(0, -0.182, z);
    sidewalk.receiveShadow = true;
    group.add(sidewalk);

    const road = new THREE.Mesh(new THREE.PlaneGeometry(size, 11.7), roadMat);
    road.rotation.x = -Math.PI / 2;
    road.position.set(0, -0.168, z);
    road.receiveShadow = true;
    group.add(road);

    for (let x = -440; x < 440; x += 7) {
      for (const lz of [z - 2.7, z + 3.0]) {
        const dash = new THREE.Mesh(dashGeo, dashMat);
        dash.rotation.x = -Math.PI / 2;
        dash.position.set(x, -0.16, lz);
        group.add(dash);
      }
    }
    if (Math.abs(z - 41.65) < 1) {
      for (let x = -440; x < 440; x += 2) {
        if (Math.abs(x) < 51) continue;
        const cMat = (Math.floor(x / 2) & 1) === 0 ? dashMat : darkCurbMat;
        const c1 = new THREE.Mesh(curbGeo, cMat);
        c1.position.set(x + 1, -0.05, 35.9);
        c1.receiveShadow = true;
        group.add(c1);
        const c2 = new THREE.Mesh(curbGeo, cMat);
        c2.position.set(x + 1, -0.08, 41.65);
        c2.receiveShadow = true;
        group.add(c2);
      }
    }
  }

  const crossAsphalt = new THREE.MeshStandardMaterial({
    ...loadTiledPbr(loader, 'asphalt', 1.6, 110, onLoad),
    color: 0xbcbcbd,
    roughness: 0.76,
    normalScale: new THREE.Vector2(0.7, 0.7),
  });
  const crossWalk = new THREE.MeshStandardMaterial({
    ...loadTiledPbr(loader, 'paving', 2, 120, onLoad),
    roughness: 0.72,
  });
  for (const x of [-110, 110]) {
    const sw = new THREE.Mesh(new THREE.PlaneGeometry(8.5, size), crossWalk);
    sw.rotation.x = -Math.PI / 2;
    sw.position.set(x, -0.184, 0);
    sw.receiveShadow = true;
    group.add(sw);

    const rd = new THREE.Mesh(new THREE.PlaneGeometry(6.2, size), crossAsphalt);
    rd.rotation.x = -Math.PI / 2;
    rd.position.set(x, -0.17, 0);
    rd.receiveShadow = true;
    group.add(rd);
  }

  // Detailed multi-bay neighboring skyline architecture (white contemporary tower + terracotta block + mid-rises).
  const texWhiteGrid = makeSkylineFacadeTexture('#ece9e2', '#dad5cc', '#6d94aa', 10, 22);
  const texTerraGrid = makeSkylineFacadeTexture('#c87645', '#a95b31', '#49687a', 8, 15);
  const texStoneGrid = makeSkylineFacadeTexture('#b7bcc2', '#8f969e', '#517184', 9, 14);
  const skylineMats = [
    new THREE.MeshStandardMaterial({ map: texWhiteGrid, roughness: 0.38, metalness: 0.15 }),
    new THREE.MeshStandardMaterial({ map: texTerraGrid, roughness: 0.48, metalness: 0.10 }),
    new THREE.MeshStandardMaterial({ map: texStoneGrid, roughness: 0.42, metalness: 0.18 }),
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
    bldg.castShadow = bldg.receiveShadow = true;
    group.add(bldg);

    const parapet = new THREE.Mesh(new THREE.BoxGeometry(bw + 0.6, 1.4, bd + 0.6), crownCapMat);
    parapet.position.set(bx, bh - 0.5, bz);
    group.add(parapet);
  }

  // Dense lush golden-green botanical canopy on flanks & deep rear; clean unobstructed boulevard in front.
  const trees: { x: number; z: number; h: number }[] = [];
  for (let i = 0; i < 6200; i++) {
    const x = (random() - 0.5) * 760;
    const z = (random() - 0.5) * 720;
    if (Math.abs(x) < 56 && z > -48 && z < 49) continue;
    // Keep camera-to-boulevard sightline completely open while framing the very bottom edge neatly
    if (z > 47 && Math.abs(x) < 320) {
      if (!(z > 52 && z < 60 && random() < 0.42)) continue;
    }
    if (streets.some(line => Math.abs(z - line) < 10.0) || [-110, 110].some(line => Math.abs(x - line) < 7.0)) continue;
    if (skyline.some(([bx, bz, bw, , bd]) => Math.abs(x - bx) < bw * 0.72 && Math.abs(z - bz) < bd * 0.72)) continue;
    const isForeground = z > 50;
    trees.push({ x, z, h: isForeground ? 2.4 + random() * 1.8 : 7.0 + random() * 10.5 });
  }

  const foliage = loader.load('/media/park-tree.png', onLoad);
  foliage.colorSpace = THREE.SRGBColorSpace;
  const material = new THREE.MeshLambertMaterial({
    map: foliage,
    alphaTest: 0.36,
    side: THREE.DoubleSide,
    emissive: 0x3b501c,
    emissiveMap: foliage,
    emissiveIntensity: 0.36,
  });
  const canopy = new THREE.InstancedMesh(new THREE.PlaneGeometry(1, 1), material, trees.length * 2);
  canopy.receiveShadow = true;
  const matrix = new THREE.Object3D();
  const color = new THREE.Color();
  for (const [i, { x, z, h }] of trees.entries()) {
    const rotation = random() * Math.PI;
    const width = h * (1.05 + random() * 0.35);
    const warm = 0.80 + random() * 0.28;
    color.setRGB(warm * 0.96, warm * 1.05, warm * 0.65);
    for (let side = 0; side < 2; side++) {
      matrix.position.set(x, h * 0.47 - 0.2, z);
      matrix.rotation.set(0, rotation + side * Math.PI / 2, 0);
      matrix.scale.set(width, h, 1);
      matrix.updateMatrix();
      canopy.setMatrixAt(2 * i + side, matrix.matrix);
      canopy.setColorAt(2 * i + side, color);
    }
  }
  group.add(canopy);
  return group;
}
