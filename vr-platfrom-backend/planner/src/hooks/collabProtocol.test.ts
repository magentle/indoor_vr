/**
 * Web 客户端 ↔ 后端协作协议一致性测试。
 *
 * 这里导入的是**真实实现**（src/api/collab.ts 与 src/hooks/useCollabSync.ts），
 * 只把浏览器 API 换成桩：WebSocket / location / localStorage / window。
 * 断言的是前端实际会发到线上的报文，而不是手写的预期格式。
 *
 * 与之配套的 scripts/verify_collab_e2e.py 会把这些报文喂给真实后端，
 * 两侧合起来才能证明"前端发的 = 后端认的"。
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

type Listener<T> = ((event: T) => void) | null;

class FakeWebSocket {
  static readonly CONNECTING = 0;
  static readonly OPEN = 1;
  static readonly CLOSING = 2;
  static readonly CLOSED = 3;
  static instances: FakeWebSocket[] = [];

  readyState = FakeWebSocket.CONNECTING;
  sent: string[] = [];
  closed = false;
  onopen: Listener<void> = null;
  onmessage: Listener<{ data: string }> = null;
  onerror: Listener<unknown> = null;
  onclose: Listener<{ code: number }> = null;

  constructor(readonly url: string) {
    FakeWebSocket.instances.push(this);
  }

  send(data: string) {
    this.sent.push(data);
  }

  close() {
    this.closed = true;
    this.readyState = FakeWebSocket.CLOSED;
  }

  /** 让连接进入 OPEN 并触发 onopen（等价于浏览器握手完成）。 */
  simulateOpen() {
    this.readyState = FakeWebSocket.OPEN;
    this.onopen?.();
    return this;
  }

  /** 模拟服务端下发一条消息。 */
  simulateMessage(payload: unknown) {
    this.onmessage?.({ data: JSON.stringify(payload) });
    return this;
  }

  simulateClose() {
    this.readyState = FakeWebSocket.CLOSED;
    this.onclose?.({ code: 1006 });
    return this;
  }

  static get last() {
    return FakeWebSocket.instances[FakeWebSocket.instances.length - 1];
  }

  static sentOf(socket: FakeWebSocket) {
    return socket.sent.map((raw) => JSON.parse(raw) as Record<string, unknown>);
  }
}

const memoryStorage = (() => {
  const data = new Map<string, string>();
  return {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => void data.set(key, value),
    removeItem: (key: string) => void data.delete(key),
    clear: () => data.clear(),
  };
})();

// 必须在动态 import 之前安装：useStore.ts 在模块顶层就读 localStorage / window。
vi.stubGlobal('WebSocket', FakeWebSocket);
vi.stubGlobal('location', { protocol: 'http:', host: '127.0.0.1:15005' });
vi.stubGlobal('localStorage', memoryStorage);
vi.stubGlobal('window', { addEventListener: () => {}, removeEventListener: () => {} });

const { default: collabClient } = await import('../api/collab');
const { sendCreateFurniture, sendDragStart, sendDragUpdate, sendDragEnd, sendDeleteFurniture,
  webTransform, serverToPlaced } =
  await import('../hooks/useCollabSync');

function connectFresh(onMessage = vi.fn()) {
  collabClient.disconnect();
  FakeWebSocket.instances.length = 0;
  collabClient.connect('tok-abc', 'room-42', { onMessage });
  const socket = FakeWebSocket.last;
  socket.simulateOpen();
  return socket;
}

beforeEach(() => {
  collabClient.disconnect();
  FakeWebSocket.instances.length = 0;
});

afterEach(() => {
  collabClient.disconnect();
  vi.useRealTimers();
});

describe('Web 客户端连接与 join 报文', () => {
  it('连到同源 /ws', () => {
    const socket = connectFresh();
    expect(socket.url).toBe('ws://127.0.0.1:15005/ws');
  });

  it('握手完成后立即发送 join（token + roomId + clientType=web）', () => {
    const socket = connectFresh();
    const sent = FakeWebSocket.sentOf(socket);
    expect(sent[0]).toEqual({
      type: 'join',
      token: 'tok-abc',
      roomId: 'room-42',
      clientType: 'web',
    });
  });

  it('未连接时 send 不写入 socket（与真实客户端一致）', () => {
    collabClient.disconnect();
    FakeWebSocket.instances.length = 0;
    collabClient.connect('tok-abc', 'room-42', {});
    const socket = FakeWebSocket.last;
    // 尚未 simulateOpen，readyState 仍是 CONNECTING
    sendDragStart('obj-1');
    expect(socket.sent).toHaveLength(0);
  });

  it('按 10s 周期发送 ping', () => {
    vi.useFakeTimers();
    const socket = connectFresh();
    vi.advanceTimersByTime(30000);
    const pings = FakeWebSocket.sentOf(socket).filter((m) => m.type === 'ping');
    expect(pings).toHaveLength(3);
  });

  it('把服务端原始 JSON 解析后交给 onMessage', () => {
    const onMessage = vi.fn();
    const socket = connectFresh(onMessage);
    socket.simulateMessage({ type: 'welcome', clientId: 'srv-1', roomId: 'room-42' });
    expect(onMessage).toHaveBeenCalledWith({ type: 'welcome', clientId: 'srv-1', roomId: 'room-42' });
  });

  it('异常断线后 2s 重连', () => {
    vi.useFakeTimers();
    const socket = connectFresh();
    socket.simulateClose();
    expect(FakeWebSocket.instances).toHaveLength(1);
    vi.advanceTimersByTime(2000);
    expect(FakeWebSocket.instances).toHaveLength(2);
    expect(FakeWebSocket.last.url).toBe('ws://127.0.0.1:15005/ws');
  });

  it('主动 disconnect 后不再重连', () => {
    vi.useFakeTimers();
    const socket = connectFresh();
    collabClient.disconnect();
    socket.simulateClose();
    vi.advanceTimersByTime(5000);
    expect(FakeWebSocket.instances).toHaveLength(1);
  });
});

describe('Web 发出的家具报文与后端协议一致', () => {
  it('create_furniture：顶层字段，pos.x 镜像，单位缩放', () => {
    const socket = connectFresh();
    socket.sent.length = 0;
    sendCreateFurniture('sofa_modern_01', { x: -1.5, y: 0, z: 2.5 }, { x: 0, y: 0, z: 0 }, 'obj-1');
    const [msg] = FakeWebSocket.sentOf(socket);
    expect(msg).toEqual({
      type: 'create_furniture',
      objectId: 'obj-1',
      prefab: 'sofa_modern_01',
      pos: { x: 1.5, y: 0, z: 2.5 },   // Unity.x = -Web.x
      rot: { x: 0, y: 0, z: 0, w: 1 },
      scale: { x: 1, y: 1, z: 1 },
    });
  });

  it('drag_update：同样的镜像规则，且不带 version（版本由服务端维护）', () => {
    const socket = connectFresh();
    socket.sent.length = 0;
    sendDragUpdate('obj-7', { x: 3.25, y: 0, z: -2 }, { x: 0, y: 0, z: 0 });
    const [msg] = FakeWebSocket.sentOf(socket);
    expect(msg).toEqual({
      type: 'drag_update',
      objectId: 'obj-7',
      properties: { gravity: true, upright: true, attachment: 'free', wallSide: 'xMin' },
      pos: { x: -3.25, y: 0, z: -2 },
      rot: { x: 0, y: 0, z: 0, w: 1 },
      scale: { x: 1, y: 1, z: 1 },
    });
    expect(msg).not.toHaveProperty('version');
  });

  it('drag_start / drag_end / delete_furniture 只带 objectId', () => {
    const socket = connectFresh();
    socket.sent.length = 0;
    sendDragStart('obj-9');
    sendDragEnd('obj-9');
    sendDeleteFurniture('obj-9');
    expect(FakeWebSocket.sentOf(socket)).toEqual([
      { type: 'drag_start', objectId: 'obj-9' },
      { type: 'drag_end', objectId: 'obj-9' },
      { type: 'delete_furniture', objectId: 'obj-9' },
    ]);
  });
});

describe('Web ↔ Unity 坐标换算', () => {
  it('预设家具的 wire 位姿就是房间地面坐标系，收发只镜像 x', async () => {
    const { default: store } = await import('../store/useStore');
    const prefab = 'demopart:Bedroom_girl:0.1.5';
    const item = serverToPlaced({ objectId: 'demo-floor', prefab,
      pos: { x: 2.8887, y: 1.4365, z: 1.148 }, rot: { x: 0, y: 0, z: 0, w: 1 },
      scale: { x: 1, y: 1, z: 1 }, version: 1 });
    expect(item.position).toEqual([-2.8887, 1.4365, 1.148]);
    const previous = store.getState().placedItems;
    store.setState({ placedItems: [item] });
    try {
      const socket = connectFresh(); socket.sent.length = 0;
      sendDragUpdate('demo-floor', { x: -2.8887, y: 1.4365, z: 1.148 }, { x: 0, y: 0, z: 0 });
      expect(FakeWebSocket.sentOf(socket)[0].pos).toEqual({ x: 2.8887, y: 1.4365, z: 1.148 });
    } finally { store.setState({ placedItems: previous }); }
  });
  it('webTransform 做 x 镜像与四元数共轭', () => {
    const t = webTransform({ x: -2.5, y: 9, z: 1.75 }, { x: 0, y: Math.PI / 2, z: 0 });
    expect(t.pos).toEqual({ x: 2.5, y: 9, z: 1.75 });   // y 原样保留，吸顶灯与悬空家具依赖真实高度
    expect(t.rot.w).toBeCloseTo(Math.cos(Math.PI / 4), 10);
    expect(t.rot.y).toBeCloseTo(-Math.sin(Math.PI / 4), 10);
    expect(t.rot.x).toBeCloseTo(0, 10);
    expect(t.rot.z).toBeCloseTo(0, 10);
  });

  it('服务端回推后能还原 Web 视口坐标与朝向（往返一致）', () => {
    const webPos = { x: -2.5, y: 2.2, z: 1.75 };
    const webRot = { x: 0, y: Math.PI / 2, z: 0 };
    const t = webTransform(webPos, webRot);
    const placed = serverToPlaced({
      objectId: 'obj-1', prefab: 'sofa', pos: t.pos, rot: t.rot,
      scale: { x: 1, y: 1, z: 1 }, version: 1,
    });
    expect(placed.position[0]).toBeCloseTo(webPos.x, 10);
    expect(placed.position[1]).toBeCloseTo(webPos.y, 10);
    expect(placed.position[2]).toBeCloseTo(webPos.z, 10);
    expect(placed.rotation?.[1] ?? NaN).toBeCloseTo(webRot.y, 10);
  });

  it('serverToPlaced 保留 objectId 并标记为远端家具', () => {
    const placed = serverToPlaced({
      objectId: 'obj-x', prefab: 'chair', pos: { x: 0, y: 0, z: 0 },
      rot: { x: 0, y: 0, z: 0, w: 1 }, scale: { x: 1, y: 1, z: 1 }, version: 4,
    });
    expect(placed.objectId).toBe('obj-x');
    expect(placed.instanceId).toBe('obj-x');
    expect(placed.isRemote).toBe(true);
    expect(placed.model_id).toBe('chair');
    expect(placed.version).toBe(4);
  });
});
