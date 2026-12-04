"""Export saved Blender edits. Run from any directory with blender -b -P path/to/export_models.py."""
import os
from pathlib import Path
import bpy
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from optimize_glb import optimize

root = Path(__file__).resolve().parents[1]
for name in ("tower", "apartment"):
    source = root / "models" / (name + ".blend")
    destination = root / "public/models" / (name + ".glb")
    temporary = destination.with_suffix(".pending.glb")
    bpy.ops.wm.open_mainfile(filepath=str(source))
    # The browser has its own instanced park and the room renderer manages its lights.
    park = bpy.data.collections.get("Landscape for elevation render")
    if park and park.name in bpy.context.scene.collection.children:
        bpy.context.scene.collection.children.unlink(park)
    try:
        status = bpy.ops.export_scene.gltf(
            filepath=str(temporary), export_format="GLB", export_animations=False, export_cameras=False, export_lights=False
        )
        if "FINISHED" not in status:
            raise RuntimeError(f"Could not export {source}")
        optimize(temporary)
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
