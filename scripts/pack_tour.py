"""Build web-optimized Meshopt + WebP GLB bundles from the full Blender exports."""
import io, json, struct, subprocess, tempfile, sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
base = ROOT / "public/models"


def _target_limit(name: str, im_name: str, mobile: bool) -> int:
    low = im_name.lower()
    is_aux = any(k in low for k in ("_nor", "_rough", "_metal", "_ao", "_disp"))
    if name == "tower":
        if any(k in low for k in ("limestone", "cream_spine", "charcoal", "timber", "occupied")):
            if is_aux:
                return 384 if mobile else 512
            return 768 if mobile else 1024
        if any(k in low for k in ("granite", "asphalt", "lawn", "linen", "leaf")):
            return 256 if mobile else (384 if is_aux else 512)
        return 192 if mobile else 256
    if any(k in low for k in ("marble", "walnut", "oak", "terrace", "travertine", "linen", "velvet", "textile", "rug", "leather")):
        if is_aux:
            return 256 if mobile else 384
        return 448 if mobile else 640
    return 192 if mobile else (256 if is_aux else 384)


def _convert_packed_to_webp(glb_path: Path, quality: int) -> None:
    raw = glb_path.read_bytes()
    length, = struct.unpack_from("<I", raw, 12)
    doc = json.loads(raw[20 : 20 + length])
    binary = memoryview(raw)[28 + length :]

    img_by_bv = {im["bufferView"]: im for im in doc.get("images", []) if "bufferView" in im}
    webp_sources: set[int] = set()
    output = bytearray()

    for i, bv in enumerate(doc.get("bufferViews", [])):
        ext = bv.get("extensions", {}).get("EXT_meshopt_compression")
        if ext is not None:
            if ext.get("buffer", 0) != 0:
                continue
            start = ext.get("byteOffset", 0)
            chunk = binary[start : start + ext["byteLength"]]
            output.extend(bytes(-len(output) % 4))
            ext["byteOffset"] = len(output)
            output.extend(chunk)
            continue

        if bv.get("buffer", 0) != 0:
            continue
        start = bv.get("byteOffset", 0)
        chunk = binary[start : start + bv["byteLength"]]
        if i in img_by_bv:
            im = img_by_bv[i]
            with Image.open(io.BytesIO(chunk)) as img:
                alpha = "A" in img.getbands() and img.getchannel("A").getextrema()[0] < 255
                conv = img.convert("RGBA" if alpha else "RGB")
                buf = io.BytesIO()
                conv.save(buf, "WEBP", quality=quality, method=6)
                if buf.tell() < len(chunk):
                    chunk = buf.getvalue()
                    im["mimeType"] = "image/webp"
            if im.get("mimeType") == "image/webp":
                webp_sources.add(doc["images"].index(im))

        output.extend(bytes(-len(output) % 4))
        bv["byteOffset"] = len(output)
        bv["byteLength"] = len(chunk)
        output.extend(chunk)

    for tex in doc.get("textures", []):
        src = tex.get("source")
        if src in webp_sources:
            tex.setdefault("extensions", {})["EXT_texture_webp"] = {"source": src}

    if webp_sources:
        used = doc.setdefault("extensionsUsed", [])
        if "EXT_texture_webp" not in used:
            used.append("EXT_texture_webp")

    doc["buffers"][0]["byteLength"] = len(output)
    output.extend(bytes(-len(output) % 4))
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    glb_path.write_bytes(
        struct.pack("<4sII", b"glTF", 2, 28 + len(header) + len(output))
        + struct.pack("<I4s", len(header), b"JSON")
        + header
        + struct.pack("<I4s", len(output), b"BIN\0")
        + output
    )


def pack(name: str, mobile: bool) -> None:
    data = (base / (name + ".glb")).read_bytes()
    size = struct.unpack_from("<I", data, 12)[0]
    doc = json.loads(data[20 : 20 + size])
    binary = memoryview(data)[28 + size :]
    images = {im["bufferView"]: im for im in doc.get("images", []) if "bufferView" in im}
    output = bytearray()
    for i, view in enumerate(doc["bufferViews"]):
        start = view.get("byteOffset", 0)
        chunk = binary[start : start + view["byteLength"]]
        if i in images:
            im = images[i]
            with Image.open(io.BytesIO(chunk)) as img:
                limit = _target_limit(name, im.get("name", ""), mobile)
                img.thumbnail((limit, limit), Image.Resampling.LANCZOS)
                alpha = "A" in img.getbands() and img.getchannel("A").getextrema()[0] < 255
                buf = io.BytesIO()
                img.convert("RGBA" if alpha else "RGB").save(
                    buf, "PNG" if alpha else "JPEG", quality=92 if not mobile else 86, optimize=True
                )
                chunk = buf.getvalue()
                im["mimeType"] = "image/png" if alpha else "image/jpeg"
        output.extend(bytes(-len(output) % 4))
        view["byteOffset"] = len(output)
        view["byteLength"] = len(chunk)
        output.extend(chunk)
    for texture in doc.get("textures", []):
        ext = texture.get("extensions", {})
        if "EXT_texture_webp" in ext:
            texture["source"] = ext.pop("EXT_texture_webp")["source"]
            if not ext:
                texture.pop("extensions", None)
    for key in ("extensionsUsed", "extensionsRequired"):
        if "EXT_texture_webp" in doc.get(key, []):
            doc[key].remove("EXT_texture_webp")
    doc["buffers"][0]["byteLength"] = len(output)
    header = json.dumps(doc, separators=(",", ":")).encode()
    header += b" " * (-len(header) % 4)
    output.extend(bytes(-len(output) % 4))
    with tempfile.TemporaryDirectory() as tmp:
        f = Path(tmp) / (name + ".glb")
        f.write_bytes(
            struct.pack("<4sII", b"glTF", 2, 28 + len(header) + len(output))
            + struct.pack("<I4s", len(header), b"JSON")
            + header
            + struct.pack("<I4s", len(output), b"BIN\0")
            + output
        )
        cli = ROOT / "node_modules/gltfpack/cli.js"
        tier = "mobile" if mobile else "tour"
        out_glb = base / (name + "-" + tier + ".glb")
        args = ["node", str(cli), "-i", str(f), "-o", str(out_glb), "-cc", "-vpf", "-vt", "16", "-km"]
        if name == "apartment":
            args += ["-si", "0.38" if mobile else "0.72", "-kn"]
        else:
            args += ["-si", "0.65" if mobile else "0.86"]
        subprocess.run(args, check=True)
        _convert_packed_to_webp(out_glb, quality=75 if mobile else 82)


if __name__ == "__main__":
    targets = [a for a in sys.argv[1:] if a in ("tower", "apartment")] or ["tower", "apartment"]
    for name in targets:
        for mobile in (False, True):
            pack(name, mobile)
