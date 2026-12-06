"""Compress oversized GLB PNG payloads while preserving sharp 2K hero PBR detail."""
import io
import json
import struct
from pathlib import Path
from PIL import Image

Image.MAX_IMAGE_PIXELS = None


def optimize(path: Path):
    raw = path.read_bytes()
    length, = struct.unpack_from("<I", raw, 12)
    doc = json.loads(raw[20 : 20 + length])
    binary = memoryview(raw)[28 + length :]
    images = {image["bufferView"]: image for image in doc.get("images", []) if "bufferView" in image}
    packed = bytearray()
    for index, view in enumerate(doc["bufferViews"]):
        start = view.get("byteOffset", 0)
        data = binary[start : start + view["byteLength"]]
        image = images.get(index)
        if image and len(data) > 450000 and image.get("mimeType") == "image/png":
            with Image.open(io.BytesIO(data)) as original:
                alpha = "A" in original.getbands() and original.getchannel("A").getextrema()[0] < 255
                raster = original.convert("RGBA" if alpha else "RGB")
            raster.thumbnail((1024, 1024) if alpha else (2048, 2048), Image.Resampling.LANCZOS)
            dest = io.BytesIO()
            if alpha:
                raster.save(dest, "PNG", optimize=True)
            else:
                raster.save(dest, "JPEG", quality=92, subsampling=0)
            if dest.tell() < len(data):
                data = dest.getvalue()
                image["mimeType"] = "image/png" if alpha else "image/jpeg"
        packed.extend(b"\0" * (-len(packed) % 4))
        view["byteOffset"] = len(packed)
        view["byteLength"] = len(data)
        packed.extend(data)
    doc["buffers"][0]["byteLength"] = len(packed)
    packed.extend(b"\0" * (-len(packed) % 4))
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    out = path.with_suffix(".optimizing")
    with out.open("wb") as f:
        f.write(struct.pack("<4sII", b"glTF", 2, 28 + len(header) + len(packed)))
        f.write(struct.pack("<I4s", len(header), b"JSON"))
        f.write(header)
        f.write(struct.pack("<I4s", len(packed), b"BIN\0"))
        f.write(packed)
    out.replace(path)


if __name__ == "__main__":
    import sys
    for arg in sys.argv[1:]:
        optimize(Path(arg))
