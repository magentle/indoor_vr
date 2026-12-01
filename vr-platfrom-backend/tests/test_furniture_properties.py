import json
import math
import pytest
from app.models.vr_furniture import VrFurniture
from app.services.furniture_properties import normalize_properties, read_properties, write_properties
from app.websocket.protocol import canonical_transform, nested_furniture

def test_legacy_defaults_and_preserve_extra_metadata():
    item = VrFurniture(extra_data=json.dumps({'demoNodePath': '0.1.2'}))
    assert read_properties(item)['upright'] is True
    write_properties(item, {'gravity': False, 'upright': False, 'attachment': 'ceiling'})
    assert json.loads(item.extra_data)['demoNodePath'] == '0.1.2'
    assert read_properties(item)['attachment'] == 'ceiling'

def test_shared_light_flag():
    item = VrFurniture(extra_data='{}')
    assert read_properties(item)['lightEnabled'] is False
    write_properties(item, {'lightEnabled': True})
    assert read_properties(item)['lightEnabled'] is True
    for invalid in (1, 'true', None):
        with pytest.raises(ValueError):
            normalize_properties({'lightEnabled': invalid})

@pytest.mark.parametrize('raw', [[], {'gravity': 1}, {'upright': 'false'}, {'attachment': 'invalid'}, {'wallSide': 'none'}, {'unknown': 1}])
def test_reject_bad_properties(raw):
    with pytest.raises(ValueError): normalize_properties(raw)

def test_tilt_survives_snapshot_with_upright_off():
    item = VrFurniture(object_id='test', prefab_name='chair', pos_x=0, pos_y=2, pos_z=0,
                       rot_x=math.sin(.4), rot_y=0, rot_z=0, rot_w=math.cos(.4), version=1)
    write_properties(item, {'upright': False, 'gravity': False})
    snapshot = nested_furniture(item)
    assert snapshot['rot']['x'] == pytest.approx(math.sin(.4))
    assert snapshot['properties']['gravity'] is False
    assert canonical_transform(snapshot['pos'], snapshot['rot'])[1]['x'] == 0
