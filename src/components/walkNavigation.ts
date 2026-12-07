export type Rect = [number,number,number,number];
export type Navigation = { floors: Rect[]; solids: Rect[] };

export function canStand(layout: Navigation, x: number, z: number) {
  const radius=.16;
  for(const dx of [-radius,radius]) for(const dz of [-radius,radius]) {
    if(!layout.floors.some(([a,b,c,d])=>x+dx>=a && x+dx<=c && z+dz>=b && z+dz<=d)) return false;
  }
  return !layout.solids.some(([a,b,c,d])=>{
    const dx=x-Math.max(a,Math.min(c,x)), dz=z-Math.max(b,Math.min(d,z));
    return dx*dx+dz*dz<radius*radius;
  });
}
