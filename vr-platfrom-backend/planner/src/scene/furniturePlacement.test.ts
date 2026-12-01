import { describe, expect, it } from 'vitest';
import type { PlacedFurniture } from '../types';
import {
  clampGroundPosition,
  collisionAnchor,
  collisionCenterY,
  collectContacts,
  findGroundPlacement,
  furnitureSolids,
  isDragBlocked,
  isGroundPlacementValid,
  obstacleSolids,
  placementKey,
  placementProperties,
  probeClearances,
  rotatedFootprint,
  type DragBox,
  type SolidBox,
  type VerticalAnchor,
} from './furniturePlacement';

function item(
  instanceId: string,
  position: [number, number, number],
  size: [number, number, number] = [1, 1, 1],
): PlacedFurniture {
  return {
    instanceId,
    model_id: instanceId,
    image: '',
    category: {
      category: 'test',
      style: '',
      material: null,
      model_id: instanceId,
      theme: null,
    },
    position,
    size,
    rotation: [0, 0, 0],
  };
}

describe('furniturePlacement', () => {
  it('keeps every clamped position on the floor and inside the room', () => {
    expect(clampGroundPosition([99, 8, -99], [1, 1, 1], 0, 6, 4))
      .toEqual([2.45, 0, -1.45]);
  });

  it('uses the rotated footprint for room bounds', () => {
    const footprint = rotatedFootprint([2, 1, 1], Math.PI / 2);
    expect(footprint.width).toBeCloseTo(1);
    expect(footprint.depth).toBeCloseTo(2);
  });

  it('returns the same collision-free result for the same input', () => {
    const options = {
      items: [item('centre', [0, 0, 0])],
      roomWidth: 5,
      roomDepth: 5,
      size: [1, 1, 1] as [number, number, number],
      preferred: [0, 0, 0] as [number, number, number],
    };
    const first = findGroundPlacement(options);
    const second = findGroundPlacement(options);
    expect(first).toEqual(second);
    expect(first.valid).toBe(true);
    expect(first.position).not.toEqual([0, 0, 0]);
  });

  it('checks static obstacles as well as placed furniture', () => {
    expect(isGroundPlacementValid(
      [0, 0, 0],
      [1, 1, 1],
      0,
      5,
      5,
      [],
      [{ id: 'column', position: [0, 0, 0], size: [0.5, 2, 0.5] }],
    )).toBe(false);
  });

  it('gives ceiling categories a ceiling attachment so gravity cannot drop them', () => {
    // 位置是吸顶算出来的，属性也必须吸顶：留 free + gravity 的话，第一次点击
    // 落笔走 constrainFurniture 就会把它按回地面。
    expect(placementProperties({ category: { category: 'Pendant Light' } })).toEqual({
      gravity: false,
      upright: true,
      attachment: 'ceiling',
      wallSide: 'xMin',
    });
    expect(placementProperties({ category: { category: 'Floor Lamp' } }).attachment)
      .toBe('free');
    expect(placementProperties({ category: { category: 'Sofa' } }).attachment)
      .toBe('free');
  });

  it('returns a stable invalid fallback when the furniture cannot fit', () => {
    const result = findGroundPlacement({
      items: [],
      roomWidth: 0.7,
      roomDepth: 0.7,
      size: [1, 1, 1],
      preferred: [4, 0, -4],
    });
    expect(result).toEqual({ position: [0, 0, 0], valid: false });
  });
});

const ROOM = { width: 6, depth: 4, height: 2.8 };

function solid(
  id: string,
  position: [number, number, number],
  size: [number, number, number] = [1, 1, 1],
  anchor: VerticalAnchor = 'floor',
  rotationY = 0,
): SolidBox {
  return { id, position, size, anchor, rotationY };
}

function probe(
  position: [number, number, number],
  size: [number, number, number] = [1, 1, 1],
  anchor: VerticalAnchor = 'floor',
  rotationY = 0,
): DragBox {
  return { position, size, anchor, rotationY };
}

/**
 * 重构前 DraggableFurniture 里手写的那两段碰撞循环，逐字复刻。
 * 只用来钉住 probeClearances 与它等价：目录家具的拖拽行为必须逐字不变。
 */
function legacyOverlaps(
  p: DragBox,
  solids: SolidBox[],
  roomHeight: number,
): boolean {
  const ownCenterY = p.anchor === 'ceiling'
    ? p.position[1] - p.size[1] / 2
    : p.position[1] + p.size[1] / 2;
  const wX = Math.abs(Math.cos(p.rotationY) * p.size[0])
    + Math.abs(Math.sin(p.rotationY) * p.size[2]);
  const wZ = Math.abs(Math.sin(p.rotationY) * p.size[0])
    + Math.abs(Math.cos(p.rotationY) * p.size[2]);

  return solids.some((other) => {
    const isOtherCeiling = other.position[1] >= roomHeight - 0.5;
    const otherCenterY = isOtherCeiling
      ? other.position[1] - other.size[1] / 2
      : other.position[1] + other.size[1] / 2;
    if (Math.abs(ownCenterY - otherCenterY) >= (p.size[1] + other.size[1]) / 2) {
      return false;
    }

    const oRotY = other.rotationY;
    const oWx = Math.abs(Math.cos(oRotY) * other.size[0])
      + Math.abs(Math.sin(oRotY) * other.size[2]);
    const oWz = Math.abs(Math.sin(oRotY) * other.size[0])
      + Math.abs(Math.cos(oRotY) * other.size[2]);

    return Math.abs(p.position[0] - other.position[0]) < (wX + oWx) / 2
      && Math.abs(p.position[2] - other.position[2]) < (wZ + oWz) / 2;
  });
}

describe('drag collision probe', () => {
  it('derives the box centre from the anchor', () => {
    expect(collisionCenterY(2.4, [0.2, 0.2, 0.2], 'prop')).toBeCloseTo(2.5);
    expect(collisionCenterY(2.4, [0.2, 0.2, 0.2], 'floor')).toBeCloseTo(2.5);
    expect(collisionCenterY(2.4, [0.2, 0.2, 0.2], 'ceiling')).toBeCloseTo(2.3);
    // 扫描出的固定物，position 本身就是中心。
    expect(collisionCenterY(2.4, [0.2, 0.2, 0.2], 'center')).toBeCloseTo(2.4);
  });

  it('anchors presets at the bottom even high up', () => {
    // 一件 2.4 m 高的挂柜不是吸顶家具：过启发式会把它算成 y - h/2。
    expect(collisionAnchor(2.4, 2.8, true)).toBe('prop');
    expect(collisionAnchor(2.4, 2.8, false)).toBe('ceiling');
    expect(collisionAnchor(0.5, 2.8, false)).toBe('floor');
  });

  it('measures the room walls when nothing is near', () => {
    const { clearances, overlapping } = probeClearances(probe([0, 0, 0]), [], ROOM);
    expect(overlapping).toEqual([]);
    expect(clearances).toEqual({ left: 2.5, right: 2.5, back: 1.5, front: 1.5 });
  });

  it('narrows only the side a solid stands off from', () => {
    const { clearances, overlapping } = probeClearances(
      probe([0, 0, 0]),
      [solid('left', [-2, 0, 0])],
      ROOM,
    );
    expect(overlapping).toEqual([]);
    expect(clearances).toEqual({ left: 1, right: 2.5, back: 1.5, front: 1.5 });
  });

  it('reports a zero clearance for a solid that only touches', () => {
    const { clearances, overlapping } = probeClearances(
      probe([0, 0, 0]),
      [solid('touch', [-1, 0, 0])],
      ROOM,
    );
    // 相切不算重叠，但净距是 0——线读作 0.00 m 是对的。
    expect(overlapping).toEqual([]);
    expect(clearances.left).toBe(0);
  });

  it('reports an overlap instead of shrinking any line', () => {
    // 探针嵌在实体里时没有哪一侧还有净距，四根线都保持到墙的距离。
    const { clearances, overlapping } = probeClearances(
      probe([0, 0, 0]),
      [solid('under', [-0.3, 0, 0])],
      ROOM,
    );
    expect(overlapping).toEqual(['under']);
    expect(clearances).toEqual({ left: 2.5, right: 2.5, back: 1.5, front: 1.5 });
  });

  it('ignores a solid the probe clears vertically', () => {
    const { clearances, overlapping } = probeClearances(
      probe([-0.3, 2, 0], [1, 1, 1], 'prop'),
      [solid('under', [-0.3, 0, 0])],
      ROOM,
    );
    // 探针抬到 2 m（底锚 → 中心 2.5 m），地面那件中心只有 0.5 m，
    // 竖直闸门直接跳过：既不挡路，也不收窄任何一根线。
    expect(overlapping).toEqual([]);
    expect(clearances.left).toBeCloseTo(2.2);
    expect(clearances.right).toBeCloseTo(2.8);
    expect(clearances.back).toBeCloseTo(1.5);
    expect(clearances.front).toBeCloseTo(1.5);
  });

  it('rotates the probe footprint', () => {
    // 探针 2×1 转 90° 后footprint 变成 1×2，横向不再够到左边的实体。
    const aside = [solid('side', [-1.2, 0, 0])];
    expect(
      probeClearances(probe([0, 0, 0], [2, 1, 1], 'floor', Math.PI / 2), aside, ROOM)
        .overlapping,
    ).toEqual([]);
    expect(
      probeClearances(probe([0, 0, 0], [2, 1, 1], 'floor', 0), aside, ROOM)
        .overlapping,
    ).toEqual(['side']);
  });

  it('agrees with the inline predicate it replaces', () => {
    const solids = [
      solid('a', [0.6, 0, 0.2]),
      solid('b', [-1.4, 0, -0.7]),
      solid('c', [0.2, 2.4, 0.1], [0.6, 0.4, 0.6]),
      solid('d', [1.2, 0.4, 0.9], [0.8, 0.8, 0.8]),
    ];
    for (let x = -3; x <= 3; x += 0.5) {
      for (let z = -2; z <= 2; z += 0.5) {
        for (const rotationY of [0, Math.PI / 4, Math.PI / 2]) {
          const p = probe([x, 0, z], [1, 1, 1], 'floor', rotationY);
          expect(probeClearances(p, solids, ROOM).overlapping.length > 0)
            .toBe(legacyOverlaps(p, solids, ROOM.height));
        }
      }
    }
  });

  it('blocks a book resting on its shelf until the gesture exempts it', () => {
    // 书架台面 0.6 m，书压在它上面并略微陷入——烘焙场景里很常见。
    const shelf = solid('shelf', [0, 0, 0], [1, 0.6, 1], 'prop');
    const book = probe([0, 0.55, 0], [0.3, 0.3, 0.2], 'prop');

    // 这正是当初整个跳过预设家具碰撞的原因：不豁免就是按住不动。
    expect(isDragBlocked(book, [shelf], ROOM)).toBe(true);

    const exempt = collectContacts(book, [shelf], ROOM);
    expect(exempt).toEqual(new Set(['shelf']));
    expect(isDragBlocked({ ...book, position: [0.1, 0.55, 0] }, [shelf], ROOM, exempt))
      .toBe(false);
    expect(isDragBlocked({ ...book, position: [0, 0.5, 0] }, [shelf], ROOM, exempt))
      .toBe(false);
  });

  it('still blocks a contact that appeared after the gesture started', () => {
    const shelf = solid('shelf', [0, 0, 0], [1, 0.6, 1], 'prop');
    const cabinet = solid('cabinet', [1.4, 0, 0], [0.6, 0.6, 0.6], 'prop');
    const book = probe([0, 0.55, 0], [0.3, 0.3, 0.2], 'prop');
    const exempt = collectContacts(book, [shelf], ROOM);

    expect(isDragBlocked({ ...book, position: [1.35, 0.55, 0] }, [shelf, cabinet], ROOM, exempt))
      .toBe(true);
  });

  it('reads a scanned obstacle as a centre-anchored box', () => {
    const chimney = solid('chimney', [0, 1, 0], [1, 2, 1], 'center');
    expect(
      probeClearances(probe([0.3, 0.6, 0], [0.5, 0.5, 0.5], 'prop'), [chimney], ROOM)
        .overlapping,
    ).toEqual(['chimney']);
    expect(
      probeClearances(probe([0.3, 3, 0], [0.5, 0.5, 0.5], 'prop'), [chimney], ROOM)
        .overlapping,
    ).toEqual([]);
  });

  it('keys a placed row by objectId so it survives the server echo', () => {
    expect(placementKey({ instanceId: 'local-1' })).toBe('local-1');
    expect(placementKey({ instanceId: 'local-1', objectId: 'server-1' }))
      .toBe('server-1');
  });

  it('skips rows whose size is not known yet and keys the rest', () => {
    const unknown = { ...item('pending', [0, 0, 0]), size: undefined };
    const solids = furnitureSolids([unknown, item('ready', [1, 0, 1])], 2.8);
    expect(solids.map((s) => s.id)).toEqual(['ready']);
    expect(solids[0].anchor).toBe('floor');
    expect(furnitureSolids([item('ready', [1, 0, 1])], 2.8, 'ready')).toEqual([]);
  });

  it('anchors a preset row at the bottom and a catalogue row by height', () => {
    const preset = { ...item('prop', [0, 2.4, 0]), model_id: 'demopart:Room:0.1' };
    expect(furnitureSolids([preset], 2.8)[0].anchor).toBe('prop');
    expect(furnitureSolids([item('lamp', [0, 2.4, 0])], 2.8)[0].anchor).toBe('ceiling');
    // 预设家具没有 rot 时不该炸。
    expect(furnitureSolids([preset], 2.8)[0].rotationY).toBe(0);
  });

  it('falls back to the room height for an obstacle with no measured height', () => {
    const [flat] = obstacleSolids(
      [{ id: 'rug', x: 1, y: 0, z: 2, w: 2, h: 0, d: 2 }],
      2.8,
    );
    expect(flat.anchor).toBe('center');
    expect(flat.size).toEqual([2, 2.8, 2]);
    expect(flat.position).toEqual([1, 0, 2]);
  });
});
