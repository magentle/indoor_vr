import { describe, expect, it } from 'vitest';
import * as THREE from 'three';
import { detachBakedProp } from './DemoFurniture';

describe('grouped demo furniture frame', () => {
  it('keeps the primary pivot even when a sidecar overhangs it', () => {
    const desk = new THREE.Mesh(new THREE.BoxGeometry(2, 1, 1));
    desk.position.set(5, 1.5, 2);
    const prop = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1));
    prop.position.set(7, 2.5, 2);
    desk.visible = prop.visible = false; // The shell hides the originals.
    const grouped = detachBakedProp([desk, prop])!;
    expect(grouped.object.children[0].position.toArray()).toEqual([0, 0.5, 0]);
    expect(grouped.object.children[1].position.toArray()).toEqual([2, 1.5, 0]);
    expect(grouped.size).toEqual([3.5, 2, 1]);
    expect(grouped.object.children.every(child => child.visible)).toBe(true);
    expect(desk.position.toArray()).toEqual([5, 1.5, 2]);
    expect(desk.visible).toBe(false);
    // "归位" restores this: the primary node's geometry bottom centre.
    expect(grouped.original.position).toEqual([5, 1, 2]);
    expect(grouped.original.yaw).toBeCloseTo(0);
  });

  it('applies the authoritative yaw once to the whole group', () => {
    const desk = new THREE.Mesh(new THREE.BoxGeometry(2, 1, 1));
    desk.position.set(5, 1.5, 2);
    desk.rotation.y = Math.PI / 2;
    const prop = new THREE.Mesh(new THREE.BoxGeometry(0.2, 0.2, 0.2));
    prop.position.set(5, 2.1, 1);
    prop.rotation.y = Math.PI / 2;
    const detached = detachBakedProp([desk, prop])!;
    expect(detached.original.yaw).toBeCloseTo(Math.PI / 2);
    const group = detached.object;
    group.position.set(5, 1, 2);
    group.rotation.y = Math.PI / 2;
    group.updateMatrixWorld(true);
    expect(group.children[1].getWorldPosition(new THREE.Vector3()).distanceTo(prop.position)).toBeLessThan(1e-6);
    group.rotation.y = Math.PI;
    group.updateMatrixWorld(true);
    expect(group.children[1].getWorldPosition(new THREE.Vector3()).x).toBeCloseTo(4);
  });
});
