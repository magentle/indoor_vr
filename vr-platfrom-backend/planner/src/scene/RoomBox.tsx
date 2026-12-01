import { useLayoutEffect, useEffect, useRef, useMemo, useState } from 'react';
import { useGLTF } from '@react-three/drei';
import { ThreeEvent } from '@react-three/fiber';
import * as THREE from 'three';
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

const log = (msg: string, data?: unknown) =>
  console.log(
    `[RoomBox] ${msg}`,
    data ?? '',
    `+${Date.now() - performance.now()}ms`,
  );

interface RoomBoxProps {
  onFloorClick: (event: ThreeEvent<MouseEvent>) => void;
  glbUrl: string;
  /** Demo scene id; baked props are located as `demopart:<sceneId>:<path>`. */
  sceneId: string;
  visible?: boolean;
  roomRotation?: [number, number, number];
}

export default function RoomBox({
  onFloorClick,
  glbUrl,
  sceneId,
  visible = true,
  roomRotation = [0, 0, 0],
}: RoomBoxProps) {
  const { scene } = useGLTF(glbUrl);

  log(`useGLTF returned for ${glbUrl}`, { meshCount: scene.children.length });

  const groupRef = useRef<THREE.Group>(null);
  const setRoomSize = useStore((s) => s.setRoomSize);
  const setStaticObstacles = useStore((s) => s.setStaticObstacles);

  const clone = useMemo(() => prepareRoomModel(scene), [scene]);

  const floorInfo = useMemo(() => {
    const info = inspectRoomModel(clone);
    log(`floorInfo computed for ${glbUrl}`, info);
    return info;
  }, [clone, glbUrl]);

  const shellSize = useMemo(() => getRoomShellSize(floorInfo), [floorInfo]);

  // Preset rooms ship their props inside this shell and publish them as ordinary
  // furniture rows whose `prefab` is a locator into it. Registering the shell is
  // what lets those rows detach the baked node and hide it, including props
  // another user already deleted — the shell GLB itself never changes.
  useLayoutEffect(() => {
    registerRoomShell(sceneId, clone);
    log('shell registered for baked preset props', { sceneId });
    return () => releaseRoomShell(clone);
  }, [clone, sceneId]);

  // The server reports which locators are baked props. Whatever gets hidden as a
  // result has to drop out of the obstacle scan below, or a deleted prop would go
  // on blocking the room invisibly for every later join.
  const [bakedRevision, setBakedRevision] = useState(0);
  useEffect(
    () => subscribeRoomShell(() => setBakedRevision(getRoomShell()?.bakedRevision ?? 0)),
    [],
  );

  useLayoutEffect(() => {
    log(`${glbUrl} mounted, visible=${visible}`);
    if (shellSize.width > 0.5 && shellSize.depth > 0.5) {
      setRoomSize(shellSize.width, shellSize.depth, shellSize.height);
    }
  }, [floorInfo, shellSize, setRoomSize, glbUrl, visible]);

  useEffect(() => {
    if (!visible || !groupRef.current) return;

    groupRef.current.updateMatrixWorld(true);
    const obstacles: any[] = [];

    groupRef.current.traverse((child) => {
      if (child instanceof THREE.Mesh) {
        // Same predicate that decided what to hide, so "drawn" and "solid" cannot
        // part ways. The local `includes('wall'|'floor'|'ceiling'|'room')` that
        // used to stand here was wider than the hiding rule and silently dropped
        // every lamp (`Lamp_ceiling_*`, `Lamp_wall_*`), ceiling fan and stair
        // rail — all of them furniture the hiding pass deliberately spares.
        if (isRoomStructureName(child.name)) return;
        // Baked props are furniture rows of their own now, so they must not also
        // act as scenery: the row can be moved away or deleted while the mesh
        // stays behind invisibly in the immutable GLB.
        if (isBakedNode(child)) return;
        const box = new THREE.Box3().setFromObject(child);
        const size = new THREE.Vector3();
        const center = new THREE.Vector3();
        box.getSize(size);
        box.getCenter(center);
        obstacles.push({
          // `id` is the key a gesture's initial-contact exemption is kept under,
          // so it has to be unique — a name is not. These shells repeat names
          // heavily (`Lamp_wall_shade` twelve times in one hallway), and once a
          // lamp is a solid, exempting one by name would exempt its eleven
          // namesakes too.
          id: child.uuid,
          x: center.x,
          y: center.y,
          z: center.z,
          w: size.x,
          h: size.y,
          d: size.z,
        });
      }
    });
    setStaticObstacles(obstacles);
    log(`扫描出 ${obstacles.length} 个内置障碍物`);
  }, [clone, visible, setStaticObstacles, bakedRevision]);

  return (
    <group visible={visible} rotation={roomRotation}>
      <group
        ref={groupRef}
        visible={visible}
        position={[-floorInfo.cx, -floorInfo.cy, -floorInfo.cz]}
      >
        <primitive object={clone} />
        <RoomSurfacePresentation root={clone} />
      </group>
      <GeneratedRoomShell
        width={shellSize.width}
        depth={shellSize.depth}
        height={shellSize.height}
        showFloor={!floorInfo.hasFloor}
        showWalls={!floorInfo.hasWalls}
        onFloorClick={onFloorClick}
      />
      <mesh
        rotation={[-Math.PI / 2, 0, 0]}
        position={[0, 0.01, 0]}
        onClick={onFloorClick}
      >
        <planeGeometry args={[shellSize.width, shellSize.depth]} />
        <meshBasicMaterial transparent opacity={0} depthWrite={false} />
      </mesh>
    </group>
  );
}
