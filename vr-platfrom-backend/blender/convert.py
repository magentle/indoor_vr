"""
Blender background conversion pipeline with native Draco compression.

Based on the pattern from Transmogrifier (SawyerRensel/Transmogrifier, GPL-3.0).

Usage: blender.exe --background --python convert.py -- <input> <output> [options_json]

Stages:
  1. Import (40+ formats via Blender native importers)
  2. Collision mesh generation (voxel remesh → decimate, skipped if face count > limit)
  3. Gentle geometry optimization (merge verts, triangulate, remove loose)
  4. Texture processing (conservative resize)
  5. Export main GLB (with optional native Draco compression)

Exit codes: 0=OK, 1=args error, 2=import error, 3=export error, 4=optimization error
"""
import json
import os
import sys
import traceback

try:
    import bpy
    from mathutils import Vector, Matrix
except ImportError:
    print(json.dumps({"ok": False, "error": "Not running inside Blender"}))
    sys.exit(1)

# _collision_map: {visual_name: collision_name} populated by generate_collision_meshes()
_collision_map = {}


def get_args():
    try:
        idx = sys.argv.index('--')
    except ValueError:
        return None, None, {}
    args = sys.argv[idx + 1:]
    if len(args) < 2:
        return None, None, {}
    options = {}
    if len(args) >= 3:
        try:
            options = json.loads(args[2])
        except (json.JSONDecodeError, TypeError):
            options = {}
    return args[0], args[1], options


def clear_scene():
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)


def clean_data_blocks():
    """Remove all userless data blocks (Transmogrifier pattern).

    Blender's import operators create data blocks that persist after
    objects are deleted. Cleaning these prevents memory accumulation.
    """
    for data_attr in ('meshes', 'materials', 'images', 'textures', 'collections'):
        collection = getattr(bpy.data, data_attr, None)
        if collection is None:
            continue
        for item in list(collection):
            if item.users == 0:
                try:
                    collection.remove(item)
                except Exception:
                    pass


def purge_orphans():
    """Recursive orphan data purge (Transmogrifier pattern).

    bpy.ops.outliner.orphans_purge handles data blocks that
    simple users==0 checks miss (nested references, etc.).
    """
    try:
        bpy.ops.outliner.orphans_purge(
            do_local_ids=True,
            do_linked_ids=True,
            do_recursive=True,
        )
    except Exception:
        pass


def clear_animation_data():
    """Clear all animation data from imported objects.

    Some DCC tools (3ds Max, etc.) export objects with keyframes
    that cause transform/scaling issues in GLB export. Removing
    animation data resolves this. (Transmogrifier pattern)
    """
    for obj in bpy.data.objects:
        try:
            obj.animation_data_clear()
        except Exception:
            pass


def import_file(filepath):
    """Import any supported format via Blender's native importers.

    Pattern from Transmogrifier Converter.py — unified multi-format import.
    """
    ext = os.path.splitext(filepath)[1].lower()

    importers = {
        '.obj':  lambda: bpy.ops.wm.obj_import(filepath=filepath),
        '.ply':  lambda: bpy.ops.wm.ply_import(filepath=filepath),
        '.stl':  lambda: bpy.ops.wm.stl_import(filepath=filepath),
        '.fbx':  lambda: bpy.ops.import_scene.fbx(filepath=filepath),
        '.dae':  lambda: bpy.ops.wm.collada_import(filepath=filepath),
        '.x3d':  lambda: bpy.ops.import_scene.x3d(filepath=filepath),
        '.abc':  lambda: bpy.ops.wm.alembic_import(filepath=filepath),
        '.gltf': lambda: bpy.ops.import_scene.gltf(filepath=filepath),
        '.glb':  lambda: bpy.ops.import_scene.gltf(filepath=filepath),
    }

    # USD family
    if ext in ('.usd', '.usda', '.usdc', '.usdz'):
        bpy.ops.wm.usd_import(filepath=filepath)
        return

    if ext in importers:
        importers[ext]()
        return

    raise ValueError(f"Unsupported format: {ext}")


# ---------------------------------------------------------------------------
# Per-component collision mesh generation
# ---------------------------------------------------------------------------

# Maps original visual object name → collision object name
_collision_map = {}


def generate_collision_meshes(options):
    """Generate a lightweight collision mesh for EACH mesh component.

    Uses bmesh copy + aggressive Decimate instead of Voxel Remesh.
    Voxel Remesh creates an expensive volumetric grid (8³+ voxels per component)
    which causes 4-8GB memory spikes for models with 100+ components.

    The bmesh approach copies only vertex positions and face indices (no
    materials, UVs, or vertex colors), then applies a single Decimate pass.
    This produces acceptable collision geometry at a fraction of the memory cost.
    """
    global _collision_map
    _collision_map = {}

    opts = options.get('collision', {})
    if not opts.get('enabled', False):
        return

    mesh_objects = [obj for obj in bpy.data.objects if obj.type == 'MESH']
    if not mesh_objects:
        return

    decimate_ratio = opts.get('decimateRatio', 0.15)
    max_faces = opts.get('maxFaces', 5000)
    max_total_faces = opts.get('maxTotalFaces', 200000)

    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    import bmesh as _bmesh

    # Phase 1: Create lightweight mesh copies via bmesh (no mode switching).
    # bmesh.ops.remove_doubles() avoids an EDIT/OBJECT roundtrip per component.
    collision_pairs = []  # [(original_name, collision_obj)]

    for obj in mesh_objects:
        face_count = len(obj.data.polygons)

        if face_count > max_total_faces:
            print(
                f"  SKIP collision for '{obj.name}': {face_count} faces > limit {max_total_faces}",
                file=sys.stderr,
            )
            continue

        if face_count < 10:
            continue

        original_name = obj.name
        original_parent = obj.parent

        # Lightweight mesh copy — only vertices + faces, no materials/UVs/colors
        bm = _bmesh.new()
        bm.from_mesh(obj.data)
        for attr in ('uv', 'color', 'float_color', 'int_color'):
            layers = getattr(bm.loops.layers, attr, None)
            if layers:
                for layer in list(layers):
                    layers.remove(layer)

        # Merge co-located vertices directly in bmesh (no EDIT mode switch)
        _bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=0.001)

        new_mesh = bpy.data.meshes.new(name=original_name + "_collision_mesh")
        bm.to_mesh(new_mesh)
        bm.free()

        collision_name = original_name + "_collision"
        duplicate = bpy.data.objects.new(collision_name, new_mesh)
        if original_parent:
            duplicate.parent = original_parent
        bpy.context.collection.objects.link(duplicate)
        duplicate.data.materials.clear()

        collision_pairs.append((original_name, duplicate, face_count))

    # Phase 2: Apply decimate modifiers to all collision objects.
    # This loop uses OBJECT mode only — no EDIT/OBJECT roundtrips.
    for original_name, duplicate, face_count in collision_pairs:
        target_ratio = min(decimate_ratio, max_faces / max(face_count, 1))
        if target_ratio < 1.0:
            bpy.context.view_layer.objects.active = duplicate
            dec = duplicate.modifiers.new(name='Collision_Dec', type='DECIMATE')
            dec.ratio = max(0.01, target_ratio)
            try:
                bpy.ops.object.modifier_apply(modifier='Collision_Dec')
            except RuntimeError:
                duplicate.modifiers.remove(dec)

        _collision_map[original_name] = duplicate.name

    total = len(_collision_map)
    if total > 0:
        print(f"  Generated {total} collision meshes (bmesh copy + decimate)", file=sys.stderr)


def export_collision_glb(output_path):
    """Export only collision meshes to a separate GLB file.

    Preserves the parent hierarchy so Unity's GLTF importer creates
    matching GameObject trees.
    """
    if not _collision_map or not output_path:
        return

    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    bpy.ops.object.select_all(action='DESELECT')
    for obj in bpy.data.objects:
        if obj.name in _collision_map.values():
            obj.select_set(True)

    if not bpy.context.selected_objects:
        return

    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)
    bpy.ops.export_scene.gltf(
        filepath=output_path,
        export_format='GLB',
        export_apply=True,
        use_selection=True,
    )
    print(f"  Exported collision GLB: {output_path}", file=sys.stderr)


def cleanup_collision_meshes():
    """Remove collision objects and their mesh data from the scene."""
    if not _collision_map:
        return

    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    # Collect mesh data names before deleting objects
    mesh_names = set()
    for obj in bpy.data.objects:
        if obj.name in _collision_map.values() and obj.data:
            mesh_names.add(obj.data.name)

    bpy.ops.object.select_all(action='DESELECT')
    for obj in bpy.data.objects:
        if obj.name in _collision_map.values():
            obj.select_set(True)

    if bpy.context.selected_objects:
        bpy.ops.object.delete()

    # Remove orphan mesh data blocks
    for name in mesh_names:
        mesh = bpy.data.meshes.get(name)
        if mesh and mesh.users == 0:
            bpy.data.meshes.remove(mesh)

    _collision_map.clear()
    bpy.ops.object.select_all(action='DESELECT')


# ---------------------------------------------------------------------------
# Model normalization — apply transforms, center pivot, unify scale
# ---------------------------------------------------------------------------

def normalize_model():
    """Apply transforms, set pivot at ground center, unify to meters.

    Fixes two Unity-side issues:
      1. Inconsistent scale — source files use different units (mm/cm/m).
         Auto-detect unit system from bounding-box size and convert to meters.
      2. Anchor point at ground level (bottom face center), not volume center.
         XY = horizontal center of bounding box
         Z  = bounding box minimum (floor, Blender Z-up)

    Unit detection heuristic (architectural models):
      • longest > 100  → millimeters  (house ≈ 6000 units → 6m)
      • longest > 10   → centimeters (house ≈ 600 units → 6m)
      • longest <= 10  → already meters, keep as-is

    Works by directly transforming mesh vertex data via mesh.transform()
    (C-level, fast) then resetting object transforms to identity.
    """
    mesh_objects = [obj for obj in bpy.data.objects if obj.type == 'MESH']
    if not mesh_objects:
        return

    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    # --- Step 1: Compute combined world-space bounding box ---
    inf = float('inf')
    min_c = Vector((inf, inf, inf))
    max_c = Vector((-inf, -inf, -inf))
    for obj in mesh_objects:
        for corner in obj.bound_box:
            wc = obj.matrix_world @ Vector(corner)
            min_c.x = min(min_c.x, wc.x)
            min_c.y = min(min_c.y, wc.y)
            min_c.z = min(min_c.z, wc.z)
            max_c.x = max(max_c.x, wc.x)
            max_c.y = max(max_c.y, wc.y)
            max_c.z = max(max_c.z, wc.z)

    size = max_c - min_c
    longest = max(size.x, size.y, size.z)
    if longest < 0.0001:
        longest = 1.0

    # --- Step 2: Auto-detect unit system, compute meter-scale factor ---
    if longest > 100:
        unit = "mm"
        to_meters = 0.001
    elif longest > 10:
        unit = "cm"
        to_meters = 0.01
    else:
        unit = "m"
        to_meters = 1.0

    # --- Step 3: Anchor point = ground center ---
    #     Blender uses Z-up; the floor is at the minimum Z of the bounding box.
    #     XY: bounding-box horizontal center
    #     Z:  bounding-box minimum (floor level)
    anchor = Vector((
        (min_c.x + max_c.x) / 2,
        (min_c.y + max_c.y) / 2,
        min_c.z,
    ))

    # --- Step 4: Transform vertices → anchor at origin + convert to meters ---
    #     v_local_new = Scale(to_meters) × Translate(-anchor) × matrix_world × v_local_old
    T = Matrix.Translation(-anchor)
    S = Matrix.Diagonal((to_meters, to_meters, to_meters, 1.0))

    for obj in mesh_objects:
        M = S @ T @ obj.matrix_world
        obj.data.transform(M)
        obj.matrix_local = Matrix.Identity(4)

    size_m = size * to_meters
    print(
        f"  Normalized [{unit}→m]: anchor=({anchor.x:.3f},{anchor.y:.3f},{anchor.z:.3f}) "
        f"size_in=({size.x:.1f},{size.y:.1f},{size.z:.1f}) "
        f"size_m=({size_m.x:.2f},{size_m.y:.2f},{size_m.z:.2f})",
        file=sys.stderr,
    )


# ---------------------------------------------------------------------------
# Quality-preserving geometry optimization
# ---------------------------------------------------------------------------

def optimize_geometry(options):
    """Gentle mesh cleanup — merge verts, triangulate, delete loose.

    NO decimation by default (decimateRatio=1.0). Based on Transmogrifier
    Functions.py optimization patterns.
    """
    opts = options.get('optimization', {})
    if not opts.get('enabled', True):
        return

    merge_distance = opts.get('mergeDistance', 0.0001)
    decimate_ratio = opts.get('decimateRatio', 1.0)
    remove_loose = opts.get('removeLoose', True)
    triangulate = opts.get('triangulate', True)

    mesh_objects = [obj for obj in bpy.data.objects
                    if obj.type == 'MESH' and obj.name not in _collision_map.values()]
    if not mesh_objects:
        return

    if bpy.context.mode != 'OBJECT':
        bpy.ops.object.mode_set(mode='OBJECT')

    bpy.ops.object.select_all(action='DESELECT')

    for obj in mesh_objects:
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj

        if merge_distance > 0:
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.mesh.remove_doubles(threshold=merge_distance)
            bpy.ops.object.mode_set(mode='OBJECT')

        if decimate_ratio < 1.0:
            modifier = obj.modifiers.new(name='Decimate_Pipeline', type='DECIMATE')
            modifier.ratio = decimate_ratio
            modifier.use_collapse_triangulate = True

            # Weighted Normal preserves shading after decimation (Transmogrifier pattern)
            weighted = obj.modifiers.new(name='WeightedNormal_Pipeline', type='WEIGHTED_NORMAL')
            obj.data.use_auto_smooth = True
            obj.data.auto_smooth_angle = 3.14159

            try:
                bpy.ops.object.modifier_apply(modifier='WeightedNormal_Pipeline')
                bpy.ops.object.modifier_apply(modifier='Decimate_Pipeline')
            except RuntimeError:
                obj.modifiers.remove(modifier)
                try:
                    obj.modifiers.remove(weighted)
                except Exception:
                    pass

        if triangulate:
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.mesh.quads_convert_to_tris(quad_method='BEAUTY', ngon_method='BEAUTY')
            bpy.ops.object.mode_set(mode='OBJECT')

        if remove_loose:
            bpy.ops.object.mode_set(mode='EDIT')
            bpy.ops.mesh.select_all(action='SELECT')
            bpy.ops.mesh.delete_loose(use_verts=True, use_edges=True, use_faces=False)
            bpy.ops.object.mode_set(mode='OBJECT')

        obj.select_set(False)


# ---------------------------------------------------------------------------
# Texture processing
# ---------------------------------------------------------------------------

def process_textures(options):
    """Resize large textures, keep original format."""
    opts = options.get('texture', {})
    if not opts.get('enabled', True):
        return
    max_size = opts.get('maxSize', 0)
    if max_size <= 0:
        return

    for img in bpy.data.images:
        w, h = img.size[0], img.size[1]
        if w <= max_size and h <= max_size:
            continue
        scale = max_size / max(w, h)
        img.scale(max(1, int(w * scale)), max(1, int(h * scale)))


# ---------------------------------------------------------------------------
# Export (with native Draco — Blender 3.6+)
# ---------------------------------------------------------------------------

def export_collision_obj(filepath):
    """Export all visual meshes as an uncompressed OBJ for V-HACD processing.

    Draco-compressed GLB is unreadable by trimesh (vertices decode as zeros),
    so we export a separate uncompressed OBJ for the V-HACD pipeline.
    No materials, no UVs — just triangulated geometry.
    """
    os.makedirs(os.path.dirname(filepath) or '.', exist_ok=True)
    bpy.ops.wm.obj_export(
        filepath=filepath,
        export_triangulated_mesh=True,
        export_materials=False,
        export_uv=False,
        export_normals=False,
    )


def export_glb(filepath, options):
    """Export scene as GLB with optional native Draco compression.

    Uses Blender's built-in Draco support (available since Blender 3.6).
    This eliminates the need for the Node.js @gltf-transform post-processing step.
    """
    tex_opts = options.get('texture', {})
    fmt = tex_opts.get('format', 'NONE').upper()

    export_kwargs = {
        'filepath': filepath,
        'export_format': 'GLB',
        'export_apply': True,
        'export_image_format': fmt,
    }

    # Native Draco compression (replaces @gltf-transform draco post-process)
    draco_opts = options.get('draco', {})
    if draco_opts.get('enabled', False):
        export_kwargs.update({
            'export_draco_mesh_compression_enable': True,
            'export_draco_mesh_compression_level': 5,
            'export_draco_position_quantization': draco_opts.get('positionQuantization', 14),
            'export_draco_normal_quantization': 10,
            'export_draco_texcoord_quantization': 12,
            'export_draco_color_quantization': 8,
            'export_draco_generic_quantization': 8,
        })

    bpy.ops.export_scene.gltf(**export_kwargs)


# ---------------------------------------------------------------------------
# Thumbnail rendering (Workbench — CPU-based, no GPU needed)
# ---------------------------------------------------------------------------

def render_thumbnail(output_path: str, size: int = 256):
    """Render a quick thumbnail of imported meshes via Workbench engine.

    Uses STUDIO lighting mode — Workbench's built-in 3-point lighting that
    follows the scene camera. No external lights are needed (the Workbench
    engine ignores scene lights entirely per the Blender manual).
    """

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
    cam_obj.rotation_euler = (1.0, 0.0, 0.8)  # ~60° down, 45° rotated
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

    # STUDIO mode: built-in 3-point lighting follows the camera.
    # Per Blender manual the Workbench engine does not use scene lights.
    # This is the same setup as Blender's official workbench_render_tests.py.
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
    for light in list(bpy.data.lights):
        if light.users == 0:
            bpy.data.lights.remove(light)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    input_path, output_path, options = get_args()
    if input_path is None:
        print(json.dumps({"ok": False, "error": "Usage: convert.py -- <input> <output> [options_json]"}))
        sys.exit(1)

    input_path = os.path.abspath(input_path)
    output_path = os.path.abspath(output_path)

    if not os.path.isfile(input_path):
        print(json.dumps({"ok": False, "error": f"Input file not found: {input_path}"}))
        sys.exit(1)

    os.makedirs(os.path.dirname(output_path) or '.', exist_ok=True)

    clear_scene()

    try:
        import_file(input_path)
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"Import failed: {str(e)}"}))
        sys.exit(2)

    # Clear animation data to prevent transform issues (Transmogrifier pattern)
    clear_animation_data()

    # Normalize: apply transforms, center pivot at geometry center, unify scale
    try:
        normalize_model()
    except Exception as e:
        print(f"WARNING: Model normalization failed: {e}", file=sys.stderr)

    collision_path = options.get('collision', {}).get('outputPath', None)

    # 1. Texture processing FIRST — resize before we duplicate objects for collision.
    #    Reduces memory pressure when collision meshes reference material textures.
    try:
        process_textures(options)
    except Exception as e:
        print(f"WARNING: Texture processing failed: {e}", file=sys.stderr)

    # 2. Per-component collision meshes (on pristine geometry, before optimization)
    try:
        generate_collision_meshes(options)
    except Exception as e:
        print(f"WARNING: Collision mesh generation failed: {e}", file=sys.stderr)

    # 3. Export collision GLB immediately, then DELETE collision objects.
    #    This minimizes memory pressure — collision meshes only live during steps 2-3.
    if collision_path and _collision_map:
        try:
            export_collision_glb(collision_path)
        except Exception as e:
            print(f"WARNING: Collision export failed: {e}", file=sys.stderr)
        finally:
            cleanup_collision_meshes()

    # 4. Geometry optimization (visual meshes only, collision already removed)
    try:
        optimize_geometry(options)
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"Optimization failed: {str(e)}"}))
        sys.exit(4)

    # 4.5 Export uncompressed OBJ for V-HACD collision processing
    collision_obj_path = options.get("collisionObjPath", None)
    if collision_obj_path:
        try:
            export_collision_obj(collision_obj_path)
        except Exception as e:
            print(f"WARNING: Collision OBJ export failed: {e}", file=sys.stderr)

    # 5. Export main GLB (all objects are visual meshes now)
    try:
        export_glb(output_path, options)
    except Exception as e:
        print(json.dumps({"ok": False, "error": f"Export failed: {str(e)}"}))
        sys.exit(3)

    # 6. Render thumbnail (after GLB export, before cleanup)
    thumbnail_path = options.get("thumbnailPath", None)
    if thumbnail_path:
        try:
            render_thumbnail(thumbnail_path)
            print(f"  Thumbnail saved: {thumbnail_path}", file=sys.stderr)
        except Exception as e:
            print(f"WARNING: Thumbnail render failed: {e}", file=sys.stderr)

    # 7. Final cleanup — prevent orphan data accumulation in Blender's memory
    clean_data_blocks()
    purge_orphans()

    print(json.dumps({"ok": True}))


if __name__ == '__main__':
    main()
