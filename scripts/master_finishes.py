from pathlib import Path
import bpy, tempfile
from PIL import Image, ImageStat
from cycles_views import ROOT, LIB

# Keep the original scan detail in the editable Blender master. The GLBs use
# compact copies so travelling between rooms doesn't transfer full source maps.
def high_resolution_finishes():
    sources={
      'Walnut':('american_walnut_veneer','725039'), 'Oak':('black_walnut_veneer_01','ae8461'),
      'Polished marble walls':('marble_01','e2cfb3'),'Polished marble floor':('marble_01','e5d3bb'),'Travertine':('marble_01','d9cbb8'),'Ivory linen':('wool_boucle','dfd6c7'),
      'Taupe linen':('rough_linen','b19a84'),'Slate textile':('rough_linen','8c8077'),
      'Olive velvet':('velour_velvet','a79a86'),'Ivory plaster':('white_plaster_02','e8ddcd'),
      'Pale rug':('wool_boucle','c1af99'),'PH_Limestone_Pier':('beige_wall_001','d9bf9f'),
      'PH_Cream_Spine':('white_stucco_02','e6dfd6'),'PH_Charcoal_Cladding':('concrete_tile_facade','2b2827'),
      'PH_Timber_Soffit':('american_walnut_veneer','cc884b'),'PH_Timber_Dark':('black_walnut_veneer_01','472f20'),
      'PH_Podium_Granite':('granite_tile_02','a6a29a'),'PH_Driveway_Asphalt':('clean_asphalt','424447')}
    cache=Path(tempfile.gettempdir())/'riviera-native-maps';cache.mkdir(exist_ok=True)
    for mat in bpy.data.materials:
        if mat.name not in sources: continue
        surface,color=sources[mat.name]
        folder=LIB/'02_PBR_Textures_PolyHaven_4K'/surface
        for node in mat.node_tree.nodes:
            if node.type!='TEX_IMAGE' or not node.image: continue
            name=node.image.name.lower()
            kind='diff' if '_diff' in name else 'rough' if '_rough' in name else 'nor_gl' if '_nor' in name else None
            if not kind:continue
            path=next(folder.glob(f'*_{kind}_4k.jpg'),None)
            if not path and surface=='marble_01':
                path=next((LIB.parent/'marble_01_4k').rglob(f'*_{kind}_4k.png'),None)
            if not path:continue
            if kind=='diff':
                with Image.open(path) as src: lum=src.convert('L')
                mean=max(1,ImageStat.Stat(lum).mean[0])
                contrast=.21 if surface in ('wool_boucle','rough_linen','velour_velvet') else .68
                channels=[lum.point([min(255,round(c*(i/mean)**contrast)) for i in range(256)]) for c in bytes.fromhex(color)]
                if mat.name.startswith('Polished marble'):
                    import numpy as np
                    dark,light=np.percentile(np.asarray(lum),[3,92])
                    channels=[lum.point([round(c-d*min(1,max(0,(light-i)/max(1,light-dark)))**1.65) for i in range(256)]) for c,d in zip(bytes.fromhex(color),(42,47,49))]
                path=cache/(mat.name+' 4K.jpg')
                Image.merge('RGB',channels).save(path,quality=93)
            if kind=='rough' and mat.name.startswith('Polished marble'):
                gloss=.095 if mat.name.endswith('floor') else .115
                with Image.open(path) as src: polished=src.convert('L').point(lambda i: round(255*gloss+(i-128)*.045))
                path=cache/(mat.name+' rough 4K.jpg');polished.save(path,quality=94)
            old=node.image
            im=bpy.data.images.load(str(path),check_existing=True)
            im.colorspace_settings.name='sRGB' if kind=='diff' else 'Non-Color'
            if not im.packed_file:im.pack()
            node.image=im
            if not old.users:bpy.data.images.remove(old)

def mark_assets():
    for mat in bpy.data.materials:
        if not mat.use_nodes or not any(n.type=='TEX_IMAGE' and n.image and n.image.packed_file for n in mat.node_tree.nodes):
            continue
        if mat.asset_data:continue
        mat.asset_mark()
        mat.asset_data.description='Packed architectural finish used in the Riviera residence.'
        mat.asset_data.tags.new('Riviera')
    for ob in bpy.context.scene.objects:
        if ob.type!='MESH' or ob.asset_data:continue
        if ob.name.startswith(('ceramic_vase_','mid_century_lounge_chair','Chandelier_01','modern_coffee_table_02','dining_chair_02')):
            if ob.name.rsplit('.',1)[0]!=ob.name and any(o.asset_data and o.data==ob.data for o in bpy.context.scene.objects if o.type=='MESH'):continue
            ob.asset_mark()
            ob.asset_data.tags.new('Poly Haven')
