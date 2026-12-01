import {useRef} from 'react';
import {useFrame,useThree} from '@react-three/fiber';
import {Html} from '@react-three/drei';
import * as THREE from 'three';
import collab from '../api/collab';
import useStore from '../store/useStore';
import {usePoseStore, type TrackedUser} from '../store/poseStore';
import type {PosePart} from '../types';
import {encodeWebView,decodeTrackedPose} from './poseCoordinates';

function Marker({part,user,color}:{part:'head'|'left'|'right';user:TrackedUser;color:string}){
  const group=useRef<THREE.Group>(null);
  const first=useRef(true);
  const pos=useRef(new THREE.Vector3());const rot=useRef(new THREE.Quaternion());
  useFrame((_,dt)=>{
    if(!group.current)return;
    const pose:PosePart|null=user.pose[part];
    group.current.visible=!!pose && performance.now()-user.seen<5000;
    if(!pose)return;
    decodeTrackedPose(pose,pos.current,rot.current);
    const a=first.current?1:1-Math.exp(-15*dt);first.current=false;
    group.current.position.lerp(pos.current,a);group.current.quaternion.slerp(rot.current,a);
  });
  return <group ref={group}>
    <mesh raycast={()=>{}}><sphereGeometry args={[part==='head'?.12:.055,12,8]}/><meshBasicMaterial color={color}/></mesh>
    {part==='head' && <><mesh position={[0,0,.15]} raycast={()=>{}}><boxGeometry args={[.04,.04,.12]}/><meshBasicMaterial color={color}/></mesh>
    <Html position={[0,.28,0]} center style={{pointerEvents:'none',whiteSpace:'nowrap',background:'#123330dd',color:'white',padding:'3px 7px',borderRadius:5,fontSize:12}}>{user.username} · {user.clientType==='web'?'Web':'VR'} · {user.clientId.slice(0,4)}</Html></>}
  </group>;
}
export default function RemotePlayers(){
  const users=usePoseStore(s=>s.users);const {camera}=useThree();const next=useRef(0);
  const p=useRef(new THREE.Vector3());const q=useRef(new THREE.Quaternion());
  useFrame(()=>{
    const s=useStore.getState();const now=performance.now();
    if(!s.activeRoom||!s.collabConnected||!s.clientId||now<next.current)return;
    next.current=now+250;camera.getWorldPosition(p.current);camera.getWorldQuaternion(q.current);
    // Canonical poses use Unity +Z forward. Three cameras look down local -Z.
    collab.send({type:'player_pose',pose:{head:encodeWebView(p.current,q.current),left:null,right:null}});
  });
  return <group name="RemotePlayers">{Object.values(users).map(user=><group key={user.clientId}>{(['head','left','right'] as const).map(part=><Marker key={part} part={part} user={user} color={user.clientType==='web'?'#eaba6b':'#5fe0bf'}/>)}</group>)}</group>;
}
