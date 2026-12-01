"""Read-only inventory of source structure and embedded materials in demo GLBs."""
import json
import struct
from pathlib import Path

root = Path(__file__).resolve().parents[1] / 'planner/public/assets/models'
for path in sorted(root.glob('*.glb')):
    with path.open('rb') as stream:
        stream.read(12)
        size, _ = struct.unpack('<II', stream.read(8))
        data = json.loads(stream.read(size))
    names = [node.get('name', '').lower() for node in data.get('nodes', []) if 'mesh' in node]
    floors = [name for name in names if 'floor' in name and 'stair' not in name and not name.startswith('lamp')]
    walls = [name for name in names if 'wall' in name and 'stair' not in name and 'ceil' not in name and not name.startswith('lamp')]
    frame = any(node.get('name') == '__RoomFrameMin' for node in data.get('nodes', []))
    print(f'{path.stem}: floors={len(floors)} walls={len(walls)} images={len(data.get("images", []))} frame={frame}')
    if not floors or not walls:
        print('  Mesh examples:', ', '.join(names[:8]))
