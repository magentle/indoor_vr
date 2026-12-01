import { useEffect, useMemo, useRef, useState, type RefObject } from 'react';
import { useFrame } from '@react-three/fiber';
import { Html } from '@react-three/drei';
import * as THREE from 'three';
import { furnitureMeshes, meshOverlap } from './furnitureOverlap';
import useStore from '../store/useStore';

// Only furniture geometry is registered: selection gizmos, walls and hint
// meshes never become obstacles. No store/network mutation occurs here.
const furniture = new Map<string, RefObject<THREE.Group | null>>();
export default function FurnitureOverlapHint({ id, model, selected, height }: {
  id: string; model: RefObject<THREE.Group | null>; selected: boolean; height: number;
}) {
  const overlay = useMemo(() => new THREE.Group(), []);
  const material = useMemo(() => new THREE.MeshBasicMaterial({
    color: '#ff7777', transparent: true, opacity: .14, depthWrite: false,
    polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1,
  }), []);
  const boxGeometry = useMemo(() => new THREE.BoxGeometry(1, 1, 1), []);
  const regionMaterial = useMemo(() => new THREE.MeshBasicMaterial({
    color: '#ef7777', transparent: true, opacity: .10, depthWrite: false,
    wireframe: true,
  }), []);
  const next = useRef(0);
  const [overlapping, setOverlapping] = useState(false);
  useEffect(() => {
    furniture.set(id, model);
    return () => {
      furniture.delete(id);
      overlay.clear(); material.dispose(); regionMaterial.dispose(); boxGeometry.dispose();
    };
  }, [id, model, overlay, material, regionMaterial, boxGeometry]);

  useFrame(({ clock }) => {
    if (clock.elapsedTime < next.current || !model.current) return;
    next.current = clock.elapsedTime + .12; // Advisory visuals, not a physics loop.
    const own = furnitureMeshes(model.current);
    const ownBox = new THREE.Box3().setFromObject(model.current);
    const regions: THREE.Box3[] = [];
    for (const [otherId, ref] of furniture) {
      if (otherId === id || !ref.current) continue;
      if (!ownBox.intersectsBox(new THREE.Box3().setFromObject(ref.current))) continue;
      const other = furnitureMeshes(ref.current);
      for (const a of own) {
        for (const b of other) {
          const region = meshOverlap(a, b);
          if (region) regions.push(region);
          if (regions.length >= 12) break;
        }
        if (regions.length >= 12) break;
      }
      if (regions.length >= 12) break;
    }
    // Fixed room props (for example the boxes under Office's desk) also get
    // advisory regions. The shell scan already excludes detached duplicates.
    for (const obstacle of useStore.getState().staticObstacles) {
      if (regions.length >= 12) break;
      const box = new THREE.Box3().setFromCenterAndSize(
        new THREE.Vector3(obstacle.x, obstacle.y, obstacle.z),
        new THREE.Vector3(obstacle.w, obstacle.h, obstacle.d));
      if (!ownBox.intersectsBox(box)) continue;
      for (const mesh of own) {
        if (!mesh.geometry.boundingBox) mesh.geometry.computeBoundingBox();
        const region = mesh.geometry.boundingBox!.clone().applyMatrix4(mesh.matrixWorld).intersect(box);
        if (!region.isEmpty() && Math.min(...region.getSize(new THREE.Vector3()).toArray()) > .01)
          regions.push(region);
        if (regions.length >= 12) break;
      }
    }
    setOverlapping(regions.length > 0);
    overlay.clear();
    if (!regions.length) return;
    overlay.updateWorldMatrix(true, false);
    const inverse = overlay.matrixWorld.clone().invert();
    for (const mesh of own) {
      // Share geometry, not the model's materials. Removing a hint cannot
      // change or dispose the original GLB's textures/materials.
      const tint = new THREE.Mesh(mesh.geometry, material);
      tint.matrixAutoUpdate = false;
      tint.matrix.copy(inverse).multiply(mesh.matrixWorld);
      tint.raycast = () => {};
      overlay.add(tint);
    }
    for (const region of regions) {
      const box = new THREE.Mesh(boxGeometry, regionMaterial);
      const world = new THREE.Matrix4().compose(region.getCenter(new THREE.Vector3()),
        new THREE.Quaternion(), region.getSize(new THREE.Vector3()));
      box.matrixAutoUpdate = false;
      box.matrix.copy(inverse).multiply(world);
      box.raycast = () => {};
      overlay.add(box);
    }
  });
  return <>
    <primitive object={overlay} />
    {overlapping && selected && <Html position={[0, height + .12, 0]} center style={{ pointerEvents: 'none' }}>
      <span style={{ color: '#a85151', background: '#fff0f0dd', fontSize: 11,
        whiteSpace: 'nowrap', padding: '3px 7px', borderRadius: 5 }}>位置有重叠 · 可继续摆放</span>
    </Html>}
  </>;
}
