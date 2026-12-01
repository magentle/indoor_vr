import asyncio
import json
import math
import pytest
from app.websocket.poses import normalize_pose
from app.websocket.handler import WsHandler
from app.websocket.manager import ConnectionManager

def pose(x=1):
    return {"head":{"pos":{"x":x,"y":1.65,"z":-2},"rot":{"x":0,"y":0,"z":0,"w":2}},"left":None,"right":None}

@pytest.mark.parametrize("x",[float("nan"),float("inf"),10001,True,"1"])
def test_pose_rejects_invalid_coordinates(x):
    with pytest.raises(ValueError):normalize_pose(pose(x))

def test_pose_normalizes_rotation():
    assert normalize_pose(pose())["head"]["rot"]["w"]==1

def test_room_isolation_identity_late_join_and_rate_limit():
    class Socket:
        def __init__(self):self.messages=[]
        async def send_text(self,text):self.messages.append(json.loads(text))
    async def run():
        m=ConnectionManager(None)
        for cid,room,kind in [("vr1","one","unity"),("vr2","one","unity"),("web","one","web"),("other","two","web"),("new","one","web")]:
            m._clients[cid]={"joined":cid!="new","room_id":room,"client_type":kind,"username":"same account","account_id":"same","ws":Socket()}
            m._rooms.setdefault(room,set()).add(cid)
        h=WsHandler(m,None)
        await h._dispatch("new",{"type":"player_pose","pose":pose()})
        assert m._clients["new"]["ws"].messages[-1]["code"]=="join_required"
        await h._dispatch("vr1",{"type":"player_pose","clientId":"spoof","roomId":"two","pose":pose()})
        assert m._clients["other"]["ws"].messages==[]
        assert m._clients["vr1"]["ws"].messages==[]
        for cid in ["vr2","web"]:
            message=m._clients[cid]["ws"].messages[-1]
            assert message["clientId"]=="vr1" and message["clientType"]=="unity"
            assert message["pose"]["head"]["pos"]["y"]==1.65
        await h._dispatch("vr1",{"type":"player_pose","pose":pose(2)})
        assert len(m._clients["web"]["ws"].messages)==1
        await h._dispatch("vr2",{"type":"player_pose","pose":pose(3)})
        m._clients["new"]["ready"]=False
        before=len(m._clients["new"]["ws"].messages)
        await m.broadcast_to_room("one",{"type":"test"})
        assert len(m._clients["new"]["ws"].messages)==before
        await m.send_presence_full("web")
        users=m._clients["web"]["ws"].messages[-1]["users"]
        assert {u["clientId"] for u in users if u["pose"]}=={"vr1","vr2"}
        m._clients["vr1"]["pose_at"]-=6
        await m.send_presence_full("web")
        assert next(u for u in m._clients["web"]["ws"].messages[-1]["users"] if u["clientId"]=="vr1")["pose"] is None
    asyncio.run(run())
