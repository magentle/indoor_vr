import * as THREE from 'three';
import useStore from '../store/useStore';
import { constrainFurniture } from './furnitureProperties';
import type { PlacedFurniture } from '../types';
import { getRoomShell } from './roomShellRegistry';

export function applyFurnitureConstraints(item: PlacedFurniture) {
  const state = useStore.getState();
  const supports = state.staticObstacles.map(o => new THREE.Box3(
    new THREE.Vector3(o.x-o.w/2, o.y-o.h/2, o.z-o.d/2), new THREE.Vector3(o.x+o.w/2, o.y+o.h/2, o.z+o.d/2)));
  for (const other of state.placedItems) {
    if (other.instanceId === item.instanceId || !other.size) continue;
    const [w,h,d] = other.size;
    const box = new THREE.Box3(new THREE.Vector3(-w/2,0,-d/2), new THREE.Vector3(w/2,h,d/2));
    box.applyMatrix4(new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(...(other.rotation ?? [0,0,0]))));
    box.translate(new THREE.Vector3(...other.position)); supports.push(box);
  }
  const result = constrainFurniture(item, state.roomWidth, state.roomDepth, state.roomHeight || 2.8, supports);
  const root = getRoomShell()?.root;
  if (root && result.properties.attachment !== 'free') {
    const mode = result.properties.attachment;
    const meshes: THREE.Mesh[] = [];
    root.updateWorldMatrix(true, true);
    root.traverse(node => {
      if (!(node instanceof THREE.Mesh) || node.userData.plannerRetiredStructure) return;
      const name=node.name.toLowerCase();
      if (mode==='wall' ? /^wall_wall(?:in|out)/i.test(name) : mode==='floor' ? name.includes('floor') && !name.includes('stair') : name.includes('ceiling')) meshes.push(node);
    });
    if (meshes.length) {
      const [w,h,d]=item.size ?? [1,1,1];
      const box=new THREE.Box3(new THREE.Vector3(-w/2,0,-d/2),new THREE.Vector3(w/2,h,d/2))
        .applyMatrix4(new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(...result.rotation)));
      const directions = mode==='wall' ? [new THREE.Vector3(1,0,0),new THREE.Vector3(-1,0,0),new THREE.Vector3(0,0,-1),new THREE.Vector3(0,0,1)]
        : [mode==='floor' ? new THREE.Vector3(0,-1,0) : new THREE.Vector3(0,1,0)];
      const origin = new THREE.Vector3(...item.position).add(box.getCenter(new THREE.Vector3()));
      const candidates = directions.flatMap(direction => new THREE.Raycaster(origin,direction,0,Math.max(state.roomWidth,state.roomDepth,state.roomHeight)*2)
        .intersectObjects(meshes,false).filter(hit => hit.face && Math.abs(hit.face.normal.clone().transformDirection(hit.object.matrixWorld).dot(direction))>.8)
        .map(hit => ({ hit, direction }))).sort((a,b)=>a.hit.distance-b.hit.distance);
      if (!candidates.length) throw new Error('附近没有可附着的实体表面，请移开门窗或调整家具位置');
      const { hit, direction } = candidates[0];
      const axis=direction.x ? 0 : direction.y ? 1 : 2;
      const key=axis===0?'x':axis===1?'y':'z';
      result.position[axis]=hit.point[key]-(direction[key]>0?box.max[key]:box.min[key]);
    }
  }
  state.upsertPlacedItem(result);
  return result;
}
