"""Render a Web-style cutaway preview of the shared hotel room GLB."""
from pathlib import Path

import bpy
from mathutils import Vector


root = Path(__file__).resolve().parent.parent
source = root / "planner/public/assets/models/Hotel_standard.glb"
output = root / "test_output/hotel-standard-preview.png"

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)
bpy.ops.import_scene.gltf(filepath=str(source))
for obj in bpy.data.objects:
    if obj.name.startswith(("Ceiling_", "Wall_WallIn_South", "Wall_WallIn_East",
                             "Wall_Door_", "Wall_Baseboard_South", "Wall_Baseboard_East")):
        obj.hide_render = True

bpy.ops.object.camera_add(location=(7.0, -8.0, 6.3))
camera = bpy.context.object
direction = Vector((0, 0, 1.1)) - camera.location
camera.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
camera.data.type = "ORTHO"
camera.data.ortho_scale = 9.5
bpy.context.scene.camera = camera

bpy.ops.object.light_add(type="AREA", location=(0, -.5, 3.8))
light = bpy.context.object.data
light.energy = 850
light.shape = "DISK"
light.size = 5

world = bpy.data.worlds.new("Neutral ambient")
world.use_nodes = True
world.node_tree.nodes["Background"].inputs["Color"].default_value = (.70, .74, .78, 1)
world.node_tree.nodes["Background"].inputs["Strength"].default_value = .8
bpy.context.scene.world = world

scene = bpy.context.scene
scene.render.engine = "BLENDER_EEVEE"
scene.render.resolution_x = 900
scene.render.resolution_y = 600
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = "PNG"
scene.render.filepath = str(output)
scene.camera.data.lens = 35
output.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.render.render(write_still=True)
print(f"Preview: {output}")
