import { useRef, useState, useCallback, useEffect, useMemo, memo } from 'react';
import { useThree } from '@react-three/fiber';
import { useDrag } from '@use-gesture/react';
import { useCursor, Edges, Line, Html, Billboard } from '@react-three/drei';
import * as THREE from 'three';
import useStore, { type StaticObstacle } from '../store/useStore';
import type { FurnitureProperties, PlacedFurniture } from '../types';
import AsyncModel from './AsyncModel';
import FurnitureSpotLight from './FurnitureSpotLight';
import DemoFurniture from './DemoFurniture';
import FurnitureOverlapHint from './FurnitureOverlapHint';
import { isDemoPrefab } from './roomShellRegistry';
import {
  collectContacts,
  furnitureSolids,
  isDragBlocked,
  obstacleSolids,
  probeClearances,
  rotatedFootprint,
  type DragBox,
  type SolidBox,
  type VerticalAnchor,
} from './furniturePlacement';
import {
  sendDragEnd,
  sendDragStart,
  sendDragUpdate,
} from '../hooks/useCollabSync';
import collabClient from '../api/collab';
import { applyFurnitureConstraints } from './commitFurniture';
import { defaultProperties } from './furnitureProperties';

const EMPTY_CONTACTS: ReadonlySet<string> = new Set();

/**
 * 未选中家具时订阅到的占位列表。
 *
 * 恒定引用，配合 selector 里的条件返回，让"别的家具移动"不会叫醒未选中的组件；
 * 选中时同一时刻也只有一个组件会跟着全量列表更新（距离线需要量到每一件家具）。
 */
const EMPTY_PLACED_ITEMS: readonly PlacedFurniture[] = [];

/**
 * 距离数字的层级范围。
 *
 * drei `Html` 挂在与画布同一层叠上下文里，默认范围会取到 100，比编辑面板
 * （z-40）、工具栏（z-50）还高，面板一展开数字就浮在上面。这里压到最低的
 * 一档：高于画布（auto/0），低于加载遮罩（z-20）和所有 UI 面板。
 */
const DISTANCE_LABEL_Z: [number, number] = [15, 0];

/** 显式悬浮：关掉重力，其余属性沿用家具自己的设置。 */
function withGravityOff(item: PlacedFurniture): PlacedFurniture {
  const properties: FurnitureProperties = {
    ...defaultProperties,
    ...item.properties,
    gravity: false,
  };
  return { ...item, properties };
}

/**
 * 房间里所有实心实体：家具行 + 扫描出的固定物。
 *
 * 碰撞判定和距离线共用这一份列表。距离线原先自己写了一遍同样的遍历，注释里
 * 承诺「线与碰撞判定一致」，靠的其实只是两段代码碰巧长得一样——现在是真的同一份。
 */
function buildSolids(
  items: readonly PlacedFurniture[],
  obstacles: readonly StaticObstacle[],
  roomHeight: number,
  excludeKey?: string,
): SolidBox[] {
  return [
    ...furnitureSolids(items, roomHeight, excludeKey),
    ...obstacleSolids(obstacles, roomHeight),
  ];
}

interface DraggableFurnitureProps {
  initialPosition?: [number, number, number];
  rotation?: [number, number, number];
  instanceId: string;
  model_id: string;
}

function DraggableFurniture({
  initialPosition = [0, 0, 0],
  rotation = [0, 0, 0],
  instanceId,
  model_id,
}: DraggableFurnitureProps) {
  // 记录旋转拖拽开始时的鼠标极角与模型朝向的偏差，防止点击圆盘边缘时产生瞬跳
  const rotateStartOffset = useRef(0);

  const groupRef = useRef<THREE.Group>(null);
  const modelRef = useRef<THREE.Group>(null);

  // 只订阅自己这一条，而不是整个家具数组。
  //
  // Zustand 用 Object.is 比较 selector 的返回值，而 upsertPlacedItem 只替换发生
  // 变化的那一个元素——所以别的家具移动时，这里的 find 返回的仍是同一个对象引用，
  // 本组件不会重渲染。这正是 React.memo 拦不到的那一半：memo 只作用于父组件传下来
  // 的 props，组件自己的 store 订阅必须从源头收窄。
  const selfItem = useStore((state) =>
    state.placedItems.find((item) => item.instanceId === instanceId),
  );
  const lightEnabled = selfItem?.properties?.lightEnabled ?? false;
  const { raycaster, camera } = useThree();

  const roomWidth = useStore((state) => state.roomWidth) || 6;
  const roomDepth = useStore((state) => state.roomDepth) || 6;
  const roomHeight = useStore((state) => state.roomHeight) || 2.8;
  // The furniture baked into the room model is solid to the drag collision, so
  // the distance lines have to measure against it as well.
  const staticObstacles = useStore((state) => state.staticObstacles);

  const halfWidth = roomWidth / 2;
  const halfDepth = roomDepth / 2;

  const [hovered, setHovered] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [hoverRotate, setHoverRotate] = useState(false);
  const [draggingRotate, setDraggingRotate] = useState(false);
  const [hoverHeight, setHoverHeight] = useState(false);
  const [draggingHeight, setDraggingHeight] = useState(false);

  const [modelSize, setModelSize] = useState<[number, number, number]>([
    1, 1, 1,
  ]);
  const dragOffset = useRef({ x: 0, y: 0, z: 0 });

  // 原始结构：livePos / liveRotY 用 useState，拖拽时每帧 setState
  const [livePos, setLivePos] =
    useState<[number, number, number]>(initialPosition);
  const [liveRotY, setLiveRotY] = useState<number>(rotation[1] || 0);

  // 拖拽引用，用于阻止远程同步在本地拖拽期间覆盖位置
  const draggingRef = useRef(false);
  // 手势被拒绝（家具被远端锁定）时置位，避免抬手时把无效位置回写并同步
  const blockedGesture = useRef(false);

  // A prop detached from a preset room shell: `model_id` is then a `demopart:`
  // locator, the geometry already sits in the loaded shell, and the baked pose is
  // a real coordinate instead of a floor placement.
  const keepsHeight = isDemoPrefab(model_id);

  // All clients use a bottom-centred furniture origin, including ceiling props.
  // Attachment moves the root by its rotated top; never offset the mesh again.
  const isCeilingAnchor = false;

  const modelOffsetY = isCeilingAnchor ? -modelSize[1] : 0;
  const boxOffsetY = isCeilingAnchor ? -modelSize[1] / 2 : modelSize[1] / 2;

  // 自身碰撞盒的竖直锚点。预设家具自带坐标系、恒为底锚；目录家具沿用冻结的吸顶
  // 判定——这和重构前 myCenterY 的算法一致，只是把约定写成了枚举。
  const selfAnchor: VerticalAnchor = keepsHeight
    ? 'prop'
    : isCeilingAnchor
      ? 'ceiling'
      : 'floor';

  // 外部数据同步（远程协作）
  useEffect(() => {
    // 本地拖拽期间跳过远程同步，防止远程数据覆盖当前拖拽位置
    if (draggingRef.current) return;
    setLivePos(initialPosition);
  }, [initialPosition]);
  useEffect(() => {
    if (draggingRef.current) return;
    setLiveRotY(rotation[1] || 0);
  }, [rotation[1]]);

  const setIsDragging = useStore((state) => state.setIsDragging);
  const updateItemPosition = useStore((state) => state.updateItemPosition);
  const updateItemSize = useStore((state) => state.updateItemSize);
  const updateItemRotation = useStore((state) => state.updateItemRotation);
  const selectedItemId = useStore((state) => state.selectedItemId);
  const setSelectedItemId = useStore((state) => state.setSelectedItemId);
  const isSelected = selectedItemId === instanceId;

  // 全量列表只有选中时才需要（距离线要量到房间里每一件家具）。未选中时返回恒定
  // 引用，别的家具怎么动都不会把本组件叫醒。
  const placedItems = useStore((state) =>
    isSelected ? state.placedItems : EMPTY_PLACED_ITEMS,
  );

  const planeRef = useRef(new THREE.Plane());
  const intersectRef = useRef(new THREE.Vector3());

  // --- 协作 ---
  const activeRoom = useStore((state) => state.activeRoom);
  const clientId = useStore((state) => state.clientId);
  const lockOwner = useStore((state) => state.lockedBy[instanceId]);
  // 从「自己这一条」取，而不是从全量列表取——全量列表在未选中时是空占位。
  const objectId = selfItem?.objectId || instanceId;

  // 手势开始时快照的「初始接触」集合。
  //
  // 预设家具（书架上的书、台面上的水壶）一开始就嵌在底座里，不豁免的话第一帧
  // 就判撞、手柄根本按不动——这正是当初让预设家具整个跳过碰撞的原因。目录家具
  // 恒为空集，于是它的拖拽行为与这次改动之前逐字一致。
  const contactsRef = useRef<ReadonlySet<string>>(EMPTY_CONTACTS);

  const roomBounds = useMemo(
    () => ({ width: roomWidth, depth: roomDepth, height: roomHeight }),
    [roomWidth, roomDepth, roomHeight],
  );

  // 渲染路径（距离线）用记忆化的一份。
  const solids = useMemo(
    () => buildSolids(placedItems, staticObstacles, roomHeight, objectId),
    [placedItems, staticObstacles, roomHeight, objectId],
  );

  const probeAt = (x: number, y: number, z: number): DragBox => ({
    position: [x, y, z],
    size: modelSize,
    rotationY: liveRotY,
    anchor: selfAnchor,
  });

  // 手势路径每次现取现建：useDrag 的闭包可能活过好几次渲染，直接读 store 才不
  // 会拿到过期的家具列表（重构前也是这么读 staticObstacles 的）。
  const liveSolids = () =>
    buildSolids(
      useStore.getState().placedItems,
      useStore.getState().staticObstacles,
      roomHeight,
      objectId,
    );

  const blocked = (probe: DragBox) =>
    isDragBlocked(probe, liveSolids(), roomBounds, contactsRef.current);

  const startContacts = () => {
    contactsRef.current = keepsHeight
      ? collectContacts(
          probeAt(livePos[0], livePos[1], livePos[2]),
          liveSolids(),
          roomBounds,
        )
      : EMPTY_CONTACTS;
  };

  const lockedByOther = Boolean(lockOwner && lockOwner !== clientId);
  // 被远端锁定的家具不允许本地改动
  const canEdit = activeRoom ? !lockedByOther : true;

  useCursor(hovered, 'grab', 'auto');
  useCursor(dragging, 'grabbing', 'auto');
  useCursor(hoverRotate, 'pointer', 'auto');
  useCursor(hoverHeight, 'ns-resize', 'auto');

  const handleModelLoad = useCallback(
    (size: [number, number, number]) => {
      setModelSize(size);
      updateItemSize(instanceId, size);
    },
    [instanceId, updateItemSize],
  );

  // ==================== 协作同步辅助 ====================
  const beginDrag = useCallback(() => {
    if (activeRoom) sendDragStart(objectId);
  }, [activeRoom, objectId]);

  const commitDrag = useCallback(
    (
      position: [number, number, number],
      rotY: number,
      options?: { preserveHeight?: boolean },
    ) => {
      const current = useStore
        .getState()
        .placedItems.find((item) => item.instanceId === instanceId);
      if (!current) return;
      // 高度手柄显式抬起的自由家具不能再让重力在落笔时把它按回支撑面：这里关掉
      // 重力，属性随 drag_update 一起同步，VR 端也会按悬浮处理。没动高度的手势
      // （水平拖动、旋转）仍然沿用家具原有的重力设置。
      const liftedByHandle =
        options?.preserveHeight &&
        (current.properties?.attachment ?? 'free') === 'free' &&
        Math.abs(position[1] - current.position[1]) > 1e-3;
      const constrained = liftedByHandle ? withGravityOff(current) : current;
      let result;
      try {
        result = applyFurnitureConstraints({
          ...constrained,
          position,
          rotation: [
            current.rotation?.[0] ?? 0,
            rotY,
            current.rotation?.[2] ?? 0,
          ],
        });
      } catch (error) {
        setLivePos(current.position);
        setLiveRotY(current.rotation?.[1] ?? 0);
        sendDragEnd(objectId);
        console.warn(error);
        return;
      }
      setLivePos(result.position);
      setLiveRotY(result.rotation[1]);
      if (activeRoom) {
        sendDragUpdate(
          objectId,
          {
            x: result.position[0],
            y: result.position[1],
            z: result.position[2],
          },
          {
            x: result.rotation[0],
            y: result.rotation[1],
            z: result.rotation[2],
          },
        );
        sendDragEnd(objectId);
      }
    },
    [activeRoom, instanceId, objectId, updateItemPosition, updateItemRotation],
  );

  // 旋转期间 liveRotY 每帧变化，用 ref 读取，避免检查点定时器被反复重建
  const liveRotYRef = useRef(liveRotY);
  liveRotYRef.current = liveRotY;

  // 拖拽期间的低频租约 + 检查点，避免长时间手势被服务端回收
  useEffect(() => {
    if (!activeRoom || (!dragging && !draggingRotate && !draggingHeight))
      return;
    const lease = setInterval(
      () => collabClient.send({ type: 'drag_keepalive', objectId }),
      1000,
    );
    const checkpoint = setInterval(() => {
      if (!groupRef.current) return;
      const { x, y, z } = groupRef.current.position;
      const current = useStore
        .getState()
        .placedItems.find((item) => item.instanceId === instanceId);
      if (!current) return;
      // 高度拖拽期间也别让检查点把坐标按回地面，否则本机还在抬、共享端已落地。
      const shared =
        draggingHeight &&
        Math.abs(y - current.position[1]) > 1e-3 &&
        (current.properties?.attachment ?? 'free') === 'free'
          ? withGravityOff(current)
          : current;
      let result;
      try {
        result = applyFurnitureConstraints({
          ...shared,
          position: [x, y, z],
          rotation: [
            current.rotation?.[0] ?? 0,
            liveRotYRef.current,
            current.rotation?.[2] ?? 0,
          ],
        });
      } catch {
        return;
      } // No valid surface: retain the last shared checkpoint.
      sendDragUpdate(
        objectId,
        { x: result.position[0], y: result.position[1], z: result.position[2] },
        { x: result.rotation[0], y: result.rotation[1], z: result.rotation[2] },
      );
    }, collabClient.furnitureCheckpointSeconds * 1000);
    return () => {
      clearInterval(lease);
      clearInterval(checkpoint);
    };
  }, [activeRoom, dragging, draggingRotate, draggingHeight, objectId]);

  // 服务端回滚：撤销本次手势并回到服务端权威状态
  useEffect(() => {
    const rollback = (event: Event) => {
      if ((event as CustomEvent<string>).detail !== objectId) return;
      setDragging(false);
      setDraggingRotate(false);
      setDraggingHeight(false);
      setIsDragging(false);
      draggingRef.current = false;
      blockedGesture.current = true;
      // 回滚时 useCollabSync 已把服务端权威数据写回 store，直接同步过来
      const authoritative = useStore
        .getState()
        .placedItems.find((item) => item.instanceId === instanceId);
      if (authoritative) setLivePos(authoritative.position);
    };
    window.addEventListener('furniture-rollback', rollback);
    return () => window.removeEventListener('furniture-rollback', rollback);
  }, [objectId, instanceId, setIsDragging]);

  // ==================== 水平拖拽 ====================
  const bind = useDrag(({ active, event, first }) => {
    setDragging(active);
    setIsDragging(active);
    draggingRef.current = active;
    if (first) blockedGesture.current = false;
    event.stopPropagation();

    if (active && groupRef.current) {
      if (first && !canEdit) {
        setDragging(false);
        setIsDragging(false);
        draggingRef.current = false;
        blockedGesture.current = true;
        return;
      }
      if (first) {
        startContacts();
        beginDrag();
      }

      planeRef.current.setFromNormalAndCoplanarPoint(
        new THREE.Vector3(0, 1, 0),
        new THREE.Vector3(0, livePos[1], 0),
      );
      const hasIntersection = raycaster.ray.intersectPlane(
        planeRef.current,
        intersectRef.current,
      );

      if (hasIntersection) {
        const intersection = intersectRef.current;
        if (first) {
          dragOffset.current.x = groupRef.current.position.x - intersection.x;
          dragOffset.current.z = groupRef.current.position.z - intersection.z;
        }

        let targetX = intersection.x + dragOffset.current.x;
        let targetZ = intersection.z + dragOffset.current.z;

        const { width: wX, depth: wZ } = rotatedFootprint(modelSize, liveRotY);
        const maxBoundX = halfWidth - wX / 2;
        const maxBoundZ = halfDepth - wZ / 2;

        targetX = THREE.MathUtils.clamp(
          targetX,
          -(halfWidth - wX / 2) + 0.05,
          maxBoundX,
        );
        targetZ = THREE.MathUtils.clamp(
          targetZ,
          -(halfDepth - wZ / 2) + 0.05,
          maxBoundZ,
        );

        // 房间边界仍然先把坐标钳进来（预设家具也一样），只判和家具 / 内置固定物
        // 的碰撞。预设家具走同一套判据，只是豁免了手势开始时它就嵌着的那些底座。
        if (!blocked(probeAt(targetX, livePos[1], targetZ))) {
          groupRef.current.position.x = targetX;
          groupRef.current.position.z = targetZ;
          setLivePos([targetX, livePos[1], targetZ]);
        }
      }
    } else if (!active && groupRef.current) {
      if (blockedGesture.current) return;
      const { x, y, z } = groupRef.current.position;
      commitDrag([x, y, z], liveRotY);
    }
  });

  // ==================== 旋转拖拽（圆盘全方位自适应） ====================
  const bindRotate = useDrag(({ active, event, first }) => {
    event.stopPropagation();
    setIsDragging(active);
    setDraggingRotate(active);
    draggingRef.current = active;
    if (first) blockedGesture.current = false;

    if (active && groupRef.current) {
      if (first && !canEdit) {
        setDraggingRotate(false);
        setIsDragging(false);
        draggingRef.current = false;
        blockedGesture.current = true;
        return;
      }
      if (first) beginDrag();

      // 构建水平拾取平面
      const horizontalPlane = new THREE.Plane().setFromNormalAndCoplanarPoint(
        new THREE.Vector3(0, 1, 0),
        new THREE.Vector3(0, livePos[1], 0),
      );
      const intersection = new THREE.Vector3();
      raycaster.ray.intersectPlane(horizontalPlane, intersection);

      if (intersection) {
        const dx = intersection.x - groupRef.current.position.x;
        const dz = intersection.z - groupRef.current.position.z;
        const currentAngle = Math.atan2(dx, dz);

        // 首次点击记录角度偏差，防止圆盘边缘点击跳变
        if (first) {
          rotateStartOffset.current = currentAngle - liveRotY;
        }

        const newRotY = currentAngle - rotateStartOffset.current;
        setLiveRotY(newRotY);
      }
    } else if (!active && groupRef.current) {
      if (blockedGesture.current) return;
      const { x, y, z } = groupRef.current.position;
      commitDrag([x, y, z], liveRotY);
    }
  });

  // ==================== 高度拖拽 ====================
  const bindHeight = useDrag(({ active, event, first }) => {
    event.stopPropagation();
    setIsDragging(active);
    setDraggingHeight(active);
    draggingRef.current = active;
    if (first) blockedGesture.current = false;

    if (active && groupRef.current) {
      if (first && !canEdit) {
        setDraggingHeight(false);
        setIsDragging(false);
        draggingRef.current = false;
        blockedGesture.current = true;
        return;
      }
      if (first) {
        startContacts();
        beginDrag();
      }

      const camDir = new THREE.Vector3();
      camera.getWorldDirection(camDir);
      camDir.y = 0;
      camDir.normalize().negate();

      const verticalPlane = new THREE.Plane().setFromNormalAndCoplanarPoint(
        camDir,
        groupRef.current.position,
      );

      const intersection = new THREE.Vector3();
      raycaster.ray.intersectPlane(verticalPlane, intersection);

      if (intersection) {
        if (first) {
          dragOffset.current.y = groupRef.current.position.y - intersection.y;
        }

        let targetY = intersection.y + dragOffset.current.y;

        const minY = isCeilingAnchor ? modelSize[1] : 0;
        const maxY = isCeilingAnchor ? roomHeight : roomHeight - modelSize[1];
        targetY = THREE.MathUtils.clamp(targetY, minY, Math.max(minY, maxY));

        // 垂直方向走同一套判据，预设家具同样只是豁免了手势开始时的底座接触。
        //
        // 这里原先还有一个「天花板家具只和天花板家具碰撞」的闸门
        // （`isCeilingAnchor !== isOtherCeiling`）。中心的 Y 重叠判定已经涵盖了
        // 它，而它反过来压制了正确碰撞——地面家具往上拖时曾能直接插进吊灯里。
        if (!blocked(probeAt(livePos[0], targetY, livePos[2]))) {
          groupRef.current.position.y = targetY;
          setLivePos([livePos[0], targetY, livePos[2]]);
        }
      }
    } else if (!active && groupRef.current) {
      if (blockedGesture.current) return;
      const { x, y, z } = groupRef.current.position;
      // 高度手柄是用户显式要求这个高度，落笔时不要被重力按回支撑面。
      commitDrag([x, y, z], liveRotY, { preserveHeight: true });
    }
  });

  // ==================== 距离线计算 ====================
  //
  // 与碰撞判定同源：`probeClearances` 一次遍历同时给出「和谁重叠」和「四向净距」，
  // 碰撞取前者、这里取后者，线不可能再和碰撞判定漂移。压在实体上面时四根线一根
  // 都不收窄（探针就嵌在里面，没有哪一侧还有净距可言），预设家具因此天然忽略自己
  // 的底座，不需要额外的豁免。
  const { width: wX, depth: wZ } = rotatedFootprint(modelSize, liveRotY);
  const {
    left: distLeft,
    right: distRight,
    back: distBack,
    front: distFront,
  } = probeClearances(
    probeAt(livePos[0], livePos[1], livePos[2]),
    solids,
    roomBounds,
  ).clearances;

  const lineY = isCeilingAnchor ? -0.1 : 0.1;

  return (
    <group
      ref={groupRef}
      position={livePos}
      rotation={[rotation[0], liveRotY, rotation[2]]}
      onClick={(e) => {
        e.stopPropagation();
        setSelectedItemId(instanceId);
      }}
    >
      <group ref={modelRef} position={[0, modelOffsetY, 0]}>
        {lightEnabled && (
          <FurnitureSpotLight
            height={Math.max(0.05, modelSize[1] * 0.75) - modelOffsetY}
          />
        )}
        {keepsHeight ? (
          <DemoFurniture locator={model_id} onLoadSize={handleModelLoad} />
        ) : (
          <AsyncModel modelId={model_id} onLoadSize={handleModelLoad} />
        )}
      </group>

      <FurnitureOverlapHint
        id={instanceId}
        model={modelRef}
        selected={isSelected}
        height={modelSize[1]}
      />

      <mesh
        {...(bind() as any)}
        onPointerOver={(e) => {
          e.stopPropagation();
          setHovered(true);
        }}
        onPointerOut={() => setHovered(false)}
        position={[0, boxOffsetY, 0]}
      >
        <boxGeometry args={[modelSize[0], modelSize[1], modelSize[2]]} />
        <meshBasicMaterial transparent opacity={0} />
        {isSelected && <Edges linewidth={1} color="white" />}
      </mesh>

      {isSelected && (
        <group>
          {/* ==================== 旋转手柄：底部专业旋转圆盘 ==================== */}
          {(() => {
            // 根据家具模型尺寸动态计算圆盘外径
            const discRadius =
              Math.max(modelSize[0], modelSize[2]) * 0.65 + 0.25;
            const discY = isCeilingAnchor ? -0.05 : 0.02; // 贴地高度，防 Z-fighting

            return (
              <group position={[0, discY, 0]}>
                {/* 1. 核心手势拾取层（加大感应区域，优化手感） */}
                <mesh
                  rotation={[-Math.PI / 2, 0, 0]}
                  {...(bindRotate() as any)}
                  onPointerOver={(e) => {
                    e.stopPropagation();
                    setHoverRotate(true);
                  }}
                  onPointerOut={(e) => {
                    e.stopPropagation();
                    setHoverRotate(false);
                  }}
                >
                  <ringGeometry
                    args={[discRadius - 0.2, discRadius + 0.2, 64]}
                  />
                  <meshBasicMaterial
                    transparent
                    opacity={0}
                    depthTest={false}
                  />
                </mesh>

                {/* 2. 半透明圆盘底色 */}
                <mesh rotation={[-Math.PI / 2, 0, 0]}>
                  <ringGeometry args={[discRadius * 0.35, discRadius, 64]} />
                  <meshBasicMaterial
                    color={
                      hoverRotate || draggingRotate ? '#3b82f6' : '#ffffff'
                    }
                    transparent
                    opacity={hoverRotate || draggingRotate ? 0.25 : 0.08}
                    depthWrite={false}
                  />
                </mesh>

                {/* 3. 外圈刻度圆环 */}
                <mesh rotation={[-Math.PI / 2, 0, 0]}>
                  <ringGeometry
                    args={[discRadius - 0.02, discRadius + 0.02, 64]}
                  />
                  <meshBasicMaterial
                    color={
                      hoverRotate || draggingRotate ? '#60a5fa' : '#000000'
                    }
                    transparent
                    opacity={hoverRotate || draggingRotate ? 0.95 : 0.55}
                    depthWrite={false}
                  />
                </mesh>

                {/* 4. 家具正向指示小箭头/圆点（指示家具正面朝向） */}
                <mesh position={[0, 0.01, discRadius]}>
                  <cylinderGeometry args={[0.08, 0.08, 0.02, 16]} />
                  <meshBasicMaterial
                    color={
                      hoverRotate || draggingRotate ? '#3b82f6' : '#666666'
                    }
                  />
                </mesh>
              </group>
            );
          })()}

          {/* 高度调节手柄 */}
          <group position={[0, boxOffsetY + modelSize[1] / 2 + 0.1, 0]}>
            {/* Billboard 确保线条箭头始终正对视角，任何角度都清晰可见 */}
            <Billboard>
              {/* 1. 箭杆：垂直竖线 */}
              <Line
                points={[
                  [0, 0, 0],
                  [0, 0.35, 0],
                ]}
                color={hoverHeight || draggingHeight ? '#3b82f6' : '#666666'}
                lineWidth={4}
              />

              {/* 2. 箭头：左右两根斜线 (共三条线) */}
              <Line
                points={[
                  [-0.08, 0.27, 0],
                  [0, 0.35, 0],
                  [0.08, 0.27, 0],
                ]}
                color={hoverHeight || draggingHeight ? '#3b82f6' : '#666666'}
                lineWidth={4}
              />

              {/* 3. 隐形鼠标拾取胶囊（防止线条太细难点中，大幅提升拖拽手感） */}
              <mesh
                position={[0, 0.22, 0]}
                {...(bindHeight() as any)}
                onPointerOver={(e) => {
                  e.stopPropagation();
                  setHoverHeight(true);
                }}
                onPointerOut={(e) => {
                  e.stopPropagation();
                  setHoverHeight(false);
                }}
              >
                <cylinderGeometry args={[0.15, 0.15, 0.48, 12]} />
                <meshBasicMaterial transparent opacity={0} depthTest={false} />
              </mesh>
            </Billboard>
          </group>

          {/* 距离线 */}
          <group rotation={[0, -liveRotY, 0]}>
            {/* 左 */}
            <Line
              points={[
                [-wX / 2, lineY, 0],
                [-wX / 2 - distLeft, lineY, 0],
              ]}
              color="#ffffff"
              lineWidth={0.8}
            />
            <Html
              position={[-wX / 2 - distLeft / 2, lineY + 0.03, 0]}
              center
              zIndexRange={DISTANCE_LABEL_Z}
            >
              <div className="bg-white text-black text-[10px] font-medium px-1 py-0.25 rounded shadow-sm pointer-events-none select-none whitespace-nowrap">
                {distLeft.toFixed(2)} m
              </div>
            </Html>

            {/* 右 */}
            <Line
              points={[
                [wX / 2, lineY, 0],
                [wX / 2 + distRight, lineY, 0],
              ]}
              color="#ffffff"
              lineWidth={0.8}
            />
            <Html
              position={[wX / 2 + distRight / 2, lineY + 0.03, 0]}
              center
              zIndexRange={DISTANCE_LABEL_Z}
            >
              <div className="bg-white text-black text-[10px] font-medium px-1 py-0.25 rounded shadow-sm pointer-events-none select-none whitespace-nowrap">
                {distRight.toFixed(2)} m
              </div>
            </Html>

            {/* 后 */}
            <Line
              points={[
                [0, lineY, -wZ / 2],
                [0, lineY, -wZ / 2 - distBack],
              ]}
              color="#ffffff"
              lineWidth={0.8}
            />
            <Html
              position={[0, lineY + 0.03, -wZ / 2 - distBack / 2]}
              center
              zIndexRange={DISTANCE_LABEL_Z}
            >
              <div className="bg-white text-black text-[10px] font-medium px-1 py-0.25 rounded shadow-sm pointer-events-none select-none whitespace-nowrap">
                {distBack.toFixed(2)} m
              </div>
            </Html>

            {/* 前 */}
            <Line
              points={[
                [0, lineY, wZ / 2],
                [0, lineY, wZ / 2 + distFront],
              ]}
              color="#ffffff"
              lineWidth={0.8}
            />
            <Html
              position={[0, lineY + 0.03, wZ / 2 + distFront / 2]}
              center
              zIndexRange={DISTANCE_LABEL_Z}
            >
              <div className="bg-white text-black text-[10px] font-medium px-1 py-0.25 rounded shadow-sm pointer-events-none select-none whitespace-nowrap">
                {distFront.toFixed(2)} m
              </div>
            </Html>
          </group>
        </group>
      )}
    </group>
  );
}

// React.memo：防止父组件重渲染时级联更新所有家具
export default memo(DraggableFurniture, (prev, next) => {
  return (
    prev.instanceId === next.instanceId &&
    prev.model_id === next.model_id &&
    prev.initialPosition?.[0] === next.initialPosition?.[0] &&
    prev.initialPosition?.[1] === next.initialPosition?.[1] &&
    prev.initialPosition?.[2] === next.initialPosition?.[2] &&
    prev.rotation?.[0] === next.rotation?.[0] &&
    prev.rotation?.[1] === next.rotation?.[1] &&
    prev.rotation?.[2] === next.rotation?.[2]
  );
});
