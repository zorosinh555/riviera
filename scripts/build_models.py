"""Build Riviera Crown geometry. Run blender --background --python scripts/build_models.py."""
from pathlib import Path
from collections import defaultdict
import bpy, math, random, json
from mathutils import Vector
import numpy as np
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from optimize_glb import optimize
from reference_furniture import furnish
from master_finishes import high_resolution_finishes, mark_assets
from finishes import finish, place_asset, place_blend_asset, process_material_maps
from cycles_views import setup, tower_windows, tower_park, animate_tour, boulevard_cars

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public/models"
BLENDS = ROOT / "models"
OUT.mkdir(exist_ok=True, parents=True)
BLENDS.mkdir(exist_ok=True)
random.seed(812)
TAU = math.tau
# Geometry is assembled in browser coordinates, then converted to Blender axes.
def reset():
    global parts, mats
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    for fn in (plant, chair, sofa):
        for attr in ('meshes', 'prototype'):
            if hasattr(fn, attr):
                delattr(fn, attr)
    parts = defaultdict(lambda: [[], []])
    mats = {}
def material(name, color, rough=.65, metal=0, alpha=1, emission=0):
    rgb = [int(color[i:i+2],16)/255 for i in (0,2,4)]
    rgb = [((v+.055)/1.055)**2.4 if v>.04045 else v/12.92 for v in rgb]
    m = bpy.data.materials.new(name)
    m.diffuse_color = (*rgb,alpha)
    m.use_nodes=True
    p=m.node_tree.nodes.get("Principled BSDF")
    for key,val in [('Base Color',(*rgb,1)),('Roughness',rough),('Metallic',metal),('Alpha',alpha),('Emission Color',(*rgb,1)),('Emission Strength',emission)]:
        p.inputs[key].default_value=val
    if alpha < 1: m.surface_render_method='BLENDED'
    mats[name]=m

def skin(name,kind):
    # Tileable wood-grain, travertine and limestone detail with physical UV scale.
    n=256
    yy,xx=np.mgrid[0:n,0:n]/n*TAU
    noise=np.random.default_rng(721).normal(0,.022,(n,n))
    if kind=='oak':
        grain=(.87+.08*np.sin(yy*19+np.sin(xx)*1.6)+.04*np.cos(yy*53+np.sin(xx*2))+noise)
        seam=(np.arange(n)[:,None]%32<=1)
        grain=np.where(seam,grain*.75,grain)
    else:
        vein=np.sin(xx+yy+1.7*np.sin(yy)+.4*np.sin(xx*4+yy*5))
        grain=.96-.13*np.exp(-vein**2*160)+.035*np.cos(yy*7+xx)+noise*.45
    m=mats[name]; color=np.array(m.diffuse_color[:3]); arr=np.ones((n,n,4),np.float32)
    arr[:,:,:3]=np.clip(color[None,None,:]*grain[:,:,None],0,1)
    im=bpy.data.images.new(name+" surface",width=n,height=n,alpha=False)
    im.pixels.foreach_set(arr.ravel())
    im.pack()
    tex=m.node_tree.nodes.new("ShaderNodeTexImage");tex.image=im
    m.node_tree.links.new(tex.outputs['Color'],m.node_tree.nodes["Principled BSDF"].inputs['Base Color'])

def mesh(mat, verts, faces):
    v,f=parts[mat];i=len(v); v.extend((x,-z,y) for x,y,z in verts)
    f.extend(tuple(i+a for a in face) for face in faces)

def prism(mat,x,y,z,w,h,d,r=0,angle=0):
    # Horizontal rounded profile with sharp architectural edges.
    r=min(r,w*.49,d*.49)
    if r:
        outline=[]
        for a,cx,cz in [(0,w/2-r,d/2-r),(90,-w/2+r,d/2-r),(180,-w/2+r,-d/2+r),(270,w/2-r,-d/2+r)]:
            for k in range(5):
                q=math.radians(a+k*22.5);outline.append((cx+r*math.cos(q),cz+r*math.sin(q)))
    else: outline=[(w/2,d/2),(-w/2,d/2),(-w/2,-d/2),(w/2,-d/2)]
    c,s=math.cos(angle),math.sin(angle);n=len(outline)
    vs=[(x+a*c-b*s,y+dy,z+a*s+b*c) for dy in (0,h) for a,b in outline]
    fs=[tuple(range(n)),tuple(reversed(range(n,2*n)))]
    fs += [(i,i+n,(i+1)%n+n,(i+1)%n) for i in range(n)]
    mesh(mat,vs,fs)

def orb(mat,x,y,z,rx,ry,rz,n=10,rows=5):
    verts=[(x,y+ry,z)]
    for k in range(1,rows):
        phi=math.pi*k/rows
        for j in range(n):
            a=TAU*j/n
            verts.append((x+rx*math.sin(phi)*math.cos(a),y+ry*math.cos(phi),z+rz*math.sin(phi)*math.sin(a)))
    verts.append((x,y-ry,z));bottom=len(verts)-1
    fs=[]
    for j in range(n):
        k=(j+1)%n;fs.append((0,1+k,1+j))
        for row in range(rows-2):
            p=1+n*row;fs.append((p+j,p+k,p+n+k,p+n+j))
        p=1+n*(rows-2);fs.append((p+j,p+k,bottom))
    mesh(mat,verts,fs)

def output(name):
    uv_scales = {
        'Ivory linen': 0.55, 'Taupe linen': 0.55, 'Olive velvet': 0.55,
        'Slate textile': 0.55, 'Pale rug': 0.52,
        'Oak': 1.65, 'Walnut': 1.65, 'Terrace deck': 1.8, 'Brown leather': 1.1,
        'Brushed steel': 0.85, 'Fluted bronze': 1.0,
        'Polished marble floor': 2.4, 'Polished marble walls': 2.4,
        'Foyer marble': 2.4, 'Bath marble': 2.4, 'Travertine': 2.4, 'Smoked marble': 2.2,
    }
    for key,(v,f) in parts.items():
        me=bpy.data.meshes.new(key);me.from_pydata(v,[],f);me.update()
        ob=bpy.data.objects.new(key,me);bpy.context.collection.objects.link(ob);me.materials.append(mats[key])
        if any(node.type=='TEX_IMAGE' for node in mats[key].node_tree.nodes):
            uv=me.uv_layers.new()
            scale = uv_scales.get(key, 2.4)
            for p in me.polygons:
                axis=max(range(3),key=lambda i:abs(p.normal[i]))
                for loop in p.loop_indices:
                    co=me.vertices[me.loops[loop].vertex_index].co
                    uv.data[loop].uv=([co.y,co.x,co.x][axis]/scale,[co.z,co.z,co.y][axis]/scale)
    bpy.ops.outliner.orphans_purge(do_recursive=True)
    setup(name)
    animate_tour()
    bpy.ops.export_scene.gltf(filepath=str(OUT/(name+".glb")),export_format='GLB',export_animations=False)
    optimize(OUT/(name+'.glb'))
    high_resolution_finishes()
    mark_assets()
    bpy.ops.wm.save_as_mainfile(filepath=str(BLENDS/(name+".blend")),compress=True)

def palette():
    for n,c in {'Limestone':'d5c6ad','Carved sandstone':'b99872','Ivory plaster':'ebe2d4','Charcoal frames':'2d2b2d','Walnut':'7c563c','Oak':'ba9063','Terrace deck':'a6784b','Travertine':'e4d4bd','Smoked marble':'4f4b46','Foyer marble':'3e423f','Bath marble':'e4e6e8','Brushed steel':'d5d7da','Brown leather':'583d2e','Fluted bronze':'9c7544','Ivory linen':'eae2d5','Taupe linen':'b8a48e','Olive velvet':'8b8971','Slate textile':'76777e','Terracotta':'af705e','Porcelain':'faf5eb','Botanical dark':'496143','Botanical light':'758650','Bark':'594b38','Pale rug':'cbbca7','Water':'5dbcb9','Night glazing':'32434b','Sky glazing':'83a6af','Pool tile':'81c4be','Asphalt':'585653','Shadow':'393732'}.items():
        material(n,c,.24 if 'glazing' in n or n in ('Porcelain','Water') else .67,.48 if 'glazing' in n or n=='Fluted bronze' else (0.95 if n=='Brushed steel' else 0))
    material('Balustrade','d9ebed',.055,.10,.16)
    material('Brass','c8a56a',.22,.92)
    material('Cabinet lacquer','d8d0c3',.38,0,1,0)
    mats['Cabinet lacquer'].node_tree.nodes.get('Principled BSDF').inputs['Coat Weight'].default_value = 0.22
    mats['Cabinet lacquer'].node_tree.nodes.get('Principled BSDF').inputs['Coat Roughness'].default_value = 0.16
    material('Soft light','ffe6c2',.35,0,1,1.35)
    finish(mats['Oak'], 'coated_pine', 'ba9063', 0.38, 0.26, 1536, tint_mix=0.28, coat=0.18, coat_rough=0.24)
    finish(mats['Walnut'], 'american_walnut_veneer', '7c563c', 0.36, 0.28, 1536, tint_mix=0.24, coat=0.22, coat_rough=0.22)
    finish(mats['Terrace deck'], 'coated_pine', 'a6784b', 0.46, 0.34, 1536, tint_mix=0.26, grid=(1, 10), grout_px=2, grout_color=(0.22, 0.17, 0.13), coat=0.10, coat_rough=0.30)
    finish(mats['Travertine'], 'travertine_banded', 'e4d4bd', 0.27, 0.24, 1536, tint_mix=0.16, grid=(2, 3), grout_px=2, grout_color=(0.48, 0.43, 0.36), coat=0.16, coat_rough=0.14, ior=1.51)
    finish(mats['Smoked marble'], 'marble_dark', '4f4b46', 0.11, 0.18, 1536, tint_mix=0.24, rough_contrast=0.28, rough_bounds=(0.06, 0.28), coat=0.55, coat_rough=0.05, ior=1.54)
    finish(mats['Foyer marble'], 'marble_dark', '3e423f', 0.095, 0.16, 2048, tint_mix=0.12, rough_contrast=0.25, rough_bounds=(0.05, 0.22), grid=(2, 2), grout_px=3, grout_color=(0.18, 0.17, 0.16), coat=0.62, coat_rough=0.04, ior=1.55)
    finish(mats['Bath marble'], 'marble_cool', 'e4e6e8', 0.115, 0.15, 2048, tint_mix=0.12, rough_contrast=0.25, rough_bounds=(0.06, 0.26), grid=(2, 3), grout_px=3, grout_color=(0.56, 0.56, 0.55), coat=0.50, coat_rough=0.05, ior=1.54)
    finish(mats['Brushed steel'], 'brushed_metal', 'd5d7da', 0.24, 0.32, 1024, tint_mix=0.12, rough_contrast=0.55, rough_bounds=(0.14, 0.42), metallic=1.0, specular=0.55)
    finish(mats['Brown leather'], 'brown_leather', '583d2e', 0.42, 0.34, 1024, tint_mix=0.26, rough_contrast=0.48, rough_bounds=(0.28, 0.62), coat=0.12, coat_rough=0.28)
    finish(mats['Ivory plaster'], 'white_plaster_02', 'ebe2d4', 0.78, 0.10, 1024, tint_mix=0.80, ao_weight=0.12, specular=0.30)
    finish(mats['Ivory linen'], 'fabric_weave', 'f3ede3', 0.88, 0.40, 1024, tint_mix=0.78, ao_weight=0.38, rough_bounds=(0.76, 0.96), specular=0.16, sheen=0.45)
    finish(mats['Taupe linen'], 'fabric_weave', 'b8a48e', 0.86, 0.46, 1024, tint_mix=0.72, ao_weight=0.50, rough_bounds=(0.74, 0.96), specular=0.16, sheen=0.42)
    finish(mats['Olive velvet'], 'velour_velvet', '8b8971', 0.72, 0.38, 1024, tint_mix=0.66, ao_weight=0.45, rough_bounds=(0.56, 0.88), specular=0.22, sheen=0.65)
    finish(mats['Slate textile'], 'rough_linen', '76777e', 0.85, 0.44, 1024, tint_mix=0.72, ao_weight=0.48, rough_bounds=(0.72, 0.95), specular=0.16, sheen=0.42)
    finish(mats['Pale rug'], 'carpet_plush', 'cbbca7', 0.93, 0.65, 1024, tint_mix=0.78, ao_weight=0.55, rough_bounds=(0.82, 0.98), specular=0.12, sheen=0.50)
    material('Ceiling brass trim','c29c64',.26,.88)
    material('Ceiling cove light','ffe4c0',.35,0,1,1.65)
    material('Mirror silver','d8cfc4',.035,.98)

def tree(x,y,z,s):
    prism('Bark',x,y,z,.15*s,1.25*s,.15*s,.03)
    for j in range(6):
        a=j*2.399; r=(.31 if j else 0)*s
        orb('Botanical light' if j%3==0 else 'Botanical dark',x+math.cos(a)*r,y+(1.55+(j%3)*.20)*s,z+math.sin(a)*r,.55*s,.64*s,.55*s)
def tower():
    """Build true-proportion 1:1.56 33-storey tower + 4-unit H-plan core + site compound with Poly Haven 4K PBR & 3D assets."""
    import tempfile
    import bmesh
    try:
        from PIL import Image as PILImage
    except ImportError:
        PILImage = None

    if bpy.app.background:
        bpy.ops.wm.read_factory_settings(use_empty=True)
    else:
        bpy.ops.wm.read_homefile(use_empty=True)
        if hasattr(bpy.context.scene, "blendermcp_use_polyhaven"):
            bpy.context.scene.blendermcp_use_polyhaven = True
    bpy.context.preferences.filepaths.save_version = 0

    tex_4k = Path(r"D:\blender texture imp\all\02_PBR_Textures_PolyHaven_4K")
    tex_2k = Path(r"D:\blender texture imp\all\02_PBR_Textures_PolyHaven")
    models_ph = Path(r"D:\blender texture imp\all\01_3D_Models_PolyHaven")
    models_ph_4k = Path(r"D:\blender texture imp\all\01_3D_Models_PolyHaven_4K")
    hdri_path = Path(r"D:\blender texture imp\all\03_HDRI_Lighting\kloofendal_48d_partly_cloudy_puresky\kloofendal_48d_partly_cloudy_puresky_4k.hdr")
    tex_cache = Path(tempfile.gettempdir()) / "rc_polyhaven_2k"
    tex_cache.mkdir(parents=True, exist_ok=True)

    # Exact 1:1.56 photo proportions: 68.0m wide x 44.0m deep x 108.8m tall (33 floors @ 3.05m + 4.8m lobby + crown)
    lobby_h = 4.80
    floor_pitch = 3.05
    num_floors = 33
    refuge_floor = 18
    roof_z = lobby_h + num_floors * floor_pitch  # 105.45m

    def prepare_tex(src_path, cache_name, size=1024, tint_hex=None, tint_mix=0.0, brightness=1.0):
        if not src_path or not src_path.exists() or PILImage is None:
            return None
        out_path = tex_cache / f"{cache_name}_{size}.jpg"
        im = PILImage.open(src_path).convert("RGB")
        if im.size[0] != size or im.size[1] != size:
            im = im.resize((size, size), PILImage.Resampling.LANCZOS)
        arr = np.asarray(im, dtype=np.float32) / 255.0
        if abs(brightness - 1.0) > 1e-3:
            arr = np.clip(arr * brightness, 0.0, 1.0)
        if tint_hex is not None and tint_mix > 0.0:
            rgb = np.array([int(tint_hex[i:i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)
            lum = np.mean(arr, axis=2, keepdims=True)
            lum_norm = np.clip(lum / max(float(np.mean(lum)), 1e-4), 0.55, 1.35)
            tinted = np.clip(rgb[None, None, :] * lum_norm, 0.0, 1.0)
            arr = arr * (1.0 - tint_mix) + tinted * tint_mix
        PILImage.fromarray(np.clip(arr * 255.0, 0, 255).astype(np.uint8), mode="RGB").save(
            out_path, format="JPEG", quality=86, optimize=True
        )
        return out_path

    def make_pbr_mat(name, fallback_hex, roughness=0.6, metallic=0.0, alpha=1.0, emission=0.0,
                     surface=None, tex_size=1536, tint_mix=0.45, brightness=1.0,
                     normal_strength=0.42, ao_weight=0.45, grid=None, grout_px=2,
                     grout_color=(0.34, 0.31, 0.28), coat=0.0, coat_rough=0.12, specular=0.5, ior=1.5):
        rgb = [int(fallback_hex[i:i + 2], 16) / 255.0 for i in (0, 2, 4)]
        lin = [((v + 0.055) / 1.055) ** 2.4 if v > 0.04045 else v / 12.92 for v in rgb]
        mat = bpy.data.materials.new(name=name)
        mat.diffuse_color = (*lin, alpha)
        mat.use_nodes = True
        nt = mat.node_tree
        bsdf = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        bsdf.inputs["Base Color"].default_value = (*lin, 1.0)
        bsdf.inputs["Roughness"].default_value = roughness
        bsdf.inputs["Metallic"].default_value = metallic
        bsdf.inputs["Alpha"].default_value = alpha
        if "Specular IOR Level" in bsdf.inputs:
            bsdf.inputs["Specular IOR Level"].default_value = specular
        if "IOR" in bsdf.inputs:
            bsdf.inputs["IOR"].default_value = ior
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = coat
            bsdf.inputs["Coat Roughness"].default_value = coat_rough
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*lin, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission
        if alpha < 1.0:
            mat.surface_render_method = "BLENDED"
        if surface is not None:
            finish(
                mat, surface, tint=fallback_hex, gloss=roughness, strength=normal_strength,
                size=tex_size, tint_mix=tint_mix, ao_weight=ao_weight, brightness=brightness,
                grid=grid, grout_px=grout_px, grout_color=grout_color,
                metallic=metallic, specular=specular, coat=coat, coat_rough=coat_rough, ior=ior,
            )
        return mat

    t_mats = {
        "Limestone": make_pbr_mat(
            "PH_Limestone_Pier", "cfa47a", 0.58, surface="travertine_banded",
            tex_size=2048, tint_mix=0.45, brightness=0.88, normal_strength=0.48, ao_weight=0.48,
            grid=(2, 2), grout_px=3, grout_color=(0.40, 0.33, 0.26), ior=1.51,
        ),
        "CreamSpine": make_pbr_mat(
            "PH_Cream_Spine", "d8d2c8", 0.54, surface="white_stucco_02",
            tex_size=2048, tint_mix=0.55, brightness=0.90, normal_strength=0.38, ao_weight=0.44,
            grid=(2, 2), grout_px=2, grout_color=(0.44, 0.42, 0.39),
        ),
        "Charcoal": make_pbr_mat(
            "PH_Charcoal_Cladding", "2d2825", 0.38, 0.25, surface="concrete_tile_facade",
            tex_size=2048, tint_mix=0.68, brightness=0.82, normal_strength=0.45, ao_weight=0.48,
        ),
        "TimberSoffit": make_pbr_mat(
            "PH_Timber_Soffit", "c4722f", 0.34, surface="american_walnut_veneer",
            tex_size=2048, tint_mix=0.52, brightness=1.18, normal_strength=0.40,
            grid=(1, 10), grout_px=2, grout_color=(0.20, 0.11, 0.06), coat=0.18, coat_rough=0.20,
        ),
        "TimberDark": make_pbr_mat(
            "PH_Timber_Dark", "462d1c", 0.42, surface="black_walnut_veneer_01",
            tex_size=2048, tint_mix=0.54, brightness=0.92, normal_strength=0.38, coat=0.18, coat_rough=0.22,
        ),
        # Real interior depth + sky-reflecting architectural glazing
        "InteriorDark": make_pbr_mat("PH_Interior_Shadow", "1a1817", 0.90),
        "InteriorWarm": make_pbr_mat("PH_Interior_Warm", "ffd496", 0.55, emission=1.15),
        "GlassReflective": make_pbr_mat("PH_Glass_Reflective", "325161", 0.04, 0.18, alpha=0.58, coat=0.92, coat_rough=0.025, specular=0.85, ior=1.52),
        "GlassSky": make_pbr_mat("PH_Glass_Sky", "3d6175", 0.04, 0.22, alpha=0.76, coat=0.92, coat_rough=0.025, specular=0.85, ior=1.52),
        "GlassNight": make_pbr_mat("PH_Glass_Night", "22343f", 0.045, 0.28, alpha=0.90, coat=0.88, coat_rough=0.025, specular=0.80, ior=1.52),
        "Balustrade": make_pbr_mat("PH_Glass_Balustrade", "4c86a3", 0.04, 0.14, alpha=0.38, coat=0.90, coat_rough=0.025, specular=0.85, ior=1.52),
        "LobbyGlow": make_pbr_mat("PH_Lobby_Glow", "ffd080", 0.35, emission=3.4),
        "GranitePodium": make_pbr_mat(
            "PH_Podium_Granite", "b5afa5", 0.58, surface="paving_stones",
            tex_size=1024, tint_mix=0.35, normal_strength=0.42, ao_weight=0.52,
        ),
        "Asphalt": make_pbr_mat(
            "PH_Driveway_Asphalt", "444649", 0.76, surface="clean_asphalt",
            tex_size=1024, tint_mix=0.50, normal_strength=0.42,
        ),
        "Lawn": make_pbr_mat(
            "PH_Lawn_Grass", "4f7036", 0.88, surface="ground_moss",
            tex_size=1024, tint_mix=0.25, normal_strength=0.50, ao_weight=0.55,
        ),
        "PoolTile": make_pbr_mat("PH_Pool_Tile", "72c2bc", 0.26, 0.05, coat=0.25, coat_rough=0.10),
        "Water": make_pbr_mat("PH_Pool_Water", "27a6b6", 0.04, 0.38, coat=0.60, coat_rough=0.03),
        "CourtBlue": make_pbr_mat("PH_Court_Blue", "1c68ab", 0.52),
        "CourtGreen": make_pbr_mat("PH_Court_Green", "296c49", 0.62),
        "WhiteLine": make_pbr_mat("PH_White_Line", "f2efe9", 0.45),
        "IvoryLinen": make_pbr_mat("PH_Ivory_Linen", "eae2d5", 0.84, surface="fabric_weave", tex_size=512, tint_mix=0.70, normal_strength=0.35),
        "Bronze": make_pbr_mat("PH_Bronze", "a37b47", 0.24, 0.88, surface="brushed_metal", tex_size=256, tint_mix=0.72, normal_strength=0.28),
        "CarWhite": make_pbr_mat("PH_Car_White", "eceef0", 0.14, 0.82, coat=0.80, coat_rough=0.04),
        "CarSilver": make_pbr_mat("PH_Car_Silver", "b8bec4", 0.16, 0.85, coat=0.80, coat_rough=0.04),
        "CarRed": make_pbr_mat("PH_Car_Red", "8e2a28", 0.16, 0.78, coat=0.80, coat_rough=0.04),
        "CarDark": make_pbr_mat("PH_Car_Dark", "2a2e33", 0.16, 0.78, coat=0.80, coat_rough=0.04),
        "Tire": make_pbr_mat("PH_Tire", "1c1c1e", 0.85),
        "PlayYellow": make_pbr_mat("PH_Play_Yellow", "e0a92d", 0.38),
        "PlayRed": make_pbr_mat("PH_Play_Red", "c73b33", 0.38),
        "PlayPad": make_pbr_mat("PH_Play_Pad", "b59e85", 0.85),
        "Bark": make_pbr_mat("PH_Bark", "574636", 0.88, surface="bark_brown_02", tex_size=512, tint_mix=0.35, normal_strength=0.45),
        "LeafGreen": make_pbr_mat(
            "PH_Leaf_Green", "3c6626", 0.62,
        ),
        "LeafJacaranda": make_pbr_mat(
            "PH_Leaf_Jacaranda", "d46eb0", 0.58,
        ),
        "LeafCoral": make_pbr_mat(
            "PH_Leaf_Coral", "de8878", 0.58,
        ),
    }
    # Load botanical leaf textures cleanly onto leaf materials, sharing the normal map across leaf tints.
    p_lnor = prepare_tex(models_ph_4k / "pachira_aquatica_01/textures/pachira_aquatica_01_leaves_nor_gl_2k.jpg", "Leaf_shared_nor", 512)
    shared_leaf_nor = None
    if p_lnor:
        shared_leaf_nor = bpy.data.images.load(str(p_lnor), check_existing=False)
        shared_leaf_nor.colorspace_settings.name = "Non-Color"
        shared_leaf_nor.pack()
    for lkey, lhex, tmix, brt in [
        ("LeafGreen", "3c6626", 0.40, 1.05),
        ("LeafJacaranda", "d46eb0", 0.82, 1.18),
        ("LeafCoral", "de8878", 0.80, 1.18),
    ]:
        p_ldiff = prepare_tex(models_ph_4k / "pachira_aquatica_01/textures/pachira_aquatica_01_leaves_diff_2k.jpg", lkey + "_diff", 512, lhex, tmix, brt)
        lnt = t_mats[lkey].node_tree
        lbsdf = next(n for n in lnt.nodes if n.type == "BSDF_PRINCIPLED")
        if p_ldiff:
            lim = bpy.data.images.load(str(p_ldiff), check_existing=False)
            lim.colorspace_settings.name = "sRGB"
            lim.pack()
            ltex = lnt.nodes.new("ShaderNodeTexImage"); ltex.image = lim
            lnt.links.new(ltex.outputs["Color"], lbsdf.inputs["Base Color"])
        if shared_leaf_nor:
            ltex = lnt.nodes.new("ShaderNodeTexImage"); ltex.image = shared_leaf_nor
            lnrm = lnt.nodes.new("ShaderNodeNormalMap"); lnrm.inputs["Strength"].default_value = 0.42
            lnt.links.new(ltex.outputs["Color"], lnrm.inputs["Color"])
            lnt.links.new(lnrm.outputs["Normal"], lbsdf.inputs["Normal"])

    bdata = defaultdict(lambda: [[], []])

    def add_box(mkey, x1, y1, z1, x2, y2, z2, angle=0.0, pivot=None):
        if x1 > x2:
            x1, x2 = x2, x1
        if y1 > y2:
            y1, y2 = y2, y1
        if z1 > z2:
            z1, z2 = z2, z1
        corners = [
            (x1, y1, z1), (x2, y1, z1), (x2, y2, z1), (x1, y2, z1),
            (x1, y1, z2), (x2, y1, z2), (x2, y2, z2), (x1, y2, z2),
        ]
        if angle != 0.0:
            px, py = pivot if pivot else ((x1 + x2) * 0.5, (y1 + y2) * 0.5)
            c, s = math.cos(angle), math.sin(angle)
            corners = [(px + (x - px) * c - (y - py) * s, py + (x - px) * s + (y - py) * c, z) for x, y, z in corners]
        v, f = bdata[mkey]
        idx = len(v)
        v.extend(corners)
        f.extend([
            (idx + 0, idx + 3, idx + 2, idx + 1), (idx + 4, idx + 5, idx + 6, idx + 7),
            (idx + 0, idx + 1, idx + 5, idx + 4), (idx + 1, idx + 2, idx + 6, idx + 5),
            (idx + 2, idx + 3, idx + 7, idx + 6), (idx + 3, idx + 0, idx + 4, idx + 7),
        ])

    def add_cyl(mkey, cx, cy, z1, z2, rx, segs=14):
        v, f = bdata[mkey]
        idx = len(v)
        v.extend((cx + rx * math.cos(TAU * k / segs), cy + rx * math.sin(TAU * k / segs), z1) for k in range(segs))
        v.extend((cx + rx * math.cos(TAU * k / segs), cy + rx * math.sin(TAU * k / segs), z2) for k in range(segs))
        f.append(tuple(reversed(range(idx, idx + segs))))
        f.append(tuple(range(idx + segs, idx + 2 * segs)))
        for k in range(segs):
            kn = (k + 1) % segs
            f.append((idx + k, idx + kn, idx + segs + kn, idx + segs + k))

    def add_car(cx, cy, ang, body_mat, is_suv=False):
        c, s = math.cos(ang), math.sin(ang)
        def rot(lx, ly):
            return cx + lx * c - ly * s, cy + lx * s + ly * c
        # Lower chassis + cabin + wheels
        add_box(body_mat, cx - 2.25, cy - 0.92, 0.26, cx + 2.25, cy + 0.92, 0.92 if is_suv else 0.82, ang, (cx, cy))
        cab_x1, cab_x2 = (-1.55, 0.85) if is_suv else (-1.20, 0.65)
        cab_h = 1.62 if is_suv else 1.38
        add_box(body_mat, cx + cab_x1, cy - 0.84, 0.82, cx + cab_x2, cy + 0.84, cab_h, ang, (cx, cy))
        add_box("GlassNight", cx + cab_x1 - 0.04, cy - 0.86, 0.86, cx + cab_x2 + 0.04, cy + 0.86, cab_h - 0.08, ang, (cx, cy))
        for wx in (-1.38, 1.38):
            for wy in (-0.84, 0.84):
                px, py = rot(wx, wy)
                add_cyl("Tire", px, py, 0.0, 0.56, 0.34, 12)

    def add_umbrella(cx, cy, z0):
        add_cyl("Bronze", cx, cy, z0, z0 + 2.45, 0.05, 8)
        add_cyl("IvoryLinen", cx, cy, z0 + 2.22, z0 + 2.36, 1.45, 10)
        add_cyl("IvoryLinen", cx, cy, z0 + 2.36, z0 + 2.58, 0.98, 10)

    # =========================================================================
    # 1. TOWER PIERS, CORNER U-PORTALS, STONE REVEALS, CENTRAL SPINE & CORE
    # =========================================================================
    top_crown = roof_z + 3.35  # 108.8m (68.0 / 108.8 = 1:1.60 matching photo!)
    for sx in (-1, 1):
        for sy in (-1, 1):
            # Outer Corner Shear Wall (29.44..34.00) with crisp non-overlapping vertical panel seam at 31.72
            add_box("Limestone", sx * 31.76, sy * 17.50, 0.0, sx * 34.00, sy * 22.00, top_crown)
            add_box("Limestone", sx * 29.44, sy * 17.50, 0.0, sx * 31.68, sy * 22.00, top_crown)
            add_box("Limestone", sx * 31.68, sy * 17.50, 0.0, sx * 31.76, sy * 21.95, top_crown - 0.04)

            # Inner-outer corner portal pier (23.32..24.48), rises full height to top_crown
            add_box("Limestone", sx * 23.32, sy * 18.00, 0.0, sx * 24.48, sy * 22.00, top_crown)
            # Crown top U-portal header beam strictly BETWEEN piers (24.48..29.44 -> zero coplanar overlap!)
            add_box("Limestone", sx * 24.48, sy * 18.80, roof_z + 1.55, sx * 29.44, sy * 22.00, top_crown)

            # Side return shear wall framing the deep East/West lightwell (Y = 4.4..6.2)
            add_box("Limestone", sx * 32.40, sy * 4.40, 0.0, sx * 34.00, sy * 6.20, top_crown)
            add_box("Limestone", sx * 29.44, sy * 4.40, 0.0, sx * 32.40, sy * 5.60, roof_z + 1.80)

            # Transition pier (18.16..19.38) + top header strictly BETWEEN 19.38..23.32
            add_box("Limestone", sx * 18.16, sy * 18.00, 0.0, sx * 19.38, sy * 21.15, roof_z + 2.15)
            add_box("Limestone", sx * 19.38, sy * 19.20, roof_z + 0.25, sx * 23.32, sy * 21.15, roof_z + 2.15)
            # Slender dark-bay divider fin (19.95..20.48)
            add_box("CreamSpine", sx * 19.95, sy * 18.80, lobby_h, sx * 20.48, sy * 20.30, roof_z + 0.25)

            # Wide balcony wing framing fins (15.84 & 6.12)
            add_box("Limestone", sx * 15.36, sy * 17.40, lobby_h, sx * 15.86, sy * 22.00, roof_z + 2.15)
            add_box("Limestone", sx * 6.08, sy * 17.40, lobby_h, sx * 6.58, sy * 22.00, roof_z + 2.15)

            # Ground lobby structural columns under wide balcony fins
            add_box("Limestone", sx * 15.30, sy * 18.00, 0.0, sx * 15.92, sy * 21.40, lobby_h)
            add_box("Limestone", sx * 6.02, sy * 18.00, 0.0, sx * 6.64, sy * 21.40, lobby_h)
            add_box("Limestone", sx * 18.12, sy * 18.00, 0.0, sx * 19.42, sy * 21.10, lobby_h)

            # Central atrium dark jamb piers (3.95..6.08)
            add_box("Charcoal", sx * 3.95, sy * 16.80, 0.0, sx * 6.08, sy * 19.30, roof_z)

            # Main wing apartment backing mass (recessed behind 1.2m deep interior room pockets!)
            add_box("Charcoal", sx * 6.08, sy * 4.50, 0.0, sx * 29.44, sy * 17.40, roof_z)
            add_box("Limestone", sx * 29.44, sy * 6.20, 0.0, sx * 31.80, sy * 17.50, roof_z)

    # Central Cream Vertical Spine (X = -0.88..+0.88) & Crown Header Bridge
    for sy in (-1, 1):
        add_box("CreamSpine", -0.88, sy * 17.10, lobby_h, 0.88, sy * 19.15, roof_z - 1.85)
        add_box("CreamSpine", -6.12, sy * 17.50, roof_z - 1.95, 6.12, sy * 19.25, roof_z)
        add_box("TimberDark", -6.12, sy * 16.60, roof_z, 6.12, sy * 18.25, roof_z + 0.95)
        add_box("CreamSpine", -0.32, sy * 18.20, 0.0, 0.32, sy * 21.60, lobby_h - 0.05)

    # Central Lift/Stair Core (X in [-16.0, +16.0], Y in [-4.5, +4.5])
    add_box("Limestone", -10.8, -4.5, 0.0, 10.8, 4.5, roof_z)
    add_box("Charcoal", -16.0, -4.3, 0.0, -10.8, 4.3, roof_z)
    add_box("Charcoal", 10.8, -4.3, 0.0, 16.0, 4.3, roof_z)
    add_box("Charcoal", -6.08, -17.1, 0.0, 6.08, -4.5, roof_z)
    add_box("Charcoal", -6.08, 4.5, 0.0, 6.08, 17.1, roof_z)

    # =========================================================================
    # 2. DOUBLE-HEIGHT ARRIVAL LOBBY (Z = 0.0..4.80m)
    # =========================================================================
    for sy in (-1, 1):
        add_box("LobbyGlow", -29.2, sy * 17.50, 0.80, 29.2, sy * 18.90, lobby_h - 0.30)
        add_box("GlassReflective", -29.2, sy * 18.95, 0.80, 29.2, sy * 19.05, lobby_h - 0.30)
        for mx in range(-28, 29, 3):
            add_box("Charcoal", mx - 0.07, sy * 18.92, 0.80, mx + 0.07, sy * 19.15, lobby_h - 0.25)
        # Wide entrance canopy with warm teak soffit
        add_box("Limestone", -15.86, sy * 18.0, lobby_h - 0.42, 15.86, sy * 22.25, lobby_h)
        add_box("TimberSoffit", -15.60, sy * 18.2, lobby_h - 0.50, 15.60, sy * 22.05, lobby_h - 0.40)
        add_box("Limestone", -29.44, sy * 18.0, lobby_h - 0.42, -24.48, sy * 22.00, lobby_h)
        add_box("Limestone", 24.48, sy * 18.0, lobby_h - 0.42, 29.44, sy * 22.00, lobby_h)

    # =========================================================================
    # 3. 33 FLOORS WITH DEEP BALCONIES, WOOD SOFFITS & REAL INTERIOR DEPTH
    # =========================================================================
    for fl in range(1, num_floors + 1):
        z0 = lobby_h + (fl - 1) * floor_pitch
        is_refuge = (fl == refuge_floor)
        for sx in (-1, 1):
            for sy in (-1, 1):
                # The reference has a continuous limestone belt across the recessed bays.
                if is_refuge:
                    add_box("Limestone", sx * 0.88, sy * 19.1, z0 + .12,
                            sx * 29.44, sy * 22.08, z0 + .58)
                # Crisp non-overlapping balcony slab fascia nose & soffit return lip.
                for inner, outer in ((6.58, 15.36), (24.48, 29.44)):
                    add_box("Limestone", sx * inner, sy * 22.00, z0,
                            sx * outer, sy * 22.08, z0 + .38)
                    add_box("Limestone", sx * inner, sy * 21.82, z0 - .08,
                            sx * outer, sy * 22.08, z0)

                # --- A. Wide Cantilevered Balcony Wing (6.58..15.36, 3.4m deep!) ---
                add_box("Limestone", sx * 6.58, sy * 18.55, z0, sx * 15.36, sy * 22.00, z0 + 0.38)
                add_box("TimberSoffit", sx * 6.62, sy * 18.58, z0 - 0.06, sx * 15.32, sy * 21.82, z0)
                # Real recessed room interior behind sliding doors (Y = 17.45..18.55)
                warm_room = ((fl * 7 + (1 if sx > 0 else 0) + (2 if sy > 0 else 0)) % 5 == 0)
                add_box("InteriorWarm" if warm_room else "InteriorDark",
                        sx * 6.62, sy * 17.42, z0 + 0.38, sx * 15.32, sy * 17.55, z0 + floor_pitch - 0.12)
                add_box("GlassReflective", sx * 6.62, sy * 18.52, z0 + 0.38, sx * 15.32, sy * 18.60, z0 + floor_pitch - 0.05)
                for mx in (8.3, 10.1, 11.9, 13.7):
                    add_box("Charcoal", sx * (mx - 0.06), sy * 18.48, z0 + 0.38, sx * (mx + 0.06), sy * 18.70, z0 + floor_pitch - 0.04)
                # Drapery and jamb returns give the recessed windows a readable depth in daylight.
                for edge in (6.78,14.23):
                    curtain_width = .46 + ((fl + int(edge) + sx) % 4) * .15
                    add_box("IvoryLinen",sx*edge,sy*18.33,z0+.40,sx*(edge+curtain_width),sy*18.44,z0+2.91)
                if is_refuge:
                    add_box("Limestone", sx * 6.58, sy * 21.25, z0 + 0.38, sx * 15.36, sy * 22.00, z0 + 1.48)
                    add_box("Charcoal", sx * 6.58, sy * 18.55, z0 + 1.48, sx * 15.36, sy * 21.25, z0 + floor_pitch - 0.05)
                else:
                    add_box("Balustrade", sx * 6.60, sy * 21.86, z0 + 0.38, sx * 15.34, sy * 21.95, z0 + 1.28)
                    add_box("Charcoal", sx * 6.60, sy * 21.84, z0 + 1.27, sx * 15.34, sy * 21.97, z0 + 1.34)
                    for mx in (8.2, 10.1, 11.9, 13.8):
                        add_box("Charcoal", sx * (mx - 0.04), sy * 21.85, z0 + 0.38, sx * (mx + 0.04), sy * 21.96, z0 + 1.28)

                # --- B. Outer Recessed Balcony Bay (24.48..29.44, 3.2m deep!) ---
                add_box("Limestone", sx * 24.48, sy * 18.75, z0, sx * 29.44, sy * 22.00, z0 + 0.38)
                add_box("TimberSoffit", sx * 24.52, sy * 18.78, z0 - 0.06, sx * 29.40, sy * 21.82, z0)
                add_box("InteriorWarm" if (fl + 2) % 6 == 0 else "InteriorDark",
                        sx * 24.52, sy * 17.55, z0 + 0.38, sx * 29.40, sy * 17.68, z0 + floor_pitch - 0.12)
                add_box("GlassReflective", sx * 24.52, sy * 18.72, z0 + 0.38, sx * 29.40, sy * 18.80, z0 + floor_pitch - 0.05)
                for mx in (26.1, 27.8):
                    add_box("Charcoal", sx * (mx - 0.06), sy * 18.68, z0 + 0.38, sx * (mx + 0.06), sy * 18.90, z0 + floor_pitch - 0.04)
                for edge in (24.68, 28.55):
                    curtain_w = .42 + ((fl + int(edge) + sy) % 3) * .12
                    add_box("IvoryLinen", sx * edge, sy * 18.48, z0 + .40, sx * (edge + curtain_w), sy * 18.60, z0 + 2.91)
                if is_refuge:
                    add_box("Limestone", sx * 24.48, sy * 21.25, z0 + 0.38, sx * 29.44, sy * 22.00, z0 + 1.48)
                    add_box("Charcoal", sx * 24.48, sy * 18.75, z0 + 1.48, sx * 29.44, sy * 21.25, z0 + floor_pitch - 0.05)
                else:
                    add_box("Balustrade", sx * 24.50, sy * 21.86, z0 + 0.38, sx * 29.42, sy * 21.95, z0 + 1.28)
                    add_box("Charcoal", sx * 24.50, sy * 21.84, z0 + 1.27, sx * 29.42, sy * 21.97, z0 + 1.34)
                    add_box("Charcoal", sx * 26.92, sy * 21.85, z0 + 0.38, sx * 27.00, sy * 21.96, z0 + 1.28)

                # --- C. Dark-Clad Inset Window Bay (19.38..23.32) ---
                add_box("Charcoal", sx * 19.38, sy * 18.20, z0, sx * 23.32, sy * 19.85, z0 + 0.98)
                add_box("Charcoal", sx * 19.38, sy * 18.20, z0 + 2.75, sx * 23.32, sy * 19.85, z0 + floor_pitch)
                add_box("Charcoal", sx * 22.35, sy * 18.20, z0 + 0.98, sx * 23.32, sy * 19.85, z0 + 2.75)
                add_box("GlassSky" if fl % 2 == 0 else "GlassNight",
                        sx * 20.48, sy * 18.50, z0 + 0.98, sx * 22.35, sy * 19.15, z0 + 2.75)
                add_box("Charcoal", sx * 21.38, sy * 18.50, z0 + 0.98, sx * 21.46, sy * 19.30, z0 + 2.75)
                add_box("Charcoal", sx * 20.48, sy * 18.50, z0 + 1.84, sx * 22.35, sy * 19.30, z0 + 1.92)

                # --- D. Dark Shadow Slit Bay (15.86..18.16) ---
                add_box("Charcoal", sx * 15.86, sy * 18.10, z0, sx * 18.16, sy * 19.95, z0 + 1.05)
                add_box("Charcoal", sx * 15.86, sy * 18.10, z0 + 2.70, sx * 18.16, sy * 19.95, z0 + floor_pitch)
                add_box("GlassNight", sx * 16.05, sy * 18.40, z0 + 1.05, sx * 17.95, sy * 19.05, z0 + 2.70)

                # --- E. Central Atrium Recessed Bay (0.88..3.95) ---
                add_box("Limestone", sx * 0.88, sy * 17.20, z0, sx * 3.95, sy * 19.10, z0 + 0.34)
                add_box("Charcoal", sx * 0.88, sy * 17.20, z0 + 0.34, sx * 3.95, sy * 18.20, z0 + 0.92)
                add_box("GlassSky" if fl % 2 == 1 else "GlassNight",
                        sx * 0.92, sy * 17.45, z0 + 0.92, sx * 3.92, sy * 17.95, z0 + floor_pitch - 0.08)
                add_box("Charcoal", sx * 2.38, sy * 17.45, z0 + 0.92, sx * 2.46, sy * 18.15, z0 + floor_pitch - 0.08)
                if not is_refuge:
                    add_box("Balustrade", sx * 0.92, sy * 18.96, z0 + 0.34, sx * 3.92, sy * 19.05, z0 + 1.12)
                    add_box("Charcoal", sx * 0.92, sy * 18.94, z0 + 1.11, sx * 3.92, sy * 19.07, z0 + 1.17)
                else:
                    add_box("Charcoal", sx * 0.88, sy * 17.20, z0 + 0.34, sx * 3.95, sy * 19.05, z0 + floor_pitch - 0.04)

                # --- F. Side Facade Windows & Lightwell Core Windows (West/East flanks) ---
                add_box("Limestone", sx * 31.80, sy * 6.20, z0, sx * 32.85, sy * 17.50, z0 + 0.38)
                add_box("Charcoal", sx * 31.80, sy * 6.20, z0 + 0.38, sx * 32.25, sy * 17.50, z0 + 0.98)
                add_box("GlassReflective", sx * 31.80, sy * 6.45, z0 + 0.98, sx * 31.95, sy * 17.25, z0 + floor_pitch - 0.12)
                for wy in (8.5, 11.2, 13.9, 16.0):
                    add_box("Charcoal", sx * 31.80, sy * (wy - 0.06), z0 + 0.38, sx * 32.30, sy * (wy + 0.06), z0 + floor_pitch - 0.05)
                add_box("Balustrade", sx * 32.72, sy * 6.28, z0 + 0.38, sx * 32.82, sy * 17.42, z0 + 1.24)
                add_box("Limestone", sx * 16.00, sy * 4.35, z0, sx * 29.44, sy * 4.70, z0 + 0.36)
                add_box("GlassNight", sx * 17.50, sy * 4.42, z0 + 0.95, sx * 27.80, sy * 4.58, z0 + floor_pitch - 0.25)
                for lx in (19.5, 22.5, 25.5):
                    add_box("Charcoal", sx * (lx - 0.08), sy * 4.35, z0 + 0.36, sx * (lx + 0.08), sy * 4.66, z0 + floor_pitch - 0.05)

        for sx in (-1, 1):
            add_box("Limestone", sx * 15.80, -4.40, z0, sx * 16.25, 4.40, z0 + 0.36)
            add_box("InteriorWarm" if fl % 4 == 0 else "GlassNight", sx * 15.95, -3.60, z0 + 0.36, sx * 16.10, 3.60, z0 + floor_pitch - 0.12)
            for ly in (-1.8, 0.0, 1.8):
                add_box("Charcoal", sx * 15.88, ly - 0.07, z0 + 0.36, sx * 16.18, ly + 0.07, z0 + floor_pitch - 0.05)

    # =========================================================================
    # 4. H-PLAN ROOFTOP CROWN, DARK WALNUT PERGOLAS & SKY INFINITY POOL
    # =========================================================================
    for sy in (-1, 1):
        add_box("Limestone", -34.00, sy * 4.50, roof_z - 0.35, 34.00, sy * 17.45, roof_z)
        add_box("TimberSoffit", -32.20, sy * 4.75, roof_z, 32.20, sy * 17.35, roof_z + 0.16)
        for sx in (-1, 1):
            add_box("Limestone", sx * 6.08, sy * 17.35, roof_z - 0.35, sx * 29.44, sy * 22.00, roof_z)
            add_box("TimberSoffit", sx * 6.20, sy * 17.35, roof_z, sx * 29.25, sy * 21.85, roof_z + 0.16)
            # Signature Dark Walnut Slatted Pergolas over Wide Balconies (matches elev_top.png!)
            add_box("TimberDark", sx * 6.15, sy * 17.45, roof_z + 1.95, sx * 15.80, sy * 21.95, roof_z + 2.30)
            for k in range(18):
                px = sx * (6.45 + k * 0.54)
                add_box("TimberDark", px - 0.05, sy * 21.82, roof_z + 0.16, px + 0.05, sy * 21.96, roof_z + 2.28)
                add_box("TimberDark", px - 0.06, sy * 17.50, roof_z + 2.00, px + 0.06, sy * 21.88, roof_z + 2.25)
            add_box("Limestone", sx * 24.7, sy * 18.8, roof_z + 0.16, sx * 29.2, sy * 21.7, roof_z + 0.72)
            add_box("Balustrade", sx * 6.15, sy * 21.86, roof_z + 0.16, sx * 18.16, sy * 21.95, roof_z + 1.15)
            add_box("Charcoal", sx * 6.15, sy * 21.84, roof_z + 1.14, sx * 18.16, sy * 21.97, roof_z + 1.20)
            add_box("Balustrade", sx * 16.2, sy * 4.65, roof_z + 0.16, sx * 32.3, sy * 4.78, roof_z + 1.15)
            add_box("Balustrade", sx * 32.35, sy * 6.1, roof_z + 0.16, sx * 32.48, sy * 17.2, roof_z + 1.15)
    add_box("Limestone", -16.00, -4.50, roof_z - 0.35, 16.00, 4.50, roof_z)
    add_box("TimberSoffit", -15.85, -4.40, roof_z, 15.85, 4.40, roof_z + 0.16)
    add_box("Limestone", -5.8, -3.8, roof_z + 0.16, 5.8, 3.8, roof_z + 2.9)
    add_box("Charcoal", -5.6, -3.9, roof_z + 2.55, 5.6, 3.9, roof_z + 3.1)
    add_box("PoolTile", -25.0, 6.0, roof_z + 0.16, -7.5, 15.8, roof_z + 0.52)
    add_box("Water", -24.6, 6.4, roof_z + 0.50, -7.9, 15.4, roof_z + 0.54)
    add_box("Balustrade", -6.1, -17.2, roof_z + 0.16, 6.1, -17.08, roof_z + 1.15)
    add_box("Balustrade", -6.1, 17.08, roof_z + 0.16, 6.1, 17.2, roof_z + 1.15)

    # =========================================================================
    # 5. COMPOUND SITE PLAN (102m x 84m) + FOREGROUND BOULEVARD MATCHING PHOTO
    # =========================================================================
    add_box("GranitePodium", -51.0, -35.8, -0.22, 51.0, 40.5, 0.0)
    add_box("Limestone", -34.8, -22.5, 0.0, 34.8, 22.5, 0.80)  # Raised lobby plinth (0.8m)

    # Perimeter compound walls
    add_box("Limestone", -51.0, 40.0, 0.0, 51.0, 40.5, 1.8)
    add_box("Limestone", 50.5, -35.8, 0.0, 51.0, 40.5, 1.8)
    add_box("Limestone", -51.0, -35.8, 0.0, -50.5, 40.5, 1.8)

    # Stepped foreground terraced retaining walls & manicured green hedge planters (elev_bot.png!)
    add_box("Limestone", -33.5, -34.8, 0.0, 7.4, -34.0, 0.95)
    add_box("Limestone", -33.5, -31.8, 0.0, 7.4, -31.0, 1.45)
    add_box("Limestone", 7.8, -34.8, 0.0, 32.5, -34.0, 0.55)
    add_box("Lawn", -33.2, -34.0, 0.0, 7.2, -31.8, 0.72)
    add_box("Lawn", -33.2, -31.0, 0.0, 7.2, -28.0, 1.25)
    # Central Arrival Steps & Circular Forecourt (09)
    for s in range(5):
        add_box("GranitePodium", -10.5 - s * 0.4, -29.5 - s * 0.85, 0.0, 10.5 + s * 0.4, -22.5, 0.80 - s * 0.14)

    # Shallow blue water feature inside the right-hand planted forecourt.
    add_box("Limestone", 7.8, -33.8, 0, 32.5, -23.6, .42)
    add_box("PoolTile", 8.1, -33.5, .42, 32.2, -23.9, .45)
    add_box("Water", 8.25, -33.35, .45, 32.05, -24.05, .48)

    # Left Entry Driveway, Tall Monolith Sign, Gatehouse (01) & Parking Cars
    add_box("Asphalt", -43.5, -36.0, 0.0, -34.5, -22.5, 0.05)
    add_box("Limestone", -49.5, -35.5, 0.0, -44.2, -31.5, 3.4)
    add_box("Charcoal", -49.8, -35.8, 3.2, -43.9, -31.2, 3.6)
    add_box("Limestone", -47.2, -26.5, 0.0, -46.2, -24.5, 8.2)  # Tall entrance pylon visible on left in photo!
    add_box("PlayRed", -43.8, -34.0, 1.1, -35.5, -33.9, 1.22)
    add_box("Asphalt", -33.0, -34.0, 0.0, -14.0, -25.5, 0.05)
    for sx in (-29.5, -23.5, -17.5):
        add_box("WhiteLine", sx, -33.6, 0.05, sx + 0.10, -26.0, 0.07)
    add_car(-38.8, -28.0, 0.55, "CarRed")
    add_car(-26.5, -29.8, 1.57, "CarSilver")
    add_car(-20.5, -29.8, 1.57, "CarDark")

    # Right Exit Driveway & Gatehouse (01)
    add_box("Asphalt", 34.5, -36.0, 0.0, 43.5, -22.5, 0.05)
    add_box("Limestone", 44.2, -35.5, 0.0, 49.8, -31.5, 3.4)
    add_box("Charcoal", 43.9, -35.8, 3.2, 50.1, -31.2, 3.6)

    # West Swimming Pool Deck (03), Change Room, 4 Umbrellas, Services
    add_box("TimberSoffit", -49.8, -27.5, 0.0, -35.5, -4.5, 0.28)
    add_box("PoolTile", -46.5, -24.5, 0.24, -40.5, -10.5, 0.34)
    add_box("Water", -46.1, -24.1, 0.30, -40.9, -10.9, 0.36)
    add_box("Limestone", -49.4, -22.0, 0.28, -47.2, -13.0, 3.0)
    add_box("Charcoal", -49.6, -22.2, 3.0, -47.0, -12.8, 3.25)
    for uy in (-22.5, -19.0, -15.5, -12.0):
        add_box("IvoryLinen", -39.2, uy - 0.45, 0.28, -37.0, uy + 0.45, 0.52)
        add_umbrella(-38.1, uy, 0.28)
    add_box("Charcoal", -48.5, -3.0, 0.0, -38.5, 2.2, 2.8, 0.35)
    add_box("Limestone", -49.2, 12.0, 0.0, -43.5, 18.0, 2.6, -0.18)

    # North Basement Ramp (02), Lawn (04), Kids Play (05), Club House (06)
    add_box("Asphalt", -26.0, 24.5, 0.0, -2.5, 34.0, 0.10, 0.32)
    for k in range(13):
        rx, ry = -23.5 + k * 1.65, 25.8 + k * 0.56
        add_box("GranitePodium", rx - 0.16, ry - 3.6, 0.08, rx + 0.16, ry + 3.6, 0.16, 0.32)
    add_box("Lawn", -16.0, 23.0, 0.0, 1.0, 25.2, 0.28)
    add_box("Lawn", 2.0, 23.2, 0.0, 28.0, 34.2, 0.15)
    add_box("Limestone", 1.8, 23.0, 0.0, 28.2, 23.4, 0.26)
    add_box("PlayPad", 21.0, 34.8, 0.0, 29.5, 39.2, 0.12)
    add_box("PlayYellow", 22.8, 36.0, 0.12, 26.0, 37.8, 2.0)
    add_box("PlayRed", 26.0, 36.4, 0.12, 28.2, 37.4, 1.35)
    add_box("Limestone", 32.0, 25.5, 0.0, 46.5, 39.2, 4.5)
    add_box("Charcoal", 31.6, 25.1, 4.2, 46.9, 39.6, 4.8)
    add_box("GlassSky", 32.4, 25.3, 0.25, 46.1, 25.6, 3.8)
    add_box("TimberSoffit", 33.0, 22.5, 0.0, 45.2, 25.5, 0.18)
    for px in range(33, 45, 2):
        add_box("TimberDark", px - 0.08, 22.6, 3.2, px + 0.08, 25.5, 3.45)

    # East Feature Walkway (07) with 4 Circular Planters
    for cy in (-20.0, -8.0, 4.0, 16.0):
        add_cyl("Limestone", 44.5, cy, 0.0, 0.55, 2.1, 18)
        add_cyl("Lawn", 44.5, cy, 0.50, 0.60, 1.8, 18)

    # Front Boulevard Highway + Striped Curb Divider + Cars (aligned cleanly across compound frontage!)
    add_box("Asphalt", -51.0, -47.5, -0.18, 51.0, -35.8, -0.02)
    for cx in range(-51, 51, 2):
        add_box("WhiteLine" if (cx // 2) % 2 == 0 else "Charcoal", cx, -36.2, -0.02, cx + 2.0, -35.6, 0.30)
        add_box("WhiteLine" if (cx // 2) % 2 == 0 else "Charcoal", cx, -41.9, -0.02, cx + 2.0, -41.4, 0.22)
    for lx in range(-48, 48, 7):
        add_box("WhiteLine", lx, -39.0, -0.02, lx + 3.2, -38.85, 0.0)
        add_box("WhiteLine", lx, -44.7, -0.02, lx + 3.2, -44.55, 0.0)
    # Detailed boulevard vehicles are instanced after the material batches are built.

    for mkey, (verts, faces) in bdata.items():
        if not verts:
            continue
        me = bpy.data.meshes.new("RC_" + mkey)
        me.from_pydata(verts, [], faces)
        me.update()
        ob = bpy.data.objects.new("RC_" + mkey, me)
        bpy.context.collection.objects.link(ob)
        me.materials.append(t_mats[mkey])
        uv = me.uv_layers.new(name="UVMap")
        uv_s = 6.10 if mkey in ("Limestone", "CreamSpine") else 5.0 if mkey in ("GranitePodium", "Asphalt", "Lawn") else 3.2
        for p in me.polygons:
            ax = max(range(3), key=lambda i: abs(p.normal[i]))
            for li in p.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co
                u = [co.y, co.x, co.x][ax] / uv_s
                v = ((co.z - lobby_h) if ax != 2 else co.y) / uv_s
                uv.data[li].uv = (u, v)

    # =========================================================================
    # 6. GENUINE POLY HAVEN BOTANICAL TREES (Real Trunks + Real 3D Leaf Meshes!)
    # =========================================================================
    # Load real 3D foliage cluster from Poly Haven pachira_aquatica_01_2k.gltf
    leaf_sprig_bm = None
    pa_gltf = models_ph_4k / "pachira_aquatica_01/pachira_aquatica_01_2k.gltf"
    if pa_gltf.exists():
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(pa_gltf))
        pa_objs = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
        src_leaf = next((o for o in pa_objs if "leaves_b" in o.name), None) or next((o for o in pa_objs if "leaves" in o.name), None)
        if src_leaf:
            mod = src_leaf.modifiers.new("Dec", "DECIMATE")
            mod.ratio = 0.24
            deps = bpy.context.evaluated_depsgraph_get()
            dec_me = bpy.data.meshes.new_from_object(src_leaf.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
            leaf_sprig_bm = bmesh.new()
            leaf_sprig_bm.from_mesh(dec_me)
            # Center sprig at origin
            cen = sum((v.co for v in leaf_sprig_bm.verts), Vector()) / max(len(leaf_sprig_bm.verts), 1)
            for v in leaf_sprig_bm.verts:
                v.co -= cen
            bpy.data.meshes.remove(dec_me)
        for o in pa_objs:
            bpy.data.objects.remove(o, do_unlink=True)

    def ph_botanical_tree(name, blend_path, trunk_name, leaf_mat, scale_h, spread):
        if not blend_path.exists():
            return None
        with bpy.data.libraries.load(str(blend_path), link=False) as (src, dst):
            dst.objects = [n for n in src.objects if n == trunk_name]
        if not dst.objects:
            return None
        ob = dst.objects[0]
        bpy.context.collection.objects.link(ob)
        mod = ob.modifiers.new("Dec", "DECIMATE")
        mod.ratio = 0.008 if "island_tree_01_LOD1" in trunk_name else 0.08
        deps = bpy.context.evaluated_depsgraph_get()
        me = bpy.data.meshes.new_from_object(ob.evaluated_get(deps), preserve_all_data_layers=False, depsgraph=deps)
        ob.modifiers.clear()
        ob.data = me
        zs = [v.co.z for v in me.vertices] or [0.0, 10.0]
        s = scale_h / max(max(zs) - min(zs), 0.1)
        zmin = min(zs)
        for v in me.vertices:
            v.co.x *= s
            v.co.y *= s
            v.co.z = (v.co.z - zmin) * s
        me.materials.clear()
        me.materials.append(t_mats["Bark"])
        me.materials.append(leaf_mat)

        top_v = [v.co.copy() for v in me.vertices if v.co.z > scale_h * 0.52] or [Vector((0, 0, scale_h * 0.72))]
        random.shuffle(top_v)
        bm = bmesh.new()
        bm.from_mesh(me)
        uv_dst = bm.loops.layers.uv.verify()

        if leaf_sprig_bm is not None:
            from mathutils import Euler
            sprig_uv = leaf_sprig_bm.loops.layers.uv.active
            clusters = 10
            for i in range(clusters):
                anc = top_v[(i * max(1, len(top_v) // clusters)) % len(top_v)]
                ang = i * 2.39996
                rad = spread * (0.22 + 0.42 * ((i % 4) / 3.0))
                offset = Vector((
                    anc.x * 0.72 + math.cos(ang) * rad * 0.52,
                    anc.y * 0.72 + math.sin(ang) * rad * 0.52,
                    max(scale_h * 0.55, anc.z + spread * 0.15),
                ))
                sc = spread * (0.86 + 0.18 * (i % 3)) / 0.55
                rot = Euler((0.35 * math.sin(i), 0.35 * math.cos(i), ang), "XYZ").to_matrix()
                vmap = {}
                for sv in leaf_sprig_bm.verts:
                    nv = bm.verts.new(offset + rot @ (sv.co * sc))
                    vmap[sv.index] = nv
                for sf in leaf_sprig_bm.faces:
                    try:
                        nf = bm.faces.new([vmap[sv.index] for sv in sf.verts])
                        nf.material_index = 1
                        nf.smooth = True
                        if sprig_uv:
                            for sl, nl in zip(sf.loops, nf.loops):
                                nl[uv_dst].uv = sl[sprig_uv].uv
                    except ValueError:
                        pass
        bm.to_mesh(me)
        bm.free()
        me.update()
        ob.name = name
        return ob

    def inst(proto, name, loc, s=1.0, rz=0.0):
        ob = bpy.data.objects.new(name, proto.data)
        ob.location, ob.scale, ob.rotation_euler = loc, (s, s, s), (0.0, 0.0, rz)
        bpy.context.collection.objects.link(ob)

    def ph_prop(gltf_path, name, scale_f=1.0, dec_r=1.0):
        if not gltf_path.exists():
            return None
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(gltf_path))
        added = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
        if not added:
            return None
        ob = added[0]
        for ex in added[1:]:
            bpy.data.objects.remove(ex, do_unlink=True)
        if dec_r < 0.99:
            mod = ob.modifiers.new("Dec", "DECIMATE")
            mod.ratio = dec_r
            deps = bpy.context.evaluated_depsgraph_get()
            me = bpy.data.meshes.new_from_object(ob.evaluated_get(deps), preserve_all_data_layers=False, depsgraph=deps)
            ob.modifiers.clear()
            ob.data = me
        for v in ob.data.vertices:
            v.co *= scale_f
        mz = min(v.co.z for v in ob.data.vertices)
        for v in ob.data.vertices:
            v.co.z -= mz
        for m in ob.data.materials:
            if m and m.use_nodes:
                for n in list(m.node_tree.nodes):
                    if n.type == "TEX_IMAGE" and n.image:
                        try:
                            src = bpy.path.abspath(n.image.filepath)
                            if src and Path(src).exists():
                                sm = prepare_tex(Path(src), name + "_" + Path(src).stem, 256)
                                if sm:
                                    n.image = bpy.data.images.load(str(sm), check_existing=False)
                            n.image.pack()
                        except Exception:
                            m.node_tree.nodes.remove(n)
        ob.name = name
        return ob

    jac = ph_botanical_tree("PH_Jacaranda_Tree", models_ph / "jacaranda_tree/jacaranda_tree_1k.blend", "jacaranda_tree_trunk_LOD1", t_mats["LeafJacaranda"], 9.5, 3.6)
    if jac:
        jac.location, jac.scale = (-44.5, -28.0, 0.0), (1.15, 1.15, 1.15)
        inst(jac, "PH_Jacaranda_Right", (42.5, -27.5, 0.0), 1.15, 2.2)

    cor = ph_botanical_tree("PH_Coral_Tree", models_ph / "tree_small_02/tree_small_02_1k.blend", "tree_small_02_trunk", t_mats["LeafCoral"], 7.5, 2.9)
    if cor:
        cor.location, cor.scale = (-7.8, -26.5, 0.6), (1.0, 1.0, 1.0)
        inst(cor, "PH_Coral_Right", (5.8, -26.5, 0.6), 1.0, 1.8)

    grn = ph_botanical_tree("PH_Island_Tree", models_ph / "tree_small_02/tree_small_02_1k.blend", "tree_small_02_trunk", t_mats["LeafGreen"], 7.2, 2.8)
    if grn:
        grn.location, grn.scale = (-26.5, -29.8, 1.25), (0.90, 0.90, 0.90)
        for idx, it in enumerate([
            (-16.5, -29.8, 0.88, 0.4, 1.25),
            (11.0, -33.2, 0.80, 0.8, 0.0), (19.8, -33.2, 0.84, 1.7, 0.0), (28.5, -33.2, 0.80, 2.6, 0.0),
            (-42.0, -32.0, 0.92, 1.2, 0.0), (-38.0, -25.0, 0.88, 2.1, 0.0),
            (44.5, -20.0, 0.72, 0.3, 0.5), (44.5, -8.0, 0.72, 1.1, 0.5), (44.5, 4.0, 0.72, 2.0, 0.5), (44.5, 16.0, 0.72, 2.8, 0.5),
            (-8.0, 24.0, 0.80, 0.6, 0.0), (2.0, 24.5, 0.85, 1.5, 0.0), (30.5, 24.0, 0.82, 2.4, 0.0),
            (-28.5, -11.0, 0.42, 0.5, roof_z + 0.16), (22.0, -11.0, 0.42, 1.6, roof_z + 0.16),
            (-28.5, 11.0, 0.42, 2.5, roof_z + 0.16), (22.0, 11.0, 0.42, 3.1, roof_z + 0.16),
        ]):
            inst(grn, f"PH_GreenTree_{idx+2}", (it[0], it[1], it[4]), it[2], it[3])

    if leaf_sprig_bm is not None:
        leaf_sprig_bm.free()

    shrub = ph_prop(models_ph_4k / "shrub_01/shrub_01_2k.gltf", "PH_Shrub_01", 1.5, 0.03)
    if shrub:
        shrub.location = (-28.0, -32.5, 0.72)
        for idx, (x, y, z, r) in enumerate([
            (-20.0, -32.5, 0.72, 0.5), (-12.0, -32.5, 0.72, 1.2), (-4.0, -32.5, 0.72, 2.1),
            (4.0, -32.5, 0.72, 0.8), (14.0, -33.8, 0.0, 0.3), (24.0, -33.8, 0.0, 1.6),
            (-36.5, -22.0, 0.28, 1.57), (-36.5, -16.0, 0.28, 1.57), (-36.5, -10.0, 0.28, 1.57),
        ]):
            inst(shrub, f"PH_Shrub_{idx+2}", (x, y, z), 1.0, r)

    lamp = ph_prop(models_ph_4k / "street_lamp_01/street_lamp_01_4k.gltf", "PH_StreetLamp", 1.0, 0.16)
    if lamp:
        lamp.location = (-32.0, -34.2, 0.0)
        for idx, (x, y) in enumerate([(6.5, -34.2), (32.0, -34.2), (41.5, -14.0), (41.5, 10.0)]):
            inst(lamp, f"PH_StreetLamp_{idx+2}", (x, y, 0.0))

    t_mats["CarWhite"].use_fake_user=True
    t_mats["CarSilver"].use_fake_user=True
    bpy.ops.outliner.orphans_purge(do_local_ids=True, do_linked_ids=True, do_recursive=True)

    # Lighting & Poly Haven 4K HDRI for Blender renders
    sun_d = bpy.data.lights.new("Sun_GoldenHour", type="SUN")
    sun_d.energy, sun_d.color, sun_d.angle = 3.5, (1.0, 0.90, 0.76), math.radians(1.6)
    sun_o = bpy.data.objects.new("Sun_GoldenHour", sun_d)
    sun_o.rotation_euler = (math.radians(62), math.radians(10), math.radians(-42))
    bpy.context.collection.objects.link(sun_o)
    world = bpy.context.scene.world or bpy.data.worlds.new("Sky_World")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out_n, bg_n = nt.nodes.new("ShaderNodeOutputWorld"), nt.nodes.new("ShaderNodeBackground")
    bg_n.inputs["Strength"].default_value = 0.85
    if hdri_path.exists():
        env = nt.nodes.new("ShaderNodeTexEnvironment")
        env.image = bpy.data.images.load(str(hdri_path), check_existing=False)
        env.image.pack()
        nt.links.new(env.outputs["Color"], bg_n.inputs["Color"])
    else:
        sky_n = nt.nodes.new("ShaderNodeTexSky")
        sky_n.sky_type, sky_n.sun_elevation, sky_n.sun_rotation = "MULTIPLE_SCATTERING", math.radians(22), math.radians(42)
        nt.links.new(sky_n.outputs["Color"], bg_n.inputs["Color"])
    nt.links.new(bg_n.outputs["Background"], out_n.inputs["Surface"])

    boulevard_cars()
    tower_windows()
    setup("tower")
    park = tower_park()
    bpy.context.scene.collection.children.unlink(park)
    bpy.ops.export_scene.gltf(
        filepath=str(OUT / "tower.glb"), export_format="GLB", export_animations=False,
        export_texcoords=True, export_normals=True, export_materials="EXPORT",
    )
    bpy.context.scene.collection.children.link(park)
    optimize(OUT/'tower.glb')
    high_resolution_finishes()
    mark_assets()
    bpy.ops.wm.save_as_mainfile(filepath=str(BLENDS / "tower.blend"), compress=True)

# Floor-plan drawing helpers. Distances in source pixels horizontally, metres vertically.
def X(px): return (px-540)/32
def Z(py): return (py-305)/32
def box(mat,x,z,w,d,y,h,r=0,angle=0):
    prism(mat,X(x),y,Z(z),w/32,h,d/32,r/32,angle)
def block(mat,x1,z1,x2,z2,y,h):
    box(mat,(x1+x2)/2,(z1+z2)/2,x2-x1,z2-z1,y,h)
def ball(mat,x,z,y,rx,ry,rz):
    orb(mat,X(x),y,Z(z),rx/32,ry,rz/32,14,6)
def plant(x,z,y=0,s=1):
    from mathutils import Matrix
    library=Path(r'D:\16flat\BLOCK_B\assets\decorations\potted_plant_02\potted_plant_02_1k.blend')
    if not hasattr(plant,'meshes'):
        with bpy.data.libraries.load(str(library)) as (src,dst):
            dst.objects=[n for n in src.objects if n.endswith(('_pot','_leaves'))]
        plant.meshes=[]
        for proto in dst.objects:
            if proto is None or proto.type!='MESH': continue
            bpy.context.collection.objects.link(proto)
            if len(proto.data.polygons) > 3600:
                mod=proto.modifiers.new('Dec','DECIMATE'); mod.ratio=min(0.9, 3400/len(proto.data.polygons))
                deps=bpy.context.evaluated_depsgraph_get()
                me=bpy.data.meshes.new_from_object(proto.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
                proto.modifiers.clear(); proto.data=me
            for p in proto.data.polygons: p.use_smooth=True
            bpy.context.collection.objects.unlink(proto)
            plant.meshes.append(proto)
        for mat in {m for ob in plant.meshes for m in ob.data.materials if m and m.use_nodes}:
            for n in mat.node_tree.nodes:
                if n.type=='TEX_IMAGE' and n.image:
                    im=n.image
                    if not im.packed_file:
                        path=library.parent/'textures'/Path(bpy.path.abspath(im.filepath)).name
                        if path.exists():
                            im.filepath=str(path)
                            im.pack()
                    if im.has_data and not im.packed_file: im.pack()
    for proto in plant.meshes:
        ob=proto.copy()
        bpy.context.collection.objects.link(ob)
        ob.matrix_world=Matrix.Translation((X(x),-Z(z),y+.03)) @ Matrix.Rotation(x*.1,4,'Z') @ Matrix.Scale(s,4) @ proto.matrix_world

def furniture_bounds(x,z,w,d):
    solids.append([X(x-w/2),Z(z-d/2),X(x+w/2),Z(z+d/2)])

def table(x,z,w,d,h,top='Travertine'):
    furniture_bounds(x,z,w,d)
    box(top,x,z,w,d,h-.085,.085,2.2)
    box('Brass',x,z,w-.6,d-.6,h-.098,.014,2.0)
    for sx in [-1,1]:
        for sz in [-1,1]: box('Walnut',x+sx*(w/2-2.6),z+sz*(d/2-2.6),2.1,2.1,0,h-.095,.6)
def chair(x,z,rot=0):
    furniture_bounds(x,z,14 if abs(math.cos(rot))>.5 else 18,18 if abs(math.cos(rot))>.5 else 14)
    from mathutils import Matrix
    if not hasattr(chair,'prototype'):
        directory=Path(r"D:\16flat\BLOCK_B\assets\furniture\dining_chair_02")
        with bpy.data.libraries.load(str(directory/'dining_chair_02_1k.blend')) as (src,dst):
            dst.objects=['dining_chair_02']
        chair.prototype=dst.objects[0]
        bpy.context.collection.objects.link(chair.prototype)
        if len(chair.prototype.data.polygons) > 3500:
            mod=chair.prototype.modifiers.new('Dec','DECIMATE'); mod.ratio=3200/len(chair.prototype.data.polygons)
            deps=bpy.context.evaluated_depsgraph_get()
            me=bpy.data.meshes.new_from_object(chair.prototype.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
            chair.prototype.modifiers.clear(); chair.prototype.data=me
        chair.prototype.data.materials.clear()
        chair.prototype.data.materials.append(mats['Brown leather'])
        bpy.context.collection.objects.unlink(chair.prototype)
    ob=chair.prototype.copy()
    bpy.context.collection.objects.link(ob)
    ob.matrix_world=Matrix.Translation((X(x),-Z(z),.035)) @ Matrix.Rotation(-rot,4,'Z') @ chair.prototype.matrix_world

def sofa(x,z,w,angle=0):
    furniture_bounds(x,z,w if abs(math.cos(angle))>.5 else 26,26 if abs(math.cos(angle))>.5 else w)
    from mathutils import Matrix
    if not hasattr(sofa,'meshes'):
        library = Path(r"D:\blender texture imp\all\01_3D_Models_PolyHaven\sofa_02\sofa_02_4k.blend")
        with bpy.data.libraries.load(str(library)) as (src,dst):
            dst.objects = [name for name in src.objects if name.startswith("sofa_02_")]
        sofa.meshes = []
        for ob in dst.objects:
            ob.data.materials.clear()
            ob.data.materials.append(mats['Ivory linen'])
            for loop in ob.data.uv_layers.active.data: loop.uv *= 7.5
            for poly in ob.data.polygons: poly.use_smooth=True
            sofa.meshes.append(ob)
    for proto in sofa.meshes:
        ob = proto.copy()
        bpy.context.collection.objects.link(ob)
        ob.matrix_world = Matrix.Translation((X(x),-Z(z),.045)) @ Matrix.Rotation(-angle,4,'Z') @ Matrix.Diagonal((w/32/1.81,1,1,1)) @ proto.matrix_world

def bed(x,z,w,d,tone):
    box('Pale rug',x,z+3,w+24,d+16,.003,.026,1.5)
    box('Walnut',x,z,w,d,.09,.23,2.2)
    box('Ivory linen',x,z,w-1,d-1,.32,.24,3)
    # Tailored pleated bedding & throw with realistic matte fabric response.
    verts=[]; faces=[]
    for j in range(39):
        t=j/38
        for i in range(53):
            u=(i-26)/26
            drop=max(0,(abs(u)-.90)/.10)**1.5
            hem=max(0,(t-.92)/.08)**1.4
            ripple=.016*math.sin(t*18+u*5)+.009*math.sin(u*23-t*9)
            verts.append((X(x+u*(w/2+1.2)),.623+ripple-.19*drop-.10*hem,Z(z-d*.29+t*d*.81)))
            if i and j:
                k=j*53+i
                faces.append((k-54,k-1,k,k-53))
    mesh(tone,verts,faces)
    box('Taupe linen',x,z+d*.31,w,10,.62,.05,1)
    for dz in (-3.8,-2.7,2.7,3.8):
        box('Ivory linen',x,z+d*.31+dz,w-.3,.48,.668,.009,.2)
    # Full-height oak panel headboard with walnut surround & warm cove backlight.
    box('Walnut',x,z-d/2-1.1,w+24,3.8,.04,2.60,1)
    for n in range(6):
        box('Oak',x+(n-2.5)*(w+22)/6,z-d/2+.98,(w+22)/6-.42,.65,1.30,1.31)
    box('Walnut',x,z-d/2+.4,w+12,3,.05,1.33,1)
    box('Brass',x,z-d/2+2.05,w+14,.48,1.34,.021)
    for n in (-1,1):
        ball('Taupe linen',x+n*w*.23,z-d*.38,.75,w*.20,.14,4.2)
    for j in [-1,1]:
        ball('Ivory linen',x+j*w*.23,z-d*.31,.64,w*.22,.10,6.4)
        table(x+j*(w/2+7),z-d/2+5,11,12,.46,'Oak')
        bx=x+j*(w/2+7); bz=z-d/2+5
        box('Brass',bx,bz,4.6,4.6,.46,.030,2.2)
        box('Brass',bx,bz,.8,.8,.49,.26,.4)
        box('Soft light',bx,bz,7.8,7.8,.75,.21,3.8)
        box('Walnut',bx,z-d/2-1.2,12,2,.08,2.47)
        box('Ceiling cove light',bx+5.5,z-d/2+.05,.45,.5,.18,2.24)
def bath(x,z):
    furniture_bounds(x,z,22,11)
    furniture_bounds(x+17,z+2,10,14)
    if x not in (616,):
        box('Bath marble',x+35,z+7,24,24,.028,.04)
        box('Bath marble',x+35,z-5.4,24,1.3,.05,2.57)
        box('Brushed steel',x+35,z-4.3,.9,.7,.93,1.29,.35)
        box('Brushed steel',x+35,z-1,.8,6.9,2.19,.035,.35)
        box('Brushed steel',x+35,z+2,6.4,5.6,2.16,.032,1.2)
        box('Balustrade',x+23.5,z+6,.45,22,.08,2.08)
        box('Brushed steel',x+23.5,z+6,.62,22,2.16,.028)
    box('Travertine',x+4,z-8,40,1.8,.03,2.58)
    box('Oak',x,z,22,11,.19,.63,1)
    box('Bath marble',x,z,23,12,.82,.055,1)
    # Open porcelain vessel with a recessed drain.
    rings=[(.04,.879),(.72,.882),(1,.975),(.965,.984),(.63,.911),(.10,.901)]
    vertices=[];faces=[]
    for k,(radius,height) in enumerate(rings):
        for j in range(36):
            t=math.tau*j/36
            vertices.append((X(x+6*radius*math.cos(t)),height,Z(z+3.7*radius*math.sin(t))))
            if k:
                q=(j+1)%36
                faces.append(((k-1)*36+j,k*36+j,k*36+q,(k-1)*36+q))
    mesh('Porcelain',vertices,faces)
    box('Brushed steel',x,z,1.4,1.1,.899,.003,.5)
    box('Brushed steel',x,z-4,.9,.9,.87,.20,.3)
    box('Brushed steel',x,z-2.9,.9,2.4,1.06,.028,.3)
    box('Charcoal frames',x,z-6.1,17,1,1.1,.74,1)
    box('Sky glazing',x,z-5.5,16,.6,1.12,.69,1)
    box('Porcelain',x+17,z+1,8,12,0,.31,3)
    ball('Porcelain',x+17,z+2,.36,5,.08,7)
    box('Porcelain',x+17,z-3.8,9,3,.3,.34,1)
    # Rolled cotton bath towels on vanity shelf
    for ti in range(3):
        box('Ivory linen',x-7.5+ti*1.8,z+1,1.3,3.8,.22,.07,.6)
def wall(x1,z1,x2,z2,glass=False):
    solids.append([X(min(x1,x2)-1.7),Z(min(z1,z2)-1.7),X(max(x1,x2)+1.7),Z(max(z1,z2)+1.7)])
    horizontal=z1==z2
    w=abs(x2-x1) or 4;d=abs(z2-z1) or 4
    x=(x1+x2)/2;z=(z1+z2)/2
    box('Walnut',x,z,w+.15,d+.15,.01,.13)
    if glass:
        box('Balustrade',x,z,w,d,.15,2.38)
        length=w if horizontal else d
        for i in range(max(1,round(length/24))+1):
            t=i/max(1,round(length/24))
            box('Charcoal frames',x1+(x2-x1)*t,z1+(z2-z1)*t,1.1,1.1,0,2.67)
        box('Charcoal frames',x,z,w,d,2.54,.11)
    else:
        box('Polished marble walls',x,z,w,d,.13,2.53)
        # Narrow bronze joints break the stone into full-height wall panels.
        length=max(w,d)
        for j in range(1,round(length/45)):
            f=j/round(length/45)
            box('Fluted bronze',x1+(x2-x1)*f,z1+(z2-z1)*f,.22 if horizontal else w+.05,d+.05 if horizontal else .22,.13,2.53)

        box('Limestone',x,z,w+.4,d+.4,2.66,.055)

def kitchen(x,z,w):
    box('Cabinet lacquer',x,z,w,17,.1,.8,1)
    box('Bath marble',x,z,w+1,18,.9,.08,1)
    for j in range(1,round(w/13)):
        box('Walnut',x-w/2+j*13,z-8.6,.35,.22,.15,.7)
        box('Brushed steel',x-w/2+j*13-4,z-8.9,4.8,.45,.73,.022,.2)
    box('Charcoal frames',x+w*.20,z,17,11,.986,.02,1)
    for a in [-1,1]:
        for b in [-1,1]: ball('Slate textile',x+w*.20+a*4,z+b*2.6,1.006,1.7,.009,1.7)
    # Brushed stainless undermount sink & gooseneck tap
    box('Brushed steel',x-w*.27,z,16,10,.968,.025,1.2)
    box('Charcoal frames',x-w*.27,z,14,8,.986,.010,1.0)
    box('Brushed steel',x-w*.27,z+5.5,.9,.9,.98,.36,.4)
    box('Brushed steel',x-w*.27,z+3.2,.7,5.2,1.33,.028,.3)

def apartment():
    reset();palette()
    global solids
    solids=[]
    for name,tint,rough,grid in [
        ('Polished marble walls','ede0cc',.125,(2,3)),
        ('Polished marble floor','f1e3cf',.105,(2,2)),
    ]:
        material(name,tint,rough)
        finish(
            mats[name], 'marble_warm', tint, rough, 0.14, 2048,
            tint_mix=0.22, ao_weight=0.38, rough_contrast=0.22, rough_bounds=(0.06, 0.25),
            grid=grid, grout_px=3, grout_color=(0.44, 0.39, 0.33),
            coat=0.52, coat_rough=0.048, ior=1.54,
        )
    rects=[
      (125,30,524,110,'Terrace deck'),
      (104,110,245,255,'Polished marble floor'),
      (104,255,245,309,'Bath marble'),
      (245,110,524,310,'Polished marble floor'),
      (524,110,610,255,'Bath marble'),
      (610,55,738,255,'Polished marble floor'),
      (738,20,855,255,'Polished marble floor'),
      (855,20,962,159,'Polished marble floor'),
      (855,199,962,255,'Bath marble'),
      (524,255,962,310,'Polished marble floor'),
      (962,255,975,310,'Polished marble floor'),
      (784,310,975,381,'Polished marble floor'),
      (753,381,978,508,'Polished marble floor'),
      (674,369,753,508,'Bath marble'),
      (552,310,674,450,'Polished marble floor'),
      (674,310,784,369,'Polished marble floor'),
      (304,310,552,432,'Polished marble floor'),
      (210,310,304,432,'Polished marble floor'),
      (95,310,210,387,'Bath marble'),
      (95,387,210,472,'Polished marble floor'),
      (84,472,210,582,'Foyer marble'),
      (210,432,331,582,'Foyer marble')]
    material('Apartment ceiling','f5efe6',0.84,0)
    mats['Apartment ceiling'].node_tree.nodes.get('Principled BSDF').inputs['Specular IOR Level'].default_value = 0.26
    for a,b,c,d,m in rects:
        if b!=30:
            block('Apartment ceiling',a,b,c,d,2.72,.09)
        block('Limestone',a,b,c,d,-.32,.32)
        block(m,a+.3,b+.3,c-.3,d-.3,0,.025)
    # Cool Carrara floor inlay for common bathroom 7
    block('Bath marble',599,311,674,354,0.002,.025)
    for a,b,c,d in [(125,30,524,30),(524,30,524,110),(125,30,125,110),(125,110,190,110),(230,110,320,110),(385,110,524,110),
        (104,110,104,309),(104,110,125,110),(104,309,160,309),(195,309,245,309),
        (245,110,245,182),(245,219,245,309),(104,255,165,255),(196,255,245,255),
        (524,110,610,110),(524,110,524,255),(524,255,610,255),(610,110,610,168),(610,202,610,255),
        (610,55,738,55),(610,55,610,110),(610,255,628,255),(665,255,738,255),
        (738,20,962,20),(738,20,738,255),(738,255,768,255),(803,255,855,255),
        (855,20,855,90),(855,126,855,255),(855,159,962,159),(962,20,962,159),
        (855,199,962,199),(962,199,962,255),(855,255,878,255),(909,255,962,255),
        (784,255,784,275),(784,310,784,381),(784,255,878,255),(909,255,975,255),
        (975,255,975,381),(784,381,812,381),(846,381,978,381),(978,381,978,508),
        (674,508,978,508),(753,369,753,421),(753,456,753,508),(674,369,753,369),(674,369,674,508),
        (753,369,753,381),(753,381,784,381),(753,381,753,402),
        (744,323,784,323),(784,323,784,381),(674,353,753,353),
        (597,309,676,309),(597,309,597,356),(597,356,620,356),(651,356,676,356),(676,309,676,356),
        (552,310,552,369),(552,400,552,450),(552,450,674,450),
        (304,432,552,432),(304,310,304,364),(304,397,304,432),(304,310,391,310),
        (210,310,210,343),(210,373,210,416),(210,432,246,432),(284,432,331,432),(331,432,331,582),
        (210,582,331,582),(210,472,210,582),(84,582,210,582),(84,472,84,582),(84,472,210,472),
        (95,310,95,472),(95,310,210,310),(95,387,151,387),(183,387,210,387),(210,416,210,472)]:
        exterior = (a==c and a in (104,962,975,978,95)) or (b==d and b in (55,20,508,30,110) and c-a>35)
        if (b==d==30) or (a==c and a in (125,524) and b==30):
            w=abs(c-a) or 2; depth=abs(d-b) or 2
            box('Travertine',(a+c)/2,(b+d)/2,w,depth,0,.22)
            box('Balustrade',(a+c)/2,(b+d)/2,w,depth,.22,.91)
            box('Brass',(a+c)/2,(b+d)/2,w,depth,1.13,.024)
        else: wall(a,b,c,d,exterior)
    furnish(X, Z, box, solids)
    for a,b,c,d in [(249,114,520,304),(108,114,241,251),(614,59,734,251),
                     (742,24,851,251),(789,260,971,377),(757,385,974,504),
                     (214,436,327,578),(309,314,548,428),(557,361,670,446),
                     (527,259,780,305),(858,24,958,155),(99,391,206,468)]:
        for x,z,w,depth in [((a+c)/2,b,c-a,7),((a+c)/2,d,c-a,7),(a,(b+d)/2,7,d-b),(c,(b+d)/2,7,d-b)]:
            box('Apartment ceiling',x,z,w,depth,2.55,.17)
        for x,z,w,depth in [((a+c)/2,b+3.6,c-a-7,.85),((a+c)/2,d-3.6,c-a-7,.85),
                             (a+3.6,(b+d)/2,.85,d-b-7),(c-3.6,(b+d)/2,.85,d-b-7)]:
            box('Ceiling cove light',x,z,w,depth,2.566,.034)
        for x in (a+10,c-10):
            for z in (b+10,d-10):
                box('Ceiling brass trim',x,z,3.3,3.3,2.707,.012,1.6)
                box('Ceiling cove light',x,z,2.1,2.1,2.703,.008,1)
    floors=[[X(a),Z(b),X(c),Z(d)] for a,b,c,d,_ in rects]
    (OUT/'navigation.json').write_text(json.dumps({'floors':floors,'solids':solids}))
    output('apartment')

def stops():
    hub=(530,284)
    west=(270,284);south=(269,391);east=(763,284); bedgate=(765,395)
    # Common graph prefixes keep room-to-room changes in the same corridors.
    stops={
    'foyer':([west,south,(265,433),(286,476)],(267,501)),
    'living':([(414,275),(408,246)],(329,192)),
    'dining':([(571,284),(571,377),(648,378)],(635,353)),
    'terrace':([(412,275),(411,140),(359,119),(355,107),(365,98)],(216,67)),
    'sitting5a':([west,south,(306,382),(364,392)],(344,361)),
    'kitchen':([west,south,(306,382),(412,395)],(465,412)),
    'bed4a':([west,(267,203),(241,202),(215,205)],(161,178)),
    'bathtoa':([west,(267,203),(241,202),(217,220),(182,247),(182,261),(185,290)],(143,269)),
    'bed12':([west,south,(235,361),(208,358),(166,366),(168,406),(161,447)],(126,424)),
    'bath7a':([west,south,(235,361),(208,358),(177,358)],(126,326)),
    'passage':([(565,285)],(751,287)),
    'bed11':([(649,284),(649,247),(638,193)],(695,152)),
    'bath1a':([(649,284),(649,247),(638,193),(604,185),(581,195)],(552,138)),
    'bed10':([east,(785,258),(784,231)],(813,152)),
    'utility10a':([east,(785,258),(784,231),(757,209),(756,110),(838,106),(863,108),(895,89)],(929,64)),
    'bed9':([east,(765,294),(788,294),(813,306)],(888,337)),
    'bath9a':([east,(765,294),(788,294),(813,287),(892,281),(895,252),(922,238)],(892,213)),
    'bed8':([east,(765,294),(788,294),(813,306),(813,365),(824,372),(824,383),(918,411)],(870,457)),
    'bath8a':([east,(765,294),(788,294),(813,306),(813,365),(824,372),(824,383),(788,405),(772,439),(742,439),(723,469)],(698,385)),
    'bath7':([(571,284),(571,379),(634,374),(635,344)],(619,321))}
    def p(point,h):return [round(X(point[0]),4),h,round(Z(point[1]),4)]
    data={key:{'position':p(path[-1],1.58),'target':p(target,1.03),'path':[p(pt,1.58) for pt in [hub]+path]} for key,(path,target) in stops.items()}
    rectangles={
      'foyer':(210,432,331,582),'living':(245,110,524,310),'dining':(552,359,674,450),
      'terrace':(125,30,524,110),'bed4a':(104,110,245,255),'bathtoa':(104,255,245,309),
      'bath7a':(95,310,210,387),'bed12':(95,387,210,472),'sitting5a':(304,310,391,407),
      'kitchen':(391,310,552,432),'passage':(524,255,784,309),'bed11':(610,55,738,255),
      'bed10':(738,20,855,255),'utility10a':(855,20,962,159),'bath1a':(524,110,610,255),
      'bath9a':(855,199,962,255),'bed9':(784,255,975,381),'bed8':(753,381,978,508),
      'bath8a':(674,369,753,508),'bath7':(597,309,676,356)}
    for key,(a,b,c,d) in rectangles.items():
        data[key]['bounds']=[X(a),Z(b),X(c),Z(d)]
    (OUT/'rooms.json').write_text(json.dumps({'rooms':data,'bounds':[X(84),Z(20),X(978),Z(582)],'floorPitch':3.6},indent=2))
if __name__=='__main__':
    stops()
    if '--apartment-only' not in sys.argv: tower()
    if '--tower-only' not in sys.argv: apartment()


