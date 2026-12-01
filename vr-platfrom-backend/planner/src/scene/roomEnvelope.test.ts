import { describe, it, expect } from 'vitest';
import * as THREE from 'three';
import {
  applyEnvelopeVisibility,
  collectEnvelopeParts,
  isEnvelopeCandidate,
  resolveHiddenSides,
  type EnvelopeParts,
} from './roomEnvelope';

function box(name: string, size: [number, number, number], position: [number, number, number]) {
  const mesh = new THREE.Mesh(
    new THREE.BoxGeometry(size[0], size[1], size[2]),
    new THREE.MeshBasicMaterial(),
  );
  mesh.name = name;
  mesh.position.set(position[0], position[1], position[2]);
  return mesh;
}

/** Mirrors the shell of `Bathroom_downstairs.glb` (6 x 3 m room, four walls). */
function buildBathroomShell() {
  const root = new THREE.Group();
  root.add(
    box('Floor_6x3', [6, 0.02, 3], [0, 0, 0.4]),
    box('Ceiling_6x3', [6, 0.02, 3], [0, 2.8, 0.4]),
    box('Ceiling_visualizationhelper', [6, 0.02, 3], [0, 2.8, 0.4]),
    box('WallIn_A_3x', [0.1, 2.8, 3], [2.85, 1.4, 0.4]),
    box('WallIn_A_3x (1)', [0.1, 2.8, 3], [-2.9, 1.4, 0.4]),
    box('WallIn_A_3x (2)', [3, 2.8, 0.1], [0, 1.4, 1.75]),
    box('WallIn_B_3x', [3, 2.8, 0.1], [0, 1.4, -2.05]),
    box('Decal_wallIn_A_3x_door', [1.5, 1.4, 0.02], [0, 1, -1]),
    box('Window_singlesmall_vinyl', [1, 1.2, 0.3], [1, 1.1, 1.75]),
    box('Door_mesh_A_L', [1.1, 2.2, 0.2], [-1.5, 1.1, -1.3]),
    box('Sofa_clean', [2, 1, 1], [0, 0.5, 0]),
    box('Lamp_ceiling_circle', [0.6, 0.1, 0.6], [0, 2.6, 0]),
  );
  root.updateMatrixWorld(true);
  return root;
}

function namesOf(parts: EnvelopeParts, side: keyof EnvelopeParts['sides']) {
  return parts.sides[side].map((object) => object.name);
}

function visibility(root: THREE.Object3D) {
  const seen: Record<string, boolean> = {};
  root.traverse((child) => { if (child.name) seen[child.name] = child.visible; });
  return seen;
}

describe('room envelope classification', () => {
  it('treats ceiling lamps as props, not structure', () => {
    expect(isEnvelopeCandidate('Lamp_ceiling_circle')).toBe(false);
    expect(isEnvelopeCandidate('Ceiling_6x3')).toBe(true);
    expect(isEnvelopeCandidate('WallIn_A_3x')).toBe(true);
    expect(isEnvelopeCandidate('Window_singlesmall_vinyl')).toBe(true);
    expect(isEnvelopeCandidate('Sofa_clean')).toBe(false);
  });

  it('returns null for prop-only models so nothing is hidden', () => {
    const root = new THREE.Group();
    root.add(box('Sofa_3seat', [2, 1, 1], [0, 0.5, 0]), box('Table_coffee', [1, 0.4, 0.6], [0, 0.2, 1]));
    root.updateMatrixWorld(true);
    expect(collectEnvelopeParts(root)).toBeNull();
  });

  it('hides a ceiling that has no walls around it (Basement_props)', () => {
    const root = new THREE.Group();
    root.add(
      box('Ceiling_wood_pilar', [0.2, 2.6, 0.2], [1, 1.3, 0]),
      box('Ceiling_wood_3x_single', [3, 0.2, 1], [0, 2.7, 0]),
      box('Storage_box_cardboard_A', [0.7, 0.4, 0.5], [0, 0.2, 1]),
    );
    root.updateMatrixWorld(true);

    const parts = collectEnvelopeParts(root)!;
    expect(parts).not.toBeNull();
    expect(parts.hidden.map((o) => o.name).sort()).toEqual([
      'Ceiling_wood_3x_single',
      'Ceiling_wood_pilar',
    ]);

    applyEnvelopeVisibility(parts, { x: 15, z: 15 });
    const seen = visibility(root);
    expect(seen['Ceiling_wood_pilar']).toBe(false);
    expect(seen['Ceiling_wood_3x_single']).toBe(false);
    expect(seen['Storage_box_cardboard_A']).toBe(true);
  });

  it('assigns every panel and wall attachment to the right side', () => {
    const parts = collectEnvelopeParts(buildBathroomShell())!;
    expect(parts).not.toBeNull();

    expect(namesOf(parts, 'right')).toContain('WallIn_A_3x');
    expect(namesOf(parts, 'left')).toContain('WallIn_A_3x (1)');
    expect(namesOf(parts, 'front')).toEqual(
      expect.arrayContaining(['WallIn_A_3x (2)', 'Window_singlesmall_vinyl']),
    );
    expect(namesOf(parts, 'back')).toEqual(
      expect.arrayContaining(['WallIn_B_3x', 'Decal_wallIn_A_3x_door', 'Door_mesh_A_L']),
    );

    // ceilings are hidden permanently; floors and props stay untouched
    expect(parts.hidden.map((o) => o.name).sort()).toEqual([
      'Ceiling_6x3',
      'Ceiling_visualizationhelper',
    ]);
  });
});

describe('room envelope visibility', () => {
  it('keeps the floor plus the two far walls from the default planner camera', () => {
    const root = buildBathroomShell();
    const parts = collectEnvelopeParts(root)!;

    const hidden = applyEnvelopeVisibility(parts, { x: 15, z: 15 });
    expect(hidden.sort()).toEqual(['front', 'right']);

    const seen = visibility(root);
    expect(seen['Floor_6x3']).toBe(true);
    expect(seen['WallIn_A_3x (1)']).toBe(true); // left, far side
    expect(seen['WallIn_B_3x']).toBe(true); // back, far side
    expect(seen['WallIn_A_3x']).toBe(false); // right, near side
    expect(seen['WallIn_A_3x (2)']).toBe(false); // front, near side
    expect(seen['Ceiling_6x3']).toBe(false);
    expect(seen['Ceiling_visualizationhelper']).toBe(false);
    expect(seen['Sofa_clean']).toBe(true); // furniture is never culled
    expect(seen['Lamp_ceiling_circle']).toBe(true);
  });

  it('flips the hidden pair when the camera orbits to the opposite corner', () => {
    const root = buildBathroomShell();
    const parts = collectEnvelopeParts(root)!;

    applyEnvelopeVisibility(parts, { x: 15, z: 15 });
    const hidden = applyEnvelopeVisibility(parts, { x: -15, z: -15 });
    expect(hidden.sort()).toEqual(['back', 'left']);

    const seen = visibility(root);
    expect(seen['WallIn_A_3x']).toBe(true);
    expect(seen['WallIn_A_3x (2)']).toBe(true);
    expect(seen['WallIn_A_3x (1)']).toBe(false);
    expect(seen['WallIn_B_3x']).toBe(false);
  });

  it('never shows more than three surfaces, from any angle', () => {
    const root = buildBathroomShell();
    const parts = collectEnvelopeParts(root)!;

    for (let angle = 0; angle < Math.PI * 2; angle += Math.PI / 8) {
      const radius = 18;
      applyEnvelopeVisibility(parts, {
        x: Math.cos(angle) * radius,
        z: Math.sin(angle) * radius,
      });
      const seen = visibility(root);
      const surfaces = [
        seen['Floor_6x3'],
        seen['WallIn_A_3x'],
        seen['WallIn_A_3x (1)'],
        seen['WallIn_A_3x (2)'],
        seen['WallIn_B_3x'],
        seen['Ceiling_6x3'],
      ].filter(Boolean).length;
      expect(surfaces).toBe(3);
    }
  });

  it('keeps the last decision while the camera sits above the room centre', () => {
    const bounds = new THREE.Box3(
      new THREE.Vector3(-3, 0, -2.1),
      new THREE.Vector3(3, 2.8, 1.9),
    );
    const axis = { x: 1 as const, z: 1 as const };

    const first = resolveHiddenSides({ x: -15, z: -15 }, bounds, axis);
    expect(first.sort()).toEqual(['back', 'left']);

    // top view: the camera sits on the room centre, so the previous sides stay
    // hidden instead of flickering between the two options
    const top = resolveHiddenSides({ x: 0, z: -0.1 }, bounds, axis);
    expect(top.sort()).toEqual(['back', 'left']);
  });
});
