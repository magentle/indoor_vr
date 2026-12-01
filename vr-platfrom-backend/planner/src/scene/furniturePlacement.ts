import * as THREE from 'three';
import type { FurnitureProperties, PlacedFurniture } from '../types';
import { defaultProperties } from './furnitureProperties';
import { isDemoPrefab } from './roomShellRegistry';

export type GroundPosition = [number, number, number];
export type FurnitureSize = [number, number, number];

export interface PlacementObstacle {
  id?: string;
  position: GroundPosition;
  size: FurnitureSize;
  rotation?: [number, number, number];
}

export interface PlacementResult {
  position: GroundPosition;
  valid: boolean;
}

export interface FindPlacementOptions {
  items: PlacedFurniture[];
  roomWidth: number;
  roomDepth: number;
  size?: FurnitureSize;
  yaw?: number;
  preferred?: GroundPosition;
  obstacles?: PlacementObstacle[];
  excludeId?: string;
  clearance?: number;
  step?: number;
}

export const DEFAULT_FURNITURE_SIZE: FurnitureSize = [0.8, 0.8, 0.8];
const WALL_MARGIN = 0.05;
const DEFAULT_CLEARANCE = 0.08;
const EPSILON = 1e-6;

export function rotatedFootprint(size: FurnitureSize, yaw: number) {
  const cos = Math.abs(Math.cos(yaw));
  const sin = Math.abs(Math.sin(yaw));
  return {
    width: cos * size[0] + sin * size[2],
    depth: sin * size[0] + cos * size[2],
  };
}

export function clampGroundPosition(
  position: GroundPosition,
  size: FurnitureSize,
  yaw: number,
  roomWidth: number,
  roomDepth: number,
): GroundPosition {
  const footprint = rotatedFootprint(size, yaw);
  const limitX = Math.max(0, roomWidth / 2 - footprint.width / 2 - WALL_MARGIN);
  const limitZ = Math.max(0, roomDepth / 2 - footprint.depth / 2 - WALL_MARGIN);
  const x = THREE.MathUtils.clamp(position[0], -limitX, limitX);
  const z = THREE.MathUtils.clamp(position[2], -limitZ, limitZ);
  return [
    Math.abs(x) <= EPSILON ? 0 : x,
    0,
    Math.abs(z) <= EPSILON ? 0 : z,
  ];
}

function sameGroundPosition(a: GroundPosition, b: GroundPosition) {
  return Math.abs(a[0] - b[0]) <= EPSILON && Math.abs(a[2] - b[2]) <= EPSILON;
}

function overlapsBox(
  position: GroundPosition,
  footprint: { width: number; depth: number },
  otherPosition: GroundPosition,
  otherFootprint: { width: number; depth: number },
  clearance: number,
) {
  return (
    Math.abs(position[0] - otherPosition[0])
      < (footprint.width + otherFootprint.width) / 2 + clearance
    && Math.abs(position[2] - otherPosition[2])
      < (footprint.depth + otherFootprint.depth) / 2 + clearance
  );
}

export function isGroundPlacementValid(
  position: GroundPosition,
  size: FurnitureSize,
  yaw: number,
  roomWidth: number,
  roomDepth: number,
  items: PlacedFurniture[],
  obstacles: PlacementObstacle[] = [],
  excludeId?: string,
  clearance = DEFAULT_CLEARANCE,
) {
  const grounded: GroundPosition = [position[0], 0, position[2]];
  const footprint = rotatedFootprint(size, yaw);
  if (
    footprint.width > Math.max(0, roomWidth - WALL_MARGIN * 2) + EPSILON
    || footprint.depth > Math.max(0, roomDepth - WALL_MARGIN * 2) + EPSILON
  ) return false;
  const clamped = clampGroundPosition(
    grounded,
    size,
    yaw,
    roomWidth,
    roomDepth,
  );
  if (!sameGroundPosition(grounded, clamped)) return false;

  for (const item of items) {
    const itemId = item.objectId || item.instanceId;
    if (item.instanceId === excludeId || itemId === excludeId) continue;
    const otherSize = item.size || DEFAULT_FURNITURE_SIZE;
    const otherFootprint = rotatedFootprint(otherSize, item.rotation?.[1] || 0);
    if (
      overlapsBox(
        grounded,
        footprint,
        [item.position[0], 0, item.position[2]],
        otherFootprint,
        clearance,
      )
    ) return false;
  }

  for (const obstacle of obstacles) {
    if (obstacle.id && obstacle.id === excludeId) continue;
    const otherFootprint = rotatedFootprint(
      obstacle.size,
      obstacle.rotation?.[1] || 0,
    );
    if (
      overlapsBox(
        grounded,
        footprint,
        [obstacle.position[0], 0, obstacle.position[2]],
        otherFootprint,
        clearance,
      )
    ) return false;
  }
  return true;
}

function candidateKey(position: GroundPosition) {
  return `${position[0].toFixed(4)}:${position[2].toFixed(4)}`;
}

/**
 * Find the closest valid ground position using a deterministic centre-out grid.
 * If the room has no valid position, return a stable clamped fallback with
 * `valid=false` so callers can keep the previous transform or notify the user.
 */
export function findGroundPlacement({
  items,
  roomWidth,
  roomDepth,
  size = DEFAULT_FURNITURE_SIZE,
  yaw = 0,
  preferred = [0, 0, 0],
  obstacles = [],
  excludeId,
  clearance = DEFAULT_CLEARANCE,
  step,
}: FindPlacementOptions): PlacementResult {
  const fallback = clampGroundPosition(
    preferred,
    size,
    yaw,
    roomWidth,
    roomDepth,
  );
  if (
    isGroundPlacementValid(
      fallback,
      size,
      yaw,
      roomWidth,
      roomDepth,
      items,
      obstacles,
      excludeId,
      clearance,
    )
  ) return { position: fallback, valid: true };

  const footprint = rotatedFootprint(size, yaw);
  const minX = -Math.max(0, roomWidth / 2 - footprint.width / 2 - WALL_MARGIN);
  const maxX = -minX;
  const minZ = -Math.max(0, roomDepth / 2 - footprint.depth / 2 - WALL_MARGIN);
  const maxZ = -minZ;
  const area = Math.max(0.01, (maxX - minX) * (maxZ - minZ));
  const gridStep = Math.max(
    step || 0.4,
    Math.sqrt(area / 12000),
  );
  const candidates: GroundPosition[] = [[0, 0, 0]];

  for (let x = minX; x <= maxX + EPSILON; x += gridStep) {
    for (let z = minZ; z <= maxZ + EPSILON; z += gridStep) {
      candidates.push([
        Number(x.toFixed(4)),
        0,
        Number(z.toFixed(4)),
      ]);
    }
  }

  const seen = new Set<string>();
  candidates.sort((a, b) => {
    const distanceA = (a[0] - fallback[0]) ** 2 + (a[2] - fallback[2]) ** 2;
    const distanceB = (b[0] - fallback[0]) ** 2 + (b[2] - fallback[2]) ** 2;
    if (Math.abs(distanceA - distanceB) > EPSILON) return distanceA - distanceB;
    if (Math.abs(a[0] - b[0]) > EPSILON) return a[0] - b[0];
    return a[2] - b[2];
  });

  for (const candidate of candidates) {
    const grounded = clampGroundPosition(
      candidate,
      size,
      yaw,
      roomWidth,
      roomDepth,
    );
    const key = candidateKey(grounded);
    if (seen.has(key)) continue;
    seen.add(key);
    if (
      isGroundPlacementValid(
        grounded,
        size,
        yaw,
        roomWidth,
        roomDepth,
        items,
        obstacles,
        excludeId,
        clearance,
      )
    ) return { position: grounded, valid: true };
  }

  return { position: fallback, valid: false };
}

export function storeObstaclesToPlacement(
  obstacles: Array<{ id: string; x: number; y: number; z: number; w: number; h: number; d: number }>,
): PlacementObstacle[] {
  return obstacles.map((obstacle) => ({
    id: obstacle.id,
    position: [obstacle.x, 0, obstacle.z],
    size: [obstacle.w, obstacle.h, obstacle.d],
  }));
}

/** Deterministic placement used by every Planner furniture creation entry point. */
export function findGroundSpawnPosition(
  items: PlacedFurniture[],
  roomWidth: number,
  roomDepth: number,
  size: FurnitureSize = DEFAULT_FURNITURE_SIZE,
  yaw = 0,
  obstacles: PlacementObstacle[] = [],
): GroundPosition {
  return findGroundPlacement({
    items,
    roomWidth,
    roomDepth,
    size,
    yaw,
    obstacles,
  }).position;
}

/* ==================== 吸顶感知的放置（原 indoor-3d-planner 方案） ==================== */

export interface RoomBounds {
  width: number;
  depth: number;
  height: number;
}

export interface CollisionBox {
  position: GroundPosition;
  size: FurnitureSize;
  rotation?: [number, number, number];
}

const CEILING_CATEGORY_PATTERN = /lamp|light|chandelier|pendant|sconce/i;
const CEILING_EXCEPTION_PATTERN = /floor/i;

/** 灯具类家具自动吸附天花板，落地灯（floor lamp）除外。 */
export function isCeilingCategory(categoryName?: string): boolean {
  const name = (categoryName || '').toLowerCase();
  if (!name) return false;
  return CEILING_CATEGORY_PATTERN.test(name) && !CEILING_EXCEPTION_PATTERN.test(name);
}

/**
 * 新放置家具的初始属性。
 *
 * 位置由 `findValidPlacement` 按类别吸顶算出，属性必须跟着一起吸顶：若留默认的
 * `free + gravity`，第一次点击（指针抬起会走 `commitDrag`）就会让
 * `constrainFurniture` 把它按回地面，看起来像「点一下就掉下来」。
 */
export function placementProperties(
  item: { category?: { category?: string } },
): FurnitureProperties {
  return isCeilingCategory(item.category?.category)
    ? { ...defaultProperties, attachment: 'ceiling', gravity: false }
    : { ...defaultProperties };
}

/**
 * 家具是否吸顶：以「顶部贴近房高」判定，拖拽与放置共用同一规则，
 * 保证新放置的吸顶灯和已被拖到天花板的家具行为一致。
 */
export function isCeilingAnchorAt(positionY: number, roomHeight: number): boolean {
  return positionY >= roomHeight - 0.5;
}

function rotAwareExtents(w: number, d: number, rotY: number) {
  const cos = Math.abs(Math.cos(rotY));
  const sin = Math.abs(Math.sin(rotY));
  return { wX: cos * w + sin * d, wZ: sin * w + cos * d };
}

/**
 * 检查候选位置是否与已有物品、障碍物、房间边界发生碰撞。
 * 吸顶物品的 Y 中心在 posY - h/2，地面物品在 posY + h/2。
 */
export function hasPlacementCollision(
  cx: number,
  cy: number,
  cz: number,
  size: FurnitureSize,
  isCeiling: boolean,
  room: RoomBounds,
  existingItems: readonly CollisionBox[],
  staticObstacles: readonly CollisionBox[],
): boolean {
  const [w, h, d] = size;
  const { wX, wZ } = rotAwareExtents(w, d, 0); // 新放置物品默认 rotation=0

  const halfW = room.width / 2;
  const halfD = room.depth / 2;
  if (
    cx - wX / 2 < -halfW + WALL_MARGIN ||
    cx + wX / 2 > halfW - WALL_MARGIN ||
    cz - wZ / 2 < -halfD + WALL_MARGIN ||
    cz + wZ / 2 > halfD - WALL_MARGIN
  ) {
    return true;
  }

  const newCenterY = isCeiling ? cy - h / 2 : cy + h / 2;

  for (const item of existingItems) {
    const [ix, iy, iz] = item.position;
    const [iw, ih, id] = item.size;
    const iRotY = item.rotation ? item.rotation[1] : 0;

    const otherCenterY = isCeilingAnchorAt(iy, room.height) ? iy - ih / 2 : iy + ih / 2;

    if (Math.abs(newCenterY - otherCenterY) >= (h + ih) / 2) continue;

    const otherExtents = rotAwareExtents(iw, id, iRotY);
    if (
      Math.abs(cx - ix) < (wX + otherExtents.wX) / 2 &&
      Math.abs(cz - iz) < (wZ + otherExtents.wZ) / 2
    ) {
      return true;
    }
  }

  for (const obs of staticObstacles) {
    const obsH = obs.size[1] || room.height;
    const obsCenterY = obs.size[1] ? obs.position[1] : 0;

    if (Math.abs(newCenterY - obsCenterY) >= (h + obsH) / 2) continue;

    if (
      Math.abs(cx - obs.position[0]) < (wX + obs.size[0]) / 2 &&
      Math.abs(cz - obs.position[2]) < (wZ + obs.size[2]) / 2
    ) {
      return true;
    }
  }

  return false;
}

/**
 * 在房间内找一个不碰撞的空位放置家具（含吸顶）。
 *
 * 优先尝试房间正中，再从中心向外按网格扩散，返回第一个合法坐标；
 * 房间已满时回退到中心附近的小随机偏移。
 */
export function findValidPlacement(
  furnitureSize: FurnitureSize,
  isCeiling: boolean,
  room: RoomBounds,
  existingItems: readonly CollisionBox[],
  staticObstacles: readonly CollisionBox[],
  stepSize = 0.4,
): GroundPosition {
  const [fw, fh, fd] = furnitureSize;
  const { wX, wZ } = rotAwareExtents(fw, fd, 0);
  const halfW = room.width / 2;
  const halfD = room.depth / 2;
  const y = isCeiling ? room.height - fh : 0;

  if (!hasPlacementCollision(0, y, 0, furnitureSize, isCeiling, room, existingItems, staticObstacles)) {
    return [0, y, 0];
  }

  const candidates: Array<[number, number]> = [];
  const startX = -halfW + wX / 2;
  const endX = halfW - wX / 2;
  const startZ = -halfD + wZ / 2;
  const endZ = halfD - wZ / 2;

  for (let x = startX; x <= endX; x += stepSize) {
    for (let z = startZ; z <= endZ; z += stepSize) {
      candidates.push([x, z]);
    }
  }
  candidates.sort((a, b) => a[0] ** 2 + a[1] ** 2 - (b[0] ** 2 + b[1] ** 2));

  for (const [x, z] of candidates) {
    if (!hasPlacementCollision(x, y, z, furnitureSize, isCeiling, room, existingItems, staticObstacles)) {
      return [Number(x.toFixed(4)), y, Number(z.toFixed(4))];
    }
  }

  return [
    Number((Math.random() - 0.5).toFixed(4)),
    y,
    Number((Math.random() - 0.5).toFixed(4)),
  ];
}

/**
 * 根据家具类别计算合法放置位置，封装吸顶判断，供 AddPanel / RecommendPanel
 * 与 store 的复制功能复用，避免随机位置导致穿模。
 *
 * 新家具真实尺寸要等 AsyncModel 加载后才知晓，这里先用估算尺寸占位。
 */
export function computePlacementPosition(
  item: { category?: { category?: string } },
  room: RoomBounds,
  existingItems: readonly CollisionBox[],
  staticObstacles: readonly CollisionBox[],
  estimatedSize: FurnitureSize = [1.0, 1.0, 1.0],
): GroundPosition {
  return findValidPlacement(
    estimatedSize,
    isCeilingCategory(item.category?.category),
    room,
    existingItems,
    staticObstacles,
  );
}

/** 把已放置家具 / staticObstacles 转成碰撞盒，供上面两个函数使用。 */
export function toCollisionBoxes(
  items: ReadonlyArray<{ position: GroundPosition; size?: FurnitureSize; rotation?: [number, number, number] }>,
): CollisionBox[] {
  return items.map((item) => ({
    position: item.position,
    size: item.size || DEFAULT_FURNITURE_SIZE,
    rotation: item.rotation,
  }));
}

/* ==================== 拖拽判定 / 距离线（统一探针） ==================== */

/**
 * 碰撞盒的竖直锚点约定。
 *
 * 这套约定原先散在 DraggableFurniture 里手写了三遍（自身盒一次、对方盒一次、
 * 障碍物又一次），锚点含义只能靠注释猜。收敛成枚举后三种情形一眼可辨：
 * - `floor` / `prop`：`position[1]` 是盒底，中心 = y + h/2
 * - `ceiling`：`position[1]` 是盒顶，中心 = y - h/2
 * - `center`：`position[1]` 本身就是中心（扫描出的障碍物是 Box3 结果）
 */
export type VerticalAnchor = 'floor' | 'ceiling' | 'prop' | 'center';

/** 一次探测的包围盒：被拖拽的那件家具当前的姿态。 */
export interface DragBox {
  position: GroundPosition;
  size: FurnitureSize;
  rotationY: number;
  anchor: VerticalAnchor;
}

/** 房间里任何一个「实心」的东西：一件家具行，或一处扫描出的固定物。 */
export interface SolidBox extends DragBox {
  id: string;
}

/** 探针到最近实体的四向净距，单位米；以房间四壁为基线。 */
export interface Clearances {
  left: number;
  right: number;
  back: number;
  front: number;
}

export function collisionCenterY(
  originY: number,
  size: FurnitureSize,
  anchor: VerticalAnchor,
): number {
  if (anchor === 'center') return originY;
  return anchor === 'ceiling' ? originY - size[1] / 2 : originY + size[1] / 2;
}

/**
 * 一件**别的**家具的锚点。
 *
 * 预设家具（`demopart:` 定位器）自带坐标系、恒为底锚，不能走吸顶启发式——
 * 否则一件高处的挂柜会被 `isCeilingAnchorAt` 误判成吸顶家具，中心 Y 差出半个
 * 高度，竖直闸门随之判错。
 */
export function collisionAnchor(
  originY: number,
  roomHeight: number,
  isProp: boolean,
): VerticalAnchor {
  if (isProp) return 'prop';
  return isCeilingAnchorAt(originY, roomHeight) ? 'ceiling' : 'floor';
}

/** 家具行的身份键；与 store 的 upsert / update 用的是同一个键。 */
export function placementKey(item: {
  instanceId: string;
  objectId?: string;
}): string {
  return item.objectId || item.instanceId;
}

/**
 * 家具行 → 实体盒。
 *
 * 跳过尺寸未知的行：预设家具的尺寸要等 `DemoFurniture` 从外壳里量出来才报回来，
 * 在那之前 `size` 是 undefined，拿默认尺寸去判会得出一堆假碰撞。
 */
export function furnitureSolids(
  items: ReadonlyArray<PlacedFurniture>,
  roomHeight: number,
  excludeKey?: string,
): SolidBox[] {
  const solids: SolidBox[] = [];
  for (const item of items) {
    if (!item.size) continue;
    const id = placementKey(item);
    if (id === excludeKey) continue;
    solids.push({
      id,
      position: item.position,
      size: item.size,
      rotationY: item.rotation?.[1] ?? 0,
      anchor: collisionAnchor(
        item.position[1],
        roomHeight,
        isDemoPrefab(item.model_id),
      ),
    });
  }
  return solids;
}

/**
 * 扫描出的固定物 → 实体盒。
 *
 * 扫描用的是 `Box3`，所以 x/y/z 是**中心点**（`anchor: 'center'`），这与家具行
 * 「position 是锚点」的语义不同。`h` 缺失时按整间房高兜底、`y` 缺失时按地面，
 * 与重构前的内联循环一致。
 */
export function obstacleSolids(
  obstacles: ReadonlyArray<{
    id: string;
    x: number;
    y: number;
    z: number;
    w: number;
    h: number;
    d: number;
  }>,
  roomHeight: number,
): SolidBox[] {
  return obstacles.map((obstacle) => ({
    id: obstacle.id,
    position: [obstacle.x, obstacle.y || 0, obstacle.z],
    size: [obstacle.w, obstacle.h || roomHeight, obstacle.d],
    rotationY: 0,
    anchor: 'center',
  }));
}

/**
 * 碰撞判定与距离线的唯一实现。
 *
 * 一次遍历同时给出两件事：探针和哪些实体重叠、以及它到最近实体的四向净距。
 * 这两件事本来就是同一个判据——`left < aRight && right > aLeft` 与
 * `|ox - cx| < (oWx + wX) / 2` 代数等价——分开写迟早会漂移，合在一起才不会。
 *
 * 重叠发生时四根线一根都不收窄：探针就嵌在那个实体里，没有哪一侧还有「净距」
 * 可言。所以距离线天然就忽略自己压在下面的底座，而判定重叠只需要看
 * `overlapping` 是否非空。
 */
export function probeClearances(
  probe: DragBox,
  solids: readonly SolidBox[],
  room: RoomBounds,
): { clearances: Clearances; overlapping: string[] } {
  const footprint = rotatedFootprint(probe.size, probe.rotationY);
  const aLeft = probe.position[0] - footprint.width / 2;
  const aRight = probe.position[0] + footprint.width / 2;
  const aBack = probe.position[2] - footprint.depth / 2;
  const aFront = probe.position[2] + footprint.depth / 2;
  const probeCenterY = collisionCenterY(
    probe.position[1],
    probe.size,
    probe.anchor,
  );

  const clearances: Clearances = {
    left: aLeft + room.width / 2,
    right: room.width / 2 - aRight,
    back: aBack + room.depth / 2,
    front: room.depth / 2 - aFront,
  };
  const overlapping: string[] = [];

  for (const solid of solids) {
    // 竖直方向不重叠的实体既不挡路，也不收窄任何一根线。
    const otherCenterY = collisionCenterY(
      solid.position[1],
      solid.size,
      solid.anchor,
    );
    if (
      Math.abs(probeCenterY - otherCenterY)
      >= (probe.size[1] + solid.size[1]) / 2
    ) continue;

    const other = rotatedFootprint(solid.size, solid.rotationY);
    const left = solid.position[0] - other.width / 2;
    const right = solid.position[0] + other.width / 2;
    const back = solid.position[2] - other.depth / 2;
    const front = solid.position[2] + other.depth / 2;

    const spansX = left < aRight && right > aLeft;
    const spansZ = back < aFront && front > aBack;

    if (spansX && spansZ) {
      overlapping.push(solid.id);
      continue;
    }
    if (spansZ) {
      if (right <= aLeft) clearances.left = Math.min(clearances.left, aLeft - right);
      if (left >= aRight) clearances.right = Math.min(clearances.right, left - aRight);
    }
    if (spansX) {
      if (front <= aBack) clearances.back = Math.min(clearances.back, aBack - front);
      if (back >= aFront) clearances.front = Math.min(clearances.front, back - aFront);
    }
  }

  return { clearances, overlapping };
}

/**
 * 手势开始时快照「初始接触」，供 `isDragBlocked` 的 `exempt` 用。
 */
export function collectContacts(
  probe: DragBox,
  solids: readonly SolidBox[],
  room: RoomBounds,
): Set<string> {
  return new Set(probeClearances(probe, solids, room).overlapping);
}

/**
 * 拖拽判定：探针是否被挡住。
 *
 * `exempt` 是手势开始时快照的「初始接触」集合。预设家具（书架上的书、台面上的
 * 水壶）一开始就嵌在底座里，不豁免的话第一帧就判撞、手柄根本按不动——这正是
 * 当初给预设家具整个跳过碰撞的原因。豁免只在这一次手势内有效，松手后会在新
 * 位置重新快照，所以把书拖离书架之后就再也穿不过书架了。
 */
export function isDragBlocked(
  probe: DragBox,
  solids: readonly SolidBox[],
  room: RoomBounds,
  exempt?: ReadonlySet<string>,
): boolean {
  return probeClearances(probe, solids, room).overlapping.some(
    (id) => !exempt?.has(id),
  );
}
