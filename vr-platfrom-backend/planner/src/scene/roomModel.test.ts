import { describe, expect, it } from 'vitest';
import * as THREE from 'three';
import {
  getRoomShellSize,
  inspectRoomModel,
  isRoomStructureName,
  isCeilingName,
  prepareRoomModel,
} from './roomModel';

describe('complete source room frame', () => {
  it('uses the original floor instead of the furniture/wall envelope', () => {
    const room = new THREE.Group();
    const min = new THREE.Object3D(); min.name = '__RoomFrameMin'; min.position.set(-3, 0, -3);
    const max = new THREE.Object3D(); max.name = '__RoomFrameMax'; max.position.set(3, 3, 3);
    const stairs = new THREE.Mesh(new THREE.BoxGeometry(1, 9, 1)); stairs.position.set(9, 0, 0);
    room.add(min, max, stairs);
    const info = inspectRoomModel(room);
    expect([info.cx, info.cy, info.cz]).toEqual([0, 0, 0]);
    expect(getRoomShellSize(info)).toEqual({ width: 6, height: 3, depth: 6 });
  });
  it('handles Unity-to-glTF X reflection and narrow closets without padding', () => {
    const room = new THREE.Group(); room.scale.x = -1;
    const min = new THREE.Object3D(); min.name = '__RoomFrameMin'; min.position.set(-1.5, 0, -1);
    const max = new THREE.Object3D(); max.name = '__RoomFrameMax'; max.position.set(1.5, 3, 1);
    room.add(min, max);
    expect(getRoomShellSize(inspectRoomModel(room))).toEqual({ width: 3, height: 3, depth: 2 });
  });
});

// Preserve authored structure and textures, with only ceilings cut away.
describe('source structure preservation', () => {
  it('retains each furniture LOD family independently and does not reorder nodes', () => {
    const source = new THREE.Group();
    for (const name of ['Bed_LOD00', 'Bed_LOD01', 'Book_LOD00', 'Book_LOD01']) {
      const mesh = new THREE.Mesh(new THREE.BoxGeometry()); mesh.name = name; source.add(mesh);
    }
    const prepared = prepareRoomModel(source);
    expect(prepared.children.map(node => node.visible)).toEqual([true, false, true, false]);
    expect(prepared.children.map(node => node.name)).toEqual(source.children.map(node => node.name));
    expect(source.children.every(node => node.visible)).toBe(true);
  });
  it('hides retired door geometry but preserves the node for stable coordinates', () => {
    const source = new THREE.Group();
    const door = new THREE.Mesh(new THREE.BoxGeometry()); door.name = 'Wall_Door_mesh_old';
    door.userData.plannerRetiredStructure = true; source.add(door);
    const prepared = prepareRoomModel(source);
    expect(prepared.children).toHaveLength(1);
    expect(prepared.children[0].visible).toBe(false);
  });
  const named = (name: string) => {
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1));
    mesh.name = name;
    return mesh;
  };
  const visible = (room: THREE.Object3D, name: string) =>
    room.getObjectByName(name)!.visible;

  it('preserves textured walls and floors while cutting away ceilings', () => {
    const room = new THREE.Group();
    room.add(
      named('Wall_WallIn_B_3x'),
      named('Wall_WallOut_6x'),
      named('Ceiling_Ceiling_6x'),
      named('Wall_Ceiling_stairs_basement_A'),
      named('Floor_Floor_6x6'),
    );
    const prepared = prepareRoomModel(room);
    for (const name of [
      'Wall_WallIn_B_3x',
      'Wall_WallOut_6x',
      'Ceiling_Ceiling_6x',
      'Wall_Ceiling_stairs_basement_A',
      'Floor_Floor_6x6',
    ]) {
      expect(visible(prepared, name)).toBe(!name.toLowerCase().includes('ceiling'));
    }
  });

  it('keeps the props whose names only mention a wall, a floor or a ceiling', () => {
    const room = new THREE.Group();
    room.add(
      named('Wall_Stairs_straight_steps'),
      named('Floor_Floor_6x3_stairs_L'),
      named('Lamp_wall_shade'),
      named('Lamp_ceiling_round'),
      named('CeilingFan_Blades'),
      named('Carpet_persian_A'),
    );
    const prepared = prepareRoomModel(room);
    for (const name of [
      'Wall_Stairs_straight_steps',
      'Floor_Floor_6x3_stairs_L',
      'Lamp_wall_shade',
      'Lamp_ceiling_round',
      'CeilingFan_Blades',
      'Carpet_persian_A',
    ]) {
      expect(visible(prepared, name)).toBe(true);
    }
  });

  it('does not replace source structure with the generated shell', () => {
    const room = new THREE.Group();
    room.add(
      named('Wall_WallIn_B_3x'),
      named('Floor_Floor_6x6'),
      named('Wall_Stairs_straight_steps'),
      named('Floor_Floor_6x3_stairs_L'),
    );
    const info = inspectRoomModel(prepareRoomModel(room));
    expect(info.hasWalls).toBe(true);
    expect(info.hasFloor).toBe(true);
  });
});

// The obstacle scans ask this same predicate, so a mesh is solid exactly when it
// is drawn. The names below are the real ones out of the bundled shells: a lamp
// is named after the surface it hangs on, which is why it reads as structure to
// a bare `includes` test and why the scans used to skip every one of them.
describe('what counts as structure for the obstacle scans', () => {
  it('counts the modelled walls, floors and ceilings', () => {
    for (const name of [
      'Wall_WallIn_A_3x',
      'Ceiling_Ceiling_6x6',
      'Wall_Ceiling_stairs_basement_A',
      'Floor_Floor_6x6',
    ]) {
      expect(isRoomStructureName(name)).toBe(true);
    }
  });

  it('counts lamps, fans, stairs and room-named props as solid furniture', () => {
    for (const name of [
      'Lamp_ceiling_spot',
      'Lamp_wall_shade',
      'Lamp_cellar_wall',
      'Lamp_ceiling_fluorescent (2)',
      'CeilingFan_Base',
      'CeilingFan_Lamps',
      'Wall_Stairs_main_steps',
      'Floor_Floor_6x3_stairs_L',
      'Bathroom_sink_double',
      'Bedroom_master__1_',
    ]) {
      expect(isRoomStructureName(name)).toBe(false);
    }
  });

  it('preserves source walls and floors while cutting away only ceilings', () => {
    // Structure classification is not a blanket visibility rule.
    for (const name of [
      'Wall_WallIn_A_3x',
      'Ceiling_Ceiling_6x6',
      'Floor_Floor_6x6',
      'Lamp_ceiling_spot',
      'Lamp_wall_shade',
      'CeilingFan_Blades',
      'Wall_Stairs_main_steps',
      'Bathroom_sink_double',
    ]) {
      const mesh = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1));
      mesh.name = name;
      const room = new THREE.Group();
      room.add(mesh);
      expect(prepareRoomModel(room).getObjectByName(name)!.visible)
        .toBe(!isCeilingName(name));
    }
  });
});
