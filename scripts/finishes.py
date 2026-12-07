"""Architectural 4K PBR finishes and instanced 3D furniture from D:\\blender texture imp."""
import json
import math
import shutil
import tempfile
from pathlib import Path

import bpy
import numpy as np
from mathutils import Matrix, Vector
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

TEX_ROOT = Path(r"D:\blender texture imp")
LIBRARY = TEX_ROOT / "all"
CACHE = Path(tempfile.gettempdir()) / "riviera_finishes_v2"
CACHE.mkdir(parents=True, exist_ok=True)

# Map logical surface aliases to real 4K/2K PBR texture packs on disk.
SURFACE_MAP = {
    "marble_warm": ("prefix", TEX_ROOT / "extracted_4k" / "Marble021_4K-JPG", "Marble021_4K-JPG"),
    "marble_cool": ("prefix", TEX_ROOT / "extracted_4k" / "Marble012_4K-JPG", "Marble012_4K-JPG"),
    "marble_dark": ("prefix", TEX_ROOT / "extracted_4k" / "Marble016_4K-JPG", "Marble016_4K-JPG"),
    "travertine_banded": ("prefix", TEX_ROOT / "extracted_4k" / "Travertine009_4K-JPG", "Travertine009_4K-JPG"),
    "tiles_checker": ("prefix", TEX_ROOT / "extracted_4k" / "Tiles074_4K-JPG", "Tiles074_4K-JPG"),
    "fabric_weave": ("prefix", TEX_ROOT / "extracted_4k" / "Fabric061_4K-JPG", "Fabric061_4K-JPG"),
    "carpet_plush": ("prefix", TEX_ROOT, "Carpet012_4K-JPG"),
    "brushed_metal": ("prefix", TEX_ROOT / "extracted_4k" / "Metal049A_4K-PNG", "Metal049A_4K-PNG"),
    "paving_stones": ("prefix", TEX_ROOT / "extracted_4k" / "PavingStones138_4K-PNG", "PavingStones138_4K-PNG"),
    "ground_moss": ("prefix", TEX_ROOT / "extracted_4k" / "Ground037_4K-PNG", "Ground037_4K-PNG"),
    "coated_pine": ("dir", TEX_ROOT / "coated_pine_4k" / "textures", "coated_pine"),
    "marble_01": ("dir", TEX_ROOT / "marble_01_4k" / "textures", "marble_01"),
}


def resolve_maps(surface: str) -> dict[str, Path]:
    """Locate diff/ao/rough/nor_gl/metal maps across ambientCG and Poly Haven folders."""
    maps: dict[str, Path] = {}
    if surface in SURFACE_MAP:
        kind, folder, prefix = SURFACE_MAP[surface]
        if kind == "prefix":
            aliases = {
                "diff": ("Color",),
                "ao": ("AmbientOcclusion",),
                "rough": ("Roughness",),
                "nor_gl": ("NormalGL",),
                "metal": ("Metalness",),
            }
            for key, suffixes in aliases.items():
                for suf in suffixes:
                    for ext in (".png", ".jpg", ".jpeg"):
                        cand = folder / f"{prefix}_{suf}{ext}"
                        if cand.exists():
                            maps[key] = cand
                            break
                    if key in maps:
                        break
            if maps:
                return maps
        else:
            folder_candidates = [folder]
    else:
        folder_candidates = [
            LIBRARY / "02_PBR_Textures_PolyHaven_4K" / surface,
            LIBRARY / "02_PBR_Textures_PolyHaven" / surface,
        ]

    for folder in folder_candidates:
        if not folder.is_dir():
            continue
        aliases = {
            "diff": ("_diff_", "_diffuse_", "_albedo_"),
            "ao": ("_ao_",),
            "rough": ("_rough_",),
            "nor_gl": ("_nor_gl_",),
            "metal": ("_metal_",),
        }
        for key, tokens in aliases.items():
            for ext in ("*.png", "*.jpg", "*.jpeg"):
                for path in sorted(folder.glob(ext)):
                    low = path.name.lower()
                    if any(tok in low for tok in tokens):
                        maps[key] = path
                        break
                if key in maps:
                    break
        if maps:
            return maps

    raise FileNotFoundError(f"No PBR maps found for surface '{surface}'")


def _load_resized(path: Path, size: int, mode: str = "RGB") -> Image.Image:
    with Image.open(path) as src:
        im = src.convert(mode)
        if im.size != (size, size):
            im = im.resize((size, size), Image.Resampling.LANCZOS)
        return im


def _apply_slab_grid(
    diff: np.ndarray,
    rough: np.ndarray,
    nor: np.ndarray,
    grid: tuple[int, int],
    grout_px: int = 2,
    grout_color: tuple[float, float, float] = (0.34, 0.31, 0.28),
    grout_rough: float = 0.78,
    variation: float = 0.028,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Carve architectural slab/plank joints and subtle tile-to-tile tonal variance."""
    nx, ny = grid
    h, w, _ = diff.shape
    yy, xx = np.mgrid[0:h, 0:w]
    cell_w = w / nx
    cell_h = h / ny
    tx = np.floor(xx / cell_w).astype(np.int32)
    ty = np.floor(yy / cell_h).astype(np.int32)

    # Subtle per-slab tonal variation & UV mirror-free shift feel
    tile_hash = ((tx * 73856093) ^ (ty * 19349663)) & 0xFFFF
    tone = 1.0 + (((tile_hash % 101) / 100.0) - 0.5) * 2.0 * variation
    diff = np.clip(diff * tone[:, :, None], 0.0, 1.0)

    # Distance in pixels to nearest horizontal/vertical joint
    lx = xx - tx * cell_w
    ly = yy - ty * cell_h
    dx = np.minimum(lx, cell_w - lx)
    dy = np.minimum(ly, cell_h - ly)
    d = np.minimum(dx, dy)

    seam = np.clip(1.0 - d / max(1.0, float(grout_px)), 0.0, 1.0) ** 1.6
    bevel = np.clip(1.0 - d / max(2.0, float(grout_px * 2.2)), 0.0, 1.0)

    # Darken grout joint in diffuse & raise roughness inside seam
    gc = np.array(grout_color, dtype=np.float32)[None, None, :]
    diff = diff * (1.0 - seam[:, :, None] * 0.65) + gc * (seam[:, :, None] * 0.65)
    rough = rough * (1.0 - seam * 0.72) + grout_rough * (seam * 0.72)

    # Beveled normal perturbation at tile edges
    slope = bevel * (1.0 - seam)
    nx_off = np.where(dx <= dy, np.where(lx < cell_w * 0.5, -0.35, 0.35), 0.0) * slope
    ny_off = np.where(dy < dx, np.where(ly < cell_h * 0.5, 0.35, -0.35), 0.0) * slope
    nor[:, :, 0] = np.clip(nor[:, :, 0] + nx_off, 0.0, 1.0)
    nor[:, :, 1] = np.clip(nor[:, :, 1] + ny_off, 0.0, 1.0)
    return diff, rough, nor


def process_material_maps(
    mat_name: str,
    surface: str,
    tint: str | None = None,
    gloss: float = 0.5,
    strength: float = 0.4,
    size: int = 1024,
    tint_mix: float = 0.25,
    ao_weight: float = 0.42,
    rough_contrast: float = 0.45,
    rough_bounds: tuple[float, float] = (0.04, 0.98),
    grid: tuple[int, int] | None = None,
    grout_px: int = 2,
    grout_color: tuple[float, float, float] = (0.34, 0.31, 0.28),
    brightness: float = 1.0,
    tag: str = "glb",
) -> dict[str, Path]:
    """Build calibrated diff/rough/nor_gl/metal textures on disk and return their paths."""
    src_maps = resolve_maps(surface)
    safe_name = "".join(c if c.isalnum() or c in "._-" else "_" for c in mat_name)
    out: dict[str, Path] = {}

    diff_im = _load_resized(src_maps["diff"], size, "RGB") if "diff" in src_maps else None
    ao_arr = np.asarray(_load_resized(src_maps["ao"], size, "L"), dtype=np.float32) / 255.0 if "ao" in src_maps else None
    rough_arr = (
        np.asarray(_load_resized(src_maps["rough"], size, "L"), dtype=np.float32) / 255.0
        if "rough" in src_maps
        else np.full((size, size), gloss, dtype=np.float32)
    )
    nor_arr = (
        np.asarray(_load_resized(src_maps["nor_gl"], size, "RGB"), dtype=np.float32) / 255.0
        if "nor_gl" in src_maps
        else np.full((size, size, 3), [0.5, 0.5, 1.0], dtype=np.float32)
    )

    if diff_im is not None:
        diff_arr = np.asarray(diff_im, dtype=np.float32) / 255.0
        if abs(brightness - 1.0) > 1e-3:
            diff_arr = np.clip(diff_arr * brightness, 0.0, 1.0)
        if tint and tint_mix > 0.0:
            pigment = np.array([int(tint[i : i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32)
            lum = np.mean(diff_arr, axis=2, keepdims=True)
            lum_norm = np.clip(lum / max(float(np.mean(lum)), 1e-4), 0.35, 1.55)
            gamma = 0.35 if surface in ("rough_linen", "wool_boucle", "velour_velvet", "fabric_weave", "carpet_plush") else 0.72
            tinted = np.clip((lum_norm ** gamma) * pigment[None, None, :], 0.0, 1.0)
            diff_arr = diff_arr * (1.0 - tint_mix) + tinted * tint_mix
        if ao_arr is not None and ao_weight > 0.0:
            diff_arr = np.clip(diff_arr * (1.0 - ao_weight + ao_weight * ao_arr[:, :, None]), 0.0, 1.0)
    else:
        pigment = np.array([int(tint[i : i + 2], 16) / 255.0 for i in (0, 2, 4)], dtype=np.float32) if tint else np.array([0.75, 0.75, 0.75], dtype=np.float32)
        diff_arr = np.broadcast_to(pigment[None, None, :], (size, size, 3)).copy()

    # Remap roughness around physical target while keeping genuine micro-detail
    r_mean = float(np.mean(rough_arr))
    rough_arr = np.clip(gloss + (rough_arr - r_mean) * rough_contrast, rough_bounds[0], rough_bounds[1])

    if grid is not None:
        diff_arr, rough_arr, nor_arr = _apply_slab_grid(
            diff_arr, rough_arr, nor_arr, grid=grid, grout_px=grout_px, grout_color=grout_color
        )

    ext = "png" if size >= 3072 else "jpg"
    save_kw = {"optimize": True} if ext == "png" else {"quality": 93, "subsampling": 0}

    p_diff = CACHE / f"{safe_name}_{tag}_diff.{ext}"
    Image.fromarray(np.clip(diff_arr * 255.0, 0, 255).astype(np.uint8), "RGB").save(p_diff, **save_kw)
    out["diff"] = p_diff

    p_rough = CACHE / f"{safe_name}_{tag}_rough.{ext}"
    Image.fromarray(np.clip(rough_arr * 255.0, 0, 255).astype(np.uint8), "L").save(p_rough, **save_kw)
    out["rough"] = p_rough

    if "nor_gl" in src_maps or grid is not None:
        p_nor = CACHE / f"{safe_name}_{tag}_nor.{ext}"
        Image.fromarray(np.clip(nor_arr * 255.0, 0, 255).astype(np.uint8), "RGB").save(p_nor, **save_kw)
        out["nor_gl"] = p_nor

    if "metal" in src_maps:
        metal_arr = np.asarray(_load_resized(src_maps["metal"], size, "L"), dtype=np.uint8)
        p_met = CACHE / f"{safe_name}_{tag}_metal.{ext}"
        Image.fromarray(metal_arr, "L").save(p_met, **save_kw)
        out["metal"] = p_met

    return out


def finish(
    material,
    surface: str,
    tint: str | None = None,
    gloss: float = 0.5,
    strength: float = 0.4,
    size: int = 1536,
    *,
    tint_mix: float = 0.25,
    ao_weight: float = 0.42,
    rough_contrast: float = 0.45,
    rough_bounds: tuple[float, float] = (0.04, 0.98),
    grid: tuple[int, int] | None = None,
    grout_px: int = 2,
    grout_color: tuple[float, float, float] = (0.34, 0.31, 0.28),
    brightness: float = 1.0,
    coat: float = 0.0,
    coat_rough: float = 0.08,
    metallic: float = 0.0,
    specular: float = 0.5,
    sheen: float = 0.0,
    ior: float = 1.5,
):
    """Apply calibrated 4K-derived PBR textures and physical BSDF response to a Blender material."""
    if not material.use_nodes:
        material.use_nodes = True
    nt = material.node_tree
    nodes = nt.nodes
    link = nt.links.new
    shader = nodes.get("Principled BSDF") or next(n for n in nodes if n.type == "BSDF_PRINCIPLED")

    # Remove old image/normal nodes if re-applying
    for n in list(nodes):
        if n.type in ("TEX_IMAGE", "NORMAL_MAP"):
            nodes.remove(n)

    maps = process_material_maps(
        material.name,
        surface,
        tint=tint,
        gloss=gloss,
        strength=strength,
        size=size,
        tint_mix=tint_mix,
        ao_weight=ao_weight,
        rough_contrast=rough_contrast,
        rough_bounds=rough_bounds,
        grid=grid,
        grout_px=grout_px,
        grout_color=grout_color,
        brightness=brightness,
        tag=f"s{size}",
    )

    if "Metallic" in shader.inputs:
        shader.inputs["Metallic"].default_value = metallic
    if "Specular IOR Level" in shader.inputs:
        shader.inputs["Specular IOR Level"].default_value = specular
    if "IOR" in shader.inputs:
        shader.inputs["IOR"].default_value = ior
    if "Coat Weight" in shader.inputs:
        shader.inputs["Coat Weight"].default_value = coat
        shader.inputs["Coat Roughness"].default_value = coat_rough
    if "Sheen Weight" in shader.inputs:
        shader.inputs["Sheen Weight"].default_value = sheen

    socket_map = [("diff", "Base Color"), ("rough", "Roughness"), ("nor_gl", "Normal"), ("metal", "Metallic")]
    for kind, socket in socket_map:
        path = maps.get(kind)
        if not path or socket not in shader.inputs:
            continue
        tex = nodes.new("ShaderNodeTexImage")
        tex.image = bpy.data.images.load(str(path), check_existing=False)
        tex.image.colorspace_settings.name = "sRGB" if kind == "diff" else "Non-Color"
        tex.image.pack()
        out_sock = tex.outputs["Color"]
        if kind == "nor_gl":
            normal = nodes.new("ShaderNodeNormalMap")
            normal.inputs["Strength"].default_value = strength
            link(out_sock, normal.inputs["Color"])
            out_sock = normal.outputs["Normal"]
        link(out_sock, shader.inputs[socket])


def _prepare_gltf_for_import(source: Path, dest: Path, tex_size: int = 1024) -> Path:
    """Copy/downscale valid textures referenced by a Poly Haven .gltf and strip missing optional refs."""
    folder = source.parent
    data = json.loads(source.read_text())
    for buf in data.get("buffers", []):
        buf["uri"] = (folder / buf["uri"]).as_posix()

    valid_img_indices: dict[int, int] = {}
    new_images = []
    for i, item in enumerate(data.get("images", [])):
        uri = item.get("uri", "")
        path = folder / uri
        if not uri or not path.exists():
            continue
        with Image.open(path) as original:
            has_alpha = original.mode in ("RGBA", "LA") or ("transparency" in original.info)
            im = original.convert("RGBA" if has_alpha else "RGB")
            im.thumbnail((tex_size, tex_size), Image.Resampling.LANCZOS)
            out_name = f"{i}.png" if has_alpha else f"{i}.jpg"
            if has_alpha:
                im.save(dest / out_name, "PNG", optimize=True)
            else:
                im.save(dest / out_name, "JPEG", quality=90, subsampling=0)
        item["uri"] = out_name
        valid_img_indices[i] = len(new_images)
        new_images.append(item)
    data["images"] = new_images

    # Remap or drop texture entries pointing to missing images
    new_textures = []
    valid_tex_indices: dict[int, int] = {}
    for ti, tex in enumerate(data.get("textures", [])):
        src_idx = tex.get("source")
        if src_idx in valid_img_indices:
            tex["source"] = valid_img_indices[src_idx]
            valid_tex_indices[ti] = len(new_textures)
            new_textures.append(tex)
    data["textures"] = new_textures

    def clean_mat_dict(obj):
        if isinstance(obj, dict):
            for k in list(obj.keys()):
                v = obj[k]
                if isinstance(v, dict) and "index" in v and k.endswith("Texture"):
                    if v["index"] in valid_tex_indices:
                        v["index"] = valid_tex_indices[v["index"]]
                    else:
                        del obj[k]
                else:
                    clean_mat_dict(v)
        elif isinstance(obj, list):
            for el in obj:
                clean_mat_dict(el)

    clean_mat_dict(data.get("materials", []))
    model = dest / source.name
    model.write_text(json.dumps(data))
    return model


def _decimate_if_heavy(meshes: list, max_tris: int):
    total_tris = sum(len(ob.data.polygons) for ob in meshes)
    if max_tris <= 0 or total_tris <= max_tris:
        return
    ratio = max(0.08, min(0.95, max_tris / max(1, total_tris)))
    deps = bpy.context.evaluated_depsgraph_get()
    for ob in meshes:
        if len(ob.data.polygons) < 400:
            continue
        mod = ob.modifiers.new("DecimateAsset", "DECIMATE")
        mod.ratio = ratio
        new_me = bpy.data.meshes.new_from_object(ob.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
        ob.modifiers.clear()
        old_me = ob.data
        ob.data = new_me
        if old_me.users == 0:
            bpy.data.meshes.remove(old_me)


def _pack_mesh_textures(meshes: list, tex_size: int = 1024, prefix: str = "asset"):
    seen = set()
    for ob in meshes:
        for mat in ob.data.materials:
            if not mat or not mat.use_nodes:
                continue
            for n in list(mat.node_tree.nodes):
                if n.type != "TEX_IMAGE" or not n.image:
                    continue
                im = n.image
                if im.name in seen:
                    continue
                seen.add(im.name)
                try:
                    src = Path(bpy.path.abspath(im.filepath)) if im.filepath else None
                    if src and src.exists():
                        with Image.open(src) as orig:
                            if max(orig.size) > tex_size:
                                has_alpha = orig.mode in ("RGBA", "LA")
                                copy = orig.convert("RGBA" if has_alpha else "RGB")
                                copy.thumbnail((tex_size, tex_size), Image.Resampling.LANCZOS)
                                out_p = CACHE / f"{prefix}_{src.stem}_{tex_size}.{'png' if has_alpha else 'jpg'}"
                                if has_alpha:
                                    copy.save(out_p, "PNG", optimize=True)
                                else:
                                    copy.save(out_p, "JPEG", quality=90, subsampling=0)
                                new_im = bpy.data.images.load(str(out_p), check_existing=True)
                                new_im.colorspace_settings.name = im.colorspace_settings.name
                                new_im.pack()
                                n.image = new_im
                                continue
                    if im.source == "FILE" and im.has_data and not im.packed_file:
                        im.pack()
                except Exception:
                    pass


def _instance_meshes(meshes: list, placements: list, mat_override=None):
    corners = [ob.matrix_world @ Vector(v) for ob in meshes for v in ob.bound_box]
    if not corners:
        return
    lo = Vector([min(v[i] for v in corners) for i in range(3)])
    hi = Vector([max(v[i] for v in corners) for i in range(3)])
    center = Vector(((lo.x + hi.x) / 2, (lo.y + hi.y) / 2, lo.z))
    span = max(hi.x - lo.x, hi.y - lo.y, 1e-4)

    for ob in meshes:
        for p in ob.data.polygons:
            p.use_smooth = True
        if mat_override is not None:
            ob.data.materials.clear()
            ob.data.materials.append(mat_override)

    for x, z, y, width, angle in placements:
        factor = width / span
        transform = (
            Matrix.Translation(((x - 540) / 32, -(z - 305) / 32, y))
            @ Matrix.Rotation(angle, 4, "Z")
            @ Matrix.Scale(factor, 4)
            @ Matrix.Translation(-center)
        )
        for ob in meshes:
            clone = ob.copy()  # Shares ob.data across instances so GLB size stays compact
            clone.parent = None
            bpy.context.collection.objects.link(clone)
            clone.matrix_world = transform @ ob.matrix_world


def place_asset(name: str, placements: list, max_tris: int = 10000, tex_size: int = 1024, mat_override=None):
    """Import a Poly Haven glTF asset from 01_3D_Models_PolyHaven_4K and instance across placements."""
    folder = LIBRARY / "01_3D_Models_PolyHaven_4K" / name
    source = next(folder.glob("*.gltf"))
    dest = CACHE / f"{name}_{tex_size}"
    dest.mkdir(exist_ok=True)
    model = _prepare_gltf_for_import(source, dest, tex_size=tex_size)

    before = set(bpy.context.scene.objects)
    bpy.ops.import_scene.gltf(filepath=str(model))
    imported = set(bpy.context.scene.objects) - before
    meshes = [ob for ob in imported if ob.type == "MESH"]
    _decimate_if_heavy(meshes, max_tris)
    _instance_meshes(meshes, placements, mat_override=mat_override)

    for ob in imported:
        bpy.data.objects.remove(ob, do_unlink=True)
    for im in bpy.data.images:
        if im.source == "FILE" and im.has_data and not im.packed_file:
            im.pack()


def place_blend_asset(
    rel_path: str,
    placements: list,
    max_tris: int = 10000,
    tex_size: int = 1024,
    obj_filter=None,
    mat_override=None,
):
    """Append meshes from a local .blend library asset and instance cleanly."""
    blend_path = LIBRARY / "01_3D_Models_PolyHaven" / rel_path
    if not blend_path.exists():
        blend_path = Path(rel_path)
    if not blend_path.exists():
        raise FileNotFoundError(f"Blend asset not found: {blend_path}")

    with bpy.data.libraries.load(str(blend_path), link=False) as (src, dst):
        if obj_filter is None:
            dst.objects = list(src.objects)
        elif callable(obj_filter):
            dst.objects = [n for n in src.objects if obj_filter(n)]
        else:
            dst.objects = [n for n in src.objects if obj_filter in n]

    temp_objs = []
    meshes = []
    for ob in dst.objects:
        if ob is None:
            continue
        bpy.context.collection.objects.link(ob)
        temp_objs.append(ob)
        if ob.type == "MESH":
            meshes.append(ob)

    # Fix external texture relative paths before packing/resizing
    tex_dir = blend_path.parent / "textures"
    for ob in meshes:
        for mat in ob.data.materials:
            if not mat or not mat.use_nodes:
                continue
            for n in mat.node_tree.nodes:
                if n.type == "TEX_IMAGE" and n.image:
                    im = n.image
                    if not im.packed_file and im.filepath:
                        cand = tex_dir / Path(bpy.path.abspath(im.filepath)).name
                        if cand.exists():
                            im.filepath = str(cand)

    _decimate_if_heavy(meshes, max_tris)
    _pack_mesh_textures(meshes, tex_size=tex_size, prefix=blend_path.stem)
    _instance_meshes(meshes, placements, mat_override=mat_override)

    for ob in temp_objs:
        bpy.data.objects.remove(ob, do_unlink=True)
