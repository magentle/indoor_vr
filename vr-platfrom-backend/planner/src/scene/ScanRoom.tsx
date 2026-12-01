import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { GLTFLoader } from 'three-stdlib';
import * as THREE from 'three';
import { fetchGlbModel } from '../api/model';
import useStore from '../store/useStore';
import GeneratedRoomShell from './GeneratedRoomShell';
import RoomSurfacePresentation from './RoomSurfacePresentation';
import {
  getRoomShellSize,
  inspectRoomModel,
  isRoomStructureName,
  prepareRoomModel,
} from './roomModel';

import {
  getRoomShell,
  isBakedNode,
  registerRoomShell,
  releaseRoomShell,
  subscribeRoomShell,
} from './roomShellRegistry';

export default function ScanRoom({
  sceneId,
  onFloorClick,
  onReady,
}: {
  sceneId: string;
  onFloorClick: () => void;
  /**
   * Called once the room is in the scene — and on a failed load too, so the
   * loading overlay in RoomScene cannot be left spinning on a dead room.
   */
  onReady?: () => void;
}) {
  const [source, setSource] = useState<THREE.Group | null>(null);
  const setRoomSize = useStore((state) => state.setRoomSize);
  const setStaticObstacles = useStore((state) => state.setStaticObstacles);

  // Held in a ref so a caller passing an inline arrow cannot re-run the fetch
  // (a 20 MB download per render) or the obstacle scan.
  const onReadyRef = useRef(onReady);
  useEffect(() => { onReadyRef.current = onReady; });

  // Reported once per room: the obstacle scan below re-runs when the server's
  // baked-prop list arrives, and the loading overlay must not be told twice.
  const readyRoomRef = useRef<THREE.Group | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchGlbModel(sceneId).then((blob) => blob.arrayBuffer()).then((buffer) => {
      new GLTFLoader().parse(buffer, '', (gltf) => { if (!cancelled) setSource(gltf.scene); });
    }).catch((error) => {
      console.error('[ScanRoom] load failed', error);
      if (!cancelled) onReadyRef.current?.();
    });
    return () => { cancelled = true; };
  }, [sceneId]);

  const room = useMemo(() => {
    if (!source) return null;
    const prepared = prepareRoomModel(source);
    // Every formal room uses a bottom-centred local coordinate frame. This is
    // intentionally identical to Unity's read-only room preparation.
    const sourceInfo = inspectRoomModel(prepared);
    prepared.position.add(new THREE.Vector3(-sourceInfo.cx, -sourceInfo.cy, -sourceInfo.cz));
    prepared.updateMatrixWorld(true);
    return prepared;
  }, [source, sceneId]);

  const roomInfo = useMemo(() => room ? inspectRoomModel(room) : null, [room]);
  const shellSize = useMemo(() => roomInfo ? getRoomShellSize(roomInfo) : null, [roomInfo]);

  // Preset rooms publish their props as furniture rows whose `prefab` is a
  // locator into this shell. Registering it is what lets those rows detach the
  // baked node and hide it, including props another user already deleted — the
  // shell GLB itself never changes.
  useLayoutEffect(() => {
    if (!room) return;
    registerRoomShell(sceneId, room);
    console.log('[ScanRoom] shell registered for baked preset props', {
      sceneId,
      rootNodes: room.children.length,
    });
    return () => releaseRoomShell(room);
  }, [room, sceneId]);

  // The server reports which locators are baked props. Whatever gets hidden as a
  // result has to drop out of the obstacle scan below, or a deleted prop would go
  // on blocking the room invisibly for every later join.
  const [bakedRevision, setBakedRevision] = useState(0);
  useEffect(
    () => subscribeRoomShell(() => setBakedRevision(getRoomShell()?.bakedRevision ?? 0)),
    [],
  );

  useEffect(() => {
    if (!room || !shellSize) return;
    if (shellSize.width > 0.5 && shellSize.depth > 0.5) {
      setRoomSize(shellSize.width, shellSize.depth, shellSize.height);
    }
    const obstacles: Array<{ id: string; x: number; y: number; z: number; w: number; h: number; d: number }> = [];
    room.traverse((child) => {
      if (!(child instanceof THREE.Mesh)) return;
      // Same predicate that decided what to hide, so "drawn" and "solid" cannot
      // part ways — see isRoomStructureName.
      if (isRoomStructureName(child.name)) return;
      // Baked props are furniture rows of their own now, so they must not also act
      // as scenery: the row can be moved away or deleted while the mesh stays
      // behind invisibly in the immutable GLB.
      if (isBakedNode(child)) return;
      const box = new THREE.Box3().setFromObject(child);
      const itemSize = box.getSize(new THREE.Vector3());
      const center = box.getCenter(new THREE.Vector3());
      obstacles.push({ id: child.uuid, x: center.x, y: center.y, z: center.z, w: itemSize.x, h: itemSize.y, d: itemSize.z });
    });
    setStaticObstacles(obstacles);
    if (readyRoomRef.current !== room) {
      readyRoomRef.current = room;
      onReadyRef.current?.();
    }
  }, [room, shellSize, setRoomSize, setStaticObstacles, bakedRevision]);

  if (!room || !roomInfo || !shellSize) return null;
  return (
    <group>
      <primitive object={room} onClick={onFloorClick} />
      <RoomSurfacePresentation root={room} />
      <GeneratedRoomShell
        width={shellSize.width}
        depth={shellSize.depth}
        height={shellSize.height}
        center={[roomInfo.cx, roomInfo.cy, roomInfo.cz]}
        showFloor={!roomInfo.hasFloor}
        showWalls={!roomInfo.hasWalls}
        onFloorClick={onFloorClick}
      />
    </group>
  );
}
