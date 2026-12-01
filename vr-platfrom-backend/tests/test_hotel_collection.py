import json
import struct
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.api.model_loader import _local_asset_path
from scripts.migrate import apply_hotel_collection_migration

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize('name', ['Hotel_compact', 'Hotel_twin', 'Hotel_suite'])
def test_shared_shell_and_convex_collision_assets(name):
    scene = SimpleNamespace(id=f'demo-{name}', is_system=True,
                            file_path=f'planner/public/assets/models/{name}.glb')
    for kind in ['model', 'collision']:
        path = _local_asset_path(scene, kind)
        assert path and path.is_file()
        data = path.read_bytes()
        assert len(data) < 4_000_000
        length = struct.unpack_from('<I', data, 12)[0]
        doc = json.loads(data[20:20+length])
        names = {n.get('name', '') for n in doc['nodes']}
        assert 'Partition_Bath_Back' in names
        assert 'Wall_Door_Leaf' in names
        assert 'Ceiling_Main' in names
        if kind == 'model':
            assert len(doc['images']) == 6
            glass = next(m for m in doc['materials'] if m['name'].startswith('Clear architectural glass'))
            assert glass['alphaMode'] == 'BLEND'
            assert glass['pbrMetallicRoughness']['baseColorFactor'][3] < .3
            assert sum('normalTexture' in m for m in doc['materials']) == 3
            assert {'__RoomFrameMin', '__RoomFrameMax'} <= names
        else:
            # Separate boxes, never a single convex hull sealing the room.
            assert len(doc['meshes']) >= 15
            assert all(doc['accessors'][p['attributes']['POSITION']]['count'] <= 24
                       for m in doc['meshes'] for p in m['primitives'])


def test_migration_preserves_existing_rooms():
    calls = []
    cursor = SimpleNamespace(execute=lambda sql, args: calls.append((sql, args)))
    apply_hotel_collection_migration(cursor)
    assert len(calls) == 3
    assert all('ON DUPLICATE KEY UPDATE id=id' in sql for sql, _ in calls)
    assert {args[0] for _, args in calls} == {
        'demo-Hotel_compact', 'demo-Hotel_twin', 'demo-Hotel_suite'}
