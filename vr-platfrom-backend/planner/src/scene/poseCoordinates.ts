import * as THREE from 'three';
import type {PosePart} from '../types';
const cameraTurn=new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0,1,0),Math.PI);
export function encodeWebView(position:THREE.Vector3,rotation:THREE.Quaternion):PosePart{
  const q=rotation.clone().multiply(cameraTurn);
  return {pos:{x:-position.x,y:position.y,z:position.z},rot:{x:q.x,y:-q.y,z:-q.z,w:q.w}};
}
export function decodeTrackedPose(pose:PosePart,position:THREE.Vector3,rotation:THREE.Quaternion){
  position.set(-pose.pos.x,pose.pos.y,pose.pos.z);
  rotation.set(pose.rot.x,-pose.rot.y,-pose.rot.z,pose.rot.w);
}
