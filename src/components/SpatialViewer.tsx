import { canStand, type Navigation } from './walkNavigation';
import { applyMarbleWallReflections } from './marbleWalls';
import { marbleReflection, marbleWallMirror } from './marbleReflection';
import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { Reflector } from 'three/addons/objects/Reflector.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { TOUR_ROOMS } from '../data/roomTourData';
import { makeLandscape } from './tourLandscape';
import { TOTAL_FLOORS } from '../data/buildingData';

THREE.Cache.enabled = true;

export type SpatialMode = 'overview' | 'tower' | 'plan' | 'walk' | 'roof';
export interface SpatialViewerProps {
  mode: SpatialMode;
  floor: number;
  floorDive?: { floor: number; key: number } | null;
  roomDive?: { id: string; key: number } | null;
  roomEntry: {id:string};
  initialRoom: string;
  onWalkIntoRoom: (id:string)=>void;
  paused: boolean;
  onFloorSelect: (floor: number) => void;
  onRoomSelect: (roomId: string) => void;
  onReady?: () => void;
  onWarm?: (kind: 'tower' | 'apartment') => void;
  onProgress?: (percent: number) => void;
  onError?: (message: string) => void;
}

type Point = [number, number, number];
type Room = { position: Point; target: Point; path: Point[]; bounds?: [number, number, number, number] };
type Layout = { rooms: Record<string, Room>; floorPitch: number };
type Orbit = { angle: number; pitch: number; radius: number; height: number };
const limit = THREE.MathUtils.clamp;

function releaseTree(root: THREE.Object3D) {
  const geometries = new Set<THREE.BufferGeometry>();
  const materials = new Set<THREE.Material>();
  const textures = new Set<THREE.Texture>();
  root.traverse(node => {
    const mesh = node as THREE.Mesh;
    if (!mesh.isMesh) return;
    geometries.add(mesh.geometry);
    for (const material of [mesh.material].flat()) {
      materials.add(material);
      for (const value of Object.values(material)) if (value instanceof THREE.Texture) textures.add(value);
    }
  });
  geometries.forEach(g => g.dispose());
  materials.forEach(m => m.dispose());
  textures.forEach(t => t.dispose());
}

// Luminous golden-hour sky dome blended smoothly into distant atmospheric horizon.
function makeBackdrop(onLoad: () => void) {
  const horizon = new THREE.TextureLoader().load('/media/park-horizon.jpg', onLoad);
  horizon.wrapS = THREE.MirroredRepeatWrapping;
  horizon.colorSpace = THREE.SRGBColorSpace;
  const material = new THREE.ShaderMaterial({
    side: THREE.BackSide, depthWrite: false,
    uniforms: { horizon: { value: horizon }, elevation: { value: 0 } },
    vertexShader: `varying vec3 direction;
      void main() { direction=position; gl_Position=projectionMatrix * modelViewMatrix * vec4(position,1.); }`,
    fragmentShader: `varying vec3 direction; uniform sampler2D horizon; uniform float elevation;
      void main() {
        vec3 d=normalize(direction);
        float y=d.y+elevation;
        vec3 zenith=vec3(.09,.31,.68);
        vec3 midSky=vec3(.42,.67,.92);
        vec3 horSky=vec3(.86,.89,.93);
        vec3 sky=mix(horSky,midSky,smoothstep(-.01,.20,y));
        sky=mix(sky,zenith,smoothstep(.16,.78,y));
        vec3 sunDir=normalize(vec3(-.78,.24,.48));
        float sunDot=max(dot(d,sunDir),0.);
        sky+=vec3(1.,.74,.40)*pow(sunDot,4.2)*.42;
        sky+=vec3(1.,.90,.72)*pow(sunDot,30.)*.68;
        gl_FragColor=vec4(sky,1.);
        #include <colorspace_fragment>
      }`,
  });
  const dome = new THREE.Mesh(new THREE.SphereGeometry(720, 48, 24), material);
  dome.renderOrder = -10;
  return { dome, material, horizon };
}

export function SpatialViewer(props: SpatialViewerProps) {
  const mount = useRef<HTMLDivElement>(null);
  const veil = useRef<HTMLDivElement>(null);
  const live = useRef(props);
  live.current = props;
  const synchronize = useRef<() => void>(() => {});
  const [failure, setFailure] = useState('');
  const [roomHint, setRoomHint] = useState('');
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const host = mount.current!;
    const setVeil = (alpha: number) => {
      if (veil.current) veil.current.style.opacity = String(THREE.MathUtils.clamp(alpha, 0, 1));
    };
    const showHint = (label: string) => setRoomHint(prev => (prev === label ? prev : label));
    let disposed = false;
    function fail(message: string) {
      if (disposed) return;
      setFailure(message);
      live.current.onError?.(message);
    }
    const mobile = matchMedia('(pointer: coarse)').matches || host.clientWidth < 800;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: false,
        powerPreference: mobile ? 'default' : 'high-performance',
      });
    } catch {
      fail('3D rendering is unavailable on this device.');
      return;
    }
    const pixelBudget = mobile ? 1.15 : 1.5;
    renderer.setPixelRatio(Math.min(devicePixelRatio, pixelBudget));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.08;
    renderer.shadowMap.enabled = !mobile;
    renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    renderer.shadowMap.autoUpdate = false;
    const maxAnisotropy = Math.min(mobile ? 2 : 4, renderer.capabilities.getMaxAnisotropy());
    const canvas = renderer.domElement;
    Object.assign(canvas.style, { display: 'block', width: '100%', height: '100%', touchAction: 'none', cursor: 'grab', opacity: '0' });
    canvas.tabIndex = 0;
    canvas.setAttribute('aria-label', 'Interactive three-dimensional property. Drag to look around. Use WASD to walk inside. Scroll to zoom outside.');
    host.prepend(canvas);

    const camera = new THREE.PerspectiveCamera(42, 1, .065, 1100);
    const scene = new THREE.Scene();
    const ambient = new THREE.HemisphereLight(0x9bc4f4, 0x7b664d, 0.82);
    const sun = new THREE.DirectionalLight(0xffdca8, 3.85);
    sun.castShadow = !mobile;
    const shadowSize = Math.min(1024, renderer.capabilities.maxTextureSize);
    sun.shadow.mapSize.set(shadowSize, shadowSize);
    sun.shadow.bias = -.00045;
    sun.shadow.normalBias = .028;
    scene.add(ambient, sun, sun.target);
    const pmrem = new THREE.PMREMGenerator(renderer);
    let studioEnv: THREE.WebGLRenderTarget | undefined;
    function getStudioEnv() {
      if (!studioEnv) {
        const studio = new RoomEnvironment();
        studioEnv = pmrem.fromScene(studio, .045);
        studio.dispose();
      }
      return studioEnv;
    }
    scene.environmentIntensity = .44;
    let daylight: THREE.WebGLRenderTarget | undefined;
    new HDRLoader().load(
      '/media/exterior-sky.hdr',
      hdr => {
        if (!disposed) {
          hdr.mapping = THREE.EquirectangularReflectionMapping;
          daylight = pmrem.fromEquirectangular(hdr);
          if (mode === 'overview' || mode === 'tower' || mode === 'roof') scene.environment = daylight.texture;
          dirty = true;
        }
        hdr.dispose();
      },
      undefined,
      () => {
        if (!disposed && !daylight && (mode === 'overview' || mode === 'tower' || mode === 'roof')) {
          scene.environment = getStudioEnv().texture;
          dirty = true;
        }
      },
    );
    const roomLights = [0,1,2,3,4,5].map(() => {
      const light = new THREE.PointLight(0xfff1de, 1.0, 9.0, 1.0);
      scene.add(light);
      return light;
    });

    let dirty = true;
    const wake = () => { dirty = true; };
    let interiorProbe: THREE.WebGLRenderTarget | undefined;
    let probeRequested=false;
    function loadInteriorProbe() {
      if(probeRequested) return;
      probeRequested=true;
      new THREE.TextureLoader().load('/media/marble-room-light.webp',texture=>{
        if(!disposed) {
          texture.colorSpace=THREE.SRGBColorSpace;
          texture.mapping=THREE.EquirectangularReflectionMapping;
          interiorProbe=pmrem.fromEquirectangular(texture);
          if(mode==='walk') scene.environment=interiorProbe.texture;
          wake();
        }
        texture.dispose();
      });
    }
    let floorReflection: Reflector | undefined;
    let wallMirror: ReturnType<typeof marbleWallMirror> | undefined;
    let wallAtlas: THREE.Texture | undefined;
    let floorStoneMesh: THREE.Mesh | undefined;
    let wallStoneMesh: THREE.Mesh | undefined;
    let mirrorsBuilt = false;
    function ensureWalkMirrors() {
      if (mirrorsBuilt || mobile || disposed) return;
      mirrorsBuilt = true;
      if (floorStoneMesh) {
        floorReflection = marbleReflection(floorStoneMesh, camera);
        apartment.add(floorReflection);
      }
      if (wallStoneMesh && layout) {
        wallMirror = marbleWallMirror(wallStoneMesh, camera);
        wallMirror.surface.visible = false;
        apartment.add(wallMirror.surface);
        wallAtlas = new THREE.TextureLoader().load('/media/marble-wall-reflections.webp', wake);
        applyMarbleWallReflections(wallStoneMesh.material as THREE.MeshPhysicalMaterial, wallAtlas, layout.rooms);
      }
    }
    let landscape: THREE.Group | undefined;
    const sky = makeBackdrop(wake);
    scene.add(sky.dome);
    const ground = new THREE.Mesh(new THREE.PlaneGeometry(1700, 1700), new THREE.MeshStandardMaterial({color: 0x697469, roughness: 1}));
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -.3;
    ground.receiveShadow = true;
    scene.add(ground);

    const bandMat = new THREE.MeshBasicMaterial({
      color: 0xffcb76, transparent: true, opacity: 0, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1,
    });
    const bandEdgeMat = new THREE.LineBasicMaterial({ color: 0xffdf9e, transparent: true, opacity: 0 });
    const band = new THREE.Mesh(new THREE.BoxGeometry(68.8, 2.55, 44.8), bandMat);
    const outline = new THREE.LineSegments(new THREE.EdgesGeometry(band.geometry), bandEdgeMat);
    band.add(outline);
    band.visible = false;
    scene.add(band);
    const loader = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
    const tower = new THREE.Group();
    const apartment = new THREE.Group();
    scene.add(tower, apartment);
    const roomHiFillMat = new THREE.MeshBasicMaterial({ color: 0xffe0a3, transparent: true, opacity: 0, depthWrite: false, side: THREE.DoubleSide });
    const roomHiEdgeMat = new THREE.LineBasicMaterial({ color: 0xf4cc78, transparent: true, opacity: 0 });
    const roomHiFill = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), roomHiFillMat);
    roomHiFill.rotation.x = -Math.PI / 2;
    const roomHiEdges = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(1, .05, 1)), roomHiEdgeMat);
    const roomHi = new THREE.Group();
    roomHi.add(roomHiFill, roomHiEdges);
    roomHi.position.y = .04;
    roomHi.visible = false;
    apartment.add(roomHi);
    const planBgColor = new THREE.Color(0xd3cec3);
    let layout: Layout | undefined;
    let ids: string[] = [];
    let fixtures: THREE.Vector3[] = [];
    let navigation: Navigation | undefined;
    const requests = new Map<string, Promise<void>>();
    const ceilings: THREE.Object3D[] = [];
    const roomOrder = TOUR_ROOMS.map(room => room.id);
    const roomNameById = Object.fromEntries(TOUR_ROOMS.map(r => [r.id, r.name]));
    const abort = new AbortController();
    let mode: SpatialMode | undefined;
    let loaded = false;
    let towerReady = false;
    let apartmentReady = false;
    let warmRendered = false;
    let revision = 0;
    let hovered: number | null = null;
    let hoveredPlanRoom: string | null = null;
    let selectedFloor = live.current.floor;
    let planFloor = live.current.floor;
    let lastRoom: string | undefined;
    let handledEntry=live.current.roomEntry;
    let goal: Orbit = { angle: .16, pitch: .14, radius: 190, height: 60 };
    let orbit = { ...goal };
    type DiveState = { floor: number; start: number; duration: number; from: Orbit; to: Orbit; preloaded: boolean };
    type CutawayState = { start: number; duration: number; from: Orbit; to: Orbit; fromY: number; fromScale: number; bgFrom: THREE.Color; fadeOutVeil: boolean };
    type LevelSwitchState = { floor: number; dir: number; start: number; outDur: number; inDur: number; phase: 'out' | 'in'; fromOrbit: Orbit; toOrbit: Orbit };
    type RoomDiveState = { id: string; start: number; duration: number; fromPos: THREE.Vector3; fromTarget: THREE.Vector3; toPos: THREE.Vector3; toTarget: THREE.Vector3 };
    let dive: DiveState | null = null;
    let cutaway: CutawayState | null = null;
    let levelSwitch: LevelSwitchState | null = null;
    let roomDive: RoomDiveState | null = null;
    let handledDiveKey = 0;
    let handledRoomDiveKey = 0;
    let seamlessPlanHandoff = false;
    let seamlessWalkHandoff = false;
    let apartmentCompiled = false;
    const bandState = { y: (selectedFloor - 1) * 3.05 + 6.32, opacity: 0, scale: 1 };
    let hiRect = { x: 0, z: 0, w: 2, d: 2, opacity: 0, ready: false };
    const held = new Set<string>();
    const velocity = new THREE.Vector2();
    const desired = new THREE.Vector2();
    const joystick = new THREE.Vector2();
    let yaw=0, tilt=0, desiredYaw=0, desiredTilt=0, stride=0;
    let stickPointer: number | undefined, stickX=0, stickY=0;
    function stopWalking() {
      held.clear(); velocity.set(0,0); joystick.set(0,0); stickPointer=undefined;
    }
    const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const lookAt = new THREE.Vector3(), position = new THREE.Vector3();
    const angles = new THREE.Euler(0,0,0,'YXZ');
    const picker = new THREE.Raycaster(), cursor = new THREE.Vector2();
    const clampFloor = (n: number) => limit(n, 1, TOTAL_FLOORS);

    function loadModel(exterior: boolean) {
      const kind = exterior ? 'tower' : 'apartment';
      const cached = requests.get(kind);
      if (cached) return cached;
      const towerUrl = mobile ? __MOBILE_TOWER_URL__ : __TOWER_URL__;
      const apartmentUrl = mobile ? __MOBILE_APARTMENT_URL__ : __APARTMENT_URL__;
      const readyDecoder = (MeshoptDecoder as { ready?: Promise<void> }).ready ?? Promise.resolve();
      const mesh = readyDecoder.then(() =>
        loader.loadAsync(exterior ? towerUrl : apartmentUrl, xhr => {
          const wantExterior = mode === 'tower' || mode === 'roof';
          const isActiveModel = (exterior && wantExterior) || (!exterior && (mode === 'plan' || mode === 'walk'));
          if (isActiveModel && xhr.lengthComputable && xhr.total > 0) {
            live.current.onProgress?.(Math.min(99, Math.round((xhr.loaded / xhr.total) * 100)));
          }
        }),
      ).then(gltf => {
        if (disposed) { releaseTree(gltf.scene); return; }
        gltf.scene.traverse(node => {
          if (/ceiling/i.test(node.name)) ceilings.push(node);
          const meshNode = node as THREE.Mesh;
          if (meshNode.isMesh) {
            meshNode.castShadow = meshNode.receiveShadow = !mobile;
            const mats = [meshNode.material].flat();
            if (exterior && mats.some(m => m && /Glass|Balustrade|Leaf/i.test(m.name || ''))) {
              meshNode.castShadow = false;
            }
            for (const mat of mats) {
              if (!mat) continue;
              for (const val of Object.values(mat)) {
                if (val instanceof THREE.Texture) val.anisotropy = maxAnisotropy;
              }
              const std = mat as THREE.MeshPhysicalMaterial;
              if (!std.isMeshStandardMaterial) continue;
              const nm = mat.name || '';
              if (meshNode.name.includes(' - ')) std.side = THREE.DoubleSide;
              if (/Ceiling cove light|Soft light/i.test(nm)) {
                std.emissiveIntensity = Math.min(std.emissiveIntensity ?? 1.0, 1.05);
              } else if (/Polished marble|Foyer marble|Bath marble/i.test(nm)) {
                std.envMapIntensity = 0.42;
                std.clearcoat = Math.min(std.clearcoat ?? 0.16, 0.16);
                std.clearcoatRoughness = Math.max(std.clearcoatRoughness ?? 0.12, 0.12);
                std.normalScale?.set(0.75, 0.75);
              } else if (/Smoked marble|Travertine/i.test(nm)) {
                std.envMapIntensity = 0.72;
                std.normalScale?.set(0.8, 0.8);
              } else if (/Walnut|Oak|Terrace deck/i.test(nm)) {
                std.envMapIntensity = 0.82;
                std.normalScale?.set(0.85, 0.85);
              } else if (/linen|velvet|textile|rug/i.test(nm)) {
                std.envMapIntensity = 0.65;
                std.roughness = Math.max(std.roughness, 0.88);
                std.side = THREE.DoubleSide;
                if (/Ivory linen/i.test(nm)) {
                  std.emissive.setHex(0x28231c);
                  std.emissiveIntensity = 0.08;
                }
              } else if (/Brushed steel|Brass|Fluted bronze|PH_Bronze/i.test(nm)) {
                std.envMapIntensity = 1.60;
              } else if (/Glass|Balustrade/i.test(nm)) {
                std.envMapIntensity = 1.72;
                std.roughness = Math.min(std.roughness, 0.04);
                std.clearcoat = 1.0;
                std.clearcoatRoughness = 0.025;
                std.ior = 1.52;
              } else if (/PH_Limestone_Pier/i.test(nm)) {
                std.color.setHex(0xffffff);
                std.envMapIntensity = 0.45;
                std.normalScale?.set(1.20, 1.20);
              } else if (/PH_Cream_Spine/i.test(nm)) {
                std.color.setHex(0xffffff);
                std.envMapIntensity = 0.45;
                std.normalScale?.set(1.0, 1.0);
              } else if (/PH_Timber_Soffit/i.test(nm)) {
                std.color.setHex(0xffffff);
                std.envMapIntensity = 0.85;
                std.emissive.setHex(0x7c3b0e);
                std.emissiveIntensity = 0.36;
              } else if (/PH_Timber_Dark/i.test(nm)) {
                std.color.setHex(0xffffff);
                std.envMapIntensity = 0.65;
              } else if (/PH_Charcoal_Cladding/i.test(nm)) {
                std.color.setHex(0xffffff);
                std.envMapIntensity = 0.72;
                std.normalScale?.set(1.10, 1.10);
              } else if (/Occupied apartments beyond glazing/i.test(nm)) {
                std.emissiveIntensity = 0.40;
                std.roughness = 0.85;
              } else if (/PH_Leaf_/i.test(nm)) {
                std.alphaTest = 0.35;
                std.transparent = false;
                std.side = THREE.DoubleSide;
                std.roughness = 0.66;
                std.envMapIntensity = 0.68;
              } else if (/PH_Car_White/i.test(nm)) {
                std.color.setHex(0xffffff);
                std.roughness = 0.08;
                std.clearcoat = 1.0;
                std.envMapIntensity = 1.65;
              } else if (/PH_Car_Silver/i.test(nm)) {
                std.roughness = 0.12;
                std.metalness = 0.88;
                std.clearcoat = 1.0;
                std.envMapIntensity = 1.85;
              }
            }
          }
        });
        (exterior ? tower : apartment).add(gltf.scene);
        if(!exterior) {
          const stone=gltf.scene.getObjectByName('Polished_marble_floor') || gltf.scene.children.find(n=>
            (n as THREE.Mesh).material?.name==='Polished marble floor');
          if(stone && (stone as THREE.Mesh).isMesh) floorStoneMesh = stone as THREE.Mesh;
        }
      });
      const data = exterior ? Promise.resolve() : fetch('/models/rooms.json', {signal: abort.signal}).then(async response => {
        if (!response.ok) throw new Error('Missing layout');
        const json: Layout = await response.json();
        if (disposed) return;
        layout = json;
        ids = roomOrder.filter(id => json.rooms[id]);
        if (!ids.length) throw new Error('Missing room cameras');
        fixtures = ids.flatMap(id => {
          const b = json.rooms[id].bounds;
          return b && id !== 'terrace' ? [new THREE.Vector3((b[0]+b[2])/2,2.46,(b[1]+b[3])/2)] : [];
        });
        const nav=await fetch('/models/navigation.json',{signal:abort.signal});
        if (!nav.ok) throw new Error('Missing walking surfaces');
        navigation=await nav.json();
      });
      const request=Promise.all([mesh,data]).then(()=>{
        if(disposed) return;
        if(exterior) {
          towerReady = true;
          live.current.onWarm?.('tower');
          return;
        }
        apartmentReady = true;
        live.current.onWarm?.('apartment');
        if(!layout) return;
        const walls=apartment.getObjectByName('Polished_marble_walls') as THREE.Mesh | undefined;
        if(walls) wallStoneMesh = walls;
        if(mode === 'walk') ensureWalkMirrors();
      });
      requests.set(kind, request);
      return request;
    }

    let prewarmStarted = false;
    let prewarmTimer = 0;
    function prewarmFloorPlan() {
      if (prewarmStarted || disposed) return;
      prewarmStarted = true;
      loadModel(false).then(async () => {
        if (disposed || apartmentCompiled || dive || (mode !== 'tower' && mode !== 'overview')) return;
        apartmentCompiled = true;
        if (!mobile) {
          apartment.visible = true;
          try { await renderer.compileAsync(apartment, camera, scene); } catch {}
          if (!disposed && (mode === 'tower' || mode === 'roof' || mode === 'overview')) apartment.visible = false;
        }
        if (mode !== 'overview') wake();
      }).catch(() => {});
    }

    function resetOrbit() {
      const aspect = camera.aspect;
      const narrow = Math.max(1, 1 / aspect);
      if (mode === 'plan') goal = {angle: .02, pitch: .72, radius: Math.max(29, 38 / aspect), height: .4};
      else if (mode === 'roof') goal = {angle: .52, pitch: .55, radius: Math.max(88, 66 * narrow), height: 106};
      else goal = {angle: .14, pitch: .035, radius: Math.max(232, 34 + 172 / aspect), height: 50};
      orbit = {...goal};
    }

    function startPlanReveal(bgFrom = 0xbec0ba, fromAngle = -.06, fromPitch = .36, fadeOutVeil = false) {
      if (reduced) { setVeil(0); return; }
      const aspect = camera.aspect;
      const from = { angle: fromAngle, pitch: fromPitch, radius: Math.max(24, 30 / aspect), height: -.05 };
      const to = { angle: .02, pitch: .72, radius: Math.max(29, 38 / aspect), height: .4 };
      cutaway = { start: performance.now(), duration: 380, from, to, fromY: -.42, fromScale: .96, bgFrom: new THREE.Color(bgFrom), fadeOutVeil };
      orbit = { ...from };
      goal = { ...to };
      apartment.position.set(0, -.42, 0);
      apartment.scale.setScalar(.96);
      scene.background = cutaway.bgFrom.clone();
      dirty = true;
    }

    function startDive(n: number) {
      if (reduced) { live.current.onFloorSelect(n); return; }
      const floorY = (n - 1) * 3.05 + 6.32;
      const startAngle = Math.atan2(Math.sin(orbit.angle), Math.cos(orbit.angle));
      const toRadius = Math.max(35, 42 / Math.min(camera.aspect, 1.35));
      hovered = n;
      selectedFloor = n;
      planFloor = n;
      if (bandState.opacity < 0.05) bandState.y = floorY;
      dive = {
        floor: n,
        start: performance.now(),
        duration: 430,
        from: { ...orbit, angle: startAngle },
        to: { angle: 0, pitch: .15, radius: toRadius, height: floorY },
        preloaded: apartmentReady,
      };
      if (!apartmentReady) {
        loadModel(false).then(() => {
          if (dive) dive.preloaded = true;
          wake();
        }).catch(() => { if (dive) dive.preloaded = true; wake(); });
      }
      dirty = true;
    }

    function startLevelSwitch(n: number) {
      if (reduced) { planFloor = n; return; }
      const dir = n >= planFloor ? 1 : -1;
      planFloor = n;
      const curAngle = Math.atan2(Math.sin(orbit.angle), Math.cos(orbit.angle));
      const aspect = camera.aspect;
      levelSwitch = {
        floor: n,
        dir,
        start: performance.now(),
        outDur: 105,
        inDur: 290,
        phase: 'out',
        fromOrbit: { ...orbit, angle: curAngle },
        toOrbit: { angle: curAngle * .35, pitch: .72, radius: Math.max(29, 38 / aspect), height: .4 },
      };
      cutaway = null;
      dirty = true;
    }

    function startRoomDive(id: string) {
      if (!layout || !layout.rooms[id] || roomDive || dive) return;
      if (reduced) { live.current.onRoomSelect(id); return; }
      const r = layout.rooms[id];
      hoveredPlanRoom = null;
      showHint('');
      roomHi.visible = false;
      cutaway = null;
      levelSwitch = null;
      apartment.position.set(0, 0, 0);
      apartment.scale.setScalar(1);
      scene.background = planBgColor.clone();
      roomDive = {
        id,
        start: performance.now(),
        duration: 540,
        fromPos: camera.position.clone(),
        fromTarget: lookAt.clone(),
        toPos: new THREE.Vector3(...r.position),
        toTarget: new THREE.Vector3(...r.target),
      };
      dirty = true;
    }

    function assignRoom(index: number) {
      if (!layout || !ids[index]) return;
      const id=ids[index], room=layout.rooms[id];
      stopWalking();
      lastRoom=id;
      camera.position.fromArray(room.position);
      camera.lookAt(...room.target);
      angles.setFromQuaternion(camera.quaternion,'YXZ');
      desiredYaw=yaw=angles.y;
      desiredTilt=tilt=angles.x;

      dirty=true;
    }

    function sync() {
      const next=live.current;
      selectedFloor=next.floor;
      if(next.paused || mode!==next.mode) {
        stopWalking();
        if(document.pointerLockElement===canvas) document.exitPointerLock();
      }
      if (mode === next.mode) {
        if (loaded && mode==='walk' && handledEntry!==next.roomEntry) {
          handledEntry=next.roomEntry;
          assignRoom(ids.indexOf(next.roomEntry.id));
        }
        if (loaded && next.floorDive && next.floorDive.key !== handledDiveKey) {
          handledDiveKey = next.floorDive.key;
          if (mode === 'tower' || mode === 'roof') startDive(next.floorDive.floor);
          else if (mode === 'plan') startLevelSwitch(next.floorDive.floor);
        }
        if (loaded && mode === 'plan' && next.roomDive && next.roomDive.key !== handledRoomDiveKey) {
          handledRoomDiveKey = next.roomDive.key;
          startRoomDive(next.roomDive.id);
        }
        dirty = true;
        return;
      }
      mode = next.mode;
      const turn = ++revision;
      const isOverview = mode === 'overview';
      const isPlanHandoff = seamlessPlanHandoff && mode === 'plan';
      const isWalkHandoff = seamlessWalkHandoff && mode === 'walk';
      seamlessPlanHandoff = false;
      seamlessWalkHandoff = false;
      dive = null;
      cutaway = null;
      levelSwitch = null;
      roomDive = null;
      hoveredPlanRoom = null;
      hiRect.opacity = 0;
      roomHi.visible = false;
      showHint('');
      band.scale.setScalar(1);
      band.visible = false;
      bandState.opacity = 0;
      bandState.scale = 1;
      bandMat.opacity = 0;
      bandEdgeMat.opacity = 0;
      apartment.position.set(0, 0, 0);
      apartment.scale.setScalar(1);
      setFailure('');
      hovered = null;
      const exterior = isOverview || mode === 'tower' || mode === 'roof';
      const alreadyLoaded = exterior ? towerReady : apartmentReady;
      loaded = alreadyLoaded;
      if (isOverview || (!alreadyLoaded && !isPlanHandoff && !isWalkHandoff)) {
        setVeil(0);
        canvas.style.opacity = '0';
      }
      scene.environment = exterior
        ? (daylight ? daylight.texture : null)
        : mode === 'walk' && interiorProbe
          ? interiorProbe.texture
          : getStudioEnv().texture;
      if(mode==='walk') loadInteriorProbe();
      scene.environmentIntensity = exterior ? 0.72 : mode === 'walk' ? 0.68 : 0.78;
      roomLights.forEach(light => { light.visible = mode === 'walk'; });
      ambient.color.setHex(exterior ? 0x8db8eb : 0xfffcf6);
      ambient.groundColor.setHex(exterior ? 0xa67e54 : 0xf2ebe0);
      ambient.intensity = exterior ? 0.62 : mode === 'walk' ? 1.05 : 0.72;
      sun.color.setHex(exterior ? 0xffd39b : 0xffe8c8);
      sun.intensity = exterior ? 3.15 : mode === 'walk' ? 1.55 : 2.15;
      renderer.toneMappingExposure = mode === 'plan' ? .82 : exterior ? .86 : .92;
      tower.visible = exterior;
      if(exterior && !landscape) {
        landscape=makeLandscape(wake, mobile);
        scene.add(landscape);
      }
      if(landscape) landscape.visible=exterior;
      apartment.visible = !exterior;
      ground.visible = mode === 'plan';
      sky.dome.visible = mode !== 'plan';
      ground.material.color.set(mode === 'plan' ? 0xbcb5a6 : 0x4b5c3b);
      ground.position.y = mode === 'plan' ? -.48 : -.3;
      scene.background = mode === 'plan' ? planBgColor.clone() : null;
      scene.fog = exterior ? new THREE.Fog(0xdbe4ed, 280, 760) : null;
      const distance = exterior ? 74 : 24;
      sun.target.position.set(0, exterior ? 48 : 0, 0);
      if (exterior) {
        sun.position.set(-185, 118, 125);
        Object.assign(sun.shadow.camera, { left: -distance, right: distance, top: distance, bottom: -distance, far: 480, near: 20 });
      } else {
        sun.position.copy(sun.target.position).add(new THREE.Vector3(-distance, distance * 1.45, distance * .82));
        Object.assign(sun.shadow.camera, { left: -distance, right: distance, top: distance, bottom: -distance, far: distance * 4.5, near: .3 });
      }
      sun.shadow.camera.updateProjectionMatrix();
      camera.fov = mode === 'walk' ? 64 : (mode === 'tower' || isOverview) ? 35 : 42;
      camera.updateProjectionMatrix();
      if (isPlanHandoff) startPlanReveal(0x9ca7b1, 0, .24, true);
      else if (mode === 'plan') startPlanReveal(0xc7c3ba, -.08, .42, false);
      else resetOrbit();

      if (!isOverview && next.floorDive && !apartmentReady) {
        prewarmFloorPlan();
      }

      const finishReady = () => {
        if (disposed || turn !== revision) return;
        ceilings.forEach(node => { node.visible = mode === 'walk'; });
        if (mode === 'walk') ensureWalkMirrors();
        if(floorReflection) floorReflection.visible=mode==='walk';
        if(wallMirror) wallMirror.surface.visible=false;
        handledEntry=live.current.roomEntry;
        if (mode === 'walk') assignRoom(Math.max(0, ids.indexOf(live.current.initialRoom)));
        renderer.shadowMap.needsUpdate = true;
        loaded = true;
        dirty = true;
        if (isOverview) {
          if (!warmRendered) {
            warmRendered = true;
            frame(performance.now(), false);
          }
          if (!mobile && !prewarmStarted) {
            prewarmTimer = window.setTimeout(prewarmFloorPlan, 180);
          }
          return;
        }
        frame(performance.now(), false);
        canvas.style.opacity = '1';
        if (isWalkHandoff) setVeil(0);
        live.current.onReady?.();
        if (next.floorDive && next.floorDive.key !== handledDiveKey && (mode === 'tower' || mode === 'roof')) {
          handledDiveKey = next.floorDive.key;
          startDive(next.floorDive.floor);
        } else if (exterior && !prewarmStarted) {
          prewarmFloorPlan();
        }
      };

      if (alreadyLoaded) {
        finishReady();
      } else {
        loadModel(exterior).then(finishReady).catch(() => {
          if (turn === revision && mode !== 'overview') fail('The 3D model could not be loaded.');
        });
      }
    }
    synchronize.current = sync;

    function cancelCutaway() {
      if (!cutaway && !levelSwitch) return;
      cutaway = null;
      levelSwitch = null;
      apartment.position.set(0, 0, 0);
      apartment.scale.setScalar(1);
      scene.background = planBgColor.clone();
      setVeil(0);
    }
    function advance(amount: number) {
      if (!loaded || dive || roomDive) return;
      if(mode==='walk') return;
      cancelCutaway();
      if (mode === 'tower') {
        goal.radius = limit(goal.radius * Math.exp(-amount * .00095), 72, Math.max(290, 180 / camera.aspect));
        goal.height = limit(goal.height + amount * .035, 14, 106);
      } else {
        const min = mode === 'plan' ? 18 : 19;
        goal.radius = limit(goal.radius * Math.exp(amount * .001), min, 140);
      }
      dirty = true;
    }
    function wheel(event: WheelEvent) {
      if(mode==='walk') return;
      event.preventDefault();
      const value = event.deltaY * (event.deltaMode === 1 ? 16 : event.deltaMode === 2 ? host.clientHeight : 1);
      advance(limit(value, -450, 450));
    }
    function key(event: KeyboardEvent) {
      if (mode==='walk') {
        if (!loaded || live.current.paused || event.ctrlKey || event.metaKey || event.altKey ||
            (event.target as HTMLElement)?.closest('input,textarea,select,[contenteditable=true]')) return;
        if (/^(Key[WASD]|Arrow(Up|Down|Left|Right)|Shift(Left|Right))$/.test(event.code)) {
          event.preventDefault(); held.add(event.code); dirty=true;
        }
        return;
      }
      if (['ArrowDown', 'ArrowUp', 'ArrowRight', 'ArrowLeft'].includes(event.key)) {
        event.preventDefault();
        const sign = ['ArrowDown','ArrowRight'].includes(event.key) ? 1 : -1;
        if (['ArrowRight','ArrowLeft'].includes(event.key)) { cancelCutaway(); goal.angle += sign * .19; dirty = true; }
        else advance(sign * 150);
      }
    }
    function hit(x: number, y: number) {
      const rect = canvas.getBoundingClientRect();
      cursor.set((x - rect.left) / rect.width * 2 - 1, -(y - rect.top) / rect.height * 2 + 1);
      picker.setFromCamera(cursor, camera);
    }
    // A simple bounding prism keeps picking constant-cost even on a dense façade.
    const facade = new THREE.Box3(new THREE.Vector3(-34.2, 4.8, -22.2), new THREE.Vector3(34.2, 105.45, 22.2));
    const floorPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), -.04);
    const picked = new THREE.Vector3();
    function floorAt(x: number, y: number) {
      hit(x, y);
      return picker.ray.intersectBox(facade, picked) ? clampFloor(Math.floor((picked.y - 4.8) / 3.05) + 1) : null;
    }
    function planRoomAt(x: number, y: number, allowNearest: boolean) {
      if (!layout) return null;
      hit(x, y);
      if (!picker.ray.intersectPlane(floorPlane, picked)) return null;
      let nearest = '', min = Infinity;
      for (const id of ids) {
        const r = layout.rooms[id], b = r.bounds;
        if (b && picked.x >= b[0] && picked.z >= b[1] && picked.x <= b[2] && picked.z <= b[3]) return id;
        if (allowNearest) {
          const distance = (picked.x - r.position[0]) ** 2 + (picked.z - r.position[2]) ** 2;
          if (distance < min) { min = distance; nearest = id; }
        }
      }
      if (allowNearest && nearest && min < 64) return nearest;
      return null;
    }
    function pickRoom(x: number, y: number) {
      const id = planRoomAt(x, y, true);
      if (id) startRoomDive(id);
    }
    const touches = new Map<number, {x: number; y: number}>();
    let originX = 0, originY = 0, dragged = false;
    function down(event: PointerEvent) {
      if (event.button !== 0 || dive || roomDive) return;
      if (levelSwitch) cancelCutaway();
      canvas.focus({preventScroll:true});
      if(mode==='walk' && event.pointerType==='touch' && event.clientX-canvas.getBoundingClientRect().left<canvas.clientWidth*.46 && stickPointer===undefined) {
        stickPointer=event.pointerId;stickX=event.clientX;stickY=event.clientY;
      }
      if (!touches.size) { originX = event.clientX; originY = event.clientY; dragged = false; }
      else dragged = true;
      touches.set(event.pointerId, {x: event.clientX, y:event.clientY});
      canvas.setPointerCapture(event.pointerId);
      canvas.style.cursor = 'grabbing';
    }
    function move(event: PointerEvent) {
      if(document.pointerLockElement===canvas || dive || roomDive) return;
      const old = touches.get(event.pointerId);
      if (!old) {
        if (loaded && mode === 'tower' && event.pointerType === 'mouse') {
          const nextHovered = floorAt(event.clientX, event.clientY);
          if (nextHovered !== hovered) {
            hovered = nextHovered;
            canvas.style.cursor = hovered ? 'pointer' : 'grab';
            dirty = true;
          }
        } else if (loaded && mode === 'plan' && !cutaway && event.pointerType === 'mouse') {
          const rid = planRoomAt(event.clientX, event.clientY, false);
          if (rid !== hoveredPlanRoom) {
            hoveredPlanRoom = rid;
            showHint(rid ? (roomNameById[rid] || '') : '');
            canvas.style.cursor = rid ? 'pointer' : 'grab';
            dirty = true;
          }
        }
        return;
      }
      cancelCutaway();
      const dx = event.clientX-old.x, dy = event.clientY-old.y;
      const other = [...touches.entries()].find(([id]) => id !== event.pointerId)?.[1];
      if (other && mode !== 'walk') {
        const before = Math.hypot(old.x-other.x, old.y-other.y);
        const after = Math.hypot(event.clientX-other.x,event.clientY-other.y);
        if (before > 2 && after > 2) goal.radius = limit(goal.radius * before / after, mode === 'tower' ? 47 : 17, 280);
      } else if (mode === 'walk') {
        if(event.pointerId===stickPointer) {
          joystick.set((event.clientX-stickX)/48,(stickY-event.clientY)/48).clampLength(0,1);
        } else {
          desiredYaw-=dx*.003;
          desiredTilt=limit(desiredTilt-dy*.003,-1.38,1.38);
        }
      } else {
        goal.angle -= dx * .006;
        goal.pitch = limit(goal.pitch + dy*.004, mode === 'plan' ? .25 : .02, 1.49);
      }
      old.x = event.clientX; old.y = event.clientY;
      dragged ||= Math.hypot(event.clientX-originX,event.clientY-originY) > 5;
      dirty = true;
    }
    function up(event: PointerEvent) {
      if(event.pointerId===stickPointer) { stickPointer=undefined; joystick.set(0,0); }
      if (!touches.delete(event.pointerId)) return;
      if (!dragged && loaded && !dive && !levelSwitch && !roomDive && event.type === 'pointerup') {
        if (mode === 'tower') {
          const n = floorAt(event.clientX,event.clientY);
          if (n) startDive(n);
        } else if (mode === 'plan') pickRoom(event.clientX,event.clientY);
        else if(mode==='walk' && event.pointerType==='mouse' && !live.current.paused && !document.pointerLockElement) {
          canvas.requestPointerLock?.()?.catch?.(()=>{});
        }
      }
      if (canvas.hasPointerCapture(event.pointerId)) canvas.releasePointerCapture(event.pointerId);
      if (!touches.size) canvas.style.cursor = hoveredPlanRoom || hovered ? 'pointer' : 'grab';
    }
    function leave() { if (!dive) hovered = null; hoveredPlanRoom = null; showHint(''); dirty = true; }
    function lost(event: Event) { event.preventDefault(); loaded = false; fail('The graphics session was interrupted.'); }

    function drawWalk(dt: number) {
      if(!layout || !navigation || !lastRoom) return;
      const axis=(a:string,b:string)=>Number(held.has(a)||held.has(b));
      desired.set(axis('KeyD','ArrowRight')-axis('KeyA','ArrowLeft')+joystick.x,
        axis('KeyW','ArrowUp')-axis('KeyS','ArrowDown')+joystick.y).clampLength(0,1);
      desired.multiplyScalar(held.has('ShiftLeft')||held.has('ShiftRight') ? 2.55 : 1.55);
      velocity.lerp(desired,1-Math.exp(-14*dt));
      if(velocity.lengthSq()<.00004) velocity.set(0,0);
      const smoothing=1-Math.exp(-24*dt);
      yaw+=(desiredYaw-yaw)*smoothing;tilt+=(desiredTilt-tilt)*smoothing;
      camera.rotation.set(tilt,yaw,0,'YXZ');
      const dx=(Math.cos(yaw)*velocity.x-Math.sin(yaw)*velocity.y)*dt;
      const dz=(-Math.sin(yaw)*velocity.x-Math.cos(yaw)*velocity.y)*dt;
      const p=camera.position, oldX=p.x, oldZ=p.z;
      for(let i=0;i<2;i++){
        if(canStand(navigation,p.x+dx/2,p.z)) p.x+=dx/2;
        if(canStand(navigation,p.x,p.z+dz/2)) p.z+=dz/2;
      }
      const distance=Math.hypot(p.x-oldX,p.z-oldZ);
      stride+=distance*7.6;
      const eye=1.58+(reduced?0:.014*Math.sin(stride)*Math.min(1,distance/dt));
      p.y=THREE.MathUtils.damp(p.y,eye,16,dt);
      const contains=(id:string, margin=0)=>{
        const b=layout!.rooms[id].bounds;
        return b && p.x>=b[0]-margin && p.z>=b[1]-margin && p.x<=b[2]+margin && p.z<=b[3]+margin;
      };
      if(!contains(lastRoom,.16)) {
        const entered=ids.find(id=>contains(id));
        if(entered && entered!==lastRoom) {
          lastRoom=entered;
          live.current.onWalkIntoRoom(entered);
        }
      }
      dirty ||= velocity.lengthSq()>0 || Math.abs(p.y-eye)>.0001 ||
        Math.abs(yaw-desiredYaw)+Math.abs(tilt-desiredTilt)>.0001;
    }

    let slowFrames=0, fastFrames=0, lastDraw=0;
    let renderScale=renderer.getPixelRatio();
    function tuneResolution(frameSeconds:number) {

      slowFrames=frameSeconds>.027 ? slowFrames+1 : Math.max(0,slowFrames-1);
      fastFrames=frameSeconds<.018 ? fastFrames+1 : 0;
      const maxScale=Math.min(window.devicePixelRatio,pixelBudget);
      const next=slowFrames>=12 ? Math.max(.7,renderScale-.15) :
        fastFrames>=150 ? Math.min(maxScale,renderScale+.1) : renderScale;
      if(next!==renderScale) {
        renderScale=next;renderer.setPixelRatio(next);
        slowFrames=fastFrames=0;
      }
    }
    let raf = 0, lastTime = performance.now();
    function frame(time: number, schedule = true) {
      if (disposed) return;
      if (schedule) raf = requestAnimationFrame(frame);
      const dt = limit((time-lastTime)/1000,.001,.08);
      lastTime = time;

      if (!loaded || document.hidden) return;
      if (!dirty && !dive && !cutaway && !levelSwitch && !roomDive) return;
      dirty = false;
      const smoothing = reduced ? 1 : 1-Math.exp(-(mode === 'plan' ? 7.0 : 10.5)*dt);
      if (mode === 'walk') {
        drawWalk(dt);
        if(wallMirror?.update(dt)) dirty=true;

        fixtures.sort((a,b) => a.distanceToSquared(camera.position)-b.distanceToSquared(camera.position));
        const cutoff=fixtures[roomLights.length]?.distanceTo(camera.position) ?? 8;
        roomLights.forEach((light,i)=>{
          const fixture=fixtures[i];
          if(!fixture) return;
          light.position.copy(fixture);
          light.intensity=1.0*THREE.MathUtils.smoothstep(cutoff-fixture.distanceTo(camera.position),0,1.2);
        });
      } else if (roomDive && mode === 'plan') {
        const t = limit((time - roomDive.start) / roomDive.duration, 0, 1);
        const e = t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
        camera.position.lerpVectors(roomDive.fromPos, roomDive.toPos, e);
        lookAt.lerpVectors(roomDive.fromTarget, roomDive.toTarget, limit(e * 1.15, 0, 1));
        camera.lookAt(lookAt);
        setVeil(limit((t - .72) / .28, 0, 1) * .32);
        if (t >= 1) {
          const targetId = roomDive.id;
          roomDive = null;
          seamlessWalkHandoff = true;
          live.current.onRoomSelect(targetId);
          return;
        }
        dirty = true;
      } else {
        if (dive) {
          const t = limit((time - dive.start) / dive.duration, 0, 1);
          const e = t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
          orbit.angle  = goal.angle  = THREE.MathUtils.lerp(dive.from.angle,  dive.to.angle,  e);
          orbit.pitch  = goal.pitch  = THREE.MathUtils.lerp(dive.from.pitch,  dive.to.pitch,  e);
          orbit.radius = goal.radius = THREE.MathUtils.lerp(dive.from.radius, dive.to.radius, e);
          orbit.height = goal.height = THREE.MathUtils.lerp(dive.from.height, dive.to.height, e);
          setVeil(Math.pow(limit((t - .62) / .38, 0, 1), 1.5) * .28);
          if (t >= 1 && dive.preloaded) {
            const n = dive.floor;
            dive = null;
            seamlessPlanHandoff = true;
            live.current.onFloorSelect(n);
            return;
          }
          dirty = true;
        } else if (levelSwitch && mode === 'plan') {
          if (levelSwitch.phase === 'out') {
            const t = limit((time - levelSwitch.start) / levelSwitch.outDur, 0, 1);
            const e = t * t * t;
            apartment.position.y = -levelSwitch.dir * .48 * e;
            apartment.scale.setScalar(1 - .03 * e);
            orbit.radius = levelSwitch.fromOrbit.radius * (1 + .035 * e);
            setVeil(.22 * e);
            if (t >= 1) { levelSwitch.phase = 'in'; levelSwitch.start = time; }
          } else {
            const t = limit((time - levelSwitch.start) / levelSwitch.inDur, 0, 1);
            const e = 1 - Math.pow(1 - t, 4);
            apartment.position.y = levelSwitch.dir * .52 * (1 - e);
            apartment.scale.setScalar(.97 + .03 * e);
            orbit.angle  = goal.angle  = THREE.MathUtils.lerp(levelSwitch.fromOrbit.angle, levelSwitch.toOrbit.angle, e);
            orbit.pitch  = goal.pitch  = THREE.MathUtils.lerp(levelSwitch.fromOrbit.pitch, levelSwitch.toOrbit.pitch, e);
            orbit.radius = goal.radius = THREE.MathUtils.lerp(levelSwitch.fromOrbit.radius * 1.035, levelSwitch.toOrbit.radius, e);
            orbit.height = goal.height = THREE.MathUtils.lerp(levelSwitch.fromOrbit.height, levelSwitch.toOrbit.height, e);
            setVeil(.22 * (1 - limit(t / .45, 0, 1)));
            if (t >= 1) {
              apartment.position.set(0, 0, 0);
              apartment.scale.setScalar(1);
              setVeil(0);
              levelSwitch = null;
            }
          }
          if (levelSwitch) dirty = true;
        } else if (cutaway && mode === 'plan') {
          const t = limit((time - cutaway.start) / cutaway.duration, 0, 1);
          const e = 1 - Math.pow(1 - t, 4);
          orbit.angle  = goal.angle  = THREE.MathUtils.lerp(cutaway.from.angle,  cutaway.to.angle,  e);
          orbit.pitch  = goal.pitch  = THREE.MathUtils.lerp(cutaway.from.pitch,  cutaway.to.pitch,  e);
          orbit.radius = goal.radius = THREE.MathUtils.lerp(cutaway.from.radius, cutaway.to.radius, e);
          orbit.height = goal.height = THREE.MathUtils.lerp(cutaway.from.height, cutaway.to.height, e);
          apartment.position.y = cutaway.fromY * (1 - e);
          apartment.scale.setScalar(cutaway.fromScale + (1 - cutaway.fromScale) * e);
          if (scene.background instanceof THREE.Color) {
            scene.background.copy(cutaway.bgFrom).lerp(planBgColor, limit(t * 2.5, 0, 1));
          }
          if (cutaway.fadeOutVeil) setVeil(.28 * (1 - Math.pow(limit(t / .36, 0, 1), .8)));
          if (t >= 1) {
            apartment.position.set(0, 0, 0);
            apartment.scale.setScalar(1);
            scene.background = planBgColor.clone();
            setVeil(0);
            cutaway = null;
          } else {
            dirty = true;
          }
        } else {
          let residual = 0;
          for (const k of ['angle','pitch','height','radius'] as const) {
            const diff = goal[k]-orbit[k];
            orbit[k] += diff*smoothing;
            residual += Math.abs(diff);
          }
          dirty ||= residual > .0004;
        }
        position.set(Math.sin(orbit.angle)*Math.cos(orbit.pitch),Math.sin(orbit.pitch),Math.cos(orbit.angle)*Math.cos(orbit.pitch)).multiplyScalar(orbit.radius);
        lookAt.set(0,orbit.height,0);
        camera.position.copy(position).add(lookAt);
        camera.lookAt(lookAt);
      }
      const tgtB = (mode === 'plan' && !cutaway && !levelSwitch && !roomDive && hoveredPlanRoom && layout?.rooms[hoveredPlanRoom]?.bounds) || null;
      const tgtAlpha = tgtB ? 1 : 0;
      if (tgtB) {
        const tx = (tgtB[0] + tgtB[2]) * .5, tz = (tgtB[1] + tgtB[3]) * .5;
        const tw = Math.max(.4, tgtB[2] - tgtB[0]), td = Math.max(.4, tgtB[3] - tgtB[1]);
        if (!hiRect.ready) hiRect = { x: tx, z: tz, w: tw, d: td, opacity: hiRect.opacity, ready: true };
        else {
          hiRect.x = THREE.MathUtils.damp(hiRect.x, tx, 15, dt);
          hiRect.z = THREE.MathUtils.damp(hiRect.z, tz, 15, dt);
          hiRect.w = THREE.MathUtils.damp(hiRect.w, tw, 15, dt);
          hiRect.d = THREE.MathUtils.damp(hiRect.d, td, 15, dt);
        }
        if (Math.hypot(hiRect.x - tx, hiRect.z - tz) + Math.abs(hiRect.w - tw) > .01) dirty = true;
      }
      hiRect.opacity = THREE.MathUtils.damp(hiRect.opacity, tgtAlpha, 14, dt);
      if (Math.abs(hiRect.opacity - tgtAlpha) > .004) dirty = true;
      roomHi.visible = mode === 'plan' && hiRect.opacity > .005;
      if (roomHi.visible) {
        roomHi.position.set(hiRect.x, .045, hiRect.z);
        roomHi.scale.set(hiRect.w, 1, hiRect.d);
        roomHiFillMat.opacity = hiRect.opacity * .13;
        roomHiEdgeMat.opacity = hiRect.opacity * .68;
      }
      sky.dome.position.copy(camera.position);
      sky.material.uniforms.elevation.value = mode === 'walk' ? selectedFloor*.0027 : camera.position.y*.00065;
      const targetBandVis = (mode === 'tower' && (hovered !== null || dive !== null)) || (mode === 'roof' && dive !== null);
      const targetBandY = ((dive?.floor ?? hovered ?? selectedFloor) - 1) * 3.05 + 6.32;
      const targetBandOp = targetBandVis ? (dive ? .34 : .24) : 0;
      const targetBandScale = dive ? 1.022 : hovered !== null ? 1.006 : 1;
      bandState.y = THREE.MathUtils.damp(bandState.y, targetBandY, 18, dt);
      bandState.opacity = THREE.MathUtils.damp(bandState.opacity, targetBandOp, 15, dt);
      bandState.scale = THREE.MathUtils.damp(bandState.scale, targetBandScale, 16, dt);
      if (Math.abs(bandState.y - targetBandY) > .01 || Math.abs(bandState.opacity - targetBandOp) > .004) dirty = true;
      band.visible = bandState.opacity > .004;
      if (band.visible) {
        band.position.y = bandState.y;
        band.scale.setScalar(bandState.scale);
        bandMat.opacity = bandState.opacity;
        bandEdgeMat.opacity = Math.min(1, bandState.opacity * 3.2);
      }
      if (!dive && !cutaway && !levelSwitch && !roomDive && lastDraw && time-lastDraw<100) tuneResolution((time-lastDraw)/1000);
      lastDraw=time;
      renderer.render(scene,camera);

    }

    const resize = new ResizeObserver(() => {
      const width = host.clientWidth, height = host.clientHeight;
      if (!width || !height) return;
      const oldAspect = camera.aspect;
      camera.aspect = width/height;
      camera.updateProjectionMatrix();
      renderer.setSize(width,height,false);
      if ((camera.aspect < .85) !== (oldAspect < .85)) resetOrbit();
      dirty = true;
    });
    resize.observe(host);
    canvas.addEventListener('wheel',wheel,{passive:false});
    function lockedLook(event: MouseEvent) {
      if(document.pointerLockElement!==canvas || mode!=='walk') return;
      desiredYaw-=event.movementX*.002;
      desiredTilt=limit(desiredTilt-event.movementY*.002,-1.38,1.38);
      dirty=true;
    }
    function lockChange() { if(document.pointerLockElement!==canvas) stopWalking(); }
    document.addEventListener('mousemove',lockedLook);
    document.addEventListener('pointerlockchange',lockChange);
    function keyDown(event: KeyboardEvent) {
      if(mode==='walk' || event.target===canvas) key(event);
    }
    function keyUp(event: KeyboardEvent) { held.delete(event.code); dirty=true; }
    function visibility() {stopWalking();wake();}
    window.addEventListener('keydown',keyDown);
    window.addEventListener('keyup',keyUp);
    window.addEventListener('blur',stopWalking);
    canvas.addEventListener('pointerdown',down);
    canvas.addEventListener('pointermove',move);
    canvas.addEventListener('pointerup',up);
    canvas.addEventListener('pointercancel',up);
    canvas.addEventListener('pointerleave',leave);
    canvas.addEventListener('webglcontextlost',lost);
    document.addEventListener('visibilitychange',visibility);
    raf = requestAnimationFrame(frame);
    sync();
    return () => {
      disposed = true;
      window.clearTimeout(prewarmTimer);
      abort.abort();
      cancelAnimationFrame(raf);
      synchronize.current = () => {};
      resize.disconnect();
      document.removeEventListener('visibilitychange',visibility);
      canvas.removeEventListener('webglcontextlost',lost);
      canvas.removeEventListener('wheel',wheel);
      document.removeEventListener('mousemove',lockedLook);
      document.removeEventListener('pointerlockchange',lockChange);
      if(document.pointerLockElement===canvas) document.exitPointerLock();
      window.removeEventListener('keydown',keyDown);
      window.removeEventListener('keyup',keyUp);
      window.removeEventListener('blur',stopWalking);
      canvas.removeEventListener('pointerdown',down);
      canvas.removeEventListener('pointermove',move);
      canvas.removeEventListener('pointerup',up);
      canvas.removeEventListener('pointercancel',up);
      canvas.removeEventListener('pointerleave',leave);
      daylight?.dispose();
      interiorProbe?.dispose();
      wallAtlas?.dispose();
      floorReflection?.dispose();
      wallMirror?.dispose();
      releaseTree(scene);
      outline.geometry.dispose();
      outline.material.dispose();
      roomHiFill.geometry.dispose();
      roomHiFillMat.dispose();
      roomHiEdges.geometry.dispose();
      roomHiEdgeMat.dispose();
      sky.horizon.dispose();

      pmrem.dispose();
      studioEnv?.dispose();
      sun.shadow.dispose();
      renderer.dispose();
      canvas.remove();
    };
  }, [retry]);
  useEffect(() => { synchronize.current(); }, [props.mode,props.floor,props.roomEntry,props.paused,props.floorDive,props.roomDive]);
  return <div className="spatial-viewer" ref={mount} style={{position:'absolute',inset:0,overflow:'hidden'}}>
    <div ref={veil} aria-hidden="true" style={{position:'absolute',inset:0,pointerEvents:'none',background:'radial-gradient(circle at 50% 48%, rgba(211,206,195,0.88) 0%, rgba(188,183,172,0.96) 100%)',opacity:0,willChange:'opacity'}} />
    {roomHint && !failure && <div role="status" aria-live="polite" style={{position:'absolute',bottom:18,left:'50%',transform:'translateX(-50%)',pointerEvents:'none',padding:'6px 14px',borderRadius:999,background:'rgba(18,22,20,0.78)',border:'1px solid rgba(226,184,84,0.42)',color:'#f5f1e6',fontSize:12.5,letterSpacing:'0.03em',backdropFilter:'blur(8px)',boxShadow:'0 8px 24px rgba(0,0,0,0.28)'}}>
      {roomHint}
    </div>}
    {failure && <div role="status" style={{position:'absolute',top:'18%',left:'50%',transform:'translateX(-50%)',textAlign:'center',borderRadius:12,background:'#171e20ed',color:'#fff',padding:'12px 17px'}}>
      {failure} <button onClick={() => {setFailure('');setRetry(value => value+1);}}>Retry 3D</button>
    </div>}
  </div>;
}


