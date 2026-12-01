import { useEffect, useMemo, useState } from 'react';
import * as THREE from 'three';
import { getRoomShell, resolveBakedProp, subscribeRoomShell } from './roomShellRegistry';
import { setDemoOriginalPose, type DemoOriginalPose } from './demoOriginalPose';

interface DemoFurnitureProps {
  /** `demopart:<scene>:<child-index path>` — the baked node behind the prop. */
  locator: string;
  onLoadSize?: (size: [number, number, number]) => void;
}

function useRoomShell() {
  const [shell, setShell] = useState(getRoomShell);
  useEffect(() => subscribeRoomShell(() => setShell(getRoomShell())), []);
  return shell;
}

interface DetachedProp {
  object: THREE.Object3D;
  size: [number, number, number];
  /** Baked pose in room-local coordinates — what "归位" restores to. */
  original: DemoOriginalPose;
}

/**
 * Re-expresses a baked node — and the nodes exported beside it — in the prop's
 * own frame.
 *
 * The server's position for a preset prop is the bottom centre of its baked
 * geometry, and its rotation is yaw-only, so the geometry itself is kept intact
 * — tilt included — and only the frame around it is rebuilt. Unity splits a
 * shell node the same way, which is what keeps the two clients' poses identical.
 */
// Pure geometry helper is also exported for cross-client pivot regression tests.
// eslint-disable-next-line react-refresh/only-export-components
export function detachBakedProp(nodes: THREE.Object3D[]): DetachedProp | null {
  const [unit] = nodes;
  if (!unit) return null;
  unit.updateWorldMatrix(true, false);

  // The manifest pose is anchored to the primary node, not the group AABB.
  // A monitor or overhanging shelf must never shift the desk's shared pivot.
  const box = new THREE.Box3().setFromObject(unit);
  if (box.isEmpty()) return null;

  const bottomCentre = new THREE.Vector3(
    (box.min.x + box.max.x) / 2,
    box.min.y,
    (box.min.z + box.max.z) / 2,
  );
  const worldRotation = unit.getWorldQuaternion(new THREE.Quaternion());
  const forward = new THREE.Vector3(0, 0, 1).applyQuaternion(worldRotation);
  const yaw = Math.atan2(forward.x, forward.z);
  const frame = new THREE.Matrix4().compose(
    bottomCentre,
    new THREE.Quaternion().setFromEuler(new THREE.Euler(0, yaw, 0)),
    new THREE.Vector3(1, 1, 1),
  );

  const object = new THREE.Group();
  const local = new THREE.Matrix4();
  const inverse = new THREE.Matrix4().copy(frame).invert();
  for (const node of nodes) {
    node.updateWorldMatrix(true, true);
    const copy = node.clone(true);
    // The shell copy this came from is hidden; the detached one must not be.
    copy.visible = true;
    local.copy(inverse).multiply(node.matrixWorld);
    local.decompose(copy.position, copy.quaternion, copy.scale);
    object.add(copy);
  }
  object.updateMatrixWorld(true);

  const localBox = new THREE.Box3().setFromObject(object);
  const size = localBox.getSize(new THREE.Vector3());
  return {
    object,
    size: [size.x, size.y, size.z],
    original: {
      position: [bottomCentre.x, bottomCentre.y, bottomCentre.z],
      yaw,
    },
  };
}

/**
 * Renders a prop that ships baked into the room shell as an editable furniture
 * object, without downloading anything: the geometry is already in memory.
 */
export default function DemoFurniture({ locator, onLoadSize }: DemoFurnitureProps) {
  const shell = useRoomShell();
  const root = shell?.root ?? null;
  const bakedRevision = shell?.bakedRevision ?? 0;

  const detached = useMemo(() => {
    if (!root) return null;
    const prop = resolveBakedProp(locator);
    if (!prop) {
      console.warn(`[DemoFurniture] 外壳中未找到预设家具节点: ${locator}`);
      return null;
    }
    const result = detachBakedProp([prop.node, ...prop.parts]);
    if (!result) {
      console.warn(`[DemoFurniture] 预设家具节点没有几何: ${locator}`);
      return null;
    }
    console.log(
      `[DemoFurniture] 已从外壳拆出可编辑家具: ${locator} (随行部件 ${prop.parts.length})`,
    );
    return result;
    // bakedRevision: the server's part ownership map arrives with the snapshot,
    // which may land after the furniture rows have already been placed.
  }, [root, locator, bakedRevision]);

  useEffect(() => {
    if (detached) onLoadSize?.(detached.size);
  }, [detached, onLoadSize]);

  // Remember the baked pose so the inspector's "归位" can put the prop back.
  useEffect(() => {
    if (detached) setDemoOriginalPose(locator, detached.original);
  }, [detached, locator]);

  if (!detached) return null;
  return <primitive object={detached.object} />;
}
