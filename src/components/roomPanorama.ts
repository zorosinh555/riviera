import * as THREE from 'three';

// Each equirectangular frame was traced at the corresponding GLB camera position.
export function createRoomPanorama(wake: () => void, pmrem: THREE.PMREMGenerator) {
  const textures = new Map<string, THREE.Texture>();
  const probes = new Map<string, THREE.WebGLRenderTarget>();
  const pending = new Set<string>();
  const failed = new Set<string>();
  const scene = new THREE.Scene();
  const material = new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, depthTest: false, side: THREE.BackSide,
    uniforms: { image: {value: null}, opacity: {value: 0} },
    vertexShader: `varying vec3 direction;
      void main() { direction=position; vec4 p=viewMatrix*vec4(position,0.0);
        gl_Position=projectionMatrix*vec4(p.xyz,1.0); }`,
    fragmentShader: `varying vec3 direction; uniform sampler2D image; uniform float opacity;
      void main(){vec3 d=normalize(direction);
        vec2 uv=vec2(.5+atan(d.x,-d.z)/6.28318530718,.5+asin(clamp(d.y,-1.,1.))/3.14159265359);
        gl_FragColor=vec4(texture2D(image,uv).rgb,opacity);
        #include <colorspace_fragment>
      }`,
  });
  const dome = new THREE.Mesh(new THREE.SphereGeometry(4,48,32),material);
  dome.frustumCulled=false;
  scene.add(dome);
  let active='', disposed=false, blend=0;
  const loader=new THREE.TextureLoader();
  function request(id: string) {
    if (!id || textures.has(id) || pending.has(id) || failed.has(id)) return;
    pending.add(id);
    loader.load('/media/cycles/'+id+'.webp', texture => {
      pending.delete(id);
      if (disposed) { texture.dispose(); return; }
      texture.colorSpace=THREE.SRGBColorSpace;
      texture.wrapS=THREE.RepeatWrapping;
      texture.generateMipmaps=false;
      texture.minFilter=THREE.LinearFilter;
      // A small irradiance probe carries the same room light into the moving PBR view.
      const canvas=document.createElement('canvas');
      canvas.width=256; canvas.height=128;
      const context=canvas.getContext('2d');
      if(context) {
        context.drawImage(texture.image,0,0,256,128);
        const probe=new THREE.CanvasTexture(canvas);
        probe.colorSpace=THREE.SRGBColorSpace;
        probe.mapping=THREE.EquirectangularReflectionMapping;
        probes.set(id,pmrem.fromEquirectangular(probe));
        probe.dispose();
      }
      textures.set(id,texture);
      if (textures.size>3) {
        const oldest=[...textures.keys()].find(key=>key!==active && key!==id);
        if (oldest) {
          textures.get(oldest)!.dispose(); textures.delete(oldest);
          probes.get(oldest)?.dispose(); probes.delete(oldest);
        }
      }
      wake();
    },undefined,()=>{ pending.delete(id); failed.add(id); });
  }
  return {
    request,
    lighting(id: string) { return probes.get(id)?.texture; },
    update(id: string, distance: number, dt: number) {
      const desired=textures.get(id);
      if (active!==id && blend<.003 && desired) {
        material.uniforms.image.value=desired;
        active=id;
      }
      const target=active===id && desired ? 1-THREE.MathUtils.smoothstep(distance,.015,.34) : 0;
      blend=THREE.MathUtils.damp(blend,target,14,dt);
      if(Math.abs(target-blend)<.003) blend=target;
      else wake();
      if (!blend && desired && active!==id) wake();
      material.uniforms.opacity.value=blend;
      return blend;
    },
    draw(renderer: THREE.WebGLRenderer, camera: THREE.Camera) {
      if (!blend) return;
      const clear=renderer.autoClear;
      renderer.autoClear=false;
      renderer.render(scene,camera);
      renderer.autoClear=clear;
    },
    dispose() {
      disposed=true;
      for(const texture of textures.values()) texture.dispose();
      for(const probe of probes.values()) probe.dispose();
      dome.geometry.dispose(); material.dispose();
    },
  };
}
