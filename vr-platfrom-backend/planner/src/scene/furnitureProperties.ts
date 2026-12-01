import * as THREE from 'three';
import type { FurnitureProperties, PlacedFurniture } from '../types';

export const defaultProperties: FurnitureProperties = { gravity: true, upright: true, attachment: 'free', wallSide: 'xMin' };

/** Bottom-centred model bounds; retain full rotation when upright is off. */
export function constrainFurniture(item: PlacedFurniture, width: number, depth: number, height: number, supports: THREE.Box3[] = []) {
  const properties = { ...defaultProperties, ...item.properties };
  const rotation: [number, number, number] = properties.upright ? [0, item.rotation?.[1] ?? 0, 0] : [...(item.rotation ?? [0, 0, 0])];
  const [w, h, d] = item.size ?? [1, 1, 1];
  const bounds = new THREE.Box3(new THREE.Vector3(-w/2, 0, -d/2), new THREE.Vector3(w/2, h, d/2))
    .applyMatrix4(new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(...rotation)));
  const position: [number, number, number] = [...item.position];
  const clamp = (v: number, low: number, high: number) => Math.min(Math.max(v, Math.min(low, high)), Math.max(low, high));
  position[0] = clamp(position[0], -width/2 - bounds.min.x, width/2 - bounds.max.x);
  position[2] = clamp(position[2], -depth/2 - bounds.min.z, depth/2 - bounds.max.z);
  if (properties.attachment === 'floor') position[1] = -bounds.min.y;
  if (properties.attachment === 'ceiling') position[1] = height - bounds.max.y;
  if (properties.attachment === 'wall') {
    // Compatibility field wallSide is no longer a user-facing constraint.
    // Empty/generated rooms select their nearest boundary automatically.
    const candidates = [
      { axis: 0, value: width/2-bounds.max.x }, { axis: 0, value: -width/2-bounds.min.x },
      { axis: 2, value: -depth/2-bounds.min.z }, { axis: 2, value: depth/2-bounds.max.z },
    ].sort((a,b) => Math.abs(a.value-position[a.axis])-Math.abs(b.value-position[b.axis]));
    position[candidates[0].axis] = candidates[0].value;
  }
  if (properties.attachment === 'free' && properties.gravity) {
    let floor = 0;
    for (const box of supports) {
      if (box.max.y <= position[1] + bounds.min.y + .1 && box.max.y > floor
        && position[0] >= box.min.x && position[0] <= box.max.x
        && position[2] >= box.min.z && position[2] <= box.max.z) floor = box.max.y;
    }
    position[1] = floor - bounds.min.y;
  }
  return { ...item, properties, rotation, position };
}
