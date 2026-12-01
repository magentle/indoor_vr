import { useEffect, useMemo } from 'react';
import { useFrame, useThree } from '@react-three/fiber';
import * as THREE from 'three';
import { inspectRoomModel, isCeilingName, isStructuralWallName } from './roomModel';
import { isBakedNode } from './roomShellRegistry';

/** Only boundary slabs may be cut away; interior partitions retain the plan. */
export function boundarySide(box: THREE.Box3, frame: THREE.Box3): { axis: 'x' | 'z'; sign: number } | null {
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  const candidates = (['x', 'z'] as const).flatMap(axis => {
    if (size[axis] > 0.8) return [];
    return [-1, 1].map(sign => ({ axis, sign,
      distance: Math.abs(center[axis] - (sign < 0 ? frame.min[axis] : frame.max[axis])) }));
  }).filter(side => side.distance < 0.5).sort((a, b) => a.distance - b.distance);
  return candidates[0] ?? null;
}

export function attachmentSide(box: THREE.Box3, panels: Array<{ box: THREE.Box3; side: NonNullable<ReturnType<typeof boundarySide>> }>) {
  const center = box.getCenter(new THREE.Vector3());
  const nearest = panels.map(panel => ({ ...panel, distance: panel.box.distanceToPoint(center) }))
    .filter(panel => panel.distance < 0.65).sort((a, b) => a.distance - b.distance)[0];
  return nearest?.side ?? null;
}

export default function RoomSurfacePresentation({ root }: { root: THREE.Object3D }) {
  const gl = useThree(state => state.gl);
  const walls = useMemo(() => {
    root.updateWorldMatrix(true, true);
    const info = inspectRoomModel(root);
    const frame = new THREE.Box3(
      new THREE.Vector3(info.cx - info.width / 2, info.cy, info.cz - info.depth / 2),
      new THREE.Vector3(info.cx + info.width / 2, info.cy + info.height, info.cz + info.depth / 2),
    );
    const entries: Array<{ mesh: THREE.Mesh; side: NonNullable<ReturnType<typeof boundarySide>>; visible: boolean }> = [];
    const panels: Array<{ box: THREE.Box3; side: NonNullable<ReturnType<typeof boundarySide>> }> = [];
    root.traverse(child => {
      if (!(child instanceof THREE.Mesh) || !child.visible || !/^Wall_Wall(?:In|Out)/i.test(child.name)) return;
      const box = new THREE.Box3().setFromObject(child);
      const side = boundarySide(box, frame);
      if (side) panels.push({ box, side });
    });
    root.traverse(child => {
      if (!(child instanceof THREE.Mesh) || !child.visible || isBakedNode(child)
        || !isStructuralWallName(child.name) || isCeilingName(child.name)) return;
      const box = new THREE.Box3().setFromObject(child);
      // Recessed glazing, curtains and door handles belong to their wall, not
      // an independent camera-facing plane. Never apply this to cabinet doors.
      const attachment = /^Wall_.*(?:window|glass|curtain|door|decal|trim)/i.test(child.name);
      const side = (attachment ? attachmentSide(box, panels) : null) ?? boundarySide(box, frame);
      if (side) entries.push({ mesh: child, side, visible: child.visible });
    });
    return { entries, center: frame.getCenter(new THREE.Vector3()), camera: new THREE.Vector3() };
  }, [root]);

  useEffect(() => {
    const anisotropy = Math.min(8, gl.capabilities.getMaxAnisotropy());
    root.traverse(child => {
      if (!(child instanceof THREE.Mesh)) return;
      for (const material of Array.isArray(child.material) ? child.material : [child.material]) {
        for (const value of Object.values(material)) {
          if (value instanceof THREE.Texture && value.anisotropy < anisotropy) {
            value.anisotropy = anisotropy;
            value.needsUpdate = true;
          }
        }
      }
    });
    return () => { walls.entries.forEach(({ mesh, visible }) => { mesh.visible = visible; }); };
  }, [root, gl, walls]);

  useFrame(({ camera }) => {
    camera.getWorldDirection(walls.camera).negate();
    // Use viewing direction (not camera position), so panning an orthographic
    // view does not unexpectedly reveal/hide walls. Small dead zone avoids flicker.
    for (const { mesh, side } of walls.entries) {
      if (isBakedNode(mesh)) continue;
      const facing = walls.camera[side.axis] * side.sign;
      if (facing > 0.08) mesh.visible = false;
      else if (facing < 0.03) mesh.visible = mesh.userData.plannerSourceVisible !== false;
    }
  });
  return null;
}
