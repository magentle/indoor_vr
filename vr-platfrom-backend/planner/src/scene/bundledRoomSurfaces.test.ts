import { readFileSync, readdirSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';
import * as THREE from 'three';
import { inspectRoomModel, isCeilingName, isFloorName, isStructuralWallName, prepareRoomModel } from './roomModel';

// Read actual shipped GLB node names, not a manually maintained Office-only
// fixture. Geometry/textures need a browser; this checks structural policy.
const directory = resolve(process.cwd(), 'public/assets/models');
const files = readdirSync(directory).filter(name => name.endsWith('.glb'));
const propsOnly = new Set(['Hallway_closetA.glb', 'Hallway_closetB.glb', 'Office_closetA.glb', 'Office_closetB.glb']);

describe('all bundled room surface policies', () => {
  it.each(files)('%s retains original surfaces or explicitly uses fallback', file => {
    const bytes = readFileSync(resolve(directory, file));
    const document = JSON.parse(bytes.subarray(20, 20 + bytes.readUInt32LE(12)).toString('utf8'));
    const room = new THREE.Group();
    for (const node of document.nodes as Array<{ name?: string; mesh?: number; extras?: Record<string, unknown> }>) {
      if (node.mesh === undefined) continue;
      const mesh = new THREE.Mesh(new THREE.BoxGeometry());
      mesh.name = node.name ?? '';
      mesh.userData = node.extras ?? {};
      room.add(mesh);
    }
    const prepared = prepareRoomModel(room);
    const info = inspectRoomModel(prepared);
    expect(info.hasFloor).toBe(!propsOnly.has(file));
    expect(info.hasWalls).toBe(!propsOnly.has(file));
    prepared.traverse(child => {
      if (!(child instanceof THREE.Mesh)) return;
      if (isCeilingName(child.name) || child.userData.plannerRetiredStructure) expect(child.visible).toBe(false);
      else if (isFloorName(child.name) || isStructuralWallName(child.name)) expect(child.visible).toBe(true);
    });
    expect(document.images.length).toBeGreaterThan(0);
  });
});
