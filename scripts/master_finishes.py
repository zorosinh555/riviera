"""Restore native 4K textures inside saved .blend master files for Cycles rendering."""
import bpy
from finishes import finish, CACHE
from cycles_views import ROOT, LIB


# Full 4K master profiles matching the upgraded GLB material calibration.
MASTER_4K_SPECS = {
    "Polished marble floor": dict(
        surface="marble_warm", tint="f1e3cf", gloss=0.105, strength=0.14, size=4096,
        tint_mix=0.22, ao_weight=0.36, rough_contrast=0.22, rough_bounds=(0.06, 0.24),
        grid=(2, 2), grout_px=3, grout_color=(0.45, 0.40, 0.34), coat=0.56, coat_rough=0.045, ior=1.54,
    ),
    "Polished marble walls": dict(
        surface="marble_warm", tint="ede0cc", gloss=0.125, strength=0.14, size=4096,
        tint_mix=0.22, ao_weight=0.38, rough_contrast=0.24, rough_bounds=(0.07, 0.26),
        grid=(2, 3), grout_px=3, grout_color=(0.44, 0.39, 0.33), coat=0.48, coat_rough=0.055, ior=1.54,
    ),
    "Foyer marble": dict(
        surface="marble_dark", tint="3e423f", gloss=0.095, strength=0.16, size=4096,
        tint_mix=0.12, ao_weight=0.35, rough_contrast=0.25, rough_bounds=(0.05, 0.22),
        grid=(2, 2), grout_px=3, grout_color=(0.18, 0.17, 0.16), coat=0.62, coat_rough=0.04, ior=1.55,
    ),
    "Bath marble": dict(
        surface="marble_cool", tint="e4e6e8", gloss=0.115, strength=0.15, size=4096,
        tint_mix=0.12, ao_weight=0.38, rough_contrast=0.25, rough_bounds=(0.06, 0.26),
        grid=(2, 3), grout_px=3, grout_color=(0.56, 0.56, 0.55), coat=0.50, coat_rough=0.05, ior=1.54,
    ),
    "Travertine": dict(
        surface="travertine_banded", tint="e4d4bd", gloss=0.27, strength=0.24, size=4096,
        tint_mix=0.16, ao_weight=0.45, rough_contrast=0.38, rough_bounds=(0.16, 0.48),
        grid=(2, 3), grout_px=2, grout_color=(0.48, 0.43, 0.36), coat=0.16, coat_rough=0.14, ior=1.51,
    ),
    "Smoked marble": dict(
        surface="marble_dark", tint="4f4b46", gloss=0.11, strength=0.18, size=4096,
        tint_mix=0.24, ao_weight=0.38, rough_contrast=0.28, rough_bounds=(0.06, 0.28),
        coat=0.55, coat_rough=0.05, ior=1.54,
    ),
    "Walnut": dict(
        surface="american_walnut_veneer", tint="7c563c", gloss=0.36, strength=0.28, size=4096,
        tint_mix=0.24, ao_weight=0.42, rough_contrast=0.42, rough_bounds=(0.22, 0.55),
        coat=0.22, coat_rough=0.22,
    ),
    "Oak": dict(
        surface="coated_pine", tint="ba9063", gloss=0.38, strength=0.26, size=4096,
        tint_mix=0.28, ao_weight=0.42, rough_contrast=0.42, rough_bounds=(0.24, 0.58),
        coat=0.18, coat_rough=0.24,
    ),
    "Terrace deck": dict(
        surface="coated_pine", tint="a6784b", gloss=0.46, strength=0.34, size=4096,
        tint_mix=0.26, ao_weight=0.48, rough_contrast=0.45, rough_bounds=(0.30, 0.68),
        grid=(1, 10), grout_px=2, grout_color=(0.22, 0.17, 0.13), coat=0.10, coat_rough=0.30,
    ),
    "Ivory plaster": dict(
        surface="white_plaster_02", tint="ebe2d4", gloss=0.78, strength=0.16, size=2048,
        tint_mix=0.55, ao_weight=0.32, rough_contrast=0.35, rough_bounds=(0.64, 0.92), specular=0.32,
    ),
    "Ivory linen": dict(
        surface="fabric_weave", tint="f3ede3", gloss=0.88, strength=0.40, size=2048,
        tint_mix=0.78, ao_weight=0.38, rough_contrast=0.35, rough_bounds=(0.76, 0.96), specular=0.16, sheen=0.45,
    ),
    "Taupe linen": dict(
        surface="fabric_weave", tint="b8a48e", gloss=0.86, strength=0.46, size=2048,
        tint_mix=0.72, ao_weight=0.50, rough_contrast=0.35, rough_bounds=(0.74, 0.96), specular=0.16, sheen=0.42,
    ),
    "Olive velvet": dict(
        surface="velour_velvet", tint="8b8971", gloss=0.72, strength=0.38, size=2048,
        tint_mix=0.66, ao_weight=0.45, rough_contrast=0.35, rough_bounds=(0.56, 0.88), specular=0.22, sheen=0.65,
    ),
    "Slate textile": dict(
        surface="rough_linen", tint="76777e", gloss=0.85, strength=0.44, size=2048,
        tint_mix=0.72, ao_weight=0.48, rough_contrast=0.35, rough_bounds=(0.72, 0.95), specular=0.16, sheen=0.42,
    ),
    "Pale rug": dict(
        surface="carpet_plush", tint="cbbca7", gloss=0.93, strength=0.65, size=2048,
        tint_mix=0.78, ao_weight=0.55, rough_contrast=0.28, rough_bounds=(0.82, 0.98), specular=0.12, sheen=0.50,
    ),
    "Brushed steel": dict(
        surface="brushed_metal", tint="d5d7da", gloss=0.24, strength=0.32, size=2048,
        tint_mix=0.12, ao_weight=0.35, rough_contrast=0.55, rough_bounds=(0.14, 0.42), metallic=1.0, specular=0.55,
    ),
    "Brown leather": dict(
        surface="brown_leather", tint="583d2e", gloss=0.42, strength=0.34, size=2048,
        tint_mix=0.26, ao_weight=0.45, rough_contrast=0.48, rough_bounds=(0.28, 0.62), coat=0.12, coat_rough=0.28,
    ),
    "PH_Limestone_Pier": dict(
        surface="travertine_banded", tint="cfa47a", gloss=0.58, strength=0.48, size=4096,
        tint_mix=0.45, brightness=0.88, ao_weight=0.48, rough_contrast=0.45, rough_bounds=(0.38, 0.78),
        grid=(2, 2), grout_px=3, grout_color=(0.40, 0.33, 0.26), ior=1.51,
    ),
    "PH_Cream_Spine": dict(
        surface="white_stucco_02", tint="d8d2c8", gloss=0.54, strength=0.38, size=4096,
        tint_mix=0.55, brightness=0.90, ao_weight=0.44, rough_contrast=0.42, rough_bounds=(0.38, 0.78),
        grid=(2, 2), grout_px=2, grout_color=(0.44, 0.42, 0.39),
    ),
    "PH_Charcoal_Cladding": dict(
        surface="concrete_tile_facade", tint="2d2825", gloss=0.38, strength=0.45, size=4096,
        tint_mix=0.68, brightness=0.82, ao_weight=0.48, rough_contrast=0.44, rough_bounds=(0.24, 0.58), metallic=0.25,
    ),
    "PH_Timber_Soffit": dict(
        surface="american_walnut_veneer", tint="c4722f", gloss=0.34, strength=0.40, size=4096,
        tint_mix=0.52, ao_weight=0.42, rough_contrast=0.42, rough_bounds=(0.24, 0.56),
        grid=(1, 10), grout_px=2, grout_color=(0.20, 0.11, 0.06), brightness=1.18, coat=0.18, coat_rough=0.20,
    ),
    "PH_Timber_Dark": dict(
        surface="black_walnut_veneer_01", tint="462d1c", gloss=0.42, strength=0.38, size=4096,
        tint_mix=0.54, brightness=0.92, ao_weight=0.42, rough_contrast=0.42, rough_bounds=(0.28, 0.62), coat=0.18, coat_rough=0.22,
    ),
    "PH_Podium_Granite": dict(
        surface="paving_stones", tint="b5afa5", gloss=0.58, strength=0.42, size=4096,
        tint_mix=0.35, ao_weight=0.52, rough_contrast=0.45, rough_bounds=(0.40, 0.85),
    ),
    "PH_Driveway_Asphalt": dict(
        surface="clean_asphalt", tint="444649", gloss=0.76, strength=0.42, size=4096,
        tint_mix=0.50, ao_weight=0.45, rough_contrast=0.45, rough_bounds=(0.56, 0.92),
    ),
    "PH_Lawn_Grass": dict(
        surface="ground_moss", tint="4f7036", gloss=0.88, strength=0.50, size=4096,
        tint_mix=0.25, ao_weight=0.55, rough_contrast=0.40, rough_bounds=(0.72, 0.98),
    ),
}


def high_resolution_finishes():
    """Upgrade packed materials in the active .blend master to native 4K resolution."""
    for mat in bpy.data.materials:
        spec = MASTER_4K_SPECS.get(mat.name)
        if not spec:
            continue
        finish(mat, **spec)


def mark_assets():
    for mat in bpy.data.materials:
        if not mat.use_nodes or not any(n.type == "TEX_IMAGE" and n.image and n.image.packed_file for n in mat.node_tree.nodes):
            continue
        if mat.asset_data:
            continue
        mat.asset_mark()
        mat.asset_data.description = "Packed 4K architectural finish used in the Riviera Crown build."
        mat.asset_data.tags.new("Riviera")
    for ob in bpy.context.scene.objects:
        if ob.type != "MESH" or ob.asset_data:
            continue
        if ob.name.startswith((
            "ceramic_vase_", "mid_century_lounge_chair", "Chandelier_", "modern_coffee_table_02",
            "dining_chair_02", "Sofa_", "sofa_", "ClassicConsole_", "ClassicNightstand_",
            "coffee_table_round_", "modern_wooden_cabinet", "Ottoman_", "throw_pillows_",
            "hanging_picture_frame_", "calathea_orbifolia_", "potted_plant_", "brass_",
        )):
            if ob.name.rsplit(".", 1)[0] != ob.name and any(
                o.asset_data and o.data == ob.data for o in bpy.context.scene.objects if o.type == "MESH"
            ):
                continue
            ob.asset_mark()
            ob.asset_data.tags.new("Poly Haven")
