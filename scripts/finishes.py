"""Architectural finishes and furniture from the local Poly Haven library."""
import json
import math
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Vector
from PIL import Image

LIBRARY = Path(r"D:\blender texture imp\all")
CACHE = Path(tempfile.gettempdir()) / "riviera_finishes"
CACHE.mkdir(exist_ok=True)

def finish(material, surface, tint, gloss, strength, size=1024):
    folder = next(path for path in (LIBRARY / "02_PBR_Textures_PolyHaven_4K" / surface,
                                    LIBRARY / "02_PBR_Textures_PolyHaven" / surface) if path.is_dir())
    nodes = material.node_tree.nodes
    link = material.node_tree.links.new
    shader = nodes.get("Principled BSDF")
    for kind, socket in [('diff','Base Color'), ('rough','Roughness'), ('nor_gl','Normal')]:
        source = next(folder.glob(f"*_{kind}_*.jpg"))
        target = CACHE / f"{material.name}_{kind}.jpg"
        with Image.open(source) as original:
            im = original.convert('RGB').resize((size,size), Image.Resampling.LANCZOS)
        if kind == 'diff':
            lum = np.asarray(im.convert('L'),dtype=np.float32)
            pigment = np.array(list(bytes.fromhex(tint)))
            im = Image.fromarray(np.clip((lum / max(1,lum.mean()))[:,:,None] ** (.21 if surface in ('rough_linen','wool_boucle','velour_velvet') else .66) * pigment,0,255).astype('uint8'))
        if kind == 'diff' and material.name.startswith('Polished marble'):
            scan=lum
            light,dark=np.percentile(scan,[92,3])
            vein=np.clip((light-scan)/max(1,light-dark),0,1)**1.65
            im=Image.fromarray(np.clip(pigment-vein[:,:,None]*[42,47,49],0,255).astype('uint8'))
        if kind == 'rough':
            im = im.point(lambda v: min(255, int(gloss*255 + (v-128)*(.045 if material.name.startswith('Polished marble') else .32))))
        im.save(target, quality=89)
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(target))
        if kind != 'diff':
            tex.image.colorspace_settings.name = 'Non-Color'
        tex.image.pack()
        channel = tex.outputs['Color']
        if kind == 'nor_gl':
            normal = nodes.new("ShaderNodeNormalMap")
            normal.inputs['Strength'].default_value = strength
            link(channel, normal.inputs['Color'])
            channel = normal.outputs['Normal']
        link(channel, shader.inputs[socket])

def place_asset(name, placements):
    folder = LIBRARY / "01_3D_Models_PolyHaven_4K" / name
    source = next(folder.glob('*.gltf'))
    data = json.loads(source.read_text())
    dest = CACHE / name
    dest.mkdir(exist_ok=True)
    for buf in data['buffers']:
        buf['uri'] = (folder / buf['uri']).as_posix()
    for i, item in enumerate(data.get('images', [])):
        path = folder / item['uri']
        with Image.open(path) as original:
            im = original.convert('RGB')
            im.thumbnail((768,768),Image.Resampling.LANCZOS)
            im.save(dest / f"{i}.jpg",quality=86)
        item['uri'] = f"{i}.jpg"
    model = dest / source.name
    model.write_text(json.dumps(data))
    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(model))
    imported = set(bpy.context.scene.objects) - before
    meshes = [ob for ob in imported if ob.type == 'MESH']
    corners = [ob.matrix_world @ Vector(v) for ob in meshes for v in ob.bound_box]
    lo = Vector([min(v[i] for v in corners) for i in range(3)])
    hi = Vector([max(v[i] for v in corners) for i in range(3)])
    center = Vector(((lo.x+hi.x)/2,(lo.y+hi.y)/2,lo.z))
    from mathutils import Matrix
    for x,z,y,width,angle in placements:
        factor = width / max(hi.x-lo.x,hi.y-lo.y)
        transform = Matrix.Translation(((x-540)/32,-(z-305)/32,y)) @ Matrix.Rotation(angle,4,'Z') @ Matrix.Scale(factor,4) @ Matrix.Translation(-center)
        for ob in meshes:
            clone = ob.copy()
            clone.parent = None
            bpy.context.collection.objects.link(clone)
            clone.matrix_world = transform @ ob.matrix_world
    for ob in imported:
        bpy.data.objects.remove(ob,do_unlink=True)
    for im in bpy.data.images:
        if im.source == 'FILE' and im.has_data and not im.packed_file:
            im.pack()

