import { canStand, type Navigation } from './walkNavigation';
import { applyMarbleWallReflections } from './marbleWalls';
import { marbleReflection, marbleWallMirror } from './marbleReflection';
import { useEffect, useRef, useState } from 'react';
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { Reflector } from 'three/addons/objects/Reflector.js';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { SSAOPass } from 'three/addons/postprocessing/SSAOPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { HDRLoader } from 'three/addons/loaders/HDRLoader.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { TOUR_ROOMS } from '../data/roomTourData';
import { makeLandscape } from './tourLandscape';
import { TOTAL_FLOORS } from '../data/buildingData';

export type SpatialMode = 'tower' | 'plan' | 'walk' | 'roof';
export type SelectionFlight = {kind:'floor';floor:number} | {kind:'room';id:string};
export interface SpatialViewerProps {
  flight: SelectionFlight | null;
  onArrive: (flight:SelectionFlight)=>void;
  mode: SpatialMode;
  floor: number;
  roomEntry: {id:string};
  initialRoom: string;
  onWalkIntoRoom: (id:string)=>void;
  paused: boolean;
  onFloorSelect: (floor: number) => void;
  onRoomSelect: (roomId: string) => void;
  onReady?: () => void;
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

// The distant treeline is sampled from the supplied exterior rendering.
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
        float u=atan(d.x,d.z)/6.2831853+.5;
        float v=clamp((d.y+0.16+elevation)*2.35,0.,1.);
        vec3 photo=texture2D(horizon,vec2(u*8.,v)).rgb;
        vec3 sky=mix(vec3(.60,.77,.96),vec3(.16,.39,.68),smoothstep(.12,.9,d.y));
        vec3 color=mix(photo,sky,smoothstep(.83,1.,v));
        gl_FragColor=vec4(color,1.);
        #include <colorspace_fragment>
      }`,
  });
  const dome = new THREE.Mesh(new THREE.SphereGeometry(650, 48, 24), material);
  dome.renderOrder = -10;
  return { dome, material, horizon };
}

export function SpatialViewer(props: SpatialViewerProps) {
  const mount = useRef<HTMLDivElement>(null);
  const live = useRef(props);
  live.current = props;
  const synchronize = useRef<() => void>(() => {});
  const [failure, setFailure] = useState('');
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const host = mount.current!;
    let disposed = false;
    function fail(message: string) {
      if (disposed) return;
      setFailure(message);
      live.current.onError?.(message);
    }
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true, powerPreference: 'high-performance' });
    } catch {
      fail('3D rendering is unavailable on this device.');
      return;
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, window.innerWidth < 800 ? 1.4 : 1.7));
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.12;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFShadowMap;
    renderer.shadowMap.autoUpdate = false;
    const canvas = renderer.domElement;
    Object.assign(canvas.style, { display: 'block', width: '100%', height: '100%', touchAction: 'none', cursor: 'grab', opacity: '0' });
    canvas.tabIndex = 0;
    canvas.setAttribute('aria-label', 'Interactive three-dimensional property. Drag to look around. Use WASD to walk inside. Scroll to zoom outside.');
    host.prepend(canvas);

    const camera = new THREE.PerspectiveCamera(42, 1, .065, 1100);
    const scene = new THREE.Scene();
    let interiorFX: EffectComposer | undefined;
    let occlusion: SSAOPass | undefined;
    function setupInteriorLighting() {
      if (interiorFX) return;
      interiorFX = new EffectComposer(renderer);
      interiorFX.setPixelRatio(Math.min(window.devicePixelRatio,1.35));
      interiorFX.addPass(new RenderPass(scene,camera));
      occlusion = new SSAOPass(scene,camera,host.clientWidth,host.clientHeight,16);
      occlusion.kernelRadius = .55;
      occlusion.minDistance = .000013;
      occlusion.maxDistance = .00075;
      interiorFX.addPass(occlusion);
      interiorFX.addPass(new OutputPass());
      interiorFX.setSize(host.clientWidth,host.clientHeight);
      occlusion.setSize(Math.max(1,Math.round(host.clientWidth*.65)),Math.max(1,Math.round(host.clientHeight*.65)));
    }
    const ambient = new THREE.HemisphereLight(0xfff5e0, 0x8f8373, 1.5);
    const sun = new THREE.DirectionalLight(0xffe1b0, 2.55);
    sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048);
    sun.shadow.bias = -.0003;
    sun.shadow.normalBias = .024;
    scene.add(ambient, sun, sun.target);
    const studio = new RoomEnvironment();
    const pmrem = new THREE.PMREMGenerator(renderer);
    const env = pmrem.fromScene(studio, .045);
    scene.environment = env.texture;
    scene.environmentIntensity = .44;
    studio.dispose();
    let daylight: THREE.WebGLRenderTarget | undefined;
    new HDRLoader().load('/media/venice-sunset.hdr', hdr => {
      if (!disposed) {
        hdr.mapping = THREE.EquirectangularReflectionMapping;
        daylight = pmrem.fromEquirectangular(hdr);
        if (mode === 'tower' || mode === 'roof') scene.environment = daylight.texture;
        dirty = true;
      }
      hdr.dispose();
    });
    const roomLights = [0,1,2,3].map(() => {
      const light = new THREE.PointLight(0xffe7ce, 9, 6, 2);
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
    const sky = makeBackdrop(wake);
    scene.add(sky.dome);
    const ground = new THREE.Mesh(new THREE.PlaneGeometry(1700, 1700), new THREE.MeshStandardMaterial({color: 0x697469, roughness: 1}));
    ground.rotation.x = -Math.PI / 2;
    ground.position.y = -.3;
    ground.receiveShadow = true;
    scene.add(ground);
    let landscape: THREE.Group | undefined;
    const band = new THREE.Mesh(new THREE.BoxGeometry(68.8, 2.55, 44.8), new THREE.MeshBasicMaterial({
      color: 0xffcb76, transparent: true, opacity: .22, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -1,
    }));
    const outline = new THREE.LineSegments(new THREE.EdgesGeometry(band.geometry), new THREE.LineBasicMaterial({color: 0xffdf9e}));
    band.add(outline);
    scene.add(band);
    const loader = new GLTFLoader();
    const tower = new THREE.Group();
    const apartment = new THREE.Group();
    scene.add(tower, apartment);
    const foyerMirror = new Reflector(new THREE.CircleGeometry(.446,80), {
      color: 0xe9e3da, textureWidth: 512, textureHeight: 512, clipBias: .003,
    });
    foyerMirror.rotation.y = Math.PI;
    foyerMirror.position.set((267-540)/32,1.68,(575-305)/32);
    apartment.add(foyerMirror);
    let layout: Layout | undefined;
    let ids: string[] = [];
    let fixtures: THREE.Vector3[] = [];
    let navigation: Navigation | undefined;
    const requests = new Map<string, Promise<void>>();
    const ceilings: THREE.Object3D[] = [];
    const roomOrder = TOUR_ROOMS.map(room => room.id);
    const abort = new AbortController();
    let mode: SpatialMode | undefined;
    let loaded = false;
    let revision = 0;
    let hovered: number | null = null;
    let selectedFloor = live.current.floor;
    let lastRoom: string | undefined;
    let handledEntry=live.current.roomEntry;
    let goal: Orbit = { angle: .16, pitch: .14, radius: 190, height: 60 };
    let orbit = { ...goal };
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
      const mesh = loader.loadAsync('/models/' + kind + '.glb').then(gltf => {
        if (disposed) { releaseTree(gltf.scene); return; }
        gltf.scene.traverse(node => {
          if (/ceiling/i.test(node.name)) ceilings.push(node);
          if ((node as THREE.Mesh).isMesh) {
            node.castShadow = node.receiveShadow = true;
          }
        });
        (exterior ? tower : apartment).add(gltf.scene);
        if(!exterior) {
          const stone=gltf.scene.getObjectByName('Polished_marble_floor') || gltf.scene.children.find(n=>
            (n as THREE.Mesh).material?.name==='Polished marble floor');
          if(stone && (stone as THREE.Mesh).isMesh) {
            floorReflection=marbleReflection(stone as THREE.Mesh,camera);
            apartment.add(floorReflection);
          }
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
        if(exterior || disposed || !layout) return;
        const walls=apartment.getObjectByName('Polished_marble_walls') as THREE.Mesh | undefined;
        if(walls) {
          wallMirror=marbleWallMirror(walls,camera);
          apartment.add(wallMirror.surface);
          wallAtlas=new THREE.TextureLoader().load('/media/marble-wall-reflections.webp',wake);
          applyMarbleWallReflections(walls.material as THREE.MeshPhysicalMaterial,wallAtlas,layout.rooms);
        }
      });
      requests.set(kind, request);
      return request;
    }

    function resetOrbit() {
      const aspect = camera.aspect;
      const narrow = Math.max(1, 1 / aspect);
      if (mode === 'plan') goal = {angle: -.12, pitch: .91, radius: Math.max(39, 29 * narrow), height: .4};
      else if (mode === 'roof') goal = {angle: .52, pitch: .55, radius: Math.max(88, 66 * narrow), height: 106};
      else goal = {angle: 0, pitch: .008, radius: Math.max(210, 134 * narrow), height: 52};
      orbit = {...goal};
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

    type Flight = {
      selection: SelectionFlight; began: number; duration: number; ready: boolean; delivered: boolean;
      start: THREE.Vector3; above: THREE.Vector3; end: THREE.Vector3;
      rotation: THREE.Quaternion; overhead: THREE.Quaternion; final: THREE.Quaternion; fov:number;
    };
    let flying: Flight | undefined;
    let reveal: HTMLCanvasElement | undefined;
    const pose=new THREE.PerspectiveCamera();
    function beginFlight(selection:SelectionFlight) {
      if(!loaded || flying?.selection===selection) return;
      if(selection.kind==='floor' && mode!=='tower' || selection.kind==='room' && mode!=='plan') return;
      const start=camera.position.clone(), end=new THREE.Vector3(), aim=new THREE.Vector3();
      const above=start.clone();
      const overhead=camera.quaternion.clone();
      if(selection.kind==='floor'){
        const y=(selection.floor-1)*3.05+6.32;
        const x=Math.sin(orbit.angle), z=Math.cos(orbit.angle);
        const edge=Math.min(34/Math.max(.001,Math.abs(x)),22/Math.max(.001,Math.abs(z)));
        const radius=edge+Math.min(54,Math.max(31,27/camera.aspect));
        end.set(x*radius,y+2.4,z*radius);
        aim.set(x*edge,y,z*edge);
      } else {
        const room=layout?.rooms[selection.id];
        if(!room) return;
        end.fromArray(room.position);aim.fromArray(room.target);
        const back=end.clone().sub(aim);back.y=0;back.normalize();
        above.copy(end).addScaledVector(back,1.6);above.y=6.4;
        pose.position.copy(above);pose.lookAt(end);overhead.copy(pose.quaternion);
      }
      pose.position.copy(end);pose.lookAt(aim);
      const trip:Flight={selection,began:performance.now(),duration:reduced?0:selection.kind==='floor'?1450:1750,
        ready:selection.kind==='room',delivered:false,start,above,end,rotation:camera.quaternion.clone(),overhead,
        final:pose.quaternion.clone(),fov:camera.fov};
      flying=trip;dirty=true;
      if(selection.kind==='floor') loadModel(false).then(()=>{
        if(!disposed && flying===trip){trip.ready=true;dirty=true;}
      }).catch(()=>{if(!disposed && flying===trip) fail('The floor plan could not be loaded.');});
    }
    function animateFlight(trip:Flight,time:number){
      const t=trip.duration ? limit((time-trip.began)/trip.duration,0,1) : 1;
      const ease=(n:number)=>n*n*(3-2*n);
      if(trip.selection.kind==='floor'){
        const k=ease(t);
        camera.position.lerpVectors(trip.start,trip.end,k);
        camera.quaternion.slerpQuaternions(trip.rotation,trip.final,k);
      } else {
        // Close in on the room from above, then tip into its eye-level view.
        const k=ease(t), u=1-k;
        camera.position.copy(trip.start).multiplyScalar(u*u*u)
          .addScaledVector(trip.above,3*u*u*k+3*u*k*k).addScaledVector(trip.end,k*k*k);
        camera.quaternion.slerpQuaternions(trip.rotation,trip.overhead,THREE.MathUtils.smoothstep(t,0,.62))
          .slerp(trip.final,THREE.MathUtils.smoothstep(t,.39,1));
        camera.fov=THREE.MathUtils.lerp(trip.fov,64,k);
        camera.updateProjectionMatrix();
      }
      dirty=t<1 || !trip.ready;
      return t===1 && trip.ready && !trip.delivered;
    }
    function handoff(trip:Flight){
      trip.delivered=true;
      if(!reduced){
        reveal?.remove();
        const plate=document.createElement('canvas');
        plate.width=canvas.width;plate.height=canvas.height;
        plate.getContext('2d')?.drawImage(canvas,0,0);
        Object.assign(plate.style,{position:'absolute',inset:'0',width:'100%',height:'100%',pointerEvents:'none'});
        host.appendChild(plate);reveal=plate;
      }
      live.current.onArrive(trip.selection);
    }

    function sync() {
      const next=live.current;
      selectedFloor=next.floor;
      if(next.paused || mode!==next.mode) {
        stopWalking();
        if(document.pointerLockElement===canvas) document.exitPointerLock();
      }
      const arrival=flying?.delivered && (flying.selection.kind==='floor' ? next.mode==='plan' : next.mode==='walk');
      if(flying && flying.selection!==next.flight && !arrival){
        flying=undefined;
        camera.fov=mode==='walk'?64:mode==='tower'?35:42;camera.updateProjectionMatrix();
      }
      if (mode === next.mode) {
        if(next.flight && !next.paused) beginFlight(next.flight);
        if (loaded && mode==='walk' && handledEntry!==next.roomEntry) {
          handledEntry=next.roomEntry;
          assignRoom(ids.indexOf(next.roomEntry.id));
        }
        dirty = true;
        return;
      }
      flying=undefined;
      mode = next.mode;
      const turn = ++revision;
      loaded = false;
      setFailure('');
      canvas.style.opacity = '0';
      hovered = null;
      const exterior = mode === 'tower' || mode === 'roof';
      scene.environment = exterior && daylight ? daylight.texture : mode==='walk' && interiorProbe ? interiorProbe.texture : env.texture;
      if(mode==='walk') loadInteriorProbe();
      scene.environmentIntensity = exterior ? .88 : 1.05;
      roomLights.forEach(light => { light.visible = mode === 'walk'; });
      ambient.intensity = exterior ? 1.05 : .78;
      renderer.toneMappingExposure = exterior ? 1.08 : .97;
      tower.visible = exterior;
      if(exterior && !landscape) {
        landscape=makeLandscape(wake);
        scene.add(landscape);
      }
      if(landscape) landscape.visible=exterior;
      apartment.visible = !exterior;
      foyerMirror.visible = mode === 'walk';
      ground.visible = mode === 'plan';
      sky.dome.visible = mode !== 'plan';
      ground.material.color.set(mode === 'plan' ? 0xbcb5a6 : 0x4b5c3b);
      ground.position.y = mode === 'plan' ? -.48 : -.3;
      scene.background = mode === 'plan' ? new THREE.Color(0xd3cec3) : null;
      scene.fog = exterior ? new THREE.FogExp2(0xcedad4, .00135) : null;
      const distance = exterior ? 140 : 24;
      sun.target.position.set(0, exterior ? 52 : 0, 0);
      sun.position.copy(sun.target.position).add(new THREE.Vector3(-distance, distance * 1.45, distance * .82));
      Object.assign(sun.shadow.camera, { left: -distance, right: distance, top: distance, bottom: -distance, far: distance * 4.5, near: .3 });
      sun.shadow.camera.updateProjectionMatrix();
      camera.fov = mode === 'walk' ? 64 : mode === 'tower' ? 35 : 42;
      camera.updateProjectionMatrix();
      if (mode === 'walk') setupInteriorLighting();
      resetOrbit();
      if(arrival && mode==='plan' && !reduced){
        orbit={...goal,pitch:.38,radius:goal.radius*.84};
      }

      loadModel(exterior).then(() => {
        if (disposed || turn !== revision) return;
        ceilings.forEach(node => { node.visible = mode === 'walk'; });
        if(floorReflection) floorReflection.visible=mode==='walk';
        if(wallMirror) wallMirror.surface.visible=false;
        handledEntry=live.current.roomEntry;
        if (mode === 'walk') assignRoom(Math.max(0, ids.indexOf(live.current.initialRoom)));
        renderer.shadowMap.needsUpdate = true;
        loaded = true;
        dirty = true;
        frame(performance.now(), false);
        canvas.style.opacity = '1';
        live.current.onReady?.();
        if(reveal){
          const plate=reveal;reveal=undefined;
          const fade=plate.animate([{opacity:1},{opacity:0}],{duration:arrival && mode==='plan'?360:220,easing:'ease-out',fill:'forwards'});
          fade.onfinish=()=>plate.remove();
        }
        if(live.current.flight) beginFlight(live.current.flight);
      }).catch(() => {
        if (turn === revision) fail('The 3D model could not be loaded.');
      });
    }
    synchronize.current = sync;

    function advance(amount: number) {
      if (!loaded || flying) return;
      if(mode==='walk') return;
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
        if (['ArrowRight','ArrowLeft'].includes(event.key)) { goal.angle += sign * .19; dirty = true; }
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
    const picked = new THREE.Vector3();
    function floorAt(x: number, y: number) {
      hit(x, y);
      return picker.ray.intersectBox(facade, picked) ? clampFloor(Math.floor((picked.y - 4.8) / 3.05) + 1) : null;
    }
    function pickRoom(x: number, y: number) {
      if (!layout) return;
      hit(x,y);
      const p = picker.intersectObject(apartment, true).find(h => h.object.visible)?.point;
      if (!p) return;
      let nearest = '', min = Infinity;
      for (const id of ids) {
        const r = layout.rooms[id], b = r.bounds;
        if (b && p.x >= b[0] && p.z >= b[1] && p.x <= b[2] && p.z <= b[3]) { nearest = id; break; }
        const distance = (p.x-r.position[0])**2 + (p.z-r.position[2])**2;
        if (distance < min) { min = distance; nearest = id; }
      }
      if (nearest) live.current.onRoomSelect(nearest);
    }
    const touches = new Map<number, {x: number; y: number}>();
    let originX = 0, originY = 0, dragged = false;
    function down(event: PointerEvent) {
      if (flying || event.button !== 0) return;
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
      if(flying || document.pointerLockElement===canvas) return;
      const old = touches.get(event.pointerId);
      if (!old) {
        if (loaded && mode === 'tower' && event.pointerType === 'mouse') {
          hovered = floorAt(event.clientX,event.clientY);
          canvas.style.cursor = hovered ? 'pointer' : 'grab';
          dirty = true;
        }
        return;
      }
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
      if (!dragged && loaded && event.type === 'pointerup') {
        if (mode === 'tower') {
          const n = floorAt(event.clientX,event.clientY);
          if (n) live.current.onFloorSelect(n);
        } else if (mode === 'plan') pickRoom(event.clientX,event.clientY);
        else if(mode==='walk' && event.pointerType==='mouse' && !live.current.paused && !document.pointerLockElement) {
          canvas.requestPointerLock?.()?.catch?.(()=>{});
        }
      }
      if (canvas.hasPointerCapture(event.pointerId)) canvas.releasePointerCapture(event.pointerId);
      if (!touches.size) canvas.style.cursor = 'grab';
    }
    function leave() { hovered = null; dirty = true; }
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

    let slowFrames=0, fastFrames=0;
    let renderScale=Math.min(window.devicePixelRatio,1.35);
    function tuneWalkingResolution(frameSeconds:number) {
      if(velocity.lengthSq()<.002) {slowFrames=fastFrames=0;return;}
      slowFrames=frameSeconds>.027 ? slowFrames+1 : Math.max(0,slowFrames-1);
      fastFrames=frameSeconds<.018 ? fastFrames+1 : 0;
      const maxScale=Math.min(window.devicePixelRatio,1.35);
      const next=slowFrames>=12 ? Math.max(.7,renderScale-.15) :
        fastFrames>=150 ? Math.min(maxScale,renderScale+.1) : renderScale;
      if(next!==renderScale) {
        renderScale=next;interiorFX?.setPixelRatio(next);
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
      if (!dirty) return;
      dirty = false;
      const smoothing = reduced ? 1 : 1-Math.exp(-11*dt);
      let finished=false;
      if(flying) finished=animateFlight(flying,time);
      else if (mode === 'walk') {
        drawWalk(dt);
        if(wallMirror?.update(dt)) dirty=true;
        tuneWalkingResolution(dt);
        fixtures.sort((a,b) => a.distanceToSquared(camera.position)-b.distanceToSquared(camera.position));
        const cutoff=fixtures[roomLights.length]?.distanceTo(camera.position) ?? 8;
        roomLights.forEach((light,i)=>{
          const fixture=fixtures[i];
          if(!fixture) return;
          light.position.copy(fixture);
          light.intensity=9*THREE.MathUtils.smoothstep(cutoff-fixture.distanceTo(camera.position),0,1.2);
        });
      }
      else {
        let residual = 0;
        for (const k of ['angle','pitch','height','radius'] as const) {
          const diff = goal[k]-orbit[k];
          orbit[k] += diff*smoothing;
          residual += Math.abs(diff);
        }
        dirty ||= residual > .0004;
        position.set(Math.sin(orbit.angle)*Math.cos(orbit.pitch),Math.sin(orbit.pitch),Math.cos(orbit.angle)*Math.cos(orbit.pitch)).multiplyScalar(orbit.radius);
        lookAt.set(0,orbit.height,0);
        camera.position.copy(position).add(lookAt);
        camera.lookAt(lookAt);
      }
      sky.dome.position.copy(camera.position);
      sky.material.uniforms.elevation.value = mode === 'walk' ? selectedFloor*.0027 : camera.position.y*.00065;
      band.visible = mode === 'tower' && (flying?.selection.kind==='floor' || hovered !== null);
      band.position.y = ((flying?.selection.kind==='floor'?flying.selection.floor:hovered ?? selectedFloor) - 1) * 3.05 + 6.32;
      if (mode === 'walk' && interiorFX && occlusion) {
        occlusion.ssaoMaterial.uniforms.cameraProjectionMatrix.value.copy(camera.projectionMatrix);
        occlusion.ssaoMaterial.uniforms.cameraInverseProjectionMatrix.value.copy(camera.projectionMatrixInverse);
        interiorFX.render();
      } else renderer.render(scene,camera);
      if(finished && flying) handoff(flying);

    }

    const resize = new ResizeObserver(() => {
      const width = host.clientWidth, height = host.clientHeight;
      if (!width || !height) return;
      const oldAspect = camera.aspect;
      camera.aspect = width/height;
      camera.updateProjectionMatrix();
      renderer.setSize(width,height,false);
      interiorFX?.setSize(width,height);
      occlusion?.setSize(Math.max(1,Math.round(width*.65)),Math.max(1,Math.round(height*.65)));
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
      reveal?.remove();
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
      interiorProbe?.dispose();
      wallAtlas?.dispose();
      floorReflection?.dispose();
      wallMirror?.dispose();
      releaseTree(scene);
      outline.geometry.dispose();
      outline.material.dispose();
      interiorFX?.passes.forEach(pass => pass.dispose());
      interiorFX?.dispose();
      foyerMirror.dispose();
      sky.horizon.dispose();
      daylight?.dispose();
      pmrem.dispose();
      env.dispose();
      sun.shadow.dispose();
      renderer.dispose();
      canvas.remove();
    };
  }, [retry]);
  useEffect(() => { synchronize.current(); }, [props.mode,props.floor,props.roomEntry,props.paused,props.flight]);
  return <div className="spatial-viewer" ref={mount} style={{position:'absolute',inset:0,overflow:'hidden'}}>
    {failure && <div role="status" style={{position:'absolute',top:'18%',left:'50%',transform:'translateX(-50%)',textAlign:'center',borderRadius:12,background:'#171e20ed',color:'#fff',padding:'12px 17px'}}>
      {failure} <button onClick={() => {setFailure('');setRetry(value => value+1);}}>Retry 3D</button>
    </div>}
  </div>;
}


