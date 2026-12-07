"""Make the small radiance maps used by the continuous walkthrough from its Cycles cameras."""
from pathlib import Path
import json
from PIL import Image,ImageFilter
def build_probes():
    public=Path(__file__).resolve().parents[1]/'public'
    media=public/'media'
    atlas=Image.new('RGB',(5*384,4*192))
    rooms=json.loads((public/'models/rooms.json').read_text())['rooms']
    for i,key in enumerate(rooms):
        with Image.open(media/'cycles'/(key+'.webp')) as src:
            tile=src.resize((384,192),Image.Resampling.LANCZOS).filter(ImageFilter.GaussianBlur(.7))
            atlas.paste(tile,(i%5*384,i//5*192))
            if key=='living': tile.save(media/'marble-room-light.webp',quality=93)
    atlas.save(media/'marble-wall-reflections.webp',quality=94)
if __name__=='__main__': build_probes()
