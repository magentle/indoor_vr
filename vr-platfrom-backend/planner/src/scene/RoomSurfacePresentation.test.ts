import { describe, expect, it } from 'vitest';
import * as THREE from 'three';
import { attachmentSide, boundarySide } from './RoomSurfacePresentation';
import { inspectRoomModel, prepareRoomModel } from './roomModel';

describe('original room presentation', () => {
  it('makes recessed window details follow the nearby exterior wall', () => {
    const panel = { box: new THREE.Box3(new THREE.Vector3(2.9, 0, -3), new THREE.Vector3(3.1, 3, 3)), side: { axis: 'x' as const, sign: 1 } };
    expect(attachmentSide(new THREE.Box3(new THREE.Vector3(2.4, 1, -1), new THREE.Vector3(2.6, 2, 1)), [panel])).toEqual(panel.side);
    expect(attachmentSide(new THREE.Box3(new THREE.Vector3(-.1, 1, -.1), new THREE.Vector3(.1, 2, .1)), [panel])).toBeNull();
  });
  const frame = new THREE.Box3(new THREE.Vector3(-3, 0, -3), new THREE.Vector3(3, 3, 3));
  it('classifies exterior walls but not interior partitions or large merged shells', () => {
    expect(boundarySide(new THREE.Box3(new THREE.Vector3(2.9, 0, -3), new THREE.Vector3(3.1, 3, 3)), frame))
      .toMatchObject({ axis: 'x', sign: 1 });
    expect(boundarySide(new THREE.Box3(new THREE.Vector3(-3, 0, -3.1), new THREE.Vector3(3, 3, -2.9)), frame))
      .toMatchObject({ axis: 'z', sign: -1 });
    expect(boundarySide(new THREE.Box3(new THREE.Vector3(-.1, 0, -2), new THREE.Vector3(.1, 3, 2)), frame)).toBeNull();
    expect(boundarySide(frame, frame)).toBeNull();
  });
  it('keeps material maps and source cache intact; cutaway does not trigger fallback walls', () => {
    const source = new THREE.Group();
    const material = new THREE.MeshStandardMaterial({ map: new THREE.Texture(), aoMap: new THREE.Texture(), transparent: true, opacity: .7 });
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(), material); mesh.name = 'Wall_WallIn_3x';
    source.add(mesh);
    const prepared = prepareRoomModel(source);
    const copy = prepared.children[0] as THREE.Mesh<THREE.BufferGeometry, THREE.MeshStandardMaterial>;
    expect(copy.material).not.toBe(material);
    expect(copy.material.aoMap).toBe(material.aoMap);
    expect(copy.material.opacity).toBe(.7);
    copy.visible = false;
    expect(mesh.visible).toBe(true);
    expect(inspectRoomModel(prepared).hasWalls).toBe(true);
  });
});
