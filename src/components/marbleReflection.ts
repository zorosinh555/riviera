import * as THREE from 'three';
import { Reflector } from 'three/addons/objects/Reflector.js';

// One planar reflection serves all coplanar marble slabs, including threshold pieces.
export function marbleReflection(mesh: THREE.Mesh, view: THREE.Camera) {
  const src=mesh.geometry, pos=src.getAttribute('position'), index=src.index;
  const vertices:number[]=[];
  for(let i=0;i<(index?.count ?? pos.count);i+=3) {
    const tri=[0,1,2].map(j=>index ? index.getX(i+j) : i+j);
    if(!tri.every(j=>Math.abs(pos.getY(j)-.025)<.001)) continue;
    for(const j of tri) vertices.push(pos.getX(j),-pos.getZ(j),0);
  }
  const footprint=new THREE.BufferGeometry();
  footprint.setAttribute('position',new THREE.Float32BufferAttribute(vertices,3));
  const surface=reflectionSurface(footprint,view,.24);
  surface.rotation.x=-Math.PI/2;
  surface.position.y=.026;
  return surface;
}

function reflectionSurface(footprint: THREE.BufferGeometry,view: THREE.Camera,opacity:number) {
  const shader=Reflector.ReflectorShader;
  const surface=new Reflector(footprint,{
    textureWidth:640,textureHeight:384,multisample:0,clipBias:.001,
    shader:{
      uniforms:{...shader.uniforms,polish:{value:opacity}},vertexShader:shader.vertexShader,
      fragmentShader:`uniform sampler2D tDiffuse; uniform float polish;
        varying vec4 vUv;
        void main(){
          vec2 uv=vUv.xy/vUv.w;
          vec3 color=texture2D(tDiffuse,uv).rgb*.5;
          vec2 blur=vec2(.0015,.0024);
          color+=texture2D(tDiffuse,uv+blur).rgb*.25;
          color+=texture2D(tDiffuse,uv-blur).rgb*.25;
          gl_FragColor=vec4(color,polish);
          #include <tonemapping_fragment>
          #include <colorspace_fragment>
        }`
    }
  });
  surface.material.transparent=true;
  surface.material.depthWrite=false;
  const capture=surface.onBeforeRender.bind(surface);
  surface.onBeforeRender=(...args)=>{
    if(args[2]===view && !args[1].overrideMaterial) capture(...args);
  };
  return surface;
}

// Keep one reflection target for the large wall most visible to the main camera.
export function marbleWallMirror(mesh:THREE.Mesh,camera:THREE.PerspectiveCamera) {
  const geo=mesh.geometry, pos=geo.getAttribute('position'), normals=geo.getAttribute('normal');
  const groups=new Map<string,{normal:THREE.Vector3; origin:THREE.Vector3; vertices:number[]; centers:THREE.Vector3[]}>();
  const v=new THREE.Vector3(),center=new THREE.Vector3(),localX=new THREE.Vector3(),up=new THREE.Vector3(0,1,0);
  for(let i=0;i<(geo.index?.count ?? pos.count);i+=3) {
    const tri=[0,1,2].map(n=>geo.index ? geo.index.getX(i+n) : i+n);
    const n=new THREE.Vector3().fromBufferAttribute(normals,tri[0]);
    if(Math.abs(n.y)>.01) continue;
    v.fromBufferAttribute(pos,tri[0]);
    const offset=n.dot(v),key=[n.x,n.z,offset].map(k=>k.toFixed(3)).join('/');
    if(!groups.has(key)) groups.set(key,{normal:n,origin:n.clone().multiplyScalar(offset),vertices:[],centers:[]});
    const group=groups.get(key)!;
    localX.crossVectors(up,n);center.set(0,0,0);
    for(const j of tri) {
      v.fromBufferAttribute(pos,j);center.add(v);
      group.vertices.push(v.dot(localX),v.y,0);
    }
    group.centers.push(center.clone().multiplyScalar(1/3));
  }
  const planes=[...groups.values()].map(g=>{
    const geometry=new THREE.BufferGeometry();
    geometry.setAttribute('position',new THREE.Float32BufferAttribute(g.vertices,3));
    return {...g,geometry};
  });
  const surface=reflectionSurface(planes[0].geometry,camera,0);
  let current=-1,opacity=0;
  const forward=new THREE.Vector3();
  return {
    surface,
    update(dt:number) {
      camera.getWorldDirection(forward);
      let top=-1,best=0;
      planes.forEach((plane,index)=>{
        const depth=v.subVectors(camera.position,plane.origin).dot(plane.normal);
        const facing=-forward.dot(plane.normal);
        if(depth<.18 || depth>8 || facing<.20) return;
        for(const c of plane.centers) {
          v.subVectors(c,camera.position);
          const distance=v.length();
          if(distance>10) continue;
          const alignment=v.dot(forward)/Math.max(.001,distance);
          const score=(alignment-.43)*facing/(1+.16*distance)*(index===current?1.2:1);
          if(score>best) {best=score;top=index;}
        }
      });
      const target=top===current && top!==-1 ? .27 : 0;
      opacity=THREE.MathUtils.damp(opacity,target,16,dt);
      if(opacity<.004 && current!==top) {
        current=top;opacity=0;
        if(top!==-1) {
          const plane=planes[top];surface.geometry=plane.geometry;
          surface.position.copy(plane.origin).addScaledVector(plane.normal,.0015);
          surface.rotation.y=Math.atan2(plane.normal.x,plane.normal.z);
        }
      }
      surface.visible=current!==-1 && opacity>.001;
      surface.material.uniforms.polish.value=opacity;
      return current!==top || (current!==-1 && Math.abs(opacity-.27)>.003);
    },
    dispose(){surface.dispose();planes.forEach(p=>p.geometry.dispose());}
  };
}
