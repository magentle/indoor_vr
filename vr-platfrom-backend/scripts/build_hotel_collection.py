"""Original metric hotel shells using the project's existing AtmosphericHouse textures.

Blender --background --python scripts/build_hotel_collection.py
No movable furniture; each collision primitive remains a separate convex mesh.
"""
from pathlib import Path
import math
import sys
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parents[1]
TEXTURES = ROOT.parent / 'SmartLayout/Assets/AtmosphericHouse/Textures/Clean'
OUT = ROOT / 'planner/public/assets/models'
COL = ROOT / 'planner/public/assets/collisions'
LAYOUTS = [('Hotel_compact', 4.2, 6.4), ('Hotel_twin', 5.4, 6.6), ('Hotel_suite', 6.4, 8.0)]


def material(name, color, texture=None, rough=.75, normal=None, alpha=1):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    p = m.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value = (*color, 1)
    p.inputs['Roughness'].default_value = rough
    p.inputs['Alpha'].default_value = alpha
    if alpha < 1:
        m.surface_render_method = 'DITHERED'
        m.use_backface_culling = False
    if texture:
        image = bpy.data.images.load(str(TEXTURES / texture), check_existing=True)
        if max(image.size) > 1024:
            ratio = 1024 / max(image.size)
            image.scale(int(image.size[0]*ratio), int(image.size[1]*ratio))
        image.pack()
        node = m.node_tree.nodes.new('ShaderNodeTexImage')
        node.image = image
        m.node_tree.links.new(node.outputs['Color'], p.inputs['Base Color'])
    if normal:
        image = bpy.data.images.load(str(TEXTURES / normal), check_existing=True)
        image.colorspace_settings.name = 'Non-Color'
        if max(image.size) > 1024:
            image.scale(1024, 1024)
        image.pack()
        node = m.node_tree.nodes.new('ShaderNodeTexImage')
        node.image = image
        bump = m.node_tree.nodes.new('ShaderNodeNormalMap')
        bump.inputs['Strength'].default_value = .35
        m.node_tree.links.new(node.outputs['Color'], bump.inputs['Color'])
        m.node_tree.links.new(bump.outputs['Normal'], p.inputs['Normal'])
    return m


def build(room_id, width, depth):
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    wood = material('Existing oak floor', (1,1,1), 'Floor_wooden_A/Floor_wooden_A_BaseColor.png', rough=.48, normal='Floor_wooden_A/Floor_wooden_A_Normal.png')
    plaster = material('Existing warm plaster', (1,1,1), 'Wall_A_plaster/Wall_A_plaster_clean_BaseColor.png', rough=.92, normal='Wall_A_plaster/Wall_A_plaster_clean_Normal.png')
    tile = material('Existing bathroom tile', (1,1,1), 'Floor_tiles_B/Floor_tiles_B_clean_BaseColor.png', rough=.32, normal='Floor_tiles_B/Floor_tiles_B_clean_Normal.png')
    trim = material('Warm ivory joinery', (.72,.69,.62))
    dark = material('Bronze window frame', (.09,.075,.055), rough=.35)
    feature = material('Muted taupe feature', (.35,.29,.23))
    glass = material('Clear architectural glass', (.80,.91,.96), rough=.10, alpha=.18)
    linen = material('Warm linen curtain', (.64,.60,.53))
    colliders = []
    x, y, h = width/2, depth/2, 2.8

    def box(name, center, size, mat, solid=True):
        bpy.ops.mesh.primitive_cube_add(size=1, location=center)
        o = bpy.context.object
        o.name = name
        o.dimensions = size
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        o.data.materials.append(mat)
        # Metric planar UVs: do not stretch a single tile across a whole room.
        uv = o.data.uv_layers.active.data
        for poly in o.data.polygons:
            axes = sorted(range(3), key=lambda a: abs(poly.normal[a]))[:2]
            for li in poly.loop_indices:
                co = o.data.vertices[o.data.loops[li].vertex_index].co + o.location
                uv[li].uv = (co[axes[0]]/2, co[axes[1]]/2)
        if solid:
            colliders.append(o)
        return o

    if room_id == 'Hotel_suite':
        # The bathroom tile top is zero: never place a second oak face beneath it at zero.
        box('Floor_Structure', (0,0,-.075), (width,depth,.09), wood)
        split_x, split_y = -x+2.25-.06, -y+2.35-.06
        box('Floor_Oak_North', (0,(split_y+y)/2,-.015), (width,y-split_y,.03), wood)
        box('Floor_Oak_Entry', ((split_x+x)/2,(-y+split_y)/2,-.015), (x-split_x,split_y+y,.03), wood)
    else:
        box('Floor_Oak', (0,0,-.06), (width,depth,.12), wood)
    box('Ceiling_Main', (0,0,h+.04), (width,depth,.08), plaster)
    side_depth = depth-.24 if room_id == 'Hotel_suite' else depth
    box('Wall_West', (-x+.06,0,h/2), (.12,side_depth,h), plaster)
    box('Wall_East', (x-.06,0,h/2), (.12,side_depth,h), plaster)
    # Closed entrance door with actual opening, not a painted-on door.
    door = x-.85
    for a,b in [(-x,door-.48),(door+.48,x)]:
        box('Wall_South', ((a+b)/2,-y+.06,h/2), (b-a,.12,h), plaster)
    box('Wall_South_Header', (door,-y+.06,2.5), (.96,.12,.6), plaster)
    box('Wall_Door_Leaf', (door,-y+.08,1.1), (.92,.06,2.2), wood)
    box('Wall_Door_Handle', (door-.3,-y+.15,1.05), (.14,.045,.025), dark, False)
    # Wide end window, with sill, recess, mullions and gathered side curtains.
    win = width-1.2
    for a,b in [(-x,-win/2),(win/2,x)]:
        box('Wall_North', ((a+b)/2,y-.06,h/2), (b-a,.12,h), plaster)
    box('Wall_North_Sill', (0,y-.06,.36), (win,.12,.72), plaster)
    box('Wall_North_Header', (0,y-.06,2.65), (win,.12,.3), plaster)
    box('Wall_Window_Glass', (0,y-.035,1.61), (win,.025,1.78), glass)
    for xx in [-win/2,0,win/2]:
        box('Wall_Window_Frame', (xx,y-.12,1.61), (.045,.10,1.83), dark, False)
    for z in [.72,2.5]:
        box('Wall_Window_Trim', (0,y-.12,z), (win+.08,.13,.05), dark, False)
    for side in [-1,1]:
        for i in range(9):
            xx = side*(win/2-.12-i*.045)
            box('Wall_Curtain_Fold', (xx,y-.23+(.035 if i%2 else 0),1.43), (.055,.065,2.55), linen, False)
    # Bathroom beside entrance; 90cm open doorway into the entry passage.
    bath_w, bath_d = 2.25, 2.35
    bx, by = -x+bath_w, -y+bath_d
    box('Floor_Bathroom_Tile', (-x+bath_w/2,-y+bath_d/2,-.015), (bath_w-.12,bath_d-.12,.03), tile, False)
    box('Partition_Bath_Back', (-x+bath_w/2,by,h/2), (bath_w,.12,h), plaster)
    for a,b in [(-y,-y+.5),(-y+1.4,by)]:
        box('Partition_Bath_Side', (bx,(a+b)/2,h/2), (.12,b-a,h), plaster)
    box('Partition_Bath_DoorHeader', (bx,-y+.95,2.5), (.12,.9,.6), plaster)
    for yy in [-y+.5,-y+1.4]:
        box('Partition_Door_Trim', (bx+.075,yy,1.1), (.04,.055,2.2), trim, False)
    # Recessed shower wet zone: fixed architecture only, no catalogue furniture.
    box('Floor_Shower_Tray', (-x+.68,-y+.67,.025), (1.1,1.1,.05), tile)
    box('Partition_Shower_Screen', (-x+1.24,-y+.7,1), (.025,1.1,2), glass)
    # Suite has a partial privacy divider with a generous 1.4m passage.
    if room_id == 'Hotel_suite':
        box('Partition_Suite_Privacy', (-x+1.25,.75,h/2), (2.5,.14,h), feature)
    # Baseboards, restrained feature panel and ceiling perimeter details.
    for side in [-1,1]:
        box('Wall_Baseboard_'+('East' if side>0 else 'West'), (side*(x-.14),0,.055), (.035,depth-.24,.11), trim, False)
        box('Ceiling_Cove', (side*(x-.23),0,h-.09), (.22,depth-.24,.18), trim, False)
    box('Wall_Feature_Panel', (-x+.135,(by+y)/2,1.25), (.025,y-by-.3,2.35), feature, False)
    for name, pos in [('__RoomFrameMin',(-x,-y,0)),('__RoomFrameMax',(x,y,h))]:
        bpy.ops.object.empty_add(location=pos)
        bpy.context.object.name=name
    OUT.mkdir(parents=True,exist_ok=True)
    COL.mkdir(parents=True,exist_ok=True)
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.export_scene.gltf(filepath=str(OUT/f'{room_id}.glb'),export_format='GLB',use_selection=True,
                              export_image_format='JPEG',export_jpeg_quality=85)
    bpy.ops.object.select_all(action='DESELECT')
    for o in colliders:
        o.select_set(True)
    bpy.ops.export_scene.gltf(filepath=str(COL/f'{room_id}.glb'),export_format='GLB',use_selection=True,export_materials='NONE')
    # Render a true cutaway of the exported geometry, not a concept image.
    for o in list(bpy.context.scene.objects):
        if o.name.startswith(('Ceiling','Wall_East','Wall_South','Wall_Door')):
            o.hide_render=True
    bpy.ops.object.camera_add(location=(width*1.3,-depth*1.3,depth*1.15))
    cam=bpy.context.object
    cam.rotation_euler=(Vector((0,0,.7))-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.data.type='ORTHO'
    cam.data.ortho_scale=depth*1.45
    scene=bpy.context.scene
    scene.camera=cam
    bpy.ops.object.light_add(type='AREA',location=(0,0,7))
    bpy.context.object.data.energy=1800
    bpy.context.object.data.shape='DISK'
    bpy.context.object.data.size=7
    scene.world.color=(.35,.35,.35)
    scene.render.engine='BLENDER_EEVEE'
    scene.render.resolution_x=1000
    scene.render.resolution_y=850
    scene.render.resolution_percentage=100
    scene.render.filepath=str(ROOT/f'test_output/{room_id}.png')
    bpy.ops.render.render(write_still=True)


for layout in LAYOUTS:
    if '--suite-only' in sys.argv and layout[0] != 'Hotel_suite':
        continue
    build(*layout)
