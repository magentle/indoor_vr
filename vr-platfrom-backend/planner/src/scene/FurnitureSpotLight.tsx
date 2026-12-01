import { useMemo, useRef } from 'react';
import { useFrame } from '@react-three/fiber';
import * as THREE from 'three';

export default function FurnitureSpotLight({ height }: { height: number }) {
  const light = useRef<THREE.SpotLight>(null);
  const target = useMemo(() => new THREE.Object3D(), []);
  useFrame(() => {
    if (!light.current) return;
    light.current.getWorldPosition(target.position);
    target.position.y -= 1;
    target.updateMatrixWorld();
  });
  return <spotLight ref={light} target={target} position={[0,height,0]}
    color="#ffe6bd" intensity={6} distance={5} decay={2}
    angle={40*Math.PI/180} penumbra={.375} />;
}
