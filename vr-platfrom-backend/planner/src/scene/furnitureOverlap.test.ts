import { describe, expect, it } from 'vitest';
import * as THREE from 'three';
import { meshOverlap } from './furnitureOverlap';

function box(x: number, y: number, z: number) {
  const mesh = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1));
  mesh.position.set(x, y, z); mesh.updateMatrixWorld(); return mesh;
}
describe('advisory furniture overlap', () => {
  it('reports the overlap region without modifying either model', () => {
    const a = box(0, 0, 0), b = box(.5, 0, 0);
    expect(meshOverlap(a, b)!.getSize(new THREE.Vector3()).toArray()).toEqual([.5, 1, 1]);
    expect(b.position.x).toBe(.5);
  });
  it('ignores touching surfaces and different heights', () => {
    expect(meshOverlap(box(0, 0, 0), box(1, 0, 0))).toBeNull();
    expect(meshOverlap(box(0, 0, 0), box(0, 2, 0))).toBeNull();
  });
});
