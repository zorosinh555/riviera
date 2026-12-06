import * as THREE from 'three';

type ProbeRoom = {position:[number,number,number]; bounds?:[number,number,number,number]};

// Project each wall's reflected ray into its own room, so adjacent rooms keep
// their windows and furniture in the same place as the viewer crosses a doorway.
export function applyMarbleWallReflections(material: THREE.MeshPhysicalMaterial, atlas: THREE.Texture, rooms: Record<string,ProbeRoom>) {
  const entries=Object.values(rooms);
  const limits=entries.map(r=>new THREE.Vector4(...r.bounds!));
  const eyes=entries.map(r=>new THREE.Vector3(...r.position));
  atlas.colorSpace=THREE.SRGBColorSpace;
  atlas.minFilter=THREE.LinearFilter;
  atlas.generateMipmaps=false;
  material.onBeforeCompile=shader=>{
    Object.assign(shader.uniforms,{
      marbleAtlas:{value:atlas}, marbleBounds:{value:limits}, marbleEyes:{value:eyes}
    });
    shader.vertexShader='varying vec3 stonePoint;\n'+shader.vertexShader.replace('#include <project_vertex>',
      '#include <project_vertex>\n stonePoint=(modelMatrix*vec4(transformed,1.)).xyz;');
    shader.fragmentShader=`varying vec3 stonePoint;
      uniform sampler2D marbleAtlas;
      uniform vec4 marbleBounds[${entries.length}];
      uniform vec3 marbleEyes[${entries.length}];
      vec3 roomReflection(vec3 color,vec3 N) {
        vec3 V=normalize(cameraPosition-stonePoint);
        vec3 origin=stonePoint+N*.14;
        vec3 ray=reflect(-V,N);
        for(int i=0;i<${entries.length};i++) {
          vec4 b=marbleBounds[i];
          if(any(lessThan(origin.xz,b.xy)) || any(greaterThan(origin.xz,b.zw))) continue;
          vec3 lo=vec3(b.x,0.,b.y),hi=vec3(b.z,2.72,b.w);
          vec3 edge=mix(lo,hi,step(vec3(0.),ray));
          vec3 t=(edge-origin)/(mix(vec3(-1.),vec3(1.),step(vec3(0.),ray))*max(abs(ray),vec3(.0001)));
          vec3 dir=normalize(origin+ray*max(.01,min(min(t.x,t.y),t.z))-marbleEyes[i]);
          vec2 uv=vec2(.5+atan(dir.x,-dir.z)/6.2831853,.5+asin(clamp(dir.y,-1.,1.))/3.14159265);
          vec2 cell=vec2(mod(float(i),5.),3.-floor(float(i)/5.));
          vec3 reflected=texture2D(marbleAtlas,(cell+clamp(uv,.003,.997))/vec2(5.,4.)).rgb;
          float grazing=pow(1.-clamp(dot(V,N),0.,1.),3.);
          return mix(color,reflected, .02+.05*grazing);
        }
        return color;
      }\n`+shader.fragmentShader.replace('#include <opaque_fragment>',
        'outgoingLight=roomReflection(outgoingLight,normalize((vec4(normal,0.)*viewMatrix).xyz));\n#include <opaque_fragment>');
  };
  material.needsUpdate=true;
}
