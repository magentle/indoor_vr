import * as THREE from 'three';
import { OBB } from 'three/examples/jsm/math/OBB.js';

export function meshOverlap(a: THREE.Mesh, b: THREE.Mesh): THREE.Box3 | null {
  if (!a.geometry.boundingBox) a.geometry.computeBoundingBox();
  if (!b.geometry.boundingBox) b.geometry.computeBoundingBox();
  const aa = a.geometry.boundingBox!.clone().applyMatrix4(a.matrixWorld);
  const bb = b.geometry.boundingBox!.clone().applyMatrix4(b.matrixWorld);
  const region = aa.intersect(bb);
  if (region.isEmpty()) return null;
  const size = region.getSize(new THREE.Vector3());
  // Touching surfaces and sub-centimetre seams are not warnings.
  if (Math.min(size.x, size.y, size.z) < .01) return null;
  const ao = new OBB().fromBox3(a.geometry.boundingBox!).applyMatrix4(a.matrixWorld);
  const bo = new OBB().fromBox3(b.geometry.boundingBox!).applyMatrix4(b.matrixWorld);
  return ao.intersectsOBB(bo) ? region : null;
}

export function furnitureMeshes(root: THREE.Object3D): THREE.Mesh[] {
  const meshes: THREE.Mesh[] = [];
  root.updateWorldMatrix(true, true);
  root.traverseVisible(node => {
    if ((node as THREE.Mesh).isMesh) meshes.push(node as THREE.Mesh);
  });
  return meshes;
}
