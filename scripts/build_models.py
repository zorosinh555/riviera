"""Build Riviera Crown geometry. Run blender --background --python scripts/build_models.py."""
from pathlib import Path
from collections import defaultdict
import bpy, math, random, json
from mathutils import Vector
import numpy as np
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from optimize_glb import optimize
from master_finishes import high_resolution_finishes, mark_assets
from finishes import finish, place_asset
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
    for key,(v,f) in parts.items():
        me=bpy.data.meshes.new(key);me.from_pydata(v,[],f);me.update()
        ob=bpy.data.objects.new(key,me);bpy.context.collection.objects.link(ob);me.materials.append(mats[key])
        if any(node.type=='TEX_IMAGE' for node in mats[key].node_tree.nodes):
            uv=me.uv_layers.new()
            for p in me.polygons:
                axis=max(range(3),key=lambda i:abs(p.normal[i]))
                for loop in p.loop_indices:
                    co=me.vertices[me.loops[loop].vertex_index].co
                    scale = .22 if key in ('Ivory linen','Pale rug','Taupe linen','Olive velvet','Slate textile') else 2.4
                    uv.data[loop].uv=([co.y,co.x,co.x][axis]/scale,[co.z,co.z,co.y][axis]/scale)
    setup(name)
    animate_tour()
    bpy.ops.export_scene.gltf(filepath=str(OUT/(name+".glb")),export_format='GLB',export_animations=False)
    optimize(OUT/(name+'.glb'))
    high_resolution_finishes()
    mark_assets()
    bpy.ops.wm.save_as_mainfile(filepath=str(BLENDS/(name+".blend")),compress=True)

def palette():
    for n,c in {'Limestone':'d5c6ad','Carved sandstone':'b99872','Ivory plaster':'eadfcf','Charcoal frames':'393638','Walnut':'71513b','Oak':'b18d64','Travertine':'e3d3b8','Smoked marble':'67594f','Fluted bronze':'a27a48','Ivory linen':'eee7d9','Taupe linen':'b4a28f','Olive velvet':'82816b','Slate textile':'696a72','Terracotta':'af705e','Porcelain':'faf5eb','Botanical dark':'496143','Botanical light':'758650','Bark':'594b38','Pale rug':'c8b7a1','Water':'5dbcb9','Night glazing':'455b63','Sky glazing':'83a6af','Pool tile':'81c4be','Asphalt':'585653','Shadow':'393732'}.items():
        material(n,c,.28 if 'glazing' in n or n in ('Porcelain','Water') else .67,.45 if 'glazing' in n or n=='Fluted bronze' else 0)
    material('Balustrade','d9ebed',.075,.07,.105)
    material('Brass','bc9a62',.29,.6)
    material('Soft light','ffe8cb',.35,0,1,.65)
    for name,surface,color,rough,bump in [
        ('Oak','black_walnut_veneer_01','ae8461',.4,.28), ('Walnut','american_walnut_veneer','725039',.39,.32),
        ('Travertine','marble_01','d9cbb8',.24,.16), ('Smoked marble','marble_01','9b8875',.24,.19),
        ('Ivory plaster','white_plaster_02','e8ddcd',.77,.15), ('Ivory linen','wool_boucle','dfd6c7',.84,.57),
        ('Taupe linen','rough_linen','b19a84',.83,.52), ('Olive velvet','velour_velvet','a79a86',.68,.45),
        ('Slate textile','rough_linen','8c8077',.82,.48), ('Pale rug','wool_boucle','c1af99',.94,.75)]:
        finish(mats[name],surface,color,rough,bump,1536 if 'marble' in surface or 'veneer' in surface else 512)
    material('Ceiling brass trim','aa8755',.32,.72)
    material('Ceiling cove light','ffe5c6',.35,0,1,2.6)
    material('Mirror silver','cec5b9',.07,.96)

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
                     diff_path=None, rough_path=None, nor_path=None, tex_size=1024,
                     tint_mix=0.65, brightness=1.0, normal_strength=0.45):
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
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (*lin, 1.0)
            bsdf.inputs["Emission Strength"].default_value = emission
        if alpha < 1.0:
            mat.surface_render_method = "BLENDED"
        p_diff = prepare_tex(diff_path, name + "_diff", tex_size, fallback_hex, tint_mix, brightness)
        if p_diff:
            im = bpy.data.images.load(str(p_diff), check_existing=False)
            im.colorspace_settings.name = "sRGB"
            im.pack()
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = im
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
        p_rough = prepare_tex(rough_path, name + "_rough", tex_size)
        if p_rough:
            im = bpy.data.images.load(str(p_rough), check_existing=False)
            im.colorspace_settings.name = "Non-Color"
            im.pack()
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = im
            nt.links.new(tex.outputs["Color"], bsdf.inputs["Roughness"])
        p_nor = prepare_tex(nor_path, name + "_nor", tex_size)
        if p_nor:
            im = bpy.data.images.load(str(p_nor), check_existing=False)
            im.colorspace_settings.name = "Non-Color"
            im.pack()
            tex = nt.nodes.new("ShaderNodeTexImage")
            tex.image = im
            nrm = nt.nodes.new("ShaderNodeNormalMap")
            nrm.inputs["Strength"].default_value = normal_strength
            nt.links.new(tex.outputs["Color"], nrm.inputs["Color"])
            nt.links.new(nrm.outputs["Normal"], bsdf.inputs["Normal"])
        return mat

    t_mats = {
        "Limestone": make_pbr_mat(
            "PH_Limestone_Pier", "d9bf9f", 0.64,
            diff_path=tex_4k / "beige_wall_001/beige_wall_001_diff_4k.jpg",
            rough_path=tex_4k / "beige_wall_001/beige_wall_001_rough_4k.jpg",
            nor_path=tex_4k / "beige_wall_001/beige_wall_001_nor_gl_4k.jpg",
            tex_size=1024, tint_mix=0.72, normal_strength=0.45,
        ),
        "CreamSpine": make_pbr_mat(
            "PH_Cream_Spine", "e6dfd6", 0.58,
            diff_path=tex_4k / "white_stucco_02/white_stucco_02_diff_4k.jpg",
            rough_path=tex_4k / "white_stucco_02/white_stucco_02_rough_4k.jpg",
            nor_path=tex_4k / "white_stucco_02/white_stucco_02_nor_gl_4k.jpg",
            tex_size=1024, tint_mix=0.76, normal_strength=0.35,
        ),
        "Charcoal": make_pbr_mat(
            "PH_Charcoal_Cladding", "2b2827", 0.42, 0.35,
            diff_path=tex_4k / "concrete_tile_facade/concrete_tile_facade_diff_4k.jpg",
            rough_path=tex_4k / "concrete_tile_facade/concrete_tile_facade_rough_4k.jpg",
            nor_path=tex_4k / "concrete_tile_facade/concrete_tile_facade_nor_gl_4k.jpg",
            tex_size=1024, tint_mix=0.82, normal_strength=0.42,
        ),
        "TimberSoffit": make_pbr_mat(
            "PH_Timber_Soffit", "cc884b", 0.44,
            diff_path=tex_4k / "american_walnut_veneer/american_walnut_veneer_diff_4k.jpg",
            rough_path=tex_4k / "american_walnut_veneer/american_walnut_veneer_rough_4k.jpg",
            nor_path=tex_4k / "american_walnut_veneer/american_walnut_veneer_nor_gl_4k.jpg",
            tex_size=1024, tint_mix=0.68, brightness=1.25, normal_strength=0.40,
        ),
        "TimberDark": make_pbr_mat(
            "PH_Timber_Dark", "472f20", 0.45,
            diff_path=tex_4k / "black_walnut_veneer_01/black_walnut_veneer_01_diff_4k.jpg",
            rough_path=tex_4k / "black_walnut_veneer_01/black_walnut_veneer_01_rough_4k.jpg",
            nor_path=tex_4k / "black_walnut_veneer_01/black_walnut_veneer_01_nor_gl_4k.jpg",
            tex_size=1024, tint_mix=0.68, normal_strength=0.40,
        ),
        # Real interior depth + reflective architectural glass
        "InteriorDark": make_pbr_mat("PH_Interior_Shadow", "22201f", 0.85),
        "InteriorWarm": make_pbr_mat("PH_Interior_Warm", "ffd9a3", 0.55, emission=0.75),
        "GlassReflective": make_pbr_mat("PH_Glass_Reflective", "4a6e7d", 0.05, 0.72, alpha=0.58),
        "GlassSky": make_pbr_mat("PH_Glass_Sky", "618da1", 0.06, 0.70, alpha=0.62),
        "GlassNight": make_pbr_mat("PH_Glass_Night", "2c3d46", 0.07, 0.68),
        "Balustrade": make_pbr_mat("PH_Glass_Balustrade", "7ec2d6", 0.06, 0.22, alpha=0.38),
        "LobbyGlow": make_pbr_mat("PH_Lobby_Glow", "ffd48a", 0.35, emission=2.6),
        "GranitePodium": make_pbr_mat(
            "PH_Podium_Granite", "a6a29a", 0.58,
            diff_path=tex_4k / "granite_tile_02/granite_tile_02_diff_4k.jpg",
            rough_path=tex_4k / "granite_tile_02/granite_tile_02_rough_4k.jpg",
            nor_path=tex_4k / "granite_tile_02/granite_tile_02_nor_gl_4k.jpg",
            tex_size=1024, tint_mix=0.52, normal_strength=0.36,
        ),
        "Asphalt": make_pbr_mat(
            "PH_Driveway_Asphalt", "424447", 0.78,
            diff_path=tex_4k / "clean_asphalt/clean_asphalt_diff_4k.jpg",
            rough_path=tex_4k / "clean_asphalt/clean_asphalt_rough_4k.jpg",
            nor_path=tex_4k / "clean_asphalt/clean_asphalt_nor_gl_4k.jpg",
            tex_size=1024, tint_mix=0.62, normal_strength=0.40,
        ),
        "Lawn": make_pbr_mat(
            "PH_Lawn_Grass", "1e4818", 0.88,
            diff_path=tex_2k / "forrest_ground_01/forrest_ground_01_diff_2k.jpg",
            rough_path=tex_2k / "forrest_ground_01/forrest_ground_01_rough_2k.jpg",
            nor_path=tex_2k / "forrest_ground_01/forrest_ground_01_nor_gl_2k.jpg",
            tex_size=1024, tint_mix=0.88, normal_strength=0.42,
        ),
        "PoolTile": make_pbr_mat("PH_Pool_Tile", "72c2bc", 0.28, 0.05),
        "Water": make_pbr_mat("PH_Pool_Water", "27a6b6", 0.05, 0.38),
        "CourtBlue": make_pbr_mat("PH_Court_Blue", "1c68ab", 0.52),
        "CourtGreen": make_pbr_mat("PH_Court_Green", "296c49", 0.62),
        "WhiteLine": make_pbr_mat("PH_White_Line", "f2efe9", 0.45),
        "IvoryLinen": make_pbr_mat("PH_Ivory_Linen", "eee7da", 0.78),
        "Bronze": make_pbr_mat("PH_Bronze", "9a7342", 0.28, 0.80),
        "CarWhite": make_pbr_mat("PH_Car_White", "eceef0", 0.16, 0.82),
        "CarSilver": make_pbr_mat("PH_Car_Silver", "b8bec4", 0.18, 0.85),
        "CarRed": make_pbr_mat("PH_Car_Red", "8e2a28", 0.18, 0.78),
        "CarDark": make_pbr_mat("PH_Car_Dark", "2a2e33", 0.18, 0.78),
        "Tire": make_pbr_mat("PH_Tire", "1c1c1e", 0.85),
        "PlayYellow": make_pbr_mat("PH_Play_Yellow", "e0a92d", 0.38),
        "PlayRed": make_pbr_mat("PH_Play_Red", "c73b33", 0.38),
        "PlayPad": make_pbr_mat("PH_Play_Pad", "b59e85", 0.85),
        "Bark": make_pbr_mat(
            "PH_Bark", "574636", 0.88,
            diff_path=tex_2k / "bark_brown_02/bark_brown_02_diff_2k.jpg",
            tex_size=512, tint_mix=0.45,
        ),
        "LeafGreen": make_pbr_mat(
            "PH_Leaf_Green", "3c6626", 0.62,
            diff_path=models_ph_4k / "pachira_aquatica_01/textures/pachira_aquatica_01_leaves_diff_2k.jpg",
            nor_path=models_ph_4k / "pachira_aquatica_01/textures/pachira_aquatica_01_leaves_nor_gl_2k.jpg",
            tex_size=512, tint_mix=0.45, brightness=1.05, normal_strength=0.4,
        ),
        "LeafJacaranda": make_pbr_mat(
            "PH_Leaf_Jacaranda", "d46eb0", 0.58,
            diff_path=models_ph_4k / "pachira_aquatica_01/textures/pachira_aquatica_01_leaves_diff_2k.jpg",
            nor_path=models_ph_4k / "pachira_aquatica_01/textures/pachira_aquatica_01_leaves_nor_gl_2k.jpg",
            tex_size=512, tint_mix=0.82, brightness=1.18, normal_strength=0.4,
        ),
        "LeafCoral": make_pbr_mat(
            "PH_Leaf_Coral", "de8878", 0.58,
            diff_path=models_ph_4k / "pachira_aquatica_01/textures/pachira_aquatica_01_leaves_diff_2k.jpg",
            nor_path=models_ph_4k / "pachira_aquatica_01/textures/pachira_aquatica_01_leaves_nor_gl_2k.jpg",
            tex_size=512, tint_mix=0.80, brightness=1.18, normal_strength=0.4,
        ),
    }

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
                # Subtle horizontal stone panel seam on outer corner piers
                add_box("Charcoal", sx * 29.44, sy * 21.97, z0, sx * 34.00, sy * 22.01, z0 + 0.04)

                # --- A. Wide Cantilevered Balcony Wing (6.58..15.36, 3.4m deep!) ---
                add_box("Limestone", sx * 6.58, sy * 18.55, z0, sx * 15.36, sy * 22.00, z0 + 0.38)
                add_box("TimberSoffit", sx * 6.62, sy * 18.60, z0 - 0.05, sx * 15.32, sy * 21.92, z0 + 0.02)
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
                if (fl+sx+sy)%4==0 and not is_refuge:
                    add_box("TimberDark",sx*7.0,sy*19.68,z0+.39,sx*8.65,sy*20.55,z0+.64)
                    add_box("IvoryLinen",sx*7.03,sy*19.70,z0+.64,sx*8.62,sy*20.53,z0+.84)
                    add_box("IvoryLinen",sx*7.03,sy*19.70,z0+.84,sx*8.62,sy*19.90,z0+1.12)
                if is_refuge:
                    add_box("Limestone", sx * 6.58, sy * 21.25, z0 + 0.30, sx * 15.36, sy * 22.00, z0 + 1.48)
                    add_box("Charcoal", sx * 6.58, sy * 18.55, z0 + 1.48, sx * 15.36, sy * 21.25, z0 + floor_pitch - 0.05)
                else:
                    add_box("Balustrade", sx * 6.60, sy * 21.86, z0 + 0.38, sx * 15.34, sy * 21.95, z0 + 1.28)
                    add_box("Charcoal", sx * 6.60, sy * 21.84, z0 + 1.27, sx * 15.34, sy * 21.97, z0 + 1.34)
                    for mx in (8.2, 10.1, 11.9, 13.8):
                        add_box("Charcoal", sx * (mx - 0.04), sy * 21.85, z0 + 0.38, sx * (mx + 0.04), sy * 21.96, z0 + 1.28)

                # --- B. Outer Recessed Balcony Bay (24.48..29.44, 3.2m deep!) ---
                add_box("Limestone", sx * 24.48, sy * 18.75, z0, sx * 29.44, sy * 22.00, z0 + 0.38)
                add_box("TimberSoffit", sx * 24.52, sy * 18.80, z0 - 0.05, sx * 29.40, sy * 21.92, z0 + 0.02)
                add_box("InteriorWarm" if (fl + 2) % 6 == 0 else "InteriorDark",
                        sx * 24.52, sy * 17.55, z0 + 0.38, sx * 29.40, sy * 17.68, z0 + floor_pitch - 0.12)
                add_box("GlassReflective", sx * 24.52, sy * 18.72, z0 + 0.38, sx * 29.40, sy * 18.80, z0 + floor_pitch - 0.05)
                for mx in (26.1, 27.8):
                    add_box("Charcoal", sx * (mx - 0.06), sy * 18.68, z0 + 0.38, sx * (mx + 0.06), sy * 18.90, z0 + floor_pitch - 0.04)
                if is_refuge:
                    add_box("Limestone", sx * 24.48, sy * 21.25, z0 + 0.30, sx * 29.44, sy * 22.00, z0 + 1.48)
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
    for ry in (8.2, 12.6):
        add_box("IvoryLinen", -5.8, ry - 0.55, roof_z + 0.16, -3.4, ry + 0.55, roof_z + 0.45)
        add_umbrella(-4.6, ry, roof_z + 0.16)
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

    # Front-Right Blue Tennis / Pickleball Court (08) — matching BOTH Plan 08 & Photo foreground!
    add_box("CourtGreen", 7.8, -33.8, 0.0, 31.8, -23.6, 0.14)
    add_box("CourtBlue", 9.6, -32.0, 0.14, 30.0, -24.4, 0.18)
    for lx1, ly1, lx2, ly2 in [
        (9.6, -32.0, 30.0, -31.88), (9.6, -24.52, 30.0, -24.4),
        (9.6, -32.0, 9.72, -24.4), (29.88, -32.0, 30.0, -24.4),
        (19.74, -32.0, 19.86, -24.4),
    ]:
        add_box("WhiteLine", lx1, ly1, 0.18, lx2, ly2, 0.20)
    add_box("Charcoal", 19.76, -32.1, 0.18, 19.84, -24.3, 1.15)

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
        uv_s = 5.0 if mkey in ("GranitePodium", "Asphalt", "Lawn") else 3.2
        for p in me.polygons:
            ax = max(range(3), key=lambda i: abs(p.normal[i]))
            for li in p.loop_indices:
                co = me.vertices[me.loops[li].vertex_index].co
                uv.data[li].uv = ([co.y, co.x, co.x][ax] / uv_s, [co.z, co.z, co.y][ax] / uv_s)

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
            clusters = 14
            for i in range(clusters):
                anc = top_v[(i * max(1, len(top_v) // clusters)) % len(top_v)]
                ang = i * 2.39996
                rad = spread * (0.22 + 0.42 * ((i % 4) / 3.0))
                offset = Vector((
                    anc.x * 0.72 + math.cos(ang) * rad * 0.52,
                    anc.y * 0.72 + math.sin(ang) * rad * 0.52,
                    max(scale_h * 0.55, anc.z + spread * 0.15),
                ))
                sc = spread * (0.78 + 0.18 * (i % 3)) / 0.55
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
                                sm = prepare_tex(Path(src), name + "_" + Path(src).stem, 512)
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
            (-14.0, -10.0, 0.35, 0.5, roof_z + 0.16), (14.0, -10.0, 0.35, 1.6, roof_z + 0.16),
            (-14.0, 10.0, 0.35, 2.5, roof_z + 0.16), (14.0, 10.0, 0.35, 3.1, roof_z + 0.16),
        ]):
            inst(grn, f"PH_GreenTree_{idx+2}", (it[0], it[1], it[4]), it[2], it[3])

    if leaf_sprig_bm is not None:
        leaf_sprig_bm.free()

    shrub = ph_prop(models_ph_4k / "shrub_01/shrub_01_2k.gltf", "PH_Shrub_01", 1.5, 0.05)
    if shrub:
        shrub.location = (-28.0, -32.5, 0.72)
        for idx, (x, y, z, r) in enumerate([
            (-20.0, -32.5, 0.72, 0.5), (-12.0, -32.5, 0.72, 1.2), (-4.0, -32.5, 0.72, 2.1),
            (4.0, -32.5, 0.72, 0.8), (14.0, -33.8, 0.0, 0.3), (24.0, -33.8, 0.0, 1.6),
            (-36.5, -22.0, 0.28, 1.57), (-36.5, -16.0, 0.28, 1.57), (-36.5, -10.0, 0.28, 1.57),
        ]):
            inst(shrub, f"PH_Shrub_{idx+2}", (x, y, z), 1.0, r)

    lounge = ph_prop(models_ph_4k / "mid_century_lounge_chair/mid_century_lounge_chair_2k.gltf", "PH_LoungeChair", 1.15, 0.55)
    if lounge:
        lounge.location, lounge.rotation_euler = (9.0, -19.2, roof_z + 0.16), (0.0, 0.0, 0.25)
        for idx, (x, y, z, r) in enumerate([
            (12.5, -19.2, roof_z + 0.16, -0.25), (9.0, 19.2, roof_z + 0.16, 2.9),
            (12.5, 19.2, roof_z + 0.16, 3.35), (-12.5, -19.2, roof_z + 0.16, 0.2), (-9.0, -19.2, roof_z + 0.16, -0.2),
        ]):
            inst(lounge, f"PH_LoungeChair_{idx+2}", (x, y, z), 1.0, r)

    lamp = ph_prop(models_ph_4k / "street_lamp_01/street_lamp_01_4k.gltf", "PH_StreetLamp", 1.0, 0.45)
    if lamp:
        lamp.location = (-32.0, -34.2, 0.0)
        for idx, (x, y) in enumerate([(6.5, -34.2), (32.0, -34.2), (41.5, -14.0), (41.5, 10.0)]):
            inst(lamp, f"PH_StreetLamp_{idx+2}", (x, y, 0.0))

    ob_blend = models_ph / "outdoor_table_chair_set_01/outdoor_table_chair_set_01_4k.blend"
    if ob_blend.exists():
        with bpy.data.libraries.load(str(ob_blend), link=False) as (src, dst):
            dst.objects = [n for n in src.objects if n == "outdoor_table_chair_set_01_table"]
        if dst.objects:
            tbl = dst.objects[0]
            bpy.context.collection.objects.link(tbl)
            for m in tbl.data.materials:
                if m and m.use_nodes:
                    for n in list(m.node_tree.nodes):
                        if n.type == "TEX_IMAGE" and n.image:
                            try:
                                src = bpy.path.abspath(n.image.filepath)
                                if src and Path(src).exists():
                                    sm = prepare_tex(Path(src), "PH_Tbl_" + Path(src).stem, 512)
                                    if sm:
                                        n.image = bpy.data.images.load(str(sm), check_existing=False)
                                n.image.pack()
                            except Exception:
                                m.node_tree.nodes.remove(n)
            tbl.name, tbl.location = "PH_OutdoorTable", (19.5, 10.5, roof_z + 0.16)
            inst(tbl, "PH_OutdoorTable_Club", (38.5, 23.8, 0.18), 1.0, 0.3)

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
        nt.links.new(env.outputs["Color"], bg_n.inputs["Color"])
    else:
        sky_n = nt.nodes.new("ShaderNodeTexSky")
        sky_n.sky_type, sky_n.sun_elevation, sky_n.sun_rotation = "MULTIPLE_SCATTERING", math.radians(22), math.radians(42)
        nt.links.new(sky_n.outputs["Color"], bg_n.inputs["Color"])
    nt.links.new(bg_n.outputs["Background"], out_n.inputs["Surface"])

    boulevard_cars()
    tower_windows()
    setup("tower")
    park=tower_park()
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
        plant.meshes=dst.objects
        for img in bpy.data.images:
            if img.source=='FILE' and not img.packed_file:
                path=library.parent/'textures'/Path(bpy.path.abspath(img.filepath)).name
                if path.exists():
                    img.filepath=str(path)
                    img.pack()
    for proto in plant.meshes:
        ob=proto.copy()
        bpy.context.collection.objects.link(ob)
        ob.matrix_world=Matrix.Translation((X(x),-Z(z),y+.03)) @ Matrix.Rotation(x*.1,4,'Z') @ Matrix.Scale(s,4) @ proto.matrix_world

def furniture_bounds(x,z,w,d):
    solids.append([X(x-w/2),Z(z-d/2),X(x+w/2),Z(z+d/2)])

def table(x,z,w,d,h,top='Travertine'):
    furniture_bounds(x,z,w,d)
    box(top,x,z,w,d,h-.1,.10,2)
    for sx in [-1,1]:
        for sz in [-1,1]: box('Walnut',x+sx*(w/2-2.5),z+sz*(d/2-2.5),2,2,0,h-.1,.5)
def chair(x,z,rot=0):
    furniture_bounds(x,z,14 if abs(math.cos(rot))>.5 else 18,18 if abs(math.cos(rot))>.5 else 14)
    from mathutils import Matrix
    if not hasattr(chair,'prototype'):
        directory=Path(r"D:\16flat\BLOCK_B\assets\furniture\dining_chair_02")
        with bpy.data.libraries.load(str(directory/'dining_chair_02_1k.blend')) as (src,dst):
            dst.objects=['dining_chair_02']
        chair.prototype=dst.objects[0]
        for mat in chair.prototype.data.materials:
            for node in mat.node_tree.nodes:
                if node.type=='TEX_IMAGE' and node.image:
                    img=node.image
                    path=directory/'textures'/Path(bpy.path.abspath(img.filepath)).name
                    if path.exists():
                        img.filepath=str(path)
                        img.pack()
    ob=chair.prototype.copy()
    bpy.context.collection.objects.link(ob)
    ob.matrix_world=Matrix.Translation((X(x),-Z(z),.035)) @ Matrix.Rotation(-rot,4,'Z') @ chair.prototype.matrix_world

def sofa(x,z,w,angle=0):
    furniture_bounds(x,z,w if abs(math.cos(angle))>.5 else 26,26 if abs(math.cos(angle))>.5 else w)
    from mathutils import Matrix
    library = Path(r"D:\blender texture imp\all\01_3D_Models_PolyHaven\sofa_02\sofa_02_4k.blend")
    with bpy.data.libraries.load(str(library)) as (src,dst):
        dst.objects = [name for name in src.objects if name.startswith("sofa_02_")]
    for ob in dst.objects:
        bpy.context.collection.objects.link(ob)
        ob.data.materials.clear()
        ob.data.materials.append(mats['Ivory linen'])
        ob.matrix_world = Matrix.Translation((X(x),-Z(z),.045)) @ Matrix.Rotation(-angle,4,'Z') @ Matrix.Diagonal((w/32/1.81,1,1,1)) @ ob.matrix_world
        for loop in ob.data.uv_layers.active.data: loop.uv *= 9
        for poly in ob.data.polygons:
            poly.use_smooth=True

def bed(x,z,w,d,tone):
    box('Pale rug',x,z+3,w+22,d+14,.003,.028,1)
    box('Walnut',x,z,w,d,.09,.23,2.2)
    box('Ivory linen',x,z,w-1,d-1,.32,.24,3)
    # Soft hanging sides and broad diagonal folds along the bedspread.
    verts=[]; faces=[]
    for j in range(39):
        t=j/38
        for i in range(53):
            u=(i-26)/26
            drop=max(0,(abs(u)-.90)/.10)**1.5
            hem=max(0,(t-.92)/.08)**1.4
            ripple=.019*math.sin(t*18+u*5)+.011*math.sin(u*23-t*9)
            verts.append((X(x+u*(w/2+1.2)),.623+ripple-.19*drop-.10*hem,Z(z-d*.29+t*d*.81)))
            if i and j:
                k=j*53+i
                faces.append((k-54,k-1,k,k-53))
    mesh(tone,verts,faces)
    box('Taupe linen',x,z+d*.31,w,10,.62,.05,1)
    for dz in (-3.8,-2.7,2.7,3.8):
        box('Ivory linen',x,z+d*.31+dz,w-.3,.48,.668,.009,.2)
    box('Walnut',x,z-d/2-1,w+22,3.8,.04,2.60,1)
    for n in range(6):
        box('Oak',x+(n-2.5)*(w+20)/6,z-d/2+.98,(w+20)/6-.38,.6,1.30,1.31)
    box('Walnut',x,z-d/2+.4,w+12,3,.05,1.33,1)
    box('Brass',x,z-d/2+2.05,w+14,.48,1.34,.021)
    for n in (-1,1):
        ball('Taupe linen',x+n*w*.23,z-d*.38,.75,w*.21,.16,4.5)
    for j in [-1,1]:
        ball('Ivory linen',x+j*w*.23,z-d*.31,.64,w*.225,.115,6.8)
        table(x+j*(w/2+7),z-d/2+5,11,12,.46,'Oak')
        bx=x+j*(w/2+7); bz=z-d/2+5
        box('Brass',bx,bz,5,5,.46,.035,2)
        box('Brass',bx,bz,1,1,.495,.25,.45)
        box('Soft light',bx,bz,8.2,8.2,.74,.22,3.8)
        box('Walnut',bx,z-d/2-1.2,12,2,.08,2.47)
        box('Soft light',bx+5.5,z-d/2+.02,.43,.5,.18,2.24)
def bath(x,z):
    furniture_bounds(x,z,22,11)
    furniture_bounds(x+17,z+2,10,14)
    if x not in (616,):
        box('Travertine',x+35,z+7,24,24,.03,.04)
        box('Smoked marble',x+35,z-5.4,24,1.3,.05,2.57)
        box('Brass',x+35,z-4.3,1,.8,.93,1.29,.38)
        box('Brass',x+35,z-1,1,6.9,2.19,.035,.4)
        box('Brass',x+35,z+2,6.6,5.8,2.16,.035,1)
        box('Balustrade',x+23.5,z+6,.45,22,.08,2.08)
        box('Brass',x+23.5,z+6,.58,22,2.16,.024)
    box('Travertine',x+4,z-8,40,1.8,.03,2.58)
    box('Oak',x,z,22,11,.19,.63,1)
    box('Porcelain',x,z,23,12,.82,.055,1)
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
    box('Brass',x,z,1.4,1.1,.899,.003,.5)
    box('Brass',x,z-4,1,1,.87,.18,.3)
    box('Charcoal frames',x,z-6.1,17,1,1.1,.74,1)
    box('Sky glazing',x,z-5.5,16,.6,1.12,.69,1)
    box('Porcelain',x+17,z+1,8,12,0,.31,3)
    ball('Porcelain',x+17,z+2,.36,5,.08,7)
    box('Porcelain',x+17,z-3.8,9,3,.3,.34,1)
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
    box('Oak',x,z,w,17,.1,.8,1)
    box('Travertine',x,z,w+1,18,.9,.08,1)
    for j in range(1,round(w/13)):
        box('Walnut',x-w/2+j*13,z-8.6,.38,.24,.15,.7)
        box('Brass',x-w/2+j*13-4,z-8.9,5,.5,.73,.025,.2)
    box('Charcoal frames',x+w*.20,z,17,11,.986,.02,1)
    for a in [-1,1]:
        for b in [-1,1]: ball('Slate textile',x+w*.20+a*4,z+b*2.6,1.006,1.7,.009,1.7)
    box('Night glazing',x-w*.27,z,15,9,.985,.022,1.5)
    box('Brass',x-w*.27,z+5,1,1,.98,.27,.4)

def apartment():
    reset();palette()
    global solids
    solids=[]
    for name,tint,rough in [('Polished marble walls','e2cfb3',.115),('Polished marble floor','e5d3bb',.095)]:
        material(name,tint,rough)
        finish(mats[name],'marble_01',tint,rough,.055,2048)
        shader=mats[name].node_tree.nodes.get('Principled BSDF')
        shader.inputs['Coat Weight'].default_value=.42
        shader.inputs['Coat Roughness'].default_value=.075
        shader.inputs['IOR'].default_value=1.53
    rects=[
      (125,30,524,110,'Oak'),(104,110,245,309,'Oak'),(245,110,524,310,'Travertine'),
      (524,110,610,255,'Travertine'),(610,55,738,255,'Oak'),(738,20,855,255,'Oak'),
      (855,20,962,159,'Travertine'),(855,199,962,255,'Travertine'),(524,255,962,310,'Travertine'),
      (962,255,975,310,'Travertine'),(784,310,975,381,'Travertine'),(753,381,978,508,'Oak'),(674,369,753,508,'Travertine'),
      (552,310,674,450,'Travertine'),(674,310,784,369,'Travertine'),(304,310,552,432,'Travertine'),
      (210,310,304,432,'Travertine'),(95,310,210,472,'Oak'),(84,472,210,582,'Smoked marble'),
      (210,432,331,582,'Smoked marble')]
    material('Apartment ceiling','f6efe3')
    for a,b,c,d,m in rects:
        if b!=30:
            block('Apartment ceiling',a,b,c,d,2.72,.09)
        block('Limestone',a,b,c,d,-.32,.32)
        block('Oak' if b==30 else 'Polished marble floor',a+.3,b+.3,c-.3,d-.3,0,.025)
    for a,b,c,d in [(125,30,524,30),(524,30,524,110),(125,30,125,110),(125,110,190,110),(230,110,320,110),(385,110,524,110),
        (104,110,104,309),(104,110,125,110),(104,309,160,309),(195,309,245,309),
        (245,110,245,182),(245,219,245,309),(104,255,165,255),(196,255,245,255),
        (524,110,610,110),(524,110,524,255),(524,255,610,255),(610,110,610,168),(610,202,610,255),
        (610,55,738,55),(610,55,610,110),(610,255,628,255),(665,255,738,255),
        (738,20,962,20),(738,20,738,255),(738,255,768,255),(803,255,855,255),
        (855,20,855,90),(855,126,855,255),(855,159,962,159),(962,20,962,159),
        (855,199,962,199),(962,199,962,255),(855,255,878,255),(909,255,962,255),
        (784,255,784,275),(784,310,784,381),(784,255,878,255),(909,255,975,255),
        (975,255,975,381),(784,381,856,381),(890,381,978,381),(978,381,978,508),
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
    # Living, terrace and foyer.
    box('Pale rug',344,213,109,109,.025,.035,3)
    sofa(345,151,76);sofa(278,207,78,-math.pi/2);sofa(387,215,53,math.pi/2)
    # Scanned coffee table placed below.
    table(463,202,40,84,.82,'Oak')
    for z in [178,202,226]:
        chair(430,z,-math.pi/2);chair(496,z,math.pi/2)
    chair(463,147);chair(463,257,math.pi)
    plant(462,202,.83,.55)
    for x in [166,264,492]:plant(x,52,0,1.2)
    # Terrace lounge chairs are instanced below.
    table(358,84,17,17,.4);plant(358,84,.4,.45)
    table(228,521,14,43,.79,'Walnut');plant(228,519,.8,.67)
    box('Brass',191,533,1.5,30,.1,2.19);box('Night glazing',192,533,1.3,27,.12,2.13)
    for left,right in [(247,264),(304,319),(387,401),(504,521)]:
        vertices=[]
        faces=[]
        for i in range(49):
            x=left+(right-left)*i/48
            wave=math.cos(i*math.pi/4)
            for height in (.055,1.34,2.56):
                vertices.append((X(x),height,Z(113.4+wave*(1.2-height*.16))))
            if i:
                for j in (0,1):
                    k=i*3+j
                    faces.append((k-3,k-2,k+1,k))
        mesh('Ivory linen',vertices,faces)
    # Five principal suites plus compact guest bedroom.
    for x,z,w,d,t in [(173,194,53,64,'Taupe linen'),(682,159,54,70,'Olive velvet'),(807,158,53,70,'Slate textile'),(882,331,58,65,'Taupe linen'),(873,459,62,68,'Slate textile'),(122,435,35,56,'Olive velvet')]:
        bed(x,z,w,d,t)
    for x,z in [(225,137),(713,86),(817,52),(951,349),(950,480),(139,119),(327,331),(517,345)]:plant(x,z,0,.85)
    for x,z in [(139,267),(125,324),(551,128),(897,211),(695,383),(616,318)]: bath(x,z)
    kitchen(435,419,196)
    kitchen(904,139,81)
    table(468,331,97,20,.94);chair(444,348,math.pi);chair(484,348,math.pi)
    sofa(345,369,49,-math.pi/2);table(377,368,24,15,.39,'Oak')
    table(608,407,58,28,.77,'Walnut')
    for x in (590,608,626):
        chair(x,383,0);chair(x,431,math.pi)
    table(658,405,12,40,.84,'Smoked marble');plant(658,405,.84,.7)
    box('Walnut',608,447,104,2,.14,2.43)
    box('Travertine',608,445.6,60,1.1,.36,1.98)
    box('Brass',608,445,31,.5,.71,1.16)
    box('Smoked marble',608,444.7,30,.35,.73,1.12)
    # Fine joinery, original abstract reliefs, wall battens, lamps and folded linens.
    for x,z,w in [(811,250,59),(682,250,66),(879,505,85),(877,258,56)]:
        box('Walnut',x,z,w,2.1,.62,1.49,1)
        box('Pale rug',x,z+1.2,w-2,.5,.65,1.43,.6)
        for j in range(3):
            ball(['Terracotta','Olive velvet','Fluted bronze'][j],x+(j-1)*w*.22,z+1.6,1.32+.14*math.sin(j),w*.14,.42,.6)
    for x0,z,w in [(322,307,59),(390,430,145),(776,23,58),(629,57,49)]:
        for k in range(0,w,4):box('Oak',x0+k,z,1.45,2.8,.14,2.47,.3)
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
    # Ribbed walnut entrance wall, floating stone console and round bronze-framed mirror.
    box('Walnut',270,580.1,113,2,.12,2.49)
    for k in range(216,325,3):
        box('Walnut',k,579,2.55,1.9,.12,2.48,.3)
    table(267,569,70,14,.84,'Smoked marble')
    bpy.ops.mesh.primitive_cylinder_add(vertices=96,radius=.47,depth=.025,
        location=(X(267),-Z(575.9),1.68),rotation=(math.pi/2,0,0))
    bpy.context.object.data.materials.append(mats['Brass'])
    bpy.ops.mesh.primitive_cylinder_add(vertices=96,radius=.446,depth=.008,
        location=(X(267),-Z(575.25),1.68),rotation=(math.pi/2,0,0))
    bpy.context.object.data.materials.append(mats['Mirror silver'])
    for x,z,w,d in [(173,194,53,64),(682,159,54,70),(807,158,53,70),(882,331,58,65),(873,459,62,68)]:
        for i in range(9):
            box('Taupe linen',x+(i-4)*w/8,z-d/2+1.7,w/8-.3,2.5,.56,.73,.8)
    for x,z in [(139,267),(125,324),(551,128),(897,211),(695,383),(616,318)]:
        box('Ceiling cove light',x,z-6.2,19,.7,1.04,.83)
        box('Mirror silver',x,z-4.7,16.4,.25,1.13,.67)
        box('Smoked marble',x,z-7.5,25,1.5,.12,2.52)
    for x,z,w in [(435,419,196),(904,139,81)]:
        box('Travertine',x,z+8.4,w,1.8,.96,.74)
        for i in range(round(w/17)):
            span=w/round(w/17)
            box('Walnut',x-w/2+(i+.5)*span,z+4,span-.35,10,1.67,.78,.3)
        box('Soft light',x,z,w-1,.6,1.65,.024)
    place_asset('modern_coffee_table_02',[(337,213,.065,1.17,0)])
    place_asset('ceramic_vase_01',[(266,569,.84,.24,0),(464,194,.82,.19,.4)])
    place_asset('mid_century_lounge_chair',[(300,73,.03,.81,.32),(401,79,.03,.81,-.6)])
    place_asset('Chandelier_01',[(463,202,1.84,.82,0),(608,407,1.88,.69,0)])
    # Tall lacquered pantry and a stacked pair of flush glass ovens at the run end.
    for h in (.66,1.34):
        box('Walnut',525,415,24,22,h-.60,.68,.45)
        box('Charcoal frames',525,403.7,21.6,.8,h-.46,.51,.3)
        box('Night glazing',525,403.1,18,.35,h-.42,.34,.2)
        box('Brass',525,402.8,16,1,h-.014,.032,.3)
    for x in (267,278):
        box('Walnut',x,568,8.4,5,.85,.06,.2)
        box('Ivory linen',x,568,8.1,4.8,.91,.04,.16)
    # A full-height limestone-and-walnut feature wall visible from the salon entrance.
    box('Walnut',248,150,2.3,61,.13,2.43)
    for z in range(121,180,3):
        box('Oak',249.5,z,1.1,1.5,.14,2.4,.3)
    box('Travertine',250.5,151,1.8,35,.38,1.84,.4)
    box('Brass',251.5,151,.4,27,.81,.96)
    box('Smoked marble',252,151,.45,26,.83,.92)
    box('Walnut',254,151,8,51,.21,.18,1)
    for x,z,w,d in [(345,151,75,24),(278,207,23,75),(387,215,22,51),(337,213,32,20),
                      (463,202,40,84),(608,407,58,28),(435,419,196,17),(904,139,81,17),
                      (267,569,70,14),(173,194,53,64),(682,159,54,70),(807,158,53,70),
                      (882,331,58,65),(873,459,62,68),(122,435,35,56),(468,331,97,20)]:
        solids.append([X(x-w/2),Z(z-d/2),X(x+w/2),Z(z+d/2)])
    floors=[[X(a),Z(b),X(c),Z(d)] for a,b,c,d,_ in rects]
    (OUT/'navigation.json').write_text(json.dumps({'floors':floors,'solids':solids}))
    output('apartment')

def stops():
    hub=(530,284)
    west=(270,284);south=(269,391);east=(763,284); bedgate=(765,395)
    # Common graph prefixes keep room-to-room changes in the same corridors.
    stops={
    'foyer':([west,south,(265,433),(286,476)],(262,570)),
    'living':([(414,275),(408,246)],(329,192)),
    'dining':([(571,284),(571,377),(648,378)],(606,415)),
    'terrace':([(412,275),(411,140),(359,119),(355,107),(355,62)],(216,67)),
    'sitting5a':([west,south,(306,382),(364,392)],(344,361)),
    'kitchen':([west,south,(306,382),(395,384)],(465,412)),
    'bed4a':([west,(267,203),(241,202),(215,205)],(161,178)),
    'bathtoa':([west,(267,203),(241,202),(217,220),(182,247),(182,261),(185,290)],(143,269)),
    'bed12':([west,south,(235,361),(208,358),(166,366),(168,406),(161,447)],(126,424)),
    'bath7a':([west,south,(235,361),(208,358),(177,358)],(126,326)),
    'passage':([(565,285)],(751,287)),
    'bed11':([(649,284),(649,247),(638,193)],(695,152)),
    'bath1a':([(649,284),(649,247),(638,193),(604,185),(581,195)],(552,138)),
    'bed10':([east,(785,258),(784,231)],(813,152)),
    'utility10a':([east,(785,258),(784,231),(757,209),(756,110),(838,106),(863,108),(932,88)],(900,136)),
    'bed9':([east,(765,294),(788,294),(813,306)],(888,337)),
    'bath9a':([east,(765,294),(788,294),(813,287),(892,281),(895,252),(922,238)],(892,213)),
    'bed8':([east,(765,294),(788,294),(813,306),(813,365),(873,372),(873,383),(932,407)],(870,457)),
    'bath8a':([east,(765,294),(788,294),(813,306),(813,365),(873,372),(873,383),(788,405),(772,439),(742,439),(723,469)],(698,385)),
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


