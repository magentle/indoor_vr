"""Generate the fixed blank-room GLB used by Unity for the AI template."""
from functools import lru_cache


AI_EMPTY_ROOM_SCENE_ID = "demo-ai_empty_room"


@lru_cache(maxsize=1)
def empty_room_glb() -> bytes:
    import trimesh

    scene = trimesh.Scene()

    def add_box(name: str, extents: tuple[float, float, float], position, color):
        mesh = trimesh.creation.box(extents=extents)
        mesh.apply_translation(position)
        # Vertex colors avoid trimesh's face-to-vertex conversion, which would
        # otherwise pull in the optional SciPy dependency at request time.
        mesh.visual.vertex_colors = color
        scene.add_geometry(mesh, node_name=name, geom_name=name)

    width, depth, height = 6.0, 6.0, 2.8
    thickness = 0.06
    add_box("Floor", (width, 0.05, depth), (0, -0.025, 0), [214, 199, 181, 255])
    add_box("WallNorth", (width, height, thickness), (0, height / 2, -depth / 2), [242, 234, 223, 255])
    add_box("WallSouth", (width, height, thickness), (0, height / 2, depth / 2), [242, 234, 223, 255])
    add_box("WallWest", (thickness, height, depth), (-width / 2, height / 2, 0), [242, 234, 223, 255])
    add_box("WallEast", (thickness, height, depth), (width / 2, height / 2, 0), [242, 234, 223, 255])
    data = scene.export(file_type="glb")
    if not isinstance(data, bytes):
        raise RuntimeError("Failed to generate the AI blank-room GLB")
    return data
