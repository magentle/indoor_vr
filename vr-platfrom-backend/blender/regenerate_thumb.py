"""Standalone Blender script: import a GLB and re-render its thumbnail.

Usage: blender --background --python regenerate_thumb.py -- <input_glb> <output_png>
"""
import json
import os
import sys

try:
    import bpy
    from mathutils import Vector
except ImportError:
    print(json.dumps({"ok": False, "error": "Not running inside Blender"}))
    sys.exit(1)


def get_args():
    try:
        idx = sys.argv.index('--')
    except ValueError:
        return None, None
    args = sys.argv[idx + 1:]
    if len(args) < 2:
        return None, None
    return args[0], args[1]


def render_thumbnail(output_path: str, size: int = 256):
    """Render a quick thumbnail via Workbench STUDIO lighting."""

    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    # Remove default camera / lights from factory-startup scene
    bpy.ops.object.select_all(action='DESELECT')
    for obj in list(bpy.data.objects):
        if obj.type in ('CAMERA', 'LIGHT'):
            obj.select_set(True)
    if bpy.context.selected_objects:
        bpy.ops.object.delete()

    # Find bounding box of all mesh objects
    mesh_objs = [o for o in bpy.data.objects if o.type == 'MESH']
    if not mesh_objs:
        print("No mesh objects found", file=sys.stderr)
        return

    inf = float('inf')
    min_c = Vector((inf, inf, inf))
    max_c = Vector((-inf, -inf, -inf))
    for obj in mesh_objs:
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            min_c.x = min(min_c.x, wc.x)
            min_c.y = min(min_c.y, wc.y)
            min_c.z = min(min_c.z, wc.z)
            max_c.x = max(max_c.x, wc.x)
            max_c.y = max(max_c.y, wc.y)
            max_c.z = max(max_c.z, wc.z)

    center = (min_c + max_c) / 2
    diag = (max_c - min_c).length
    if diag < 0.001:
        diag = 2.0
    dist = diag * 2.0

    # Camera — isometric view from above
    bpy.ops.object.camera_add(
        location=(center.x + dist * 0.6, center.y - dist * 0.6, center.z + dist * 0.5),
    )
    cam_obj = bpy.context.object
    cam_obj.rotation_euler = (1.0, 0.0, 0.8)
    bpy.context.scene.camera = cam_obj

    # Render settings
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.render.resolution_x = size
    scene.render.resolution_y = size
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = False
    scene.render.filepath = os.path.abspath(output_path)
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGB'

    display = scene.display
    display.shading.light = 'STUDIO'
    display.shading.color_type = 'MATERIAL'
    display.shading.show_cavity = False

    bpy.ops.render.render(write_still=True)

    # Clean up
    bpy.data.objects.remove(cam_obj, do_unlink=True)
    for cam in list(bpy.data.cameras):
        if cam.users == 0:
            bpy.data.cameras.remove(cam)


def main():
    input_glb, output_png = get_args()
    if input_glb is None:
        print(json.dumps({"ok": False, "error": "Usage: -- <input.glb> <output.png>"}))
        sys.exit(1)

    input_glb = os.path.abspath(input_glb)
    output_png = os.path.abspath(output_png)

    if not os.path.isfile(input_glb):
        print(json.dumps({"ok": False, "error": f"GLB not found: {input_glb}"}))
        sys.exit(1)

    try:
        bpy.ops.import_scene.gltf(filepath=input_glb)
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"Import failed: {e}"}))
        sys.exit(2)

    try:
        render_thumbnail(output_png)
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"Render failed: {e}"}))
        sys.exit(3)

    print(json.dumps({"ok": True, "output": output_png}))


if __name__ == "__main__":
    main()
