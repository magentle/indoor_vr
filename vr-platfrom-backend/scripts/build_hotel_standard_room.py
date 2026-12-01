"""Build the lightweight shared Web/Quest hotel-room shell.

Run with: blender -b --python scripts/build_hotel_standard_room.py
The GLB contains architecture only; movable furniture always comes from the
server catalogue. All dimensions are metres, with a 6.0 x 5.4 x 2.8 room frame.
"""
from pathlib import Path
import math

import bpy


ROOT = Path(__file__).resolve().parent.parent
OUTPUT = ROOT / "planner/public/assets/models/Hotel_standard.glb"
WIDTH = 6.0
DEPTH = 5.4
HEIGHT = 2.8
HALF_X = WIDTH / 2
HALF_Y = DEPTH / 2
WALL = 0.12

bpy.ops.object.select_all(action="SELECT")
bpy.ops.object.delete(use_global=False)


def material(name, rgb, roughness=0.78, metallic=0.0):
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb, 1)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (*rgb, 1)
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    return mat


wall_paint = material("Warm ivory washable wall", (0.78, 0.755, 0.70))
feature_paint = material("Hotel headboard feature wall", (0.48, 0.435, 0.395))
ceiling_paint = material("Matte white ceiling", (0.88, 0.87, 0.83))
oak = [
    material("Oak plank light", (0.46, 0.285, 0.145)),
    material("Oak plank medium", (0.40, 0.24, 0.115)),
    material("Oak plank warm", (0.51, 0.32, 0.17)),
]
trim = material("Warm white trim", (0.83, 0.80, 0.75))
door_wood = material("Walnut entrance door", (0.29, 0.18, 0.11))
door_dark = material("Door recess", (0.10, 0.095, 0.09))
metal = material("Brushed champagne metal", (0.48, 0.43, 0.33), 0.35, 0.7)
glass = material("Soft daylight glazing", (0.48, 0.64, 0.70), 0.24, 0.05)
window_dark = material("Recessed window surround", (0.26, 0.28, 0.27))

# One tiny embedded grain map keeps the entrance door from reading as a flat
# coloured slab. No external texture path is needed on either client.
grain = bpy.data.images.new("Walnut grain 128", width=128, height=128)
pixels = []
for y in range(128):
    for x in range(128):
        wave = math.sin(x * .19 + math.sin(y * .055) * 2.2)
        fine = math.sin(x * .71 + y * .11)
        shade = .84 + .10 * wave + .025 * fine
        pixels.extend((.29 * shade, .175 * shade, .096 * shade, 1.0))
grain.pixels = pixels
grain.pack()
image_node = door_wood.node_tree.nodes.new("ShaderNodeTexImage")
image_node.image = grain
door_wood.node_tree.links.new(
    image_node.outputs["Color"],
    door_wood.node_tree.nodes["Principled BSDF"].inputs["Base Color"],
)


def box(name, center, size, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=center)
    obj = bpy.context.object
    obj.name = name
    obj.dimensions = size
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    obj.data.materials.append(mat)
    return obj


def merge(name, objects):
    bpy.ops.object.select_all(action="DESELECT")
    for obj in objects:
        obj.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.ops.object.join()
    objects[0].name = name


# Finished floor: narrow planks with subtle variation, grouped into three
# meshes so Quest gets detail without a draw call for every board.
boards = [[], [], []]
board_count = 30
pitch = WIDTH / board_count
for i in range(board_count):
    variant = (i * 7 + i // 4) % len(oak)
    boards[variant].append(box(
        f"Floor_Board_{i:02d}",
        (-HALF_X + (i + .5) * pitch, 0, -.045),
        (pitch - .005, DEPTH, .09), oak[variant],
    ))
for i, group in enumerate(boards):
    merge(f"Floor_Oak_{i}", group)

# Four true boundary walls. The far wall has an actual glazed opening; the
# entry wall has a real door recess rather than a view into grey nothingness.
box("Wall_WallIn_East", (HALF_X - WALL / 2, 0, HEIGHT / 2),
    (WALL, DEPTH, HEIGHT), wall_paint)
box("Wall_WallIn_West", (-HALF_X + WALL / 2, 0, HEIGHT / 2),
    (WALL, DEPTH, HEIGHT), feature_paint)
for y in (-1.35, 0, 1.35):
    box("Wall_Feature_VerticalTrim", (-HALF_X + WALL + .018, y, 1.37),
        (.024, .018, 2.52), metal)

window_left, window_right = -1.6, 1.6
window_bottom, window_top = .92, 2.22
far_y = HALF_Y - WALL / 2
north = [
    box("Wall_North_Left", ((-HALF_X + window_left) / 2, far_y, HEIGHT / 2),
        (window_left + HALF_X, WALL, HEIGHT), wall_paint),
    box("Wall_North_Right", ((window_right + HALF_X) / 2, far_y, HEIGHT / 2),
        (HALF_X - window_right, WALL, HEIGHT), wall_paint),
    box("Wall_North_Sill", (0, far_y, window_bottom / 2),
        (window_right - window_left, WALL, window_bottom), wall_paint),
    box("Wall_North_Header", (0, far_y, (window_top + HEIGHT) / 2),
        (window_right - window_left, WALL, HEIGHT - window_top), wall_paint),
]
merge("Wall_WallIn_North", north)

door_left, door_right = 1.24, 2.24
door_top = 2.18
near_y = -HALF_Y + WALL / 2
south = [
    box("Wall_South_Left", ((-HALF_X + door_left) / 2, near_y, HEIGHT / 2),
        (door_left + HALF_X, WALL, HEIGHT), wall_paint),
    box("Wall_South_Right", ((door_right + HALF_X) / 2, near_y, HEIGHT / 2),
        (HALF_X - door_right, WALL, HEIGHT), wall_paint),
    box("Wall_South_Header", ((door_left + door_right) / 2, near_y,
                              (door_top + HEIGHT) / 2),
        (door_right - door_left, WALL, HEIGHT - door_top), wall_paint),
]
merge("Wall_WallIn_South", south)

# The glazing is opaque but daylight-coloured: no transparent overdraw and no
# view through the room into the otherwise empty Unity environment.
box("Wall_Window_Daylight", (0, HALF_Y - .038, (window_bottom + window_top) / 2),
    (window_right - window_left, .012, window_top - window_bottom), glass)
window_frame = [
    box("Wall_Window_Left_Jamb", (window_left, HALF_Y - .105, 1.57),
        (.07, .085, 1.42), window_dark),
    box("Wall_Window_Right_Jamb", (window_right, HALF_Y - .105, 1.57),
        (.07, .085, 1.42), window_dark),
    box("Wall_Window_Sill", (0, HALF_Y - .12, window_bottom),
        (3.29, .14, .07), trim),
    box("Wall_Window_Header", (0, HALF_Y - .105, window_top),
        (3.27, .085, .07), window_dark),
    box("Wall_Window_Center", (0, HALF_Y - .115, 1.57),
        (.045, .065, 1.25), window_dark),
]

door_mid = (door_left + door_right) / 2
box("Wall_Door_Recess", (door_mid, -HALF_Y + .042, door_top / 2),
    (.98, .025, door_top), door_dark)
box("Wall_Door_Leaf", (door_mid, -HALF_Y + .102, 1.07),
    (.91, .048, 2.12), door_wood)
box("Wall_Door_Handle", (door_left + .19, -HALF_Y + .135, 1.04),
    (.115, .035, .026), metal)
for x in (door_left - .05, door_right + .05):
    box("Wall_Door_Frame", (x, -HALF_Y + .105, 1.09),
        (.055, .08, 2.18), trim)
box("Wall_Door_Header_Trim", (door_mid, -HALF_Y + .105, 2.20),
    (1.13, .08, .055), trim)

# Baseboards are architecture, not editable furniture. They also create a
# visually clean joint where the scan shell meets the floor.
for name, center, size in (
    ("Wall_Baseboard_West", (-HALF_X + .15, 0, .065), (.055, DEPTH - .20, .13)),
    ("Wall_Baseboard_East", (HALF_X - .15, 0, .065), (.055, DEPTH - .20, .13)),
    ("Wall_Baseboard_North", (0, HALF_Y - .15, .065), (WIDTH - .28, .055, .13)),
    ("Wall_Baseboard_South", (0, -HALF_Y + .15, .065), (WIDTH - .28, .055, .13)),
):
    box(name, center, size, trim)

# A fully enclosed VR room; Web's roomModel hides this ceiling while its
# camera-facing-wall presentation cuts away only the relevant boundary sides.
box("Ceiling_Matte_Plane", (0, 0, HEIGHT + .035),
    (WIDTH, DEPTH, .07), ceiling_paint)

for name, location in (
    ("__RoomFrameMin", (-HALF_X, -HALF_Y, 0)),
    ("__RoomFrameMax", (HALF_X, HALF_Y, HEIGHT)),
):
    bpy.ops.object.empty_add(type="PLAIN_AXES", location=location)
    bpy.context.object.name = name

OUTPUT.parent.mkdir(parents=True, exist_ok=True)
bpy.ops.object.select_all(action="SELECT")
bpy.ops.export_scene.gltf(
    filepath=str(OUTPUT), export_format="GLB", use_selection=True,
    export_yup=True, export_materials="EXPORT", export_cameras=False,
    export_lights=False,
)
print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size} bytes)")
