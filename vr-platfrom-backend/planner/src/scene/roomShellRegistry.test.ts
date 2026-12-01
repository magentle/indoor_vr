import { describe, expect, it, afterEach } from 'vitest';
import * as THREE from 'three';
import {
  DEMO_PREFAB_PREFIX,
  bakedHiddenCount,
  demoSceneId,
  forgetBakedProps,
  getRoomShell,
  isBakedNode,
  isDemoPrefab,
  registerRoomShell,
  releaseRoomShell,
  resolveBakedProp,
  setBakedProps,
} from './roomShellRegistry';

/**
 * A miniature stand-in for a GLB scene. It deliberately mirrors the one bundled
 * shape that has attached parts: Bathroom_downstairs exports `Cabinet_B` and its
 * `Cabinet_B_door_L/R` as siblings, while `Workdesk` and `Workdesk_extension`
 * are two *separate* props that merely share a name prefix.
 */
function makeShell() {
  const root = new THREE.Group();
  const children: THREE.Object3D[] = [];

  const cabinet = new THREE.Group();
  cabinet.name = 'Cabinet_B';
  const cabinetDoor = new THREE.Group();
  cabinetDoor.name = 'Cabinet_B_door_L';
  children.push(cabinet, cabinetDoor);

  const workdesk = new THREE.Mesh(new THREE.BoxGeometry(1.2, 0.75, 0.6));
  workdesk.name = 'Workdesk';
  const extension = new THREE.Mesh(new THREE.BoxGeometry(1.2, 0.75, 0.6));
  extension.name = 'Workdesk_extension';
  children.push(workdesk, extension);

  root.add(...children);
  return { root, cabinet, cabinetDoor, workdesk, extension };
}

/** The registry holds one active shell; keep the last one for teardown. */
let registered: THREE.Object3D | null = null;

function register(sceneId: string, root: THREE.Object3D) {
  registered = root;
  registerRoomShell(sceneId, root);
}

/**
 * The registry holds a single shell *and* a single remembered snapshot for the
 * whole module, so both have to be cleared between tests.
 */
afterEach(() => {
  if (registered) releaseRoomShell(registered);
  registered = null;
  forgetBakedProps();
});

describe('isDemoPrefab', () => {
  it('只认 demopart: 前缀', () => {
    expect(DEMO_PREFAB_PREFIX).toBe('demopart:');
    expect(isDemoPrefab('demopart:Kitchen:0.4')).toBe(true);
    expect(isDemoPrefab('demo:room-1:Chair')).toBe(false);
    expect(isDemoPrefab('sofa_modern_01')).toBe(false);
    expect(isDemoPrefab('')).toBe(false);
    expect(isDemoPrefab(null)).toBe(false);
    expect(isDemoPrefab(undefined)).toBe(false);
  });
});

describe('roomShellRegistry 外壳节点登记', () => {
  afterEach(() => {
    if (registered) releaseRoomShell(registered);
    registered = null;
  });

  it('setBakedProps 隐藏全部烘焙节点，含被删除、不再有行的那些', () => {
    const { root, cabinet, cabinetDoor, workdesk } = makeShell();
    register('Bathroom_downstairs', root);
    expect(bakedHiddenCount()).toBe(0);

    setBakedProps('Bathroom_downstairs', [
      'demopart:Bathroom_downstairs:0',
      'demopart:Bathroom_downstairs:1',
      'demopart:Bathroom_downstairs:2',
      'demopart:Bathroom_downstairs:3',
    ]);
    for (const node of [cabinet, cabinetDoor, workdesk]) {
      expect(node.visible).toBe(false);
    }
    expect(bakedHiddenCount()).toBe(4);
  });

  it('路径可以只给裸段（服务端两种写法都兼容）', () => {
    const { root, workdesk } = makeShell();
    register('Kitchen', root);
    setBakedProps('Kitchen', ['2']);
    expect(workdesk.visible).toBe(false);
    expect(bakedHiddenCount()).toBe(1);
  });

  it('resolveBakedProp 按子索引链定位，并带出导出在旁边的部件', () => {
    const { root, cabinet, cabinetDoor, workdesk, extension } = makeShell();
    register('Bathroom_downstairs', root);
    setBakedProps(
      'Bathroom_downstairs',
      ['demopart:Bathroom_downstairs:0', 'demopart:Bathroom_downstairs:1'],
      { 'demopart:Bathroom_downstairs:0': ['demopart:Bathroom_downstairs:1'] },
    );

    const prop = resolveBakedProp('demopart:Bathroom_downstairs:0');
    expect(prop?.node).toBe(cabinet);
    expect(prop?.parts).toEqual([cabinetDoor]);
    expect(cabinet.visible).toBe(false);
    expect(cabinetDoor.visible).toBe(false);

    // 名字前缀不是归属依据：Workdesk_extension 是独立家具，不能跟着 Workdesk。
    const desk = resolveBakedProp('demopart:Bathroom_downstairs:2');
    expect(desk?.node).toBe(workdesk);
    expect(desk?.parts).toEqual([]);
    expect(extension.visible).toBe(true);
  });

  it('无效、异场景或越界的 locator 一律忽略，不抛异常', () => {
    const { root, extension } = makeShell();
    register('Kitchen', root);
    for (const bad of [
      'demopart:',
      'demopart:Kitchen:',
      'demopart:Kitchen:abc',
      'demopart:Kitchen:-1',
      'demopart:Bathroom_downstairs:0',
      'demopart:Kitchen:9',
      'demopart:Kitchen:0.9.9',
      'sofa_modern_01',
    ]) {
      expect(resolveBakedProp(bad)).toBeNull();
    }
    setBakedProps('Bathroom_downstairs', ['0']);   // 不是当前外壳
    expect(extension.visible).toBe(true);
    expect(bakedHiddenCount()).toBe(0);
  });

  it('未登记外壳时查询返回 null', () => {
    expect(resolveBakedProp('demopart:Kitchen:0')).toBeNull();
    expect(bakedHiddenCount()).toBe(0);
  });

  it('重复登记保留已下发的烘焙集合，释放后清空', () => {
    const { root, workdesk } = makeShell();
    register('Kitchen', root);
    setBakedProps('Kitchen', ['2']);
    register('Kitchen', root);   // 同一房间重挂载
    expect(workdesk.visible).toBe(false);
    expect(bakedHiddenCount()).toBe(1);

    releaseRoomShell(root);
    registered = null;
    expect(resolveBakedProp('demopart:Kitchen:2')).toBeNull();
    expect(bakedHiddenCount()).toBe(0);
  });

  it('释放别的外壳不影响当前登记', () => {
    const first = makeShell();
    register('Kitchen', first.root);
    releaseRoomShell(new THREE.Group());
    expect(resolveBakedProp('demopart:Kitchen:2')?.node).toBe(first.workdesk);
  });
});

/**
 * The room components filter their obstacle scans with `isBakedNode`: a prop the
 * furniture layer draws must not also act as scenery, or a prop somebody deleted
 * would keep blocking the room through the immutable GLB.
 */
describe('roomShellRegistry isBakedNode', () => {
  afterEach(() => {
    if (registered) releaseRoomShell(registered);
    registered = null;
  });

  /** A prop whose own mesh sits one level under the baked node. */
  function makeNestedShell() {
    const root = new THREE.Group();
    const desk = new THREE.Group();
    desk.name = 'Workdesk';
    const deskTop = new THREE.Mesh(new THREE.BoxGeometry(1.2, 0.05, 0.6));
    deskTop.name = 'Workdesk_top';
    desk.add(deskTop);
    const chair = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.9, 0.5));
    chair.name = 'Chair';
    root.add(desk, chair);
    return { root, desk, deskTop, chair };
  }

  it('烘焙节点及其内部网格都算烘焙，其它家具不算', () => {
    const { root, desk, deskTop, chair } = makeNestedShell();
    register('Kitchen', root);
    setBakedProps('Kitchen', ['0']);

    expect(isBakedNode(desk)).toBe(true);
    expect(isBakedNode(deskTop)).toBe(true);    // 内部网格也算，障碍扫描要跳过它
    expect(isBakedNode(chair)).toBe(false);
    expect(isBakedNode(root)).toBe(false);      // 外壳根节点本身不是家具
    expect(isBakedNode(null)).toBe(false);
  });

  it('未登记外壳、或该 locator 解析不到节点时都不算', () => {
    const { root, desk, chair } = makeNestedShell();
    expect(isBakedNode(desk)).toBe(false);

    register('Kitchen', root);
    setBakedProps('Kitchen', ['9']);            // 越界，解析不到
    expect(isBakedNode(desk)).toBe(false);
    expect(isBakedNode(chair)).toBe(false);

    releaseRoomShell(root);
    registered = null;
    expect(isBakedNode(desk)).toBe(false);
  });

  it('释放后不再报告为烘焙节点', () => {
    const { root, desk } = makeNestedShell();
    register('Kitchen', root);
    setBakedProps('Kitchen', ['0']);
    expect(isBakedNode(desk)).toBe(true);

    releaseRoomShell(root);
    registered = null;
    expect(isBakedNode(desk)).toBe(false);
  });
});

describe('roomShellRegistry bakedRevision', () => {
  afterEach(() => {
    if (registered) releaseRoomShell(registered);
    registered = null;
  });

  it('每次下发烘焙集合都递增，登记/释放本身不递增', () => {
    const { root } = makeShell();
    register('Kitchen', root);
    const before = getRoomShell()?.bakedRevision;

    setBakedProps('Kitchen', ['2']);
    const afterFirst = getRoomShell()?.bakedRevision;
    expect(afterFirst).toBe((before ?? 0) + 1);

    setBakedProps('Kitchen', ['2', '3']);
    expect(getRoomShell()?.bakedRevision).toBe((afterFirst ?? 0) + 1);
  });
});

/**
 * Two facts the wiring depends on, both of which would make the feature silently
 * do nothing: the planner knows a preset room by its scene row id
 * (`demo-<demoId>`, see `scripts/migrate.py`) while locators carry the bare
 * `<demoId>`, and `sync_full` is sent before the room GLB finishes downloading.
 */
describe('roomShellRegistry 预设房间的 id 与到达顺序', () => {
  it('外壳按 demo-<id> 登记时仍能绑定 <id> 的 locator', () => {
    const { root, workdesk } = makeShell();
    expect(demoSceneId('demo-Bedroom_girl')).toBe('Bedroom_girl');   // 与 Unity SceneMatches 一致
    expect(demoSceneId('Bedroom_girl')).toBe('Bedroom_girl');
    expect(demoSceneId('ai_empty_room')).toBe('ai_empty_room');
    expect(demoSceneId(undefined)).toBe('');

    register('demo-Bedroom_girl', root);        // ScanRoom 拿到的是 Scene.id
    setBakedProps('Bedroom_girl', ['2']);       // 服务端下发的是 demoId
    expect(workdesk.visible).toBe(false);
    expect(bakedHiddenCount()).toBe(1);
    expect(resolveBakedProp('demopart:Bedroom_girl:2')?.node).toBe(workdesk);
  });

  it('快照先到、外壳后到时依然生效', () => {
    const { root, workdesk } = makeShell();
    setBakedProps('Kitchen', ['2']);            // 模型还在下载
    expect(bakedHiddenCount()).toBe(0);

    register('demo-Kitchen', root);             // 模型到位
    expect(workdesk.visible).toBe(false);
    expect(bakedHiddenCount()).toBe(1);
  });

  it('重挂载（释放后重新登记）不会丢掉已下发的集合', () => {
    const { root, workdesk } = makeShell();
    register('demo-Kitchen', root);
    setBakedProps('Kitchen', ['2']);
    releaseRoomShell(root);

    register('demo-Kitchen', root);
    expect(workdesk.visible).toBe(false);
  });

  it('别的房间的快照不会绑到当前外壳上', () => {
    const { root, workdesk } = makeShell();
    register('demo-Kitchen', root);
    setBakedProps('Bathroom_downstairs', ['2']);
    expect(workdesk.visible).toBe(true);
    expect(bakedHiddenCount()).toBe(0);
  });

  /**
   * 把快照记在外壳之外，就必须有人负责在退房时忘掉它 —— 否则一个已经离开
   * 的协作房间会继续描述下一个外壳。`useCollabSync` 在开局、断线、卸载三个
   * 清理点都会调用 `forgetBakedProps()`，与 `clearPoses()` 同一时机。
   */
  it('退房后旧快照不再藏掉下一个外壳的家具', () => {
    const stale = makeShell();
    register('demo-Kitchen', stale.root);
    setBakedProps('Kitchen', ['2']);
    expect(stale.workdesk.visible).toBe(false);
    releaseRoomShell(stale.root);
    registered = null;

    // 先证明「留着快照」的确会绑到下一个外壳上，再证明忘掉它就解除了。
    const carried = makeShell();
    register('demo-Kitchen', carried.root);
    expect(carried.workdesk.visible).toBe(false);
    releaseRoomShell(carried.root);

    forgetBakedProps();                          // 退房 / 断线 / 卸载
    const fresh = makeShell();
    register('demo-Kitchen', fresh.root);
    expect(fresh.workdesk.visible).toBe(true);
    expect(bakedHiddenCount()).toBe(0);
    expect(resolveBakedProp('demopart:Kitchen:2')?.node).toBe(fresh.workdesk);
  });
});
