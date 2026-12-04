import * as THREE from 'three';

// A low-draw-call planted boulevard gives the orbit a foreground at street level.
export function makeLandscape(onLoad: () => void) {
  let seed = 24218;
  const random = () => {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  };
  const group = new THREE.Group();
  const matrix = new THREE.Object3D();
  const color = new THREE.Color();
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 1024;
  const ctx = canvas.getContext('2d')!;
  const size = 560, scale = canvas.width / size;
  const pix = (m: number) => (m + size / 2) * scale;
  ctx.fillStyle = '#536441';
  ctx.fillRect(0,0,1024,1024);
  for (let i=0; i<48000; i++) {
    ctx.fillStyle = random() < .55 ? 'rgba(42,60,26,.22)' : 'rgba(130,145,92,.14)';
    ctx.fillRect(random()*1024, random()*1024, random()*9+1, random()*5+1);
  }
  function rectangle(x:number,z:number,w:number,d:number,fill:string) {
    ctx.fillStyle = fill;
    ctx.fillRect(pix(x),pix(z),w*scale,d*scale);
  }
  const streets = [43, -88, 130];
  for(const z of streets) {
    rectangle(-280,z-6.5,560,13,'#c5bbab');
    rectangle(-280,z-5,560,10,'#454749');
    for(let x=-280; x<280; x+=7) rectangle(x,z-.08,3.2,.16,'#d8d4c8');
  }
  for(const x of [-95,95]) {
    rectangle(x-4,-280,8,560,'#b8ad9b');
    rectangle(x-3,-280,6,560,'#525350');
  }
  rectangle(-52,-41,104,82,'#b9afa0');
  rectangle(-8,35,16,12,'#b6ab99');
  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.anisotropy = 4;
  const terrain = new THREE.Mesh(new THREE.PlaneGeometry(size,size),new THREE.MeshStandardMaterial({map:texture,roughness:.96}));
  terrain.rotation.x = -Math.PI/2;
  terrain.position.y = -.20;
  terrain.receiveShadow = true;
  group.add(terrain);
  const trees: {x:number;z:number;h:number}[] = [];
  for(let i=0;i<4800;i++) {
    const x=(random()-.5)*520,z=(random()-.5)*520;
    if ((Math.abs(x)<54 && Math.abs(z)<43) || (Math.abs(x)<54 && z>35 && z<51)) continue;
    if(streets.some(line=>Math.abs(z-line)<8) || [-95,95].some(line=>Math.abs(x-line)<5)) continue;
    trees.push({x,z,h:5.4+random()*8.6});
  }
  const foliage = new THREE.TextureLoader().load('/media/park-tree.png', onLoad);
  foliage.colorSpace = THREE.SRGBColorSpace;
  const material = new THREE.MeshBasicMaterial({
    map: foliage, alphaTest: .34, side: THREE.DoubleSide, toneMapped: false,
  });
  const canopy = new THREE.InstancedMesh(new THREE.PlaneGeometry(1,1), material, trees.length*2);
  for (const [i,{x,z,h}] of trees.entries()) {
    const rotation = random()*Math.PI;
    const width = h*(.93+random()*.3);
    color.setRGB(.78+random()*.22,.82+random()*.18,.72+random()*.2);
    for(let side=0;side<2;side++) {
      matrix.position.set(x,h*.47-.2,z);
      matrix.rotation.set(0,rotation+side*Math.PI/2,0);
      matrix.scale.set(width,h,1);
      matrix.updateMatrix();
      canopy.setMatrixAt(2*i+side,matrix.matrix);
      canopy.setColorAt(2*i+side,color);
    }
  }
  group.add(canopy);
  return group;
}
