"""Import the owner's library (D:\\furniture all) and place logically matched furniture in plan coordinates."""
import io
import json
import math
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector
from PIL import Image

LIBRARY = Path(r"D:\furniture all")
CACHE = Path(tempfile.gettempdir()) / "riviera-furniture-tools-v2"

# Preserve UV seams: run gltfpack WITHOUT -sa so high-res Tripo scans keep crisp textures.
SCAN_RATIOS = {
    "bed": "0.008",
    "cafe table": "0.012",
    "tv unit": "0.010",
    "kitchen table": "0.007",
    "fridge": "0.007",
    "hoptop": "0.008",
    "basin": "0.008",
    "toilet": "0.007",
    "lamp": "0.007",
    "chair": "0.008",
    "bathtub": "0.007",
}


def import_path(name: str) -> Path:
    source = LIBRARY / (name + ".glb")
    CACHE.mkdir(exist_ok=True)
    if name in SCAN_RATIOS:
        packed = CACHE / source.name
        if not packed.exists() or packed.stat().st_mtime < source.stat().st_mtime:
            cli = CACHE / "node_modules/gltfpack/cli.js"
            if not cli.exists():
                old_cli = Path(tempfile.gettempdir()) / "riviera-furniture-tools/node_modules/gltfpack/cli.js"
                if old_cli.exists():
                    cli.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copytree(old_cli.parent.parent, CACHE / "node_modules", dirs_exist_ok=True)
                else:
                    subprocess.run([shutil.which("npm.cmd"), "install", "--prefix", str(CACHE), "gltfpack@1.3.0"], check=True)
            subprocess.run(
                ["node", str(cli), "-i", str(source), "-o", str(packed), "-si", SCAN_RATIOS[name], "-noq"],
                check=True,
            )
        source = packed

    target = CACHE / ("tour-" + source.name)
    if target.exists() and target.stat().st_mtime >= source.stat().st_mtime:
        return target

    raw = source.read_bytes()
    size = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20 : 20 + size])
    data = memoryview(raw)[28 + size :]
    images = {im["bufferView"]: im for im in doc.get("images", []) if "bufferView" in im}
    payload = bytearray()
    for index, view in enumerate(doc["bufferViews"]):
        start = view.get("byteOffset", 0)
        chunk = data[start : start + view["byteLength"]]
        if index in images:
            with Image.open(io.BytesIO(chunk)) as im:
                if max(im.size) > 1024:
                    im.thumbnail((1024, 1024), Image.Resampling.LANCZOS)
                    stream = io.BytesIO()
                    alpha = "A" in im.getbands() and im.getchannel("A").getextrema()[0] < 255
                    im.convert("RGBA" if alpha else "RGB").save(stream, "PNG" if alpha else "JPEG", quality=90)
                    chunk = stream.getvalue()
                    images[index]["mimeType"] = "image/png" if alpha else "image/jpeg"
        payload.extend(bytes(-len(payload) % 4))
        view.update(byteOffset=len(payload), byteLength=len(chunk))
        payload.extend(chunk)
    doc["buffers"][0]["byteLength"] = len(payload)
    payload.extend(bytes(-len(payload) % 4))
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    target.write_bytes(
        struct.pack("<4sII", b"glTF", 2, 28 + len(header) + len(payload))
        + struct.pack("<I4s", len(header), b"JSON")
        + header
        + struct.pack("<I4s", len(payload), b"BIN\0")
        + payload
    )
    return target


def _split_components(bm):
    visited = set()
    comps = []
    for v in bm.verts:
        if v.index in visited:
            continue
        q = [v]
        visited.add(v.index)
        comp = []
        while q:
            cur = q.pop()
            comp.append(cur)
            for e in cur.link_edges:
                ov = e.other_vert(cur)
                if ov.index not in visited:
                    visited.add(ov.index)
                    q.append(ov)
        comps.append(comp)
    return comps


def _split_sharp_edges(bm, angle_deg=40.0):
    thresh = math.radians(angle_deg)
    sharp = [
        e for e in bm.edges
        if len(e.link_faces) == 2 and e.calc_face_angle(0.0) > thresh
    ]
    if sharp:
        bmesh.ops.split_edges(bm, edges=sharp)


def _extract_straight_sofa(meshes, two_seater=False):
    """Build watertight straight 3-seater or 2-seater sofa in seamless Ivory linen with solid back, arms & base."""
    ivory = bpy.data.materials.get("Ivory linen")
    if ivory:
        ivory.use_backface_culling = False
    out = []
    for me in meshes:
        bm = bmesh.new()
        bm.from_mesh(me)

        # Slice spanning base/backrest panels cleanly along module seams before filtering vertices
        for px in (-6.72, -5.09):
            all_geom = bm.verts[:] + bm.edges[:] + bm.faces[:]
            bmesh.ops.bisect_plane(bm, geom=all_geom, plane_co=(px, 0.0, 0.0), plane_no=(1.0, 0.0, 0.0))

        # Remove chaise extension, chaotic left chaise module, and torn upper rear cushion backing above z=1.18
        del_v = [
            v for v in bm.verts
            if v.co.y > -2.54
            or (-6.719 < v.co.x < -5.091)
            or (v.co.y < -4.18 and v.co.z > 1.18)
        ]
        if del_v:
            bmesh.ops.delete(bm, geom=del_v, context="VERTS")

        left_arm = [v for v in bm.verts if v.co.x <= -6.719]
        if two_seater:
            for v in left_arm:
                v.co.x += 1.63
            min_x, max_x = -5.50, -0.66
            back_bays = [(-4.06, 1.94), (-2.06, 1.94)]
        else:
            mid_set = {v for v in bm.verts if -5.091 <= v.co.x <= -3.06}
            mid_faces = [f for f in bm.faces if all(v in mid_set for v in f.verts)]
            if mid_faces:
                res = bmesh.ops.duplicate(bm, geom=mid_faces)
                for g in res["geom"]:
                    if isinstance(g, bmesh.types.BMVert):
                        g.co.x -= 2.025
            for v in left_arm:
                v.co.x -= 0.395
            min_x, max_x = -7.52, -0.66
            back_bays = [(-6.08, 1.94), (-4.06, 1.94), (-2.06, 1.94)]

        # Seal backrest frame, upper tailored back cushions, base platform, and both armrests cleanly
        cores = [
            ((min_x + max_x) * 0.5, (max_x - min_x) - 0.08, -4.67, 0.44, 0.59, 1.06),
            ((min_x + max_x) * 0.5, (max_x - min_x) - 0.08, -3.75, 2.12, 0.25, 0.44),
            (min_x + 0.19, 0.39, -3.76, 2.28, 0.58, 1.12),
            (-0.865, 0.39, -3.76, 2.28, 0.58, 1.12),
        ]
        for bx, bw in back_bays:
            cores.append((bx, bw, -4.36, 0.34, 1.36, 0.42))

        core_edges = []
        for cx, sx, cy, sy, cz, sz in cores:
            m_box = Matrix.Translation((cx, cy, cz)) @ Matrix.Diagonal((sx, sy, sz, 1.0))
            created = bmesh.ops.create_cube(bm, size=1.0, matrix=m_box)
            if cz > 1.0:
                c_set = set(created["verts"])
                core_edges.extend(e for e in bm.edges if all(v in c_set for v in e.verts))
        if core_edges:
            bmesh.ops.bevel(bm, geom=core_edges, offset=0.05, segments=2, affect="EDGES")

        _split_sharp_edges(bm, 40.0)
        uv_layer = bm.loops.layers.uv.active or bm.loops.layers.uv.new("UVMap")
        bm.normal_update()
        for f in bm.faces:
            n = f.normal
            ax, ay, az = abs(n.x), abs(n.y), abs(n.z)
            for loop in f.loops:
                p = loop.vert.co
                if ax >= ay and ax >= az:
                    loop[uv_layer].uv = (p.y * 0.68, p.z * 0.68)
                elif ay >= ax and ay >= az:
                    loop[uv_layer].uv = (p.x * 0.68, p.z * 0.68)
                else:
                    loop[uv_layer].uv = (p.x * 0.68, p.y * 0.68)

        new_me = me.copy()
        bm.to_mesh(new_me)
        bm.free()
        if ivory:
            new_me.materials.clear()
            new_me.materials.append(ivory)
        for p in new_me.polygons:
            p.use_smooth = True
        out.append(new_me)
    return out


def _extract_single_stool(meshes):
    """Isolate one barstool from modern_kitchen's Stools group and re-skin seat to warm ivory."""
    out = []
    for me in meshes:
        bm = bmesh.new()
        bm.from_mesh(me)
        keep_v = set()
        for comp in _split_components(bm):
            cy = sum(c.co.y for c in comp) / len(comp)
            if -1.65 < cy < -0.75:
                keep_v.update(comp)
        del_v = [v for v in bm.verts if v not in keep_v]
        if del_v:
            bmesh.ops.delete(bm, geom=del_v, context="VERTS")
        new_me = me.copy()
        bm.to_mesh(new_me)
        bm.free()
        for p in new_me.polygons:
            p.use_smooth = True
        ivory = bpy.data.materials.get("Ivory linen")
        if ivory:
            new_me.materials.clear()
            new_me.materials.append(ivory)
        out.append(new_me)
    return out


def _recolor_meshes(meshes, mat_key):
    mat = bpy.data.materials.get("Taupe linen" if mat_key == "Taupe" else "Ivory linen")
    if mat:
        mat.use_backface_culling = False
    out = []
    for me in meshes:
        cm = me.copy()
        bm = bmesh.new()
        bm.from_mesh(cm)
        _split_sharp_edges(bm, 40.0)
        bm.to_mesh(cm)
        bm.free()
        if cm.uv_layers.active:
            for d in cm.uv_layers.active.data:
                d.uv *= 2.4
        if mat:
            cm.materials.clear()
            cm.materials.append(mat)
        for p in cm.polygons:
            p.use_smooth = True
        out.append(cm)
    return out


def _decimate_meshes(meshes, max_tris=12000):
    """Safely decimate heavy meshes while keeping rigid pot/stand geometry intact."""
    total = sum(len(me.polygons) for me in meshes)
    if total <= max_tris:
        return meshes
    ratio = max(0.03, max_tris / max(1, total))
    out = []
    for me in meshes:
        if len(me.polygons) < 400:
            out.append(me)
            continue
        low_name = me.name.lower()
        rigid = any(k in low_name for k in ("pot", "concrete", "metal", "dirt", "marble"))
        ob = bpy.data.objects.new("_dec_tmp", me)
        bpy.context.collection.objects.link(ob)
        mod = ob.modifiers.new("Dec", "DECIMATE")
        mod.ratio = max(ratio, 0.35) if rigid else ratio
        bpy.context.view_layer.update()
        deps = bpy.context.evaluated_depsgraph_get()
        new_me = bpy.data.meshes.new_from_object(ob.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
        bpy.data.objects.remove(ob, do_unlink=True)
        for p in new_me.polygons:
            p.use_smooth = True
        out.append(new_me)
    return out


def furnish(X, Z, box, solids):
    assets = {}

    # Group multi-asset packs so each GLB is imported ONCE (preventing duplicate texture bloat).
    PACK_SPECS = {
        "interior_20": {
            "sofa_3_raw": lambda o: o.parent and any(ord(c) > 127 for c in o.parent.name),
            "round_marble": lambda o: o.parent and o.parent.name == "Cylinder",
            "credenza": lambda o: o.parent and o.parent.name == "node_0.001",
            "tv_curved": lambda o: o.parent and o.parent.name == "Cube",
        },
        "dining": {
            "table": lambda o: o.parent and o.parent.name == "Cube.001",
            "dining_chair": lambda o: o.parent and o.parent.name == "node_0.002",
        },
        "free_loft_17_interior_floors_view_of_the_city..glb"[:-4]: {
            "armchair_raw": lambda o: o.parent and o.parent.name == "node_0_S-Remesh.002",
            "round_dark": lambda o: o.parent and o.parent.name == "Cylinder.001",
        },
        "modern_kitchen": {
            "stool_raw": lambda o: o.parent and o.parent.name == "Stools",
        },
        "simple_dining_table": {
            "centerpiece": lambda o: o.parent and any(k in o.parent.name for k in ("lvzhi", "qita")),
        },
        "plant_in_pot_asset_pack": {
            "plant_fern": lambda o: o.parent and o.parent.name == "PLANT",
            "plant_dracaena": lambda o: o.parent and o.parent.name == "PLANT.001",
            "plant_small": lambda o: o.parent and o.parent.name == "PLANT.002",
            "plant_ficus": lambda o: o.parent and o.parent.name == "PLANT.003",
            "plant_palm_tall": lambda o: o.parent and o.parent.name == "PLANT.004",
            "plant_palm": lambda o: o.parent and o.parent.name == "PLANT.005",
            "plant_bamboo": lambda o: o.parent and o.parent.name == "PLANT.006",
            "plant_leafy": lambda o: o.parent and o.parent.name == "PLANT.007",
            "plant_bird": lambda o: o.parent and o.parent.name == "PLANT.008",
        },
    }
    KEY_TO_PACK = {k: src for src, mp in PACK_SPECS.items() for k in mp}

    def prepare(key):
        if key in assets:
            return assets[key]
        if key == "sofa_3":
            assets[key] = _extract_straight_sofa(prepare("sofa_3_raw"), two_seater=False)
            return assets[key]
        if key == "sofa_2":
            assets[key] = _extract_straight_sofa(prepare("sofa_3_raw"), two_seater=True)
            return assets[key]
        if key == "armchair_cream":
            assets[key] = _recolor_meshes(prepare("armchair_raw"), "Ivory")
            return assets[key]
        if key == "armchair_taupe":
            assets[key] = _recolor_meshes(prepare("armchair_raw"), "Taupe")
            return assets[key]
        if key == "barstool":
            assets[key] = _extract_single_stool(prepare("stool_raw"))
            return assets[key]

        source = KEY_TO_PACK.get(key, key)
        before = set(bpy.data.objects)
        bpy.ops.import_scene.gltf(filepath=str(import_path(source)))
        imported = set(bpy.data.objects) - before

        if source in PACK_SPECS:
            for pkey, include in PACK_SPECS[source].items():
                meshes = []
                for ob in imported:
                    if ob.type != "MESH" or not include(ob):
                        continue
                    me = ob.data.copy()
                    me.transform(ob.matrix_world)
                    for p in me.polygons:
                        p.use_smooth = True
                    meshes.append(me)
                if pkey.startswith("plant_"):
                    meshes = _decimate_meshes(meshes, max_tris=9000)
                elif pkey == "centerpiece":
                    meshes = _decimate_meshes(meshes, max_tris=8000)
                else:
                    meshes = _decimate_meshes(meshes, max_tris=35000)
                assets[pkey] = meshes
        else:
            meshes = []
            for ob in imported:
                if ob.type != "MESH":
                    continue
                me = ob.data.copy()
                me.transform(ob.matrix_world)
                for p in me.polygons:
                    p.use_smooth = True
                meshes.append(me)
            cap = 45000 if key == "bed" else 30000
            assets[key] = _decimate_meshes(meshes, max_tris=cap)

        for ob in imported:
            bpy.data.objects.remove(ob, do_unlink=True)
        for me in assets.get(key, []):
            for mat in me.materials:
                if mat:
                    mat.use_backface_culling = False
        if not assets.get(key):
            raise ValueError("Empty furniture selection: " + key)
        return assets[key]

    canonical = {}
    fitted = {}

    def get_canonical(key):
        if key in canonical:
            return canonical[key]
        raw = prepare(key)
        pts = [v.co for me in raw for v in me.vertices]
        low = Vector([min(p[k] for p in pts) for k in range(3)])
        high = Vector([max(p[k] for p in pts) for k in range(3)])
        center = (high + low) * 0.5
        span = high - low
        shift = Matrix.Translation((-center.x, -center.y, -low.z))
        c_meshes = []
        for me in raw:
            cm = me.copy()
            cm.transform(shift)
            for p in cm.polygons:
                p.use_smooth = True
            c_meshes.append(cm)
        canonical[key] = (c_meshes, span)
        return canonical[key]

    def put(room, key, x, z, w, d, h, angle=0, base=0.026, solid=True, proportional=False):
        meshes, span = get_canonical(key)
        rot3 = Matrix.Rotation(math.radians(angle), 3, "Z")
        corners = [rot3 @ v.co for me in meshes for v in me.vertices]
        low = Vector([min(p[k] for p in corners) for k in range(3)])
        high = Vector([max(p[k] for p in corners) for k in range(3)])
        r_span = high - low
        r_center = (high + low) * 0.5
        sz = h / max(span.z, 1e-4)

        if proportional:
            u = min((w / 32.0) / max(r_span.x, 1e-4), (d / 32.0) / max(r_span.y, 1e-4))
            lsx, lsy = u, u
            use_meshes = meshes
        elif int(round(angle)) % 90 == 0:
            if int(round(angle)) % 180 == 0:
                lsx = (w / 32.0) / max(span.x, 1e-4)
                lsy = (d / 32.0) / max(span.y, 1e-4)
            else:
                lsx = (d / 32.0) / max(span.x, 1e-4)
                lsy = (w / 32.0) / max(span.y, 1e-4)
            use_meshes = meshes
        else:
            sx = (w / 32.0) / max(r_span.x, 1e-4)
            sy = (d / 32.0) / max(r_span.y, 1e-4)
            scale = Matrix.Diagonal(Vector((sx, sy, sz, 1.0)))
            transform = scale @ Matrix.Translation((-r_center.x, -r_center.y, 0.0)) @ Matrix.Rotation(math.radians(angle), 4, "Z")
            signature = (key, round(w, 2), round(d, 2), round(h, 3), round(angle, 1), proportional)
            if signature not in fitted:
                fitted[signature] = []
                for original in meshes:
                    me = original.copy()
                    me.transform(transform)
                    fitted[signature].append(me)
            use_meshes = fitted[signature]

        ox = X(x) - (lsx * r_center.x if use_meshes is meshes and proportional else 0.0)
        oz = -Z(z) - (lsy * r_center.y if use_meshes is meshes and proportional else 0.0)
        for me in use_meshes:
            ob = bpy.data.objects.new(f"{room} - {key}", me)
            bpy.context.scene.collection.objects.link(ob)
            ob.location = (ox, oz, base)
            if use_meshes is meshes:
                ob.rotation_euler = (0.0, 0.0, math.radians(angle))
                ob.scale = (lsx, lsy, sz)
        if solid:
            solids.append([X(x - w / 2), Z(z - d / 2), X(x + w / 2), Z(z + d / 2)])

    def nightstand(x, z, w=13, d=13):
        box("Walnut", x, z, w, d, 0.026, 0.45, 0.8)
        box("Oak", x, z, w + 0.6, d + 0.6, 0.476, 0.032, 0.8)
        box("Brass", x, z, w * 0.38, 0.6, 0.34, 0.025, 0.2)
        put("Nightstand", "lamp", x, z, 9.5, 9.5, 0.38, base=0.508, solid=False, proportional=True)
        box("Soft light", x, z, 3.2, 3.2, 0.68, 0.08, 1.5)

    def wardrobe(x, z, w, d, solid=True):
        """Detailed open/glass-front wardrobe with shelves, rod, hanging garments, and warm LED strip."""
        box("Walnut", x, z, w, d, 0.026, 2.18, 0.4)
        horiz = w >= d
        inner_w = w - 2.4 if horiz else w - 2.0
        inner_d = d - 2.0 if horiz else d - 2.4
        box("Shadow", x, z, inner_w, inner_d, 0.10, 1.98)
        box("Ceiling cove light", x, z, inner_w - 0.8, inner_d - 0.8, 2.05, 0.025)
        box("Oak", x, z, inner_w, inner_d, 1.72, 0.04)
        box("Brushed steel", x, z, inner_w - 0.4 if horiz else 0.5, 0.5 if horiz else inner_d - 0.4, 1.62, 0.025)
        garments = ("Ivory linen", "Taupe linen", "Slate textile", "Brown leather", "Charcoal frames")
        if horiz:
            bays = max(2, round(w / 20))
            bay_w = inner_w / bays
            for bi in range(1, bays):
                box("Walnut", x - inner_w / 2 + bi * bay_w, z, 0.8, inner_d, 0.10, 1.98)
            count = max(4, round(inner_w / 2.2))
            for gi in range(count):
                gx = x - inner_w / 2 + (gi + 0.5) * (inner_w / count)
                gh = 0.92 + (gi % 3) * 0.14
                box(garments[gi % len(garments)], gx, z, 1.4, inner_d * 0.72, 1.60 - gh, gh, 0.3)
        else:
            bays = max(2, round(d / 20))
            bay_d = inner_d / bays
            for bi in range(1, bays):
                box("Walnut", x, z - inner_d / 2 + bi * bay_d, inner_w, 0.8, 0.10, 1.98)
            count = max(4, round(inner_d / 2.2))
            for gi in range(count):
                gz = z - inner_d / 2 + (gi + 0.5) * (inner_d / count)
                gh = 0.92 + (gi % 3) * 0.14
                box(garments[gi % len(garments)], x, gz, inner_w * 0.72, 1.4, 1.60 - gh, gh, 0.3)
        if solid:
            solids.append([X(x - w / 2), Z(z - d / 2), X(x + w / 2), Z(z + d / 2)])

    def porcelain_basin(x, z, r_x=5.6, r_z=4.2, base=0.80):
        box("Porcelain", x, z, r_x * 2, r_z * 2, base, 0.125, r=min(r_x, r_z) * 0.75)
        box("Shadow", x, z, r_x * 1.55, r_z * 1.45, base + 0.095, 0.032, r=min(r_x, r_z) * 0.55)
        box("Brushed steel", x, z, 1.1, 1.1, base + 0.098, 0.006, 0.4)
        box("Brushed steel", x, z - r_z * 0.72, 0.8, 0.8, base + 0.10, 0.22, 0.3)
        box("Brushed steel", x, z - r_z * 0.35, 0.7, 2.2, base + 0.30, 0.026, 0.2)

    def vanity(x, z, w, d, wall_side="N", basins=1, cab_mat="Oak", top_mat="Bath marble"):
        box(cab_mat, x, z, w, d, 0.14, 0.62, 0.8)
        box(top_mat, x, z, w + 0.8, d + 0.8, 0.76, 0.045, 0.8)
        horiz = w >= d
        if basins == 2 and horiz:
            for ox in (-w * 0.26, w * 0.26):
                porcelain_basin(x + ox, z, 5.6, min(4.2, d * 0.34), 0.805)
        elif basins == 2 and not horiz:
            for oz in (-d * 0.26, d * 0.26):
                porcelain_basin(x, z + oz, min(4.2, w * 0.34), 5.6, 0.805)
        else:
            porcelain_basin(x, z, min(5.6, w * 0.36), min(4.2, d * 0.36), 0.805)
        if wall_side == "N":
            box("Mirror silver", x, z - d / 2 - 0.2, w * 0.86, 0.6, 1.05, 0.88, 0.4)
            box("Soft light", x, z - d / 2 - 0.5, w * 0.82, 0.3, 1.07, 0.84)
        elif wall_side == "S":
            box("Mirror silver", x, z + d / 2 + 0.2, w * 0.86, 0.6, 1.05, 0.88, 0.4)
            box("Soft light", x, z + d / 2 + 0.5, w * 0.82, 0.3, 1.07, 0.84)
        elif wall_side == "W":
            box("Mirror silver", x - w / 2 - 0.2, z, 0.6, d * 0.86, 1.05, 0.88, 0.4)
            box("Soft light", x - w / 2 - 0.5, z, 0.3, d * 0.82, 1.07, 0.84)
        elif wall_side == "E":
            box("Mirror silver", x + w / 2 + 0.2, z, 0.6, d * 0.86, 1.05, 0.88, 0.4)
            box("Soft light", x + w / 2 + 0.5, z, 0.3, d * 0.82, 1.07, 0.84)
        solids.append([X(x - w / 2), Z(z - d / 2), X(x + w / 2), Z(z + d / 2)])

    def shower_zone(x, z, w=24, d=29, glass_side="E"):
        box("Bath marble", x, z, w, d, 0.026, 0.032, 0.8)
        if glass_side == "E":
            box("Balustrade", x + w / 2, z, 0.8, d, 0.058, 1.98)
            solids.append([X(x + w / 2 - 0.5), Z(z - d / 2), X(x + w / 2 + 0.5), Z(z + d / 2)])
        elif glass_side == "S":
            box("Balustrade", x, z + d / 2, w, 0.8, 0.058, 1.98)
            solids.append([X(x - w / 2), Z(z + d / 2 - 0.5), X(x + w / 2), Z(z + d / 2 + 0.5)])
        elif glass_side == "W":
            box("Balustrade", x - w / 2, z, 0.8, d, 0.058, 1.98)
            solids.append([X(x - w / 2 - 0.5), Z(z - d / 2), X(x - w / 2 + 0.5), Z(z + d / 2)])
        box("Brushed steel", x, z - d * 0.38, 0.8, 0.8, 0.06, 2.02)
        box("Brushed steel", x, z - d * 0.22, 0.8, 9.0, 2.04, 0.035)
        box("Brushed steel", x, z - d * 0.08, 5.2, 5.2, 2.02, 0.045, 2.0)

    def planter_strip(x, z, w, d, count=4):
        box("Travertine", x, z, w, d, 0.026, 0.16, 0.5)
        box("Bark", x, z, w - 1.2, d - 1.2, 0.15, 0.05)
        horiz = w >= d
        for i in range(count):
            t = (i + 0.5) / count - 0.5
            px = x + t * (w - 8) if horiz else x
            pz = z if horiz else z + t * (d - 8)
            key = ("plant_palm", "plant_ficus", "plant_leafy", "plant_fern")[i % 4]
            put("Planter", key, px, pz, 11, 11, 0.62 + (i % 2) * 0.12, angle=i * 55, base=0.18, solid=False, proportional=True)

    def tv_console(room, x, z, w, d, h=1.24, angle=0):
        """Grounded white architectural TV console + flatscreen over a recessed Walnut shadow plinth."""
        pw = w * 0.88 if w >= d else w * 0.72
        pd = d * 0.72 if w >= d else d * 0.88
        box("Walnut", x, z, pw, pd, 0.026, 0.042, 0.4)
        put(room, "tv unit", x, z, w, d, h, angle=angle, base=0.026, proportional=True)

    # =========================================================================
    # 1. FOYER (210..331, 432..582) — smooth dark marble round table + lush floral
    # =========================================================================
    put("Foyer", "round_dark", 268, 504, 38, 38, 0.74, proportional=True)
    put("Foyer", "plant_bird", 268, 504, 18, 18, 0.65, base=0.766, solid=False, proportional=True)

    # =========================================================================
    # 2. ENTRY GALLERY (210..304, 310..432) — 2 cream chairs + side table
    # =========================================================================
    put("Entry", "armchair_cream", 225, 325, 20, 20, 0.78, angle=75, proportional=True)
    put("Entry", "round_marble", 222, 382, 13, 13, 0.48, proportional=True)
    put("Entry", "armchair_cream", 225, 404, 20, 20, 0.78, angle=105, proportional=True)
    put("Entry", "plant_small", 218, 422, 10, 10, 0.52, proportional=True)

    # =========================================================================
    # 3. TERRACE (125..524, 30..110) — 2 lounge chairs + dark round table + 2-seater sofa + palms
    # =========================================================================
    put("Terrace", "armchair_cream", 328, 66, 24, 24, 0.80, angle=90, proportional=True)
    put("Terrace", "round_dark", 362, 68, 17, 17, 0.45, proportional=True)
    put("Terrace", "plant_small", 362, 68, 7, 7, 0.28, base=0.476, solid=False, proportional=True)
    put("Terrace", "armchair_cream", 396, 66, 24, 24, 0.80, angle=-90, proportional=True)
    put("Terrace", "sofa_2", 482, 68, 26, 50, 0.84, angle=90, proportional=True)
    for px, pz, pk, ph in [
        (140, 44, "plant_palm_tall", 1.15),
        (140, 92, "plant_palm", 1.05),
        (292, 46, "plant_ficus", 1.10),
        (438, 64, "plant_palm_tall", 1.25),
        (510, 45, "plant_bamboo", 0.95),
        (510, 94, "plant_fern", 0.65),
    ]:
        put("Terrace", pk, px, pz, 16, 16, ph, angle=px, proportional=True)

    # =========================================================================
    # 4. GRAND LIVING & DINING SALON (Room 2: 245..524, 110..310)
    # =========================================================================
    box("Pale rug", 318, 204, 108, 98, 0.025, 0.013, 2.0)
    put("2", "sofa_3", 302, 146, 78, 27, 0.84, angle=180, proportional=True)
    put("2", "sofa_2", 324, 258, 56, 26, 0.84, angle=0, proportional=True)
    put("2", "cafe table", 318, 204, 34, 40, 0.45, base=0.038, proportional=True)
    nightstand(254, 146, 13, 13)
    put("2", "plant_palm", 254, 286, 16, 16, 1.05, proportional=True)
    put("2", "plant_ficus", 398, 122, 15, 15, 0.95, proportional=True)
    put("2", "plant_leafy", 504, 124, 15, 15, 0.95, proportional=True)

    put("2", "table", 458, 202, 34, 88, 0.77)
    put("2", "centerpiece", 458, 202, 22, 34, 0.36, base=0.796, solid=False, proportional=True)
    for z in (170, 191, 213, 234):
        put("2", "dining_chair", 434, z, 18, 18, 0.88, angle=0, proportional=True)
        put("2", "dining_chair", 482, z, 18, 18, 0.88, angle=180, proportional=True)
    put("2", "dining_chair", 458, 148, 18, 18, 0.88, angle=-90, proportional=True)
    put("2", "dining_chair", 458, 256, 18, 18, 0.88, angle=90, proportional=True)

    wardrobe(515, 152, 12, 46)
    tv_console("2", 514, 214, 13, 50, 1.26, angle=180)

    # =========================================================================
    # 5. FAMILY SITTING 5A (304..391, 310..432) & MAIN KITCHEN 5 (391..552, 310..432)
    # =========================================================================
    tv_console("5A", 334, 320, 48, 13, 1.24, angle=-90)
    box("Oak", 374, 323, 24, 18, 0.026, 0.88, 0.8)
    box("Travertine", 374, 323, 25, 19, 0.906, 0.04, 0.8)
    solids.append([X(361), Z(314), X(387), Z(333)])
    put("5A", "plant_small", 316, 336, 11, 11, 0.65, proportional=True)
    put("5A", "sofa_2", 336, 384, 24, 50, 0.82, angle=-90, proportional=True)
    box("Walnut", 390, 366, 46, 16, 0.026, 0.36, 1.0)
    box("Travertine", 390, 366, 47, 17, 0.386, 0.035, 1.0)
    solids.append([X(367), Z(357), X(413), Z(375)])
    put("5A", "plant_fern", 390, 366, 8, 8, 0.24, base=0.422, solid=False, proportional=True)

    box("Cabinet lacquer", 470, 420, 152, 18, 0.08, 0.82, 0.6)
    box("Walnut", 470, 420, 150, 16, 0.026, 0.06)
    box("Bath marble", 470, 420, 154, 19.5, 0.90, 0.06, 0.6)
    for j in range(1, 10):
        box("Walnut", 395 + j * 15, 411, 0.35, 0.2, 0.10, 0.78)
    solids.append([X(394), Z(410), X(546), Z(430)])
    put("5", "hoptop", 448, 420, 26, 16, 0.065, angle=90, base=0.96, solid=False, proportional=True)
    put("5", "basin", 522, 420, 24, 15, 0.26, angle=90, base=0.96, solid=False, proportional=True)

    box("Cabinet lacquer", 464, 358, 60, 20, 0.026, 0.87, 0.8)
    box("Bath marble", 464, 358, 62, 22, 0.896, 0.055, 0.8)
    solids.append([X(433), Z(347), X(495), Z(369)])
    for sx in (444, 464, 484):
        put("5", "barstool", sx, 340, 14, 14, 0.80, angle=-90, proportional=True)
    put("5", "plant_bird", 534, 366, 14, 14, 0.82, proportional=True)

    # =========================================================================
    # 6. COMMON AREA 6 & BATHROOM 7 & PASSAGE TWIN VANITY
    # =========================================================================
    planter_strip(586, 442, 56, 12, count=4)
    put("7", "toilet", 615, 326, 16, 22, 0.45, angle=-90, proportional=True)
    vanity(656, 344, 18, 12, wall_side="S", basins=1)
    vanity(712, 341, 62, 14, wall_side="S", basins=2, cab_mat="Travertine")

    # =========================================================================
    # 7. WEST MASTER 4A (104..245, 110..255) & BATH TOA (104..245, 255..309)
    # =========================================================================
    box("Pale rug", 164, 182, 86, 78, 0.025, 0.012, 2.0)
    put("4A", "bed", 158, 182, 74, 60, 1.03, angle=0, base=0.037, proportional=True)
    nightstand(124, 142)
    nightstand(124, 222)
    wardrobe(138, 244, 54, 12)
    # Place 4A grounded TV console + flatscreen on solid east wall north of doorway (z=114..180)
    tv_console("4A", 236, 146, 13, 44, 1.24, angle=180)

    vanity(122, 296, 24, 14, wall_side="S", basins=1, cab_mat="Oak")
    put("TOA", "toilet", 150, 292, 16, 22, 0.45, angle=90, proportional=True)
    shower_zone(214, 283, 24, 29, glass_side="W")

    # =========================================================================
    # 8. BATH 7A (95..210, 310..387) & GUEST ROOM 12 (95..210, 387..472)
    # =========================================================================
    vanity(134, 322, 24, 14, wall_side="N", basins=1, cab_mat="Oak")
    put("7A", "toilet", 174, 326, 16, 22, 0.45, angle=-90, proportional=True)
    put("12", "bed", 114, 424, 30, 66, 0.92, angle=-90, base=0.026)
    box("Walnut", 114, 463, 14, 10, 0.026, 0.46, 0.6)
    box("Charcoal frames", 156, 463, 24, 11, 0.026, 0.68, 0.6)
    solids.append([X(106), Z(457), X(170), Z(469)])

    # =========================================================================
    # 9. BATH 1A (524..610, 110..255)
    # =========================================================================
    shower_zone(590, 132, 24, 28, glass_side="S")
    vanity(538, 160, 14, 26, wall_side="W", basins=1, cab_mat="Oak")
    put("1A", "toilet", 572, 224, 16, 22, 0.45, angle=90, proportional=True)
    wardrobe(564, 244, 56, 12)

    # =========================================================================
    # 10. SUITE 11 (610..738, 55..255)
    # =========================================================================
    planter_strip(674, 64, 116, 12, count=5)
    put("11", "armchair_cream", 642, 98, 22, 22, 0.78, angle=40, proportional=True)
    put("11", "round_marble", 670, 102, 13, 13, 0.48, proportional=True)
    put("11", "armchair_cream", 698, 98, 22, 22, 0.78, angle=-40, proportional=True)
    put("11", "plant_ficus", 724, 96, 14, 14, 0.88, proportional=True)
    box("Pale rug", 690, 157, 84, 76, 0.025, 0.012, 2.0)
    put("11", "bed", 694, 157, 72, 60, 1.03, angle=180, base=0.037, proportional=True)
    nightstand(722, 118)
    nightstand(722, 198)
    # Mount 11's grounded TV console + flatscreen cleanly on solid west wall above 1A doorway (z=114..165)
    tv_console("11", 618, 138, 12, 42, 1.24, angle=0)
    wardrobe(694, 244, 68, 12)

    # =========================================================================
    # 11. SUITE 10 (738..855, 20..255) + ENSUITE TWIN VANITY + UTILITY 10A
    # =========================================================================
    box("Polished marble walls", 778, 74, 76, 3, 0.03, 2.64)
    solids.append([X(740), Z(72.5), X(816), Z(75.5)])
    vanity(780, 38, 66, 18, wall_side="N", basins=2, cab_mat="Travertine", top_mat="Travertine")
    put("10 ensuite", "plant_small", 780, 38, 8, 8, 0.25, base=0.805, solid=False, proportional=True)
    put("10 ensuite", "plant_leafy", 834, 44, 14, 14, 0.82, proportional=True)

    put("10", "sofa_2", 778, 94, 56, 24, 0.82, angle=180, proportional=True)
    box("Pale rug", 808, 174, 82, 74, 0.025, 0.012, 2.0)
    put("10", "bed", 814, 174, 70, 58, 1.03, angle=180, base=0.037, proportional=True)
    nightstand(840, 134)
    nightstand(840, 214)
    wardrobe(816, 244, 64, 12)

    put("10A", "kitchen table", 906, 68, 86, 82, 0.91, angle=180, solid=False)
    for a, b, c, e in [(863, 26, 949, 49), (926, 49, 949, 109)]:
        solids.append([X(a), Z(b), X(c), Z(e)])
    put("10A", "fridge", 940, 138, 25, 28, 1.85, angle=180, proportional=True)
    box("Cabinet lacquer", 894, 148, 34, 16, 0.026, 0.875)
    put("10A", "basin", 894, 148, 24, 15, 0.25, angle=90, base=0.90, solid=False, proportional=True)

    # =========================================================================
    # 12. BATH 9A (855..962, 199..255) & SUITE 9 (784..975, 255..381)
    # =========================================================================
    put("9A", "toilet", 912, 214, 16, 22, 0.45, angle=-90, proportional=True)
    vanity(944, 212, 24, 14, wall_side="N", basins=1, cab_mat="Oak")

    planter_strip(968, 318, 11, 112, count=5)
    tv_console("9", 844, 263, 44, 13, 1.24, angle=-90)
    box("Pale rug", 894, 336, 80, 84, 0.025, 0.012, 2.0)
    put("9", "bed", 894, 338, 68, 72, 1.03, angle=90, base=0.037, proportional=True)
    nightstand(844, 368)
    nightstand(944, 368)
    wardrobe(794, 344, 12, 50)

    # =========================================================================
    # 13. GRAND MASTER SUITE 8 (753..978, 381..508) & SPA BATH 8A (674..753, 369..508)
    # =========================================================================
    planter_strip(970, 444, 11, 116, count=5)
    tv_console("8", 896, 389, 52, 13, 1.24, angle=-90)
    box("Pale rug", 862, 460, 86, 88, 0.025, 0.012, 2.0)
    put("8", "bed", 862, 462, 72, 76, 1.03, angle=90, base=0.037, proportional=True)
    nightstand(812, 492)
    nightstand(912, 492)
    wardrobe(763, 468, 12, 60)
    put("8", "armchair_taupe", 938, 408, 22, 22, 0.78, angle=-45, proportional=True)
    put("8", "round_marble", 940, 440, 13, 13, 0.48, proportional=True)
    put("8", "armchair_taupe", 942, 472, 22, 22, 0.78, angle=-135, proportional=True)
    put("8", "plant_palm", 956, 496, 14, 14, 0.90, proportional=True)

    # Spa Bath 8A (keep east doorway z=421..456 open)
    wardrobe(714, 380, 62, 12)
    shower_zone(689, 480, 24, 26, glass_side="E")
    vanity(686, 422, 14, 32, wall_side="W", basins=1, cab_mat="Bath marble")
    put("8A", "toilet", 732, 480, 22, 16, 0.45, angle=180, proportional=True)
