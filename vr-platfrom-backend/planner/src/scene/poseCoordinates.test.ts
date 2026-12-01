import {describe,it,expect} from 'vitest';
import * as THREE from 'three';
import {encodeWebView,decodeTrackedPose} from './poseCoordinates';
describe('Web/Unity player coordinate contract',()=>{
  it('preserves height and mirrors X only',()=>{
    const pose=encodeWebView(new THREE.Vector3(2,1.65,-3),new THREE.Quaternion());
    expect(pose.pos).toEqual({x:-2,y:1.65,z:-3});
    const p=new THREE.Vector3(),q=new THREE.Quaternion();decodeTrackedPose(pose,p,q);
    expect(p.toArray()).toEqual([2,1.65,-3]);
  });
  it('marker +Z faces the same direction as camera -Z, including pitch',()=>{
    for(const angles of [[0,0,0],[.3,1.2,0],[-.6,-2,.1]]){
      const camera=new THREE.Quaternion().setFromEuler(new THREE.Euler(...angles as [number,number,number]));
      const pose=encodeWebView(new THREE.Vector3(),camera);
      const marker=new THREE.Quaternion();decodeTrackedPose(pose,new THREE.Vector3(),marker);
      expect(new THREE.Vector3(0,0,1).applyQuaternion(marker).distanceTo(new THREE.Vector3(0,0,-1).applyQuaternion(camera))).toBeLessThan(1e-6);
    }
  });
});
