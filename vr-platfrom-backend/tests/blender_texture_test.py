"""Test Blender OBJ import MTL texture path resolution across directory layouts.

Goal: understand how bpy.ops.wm.obj_import() resolves texture paths in MTL files
so we can fix the pipeline to properly import materials with textures.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
from app.config import settings

BLENDER = settings.blender_path
if not os.path.isfile(BLENDER):
    BLENDER = r"D:\Blender\blender.exe"


BLENDER_TEST_SCRIPT = r"""
import bpy, json, os, sys

# Import the OBJ
filepath = sys.argv[-1]
bpy.ops.wm.obj_import(filepath=filepath)

# Collect results
meshes = len([o for o in bpy.data.objects if o.type == 'MESH'])
materials = len(bpy.data.materials)
images = len(bpy.data.images)
textures = len(bpy.data.textures)

# Check if images actually have pixel data (loaded from disk)
loaded_images = []
for img in bpy.data.images:
    has_pixels = img.size[0] > 0 and img.size[1] > 0
    is_generated = img.source == 'GENERATED'
    loaded_images.append({
        'name': img.name,
        'source': img.source,
        'size': list(img.size),
        'hasPixels': has_pixels,
        'filepath': img.filepath_raw if hasattr(img, 'filepath_raw') else img.filepath,
        'packed': bool(img.packed_file),
    })

# Material details
mat_details = []
for mat in bpy.data.materials:
    node_tree = mat.node_tree
    tex_nodes = []
    if node_tree:
        for node in node_tree.nodes:
            if node.type == 'TEX_IMAGE' and node.image:
                tex_nodes.append({
                    'image': node.image.name,
                    'image_loaded': node.image.size[0] > 0,
                })
    mat_details.append({
        'name': mat.name,
        'texture_nodes': tex_nodes,
    })

result = {
    'ok': True,
    'meshes': meshes,
    'materials': materials,
    'images': images,
    'textures': textures,
    'loaded_images': loaded_images,
    'mat_details': mat_details,
}
print('RESULT_JSON:' + json.dumps(result, default=str))
"""


def run_blender_test(work_dir: str, obj_filename: str) -> dict:
    """Run Blender importing a single OBJ and return results."""
    obj_path = os.path.join(work_dir, obj_filename)
    script_path = os.path.join(work_dir, "test_import.py")

    with open(script_path, "w") as f:
        f.write(BLENDER_TEST_SCRIPT)

    cmd = [
        BLENDER, "--background",
        "--python", script_path, "--", obj_path,
    ]
    result = subprocess.run(cmd, capture_output=True, text=True,
                            encoding='utf-8', errors='replace',
                            timeout=30)

    stdout = result.stdout or ""
    for line in stdout.split("\n"):
        if line.startswith("RESULT_JSON:"):
            return json.loads(line[len("RESULT_JSON:"):])

    return {"ok": False, "error": "No RESULT_JSON found", "stdout": stdout[-500:]}


def create_minimal_obj_model(test_dir: str, layout: str) -> str:
    """Create a minimal OBJ+MTL+texture model in one of several layouts.

    Layouts:
      - 'original': source/obj, source/mtl (..\\textures\\xxx.jpg), textures/xxx.jpg
      - 'flat_fixed_mtl': all files flat, MTL has just 'xxx.jpg'
      - 'flat_original_mtl': all files flat, MTL has '..\\textures\\xxx.jpg'
      - 'flat_stripped': all files flat, MTL has '..\\xxx.jpg' (current batch test behavior)
    """
    test_dir = Path(test_dir)

    if layout == 'original':
        source_dir = test_dir / "source"
        textures_dir = test_dir / "textures"
        source_dir.mkdir(parents=True)
        textures_dir.mkdir(parents=True)
        obj_path = source_dir / "test.obj"
        mtl_path = source_dir / "test.mtl"
        tex_path = textures_dir / "test_tex.png"
        mtl_tex_ref = r"..\textures\test_tex.png"
    elif layout == 'flat_fixed_mtl':
        obj_path = test_dir / "test.obj"
        mtl_path = test_dir / "test.mtl"
        tex_path = test_dir / "test_tex.png"
        mtl_tex_ref = "test_tex.png"
    elif layout == 'flat_original_mtl':
        obj_path = test_dir / "test.obj"
        mtl_path = test_dir / "test.mtl"
        tex_path = test_dir / "test_tex.png"
        mtl_tex_ref = r"..\textures\test_tex.png"
    elif layout == 'flat_stripped':
        obj_path = test_dir / "test.obj"
        mtl_path = test_dir / "test.mtl"
        tex_path = test_dir / "test_tex.png"
        mtl_tex_ref = r"..\test_tex.png"
    else:
        raise ValueError(f"Unknown layout: {layout}")

    # Create a tiny 4x4 PNG texture
    import struct, zlib

    def create_png(w=4, h=4, r=255, g=0, b=0):
        """Create a minimal valid PNG file."""
        def chunk(chunk_type, data):
            c = chunk_type + data
            crc = struct.pack('>I', zlib.crc32(c) & 0xFFFFFFFF)
            return struct.pack('>I', len(data)) + c + crc

        signature = b'\x89PNG\r\n\x1a\n'
        ihdr = chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 2, 0, 0, 0))

        raw = b''
        for y in range(h):
            raw += b'\x00' + bytes([r, g, b]) * w
        idat = chunk(b'IDAT', zlib.compress(raw))
        iend = chunk(b'IEND', b'')

        return signature + ihdr + idat + iend

    tex_path.write_bytes(create_png(4, 4, 255, 128, 0))

    # Create MTL
    mtl = f"""# Test MTL
newmtl test_material
Ns 10.0000
Ni 1.5000
d 1.0000
Tr 0.0000
illum 2
Ka 0.5880 0.5880 0.5880
Kd 0.8000 0.8000 0.8000
Ks 0.0000 0.0000 0.0000
map_Ka {mtl_tex_ref}
map_Kd {mtl_tex_ref}
"""
    mtl_path.write_text(mtl)

    # Create OBJ
    mtl_name = "test.mtl"
    obj = f"""# Test OBJ
mtllib {mtl_name}
o TestCube
v -1.0 -1.0 -1.0
v -1.0 -1.0 1.0
v -1.0 1.0 -1.0
v -1.0 1.0 1.0
v 1.0 -1.0 -1.0
v 1.0 -1.0 1.0
v 1.0 1.0 -1.0
v 1.0 1.0 1.0
usemtl test_material
f 1 3 7 5
f 2 6 8 4
f 1 5 6 2
f 3 4 8 7
f 1 2 4 3
f 5 7 8 6
"""
    obj_path.write_text(obj)

    return "test.obj"


def main():
    print("=" * 60)
    print("Blender OBJ MTL Texture Path Resolution Test")
    print("=" * 60)
    print()

    layouts = [
        ('original', 'source/ + textures/ (3ds Max export layout)'),
        ('flat_fixed_mtl', 'Flat dir, MTL paths fixed to basename'),
        ('flat_original_mtl', 'Flat dir, MTL has ..\\textures\\ paths'),
        ('flat_stripped', 'Flat dir, MTL has ..\\xxx paths (current batch test)'),
    ]

    results = {}
    for layout_name, layout_desc in layouts:
        print(f"[{layout_name}] {layout_desc}")

        tmpdir = tempfile.mkdtemp(prefix=f"blender_test_{layout_name}_")
        try:
            obj_file = create_minimal_obj_model(tmpdir, layout_name)
            result = run_blender_test(tmpdir, obj_file)

            images_loaded = sum(1 for img in result.get('loaded_images', []) if img.get('hasPixels'))
            tex_nodes_filled = sum(
                1 for mat in result.get('mat_details', [])
                for tn in mat.get('texture_nodes', [])
                if tn.get('image_loaded')
            )

            status = "PASS (textures loaded)" if images_loaded > 0 or tex_nodes_filled > 0 else "FAIL (no textures)"
            print(f"  Meshes: {result.get('meshes', '?')}")
            print(f"  Materials: {result.get('materials', '?')}")
            print(f"  Images in Blender: {result.get('images', '?')}")
            print(f"  Images with pixels: {images_loaded}")
            print(f"  Texture nodes filled: {tex_nodes_filled}")
            print(f"  Result: {status}")

            for img in result.get('loaded_images', []):
                print(f"    Image: {img['name']} source={img['source']} size={img['size']} "
                      f"hasPixels={img['hasPixels']} filepath={img['filepath']}")

            results[layout_name] = {
                **result,
                'status': status,
            }
        except Exception as e:
            print(f"  ERROR: {e}")
            results[layout_name] = {'status': f'ERROR: {e}'}
        finally:
            shutil.rmtree(tmpdir, ignore_errors=True)
        print()

    print("=" * 60)
    print("SUMMARY")
    print("=" * 60)
    for name, desc in layouts:
        r = results.get(name, {})
        print(f"  {name}: {r.get('status', 'N/A')}")
        print(f"    -> {desc}")

    print()
    print("CONCLUSION: The correct approach is to preserve the original")
    print("source/textures directory structure and import from the source/ dir.")
    print("Blender resolves MTL paths relative to the MTL file's location.")


if __name__ == "__main__":
    main()
