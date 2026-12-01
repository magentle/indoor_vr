import * as THREE from 'three';

export interface RoomModelInfo {
  width: number;
  depth: number;
  height: number;
  cx: number;
  cy: number;
  cz: number;
  hasFloor: boolean;
  hasWalls: boolean;
  hasCanonicalFrame?: boolean;
}

export interface RoomShellSize {
  width: number;
  depth: number;
  height: number;
}

/**
 * Identify source floors so a generated fallback never covers their textures.
 * Stair treads and lamps do not count as a room floor.
 */
export function isFloorName(name: string) {
  const n = name.toLowerCase();
  if (!n.includes('floor')) return false;
  return !n.includes('stair') && !n.startsWith('lamp');
}

/**
 * Source walls and their attached trim share the wall prefix. Only boundary
 * segments are eligible for view-dependent cutaway; stairs and lamps stay.
 */
export function isStructuralWallName(name: string) {
  const n = name.toLowerCase();
  if (!n.includes('wall')) return false;
  return !n.includes('stair') && !n.startsWith('lamp');
}

/**
 * Ceilings come out as well, so looking down from above shows the room the way
 * the empty room looks — that one has no ceiling either, and `GeneratedRoomShell`
 * has none to put back, so this is a straight removal.
 *
 * Ceiling-mounted props are named after the ceiling too, and they are the
 * room's light fittings. A ceiling lamp or a ceiling fan is furniture; hiding
 * one would leave the room lit only by the scene lights. Stairwell ceilings are
 * named `Wall_Ceiling_stairs_*`, so this is what catches those.
 */
export function isCeilingName(name: string) {
  const n = name.toLowerCase();
  if (!n.includes('ceil') && !n.includes('roof')) return false;
  return !n.startsWith('lamp') && !n.includes('fan');
}

/**
 * "Is this mesh room structure rather than furniture?" — the single question the
 * presentation pass and the obstacle scans both have to answer.
 *
 * The scans used to re-derive it with a plain `includes('wall'|'floor'|
 * 'ceiling'|'room')` test, which is *wider* than these predicates. Lamps,
 * ceiling fans and stair railings are deliberately spared above because they are
 * furniture — so the bare test left them drawn but with no collision box at all
 * (a `Lamp_ceiling_spot` could be walked through, and any prop named after its
 * room, `Bathroom_sink_double`, went the same way). Asking the same predicate is
 * what makes the set that is drawn and the set that is solid the same set.
 */
export function isRoomStructureName(name: string) {
  return (
    isStructuralWallName(name) || isCeilingName(name) || isFloorName(name)
  );
}

/**
 * Materials are cloned so anything downstream that mutates them cannot corrupt
 * the shared useGLTF cache; `side` and every other property are left exactly as
 * exported.
 *
 * Keep alpha, AO, normal and roughness maps, including double-sided curtains.
 */
function cloneMaterial(material: THREE.Material) {
  return material.clone();
}

/**
 * Makes cached GLB scenes safe to present in the planner without mutating the
 * loader cache. Unsupported MSFT_lod exports contain all LOD meshes as normal
 * children, so keep only the highest-detail child to prevent z-fighting.
 */
export function prepareRoomModel(source: THREE.Group) {
  const clone = source.clone(true);

  clone.traverse((object) => {
    const families = new Map<string, Array<{ child: THREE.Object3D; level: number }>>();
    for (const child of object.children) {
      const match = child.name.match(/^(.*)_LOD0*(\d+)$/i);
      if (!match) continue;
      const family = match[1].toLowerCase();
      const entries = families.get(family) ?? [];
      entries.push({ child, level: Number(match[2]) });
      families.set(family, entries);
    }
    for (const entries of families.values()) {
      const best = Math.min(...entries.map(entry => entry.level));
      // Preserve all parts at the highest available level, not just one mesh.
      entries.forEach(({ child, level }) => { child.visible = child.visible && level === best; });
    }
  });

  clone.traverse((child) => {
    if (!(child instanceof THREE.Mesh)) return;
    child.castShadow = true;
    child.receiveShadow = true;
    child.material = Array.isArray(child.material)
      ? child.material.map((material) => cloneMaterial(material))
      : cloneMaterial(child.material);

    // Preserve textured source structure. Only the roof is permanently cut away
    // in the Web editor; boundary walls are managed by RoomSurfacePresentation.
    child.userData.plannerSourceVisible = child.visible;
    if (isCeilingName(child.name) || child.userData.plannerRetiredStructure) {

      child.visible = false;
    }
  });

  return clone;
}

export function inspectRoomModel(room: THREE.Object3D): RoomModelInfo {
  const floorBounds = new THREE.Box3();
  let hasFloor = false;
  let hasWalls = false;

  room.updateMatrixWorld(true);
  const frameMin = room.getObjectByName('__RoomFrameMin');
  const frameMax = room.getObjectByName('__RoomFrameMax');
  room.traverse((child) => {
    if (!(child instanceof THREE.Mesh) || isCeilingName(child.name)) return;
    if (!(child.userData.plannerSourceVisible ?? child.visible)) return;
    if (isStructuralWallName(child.name)) hasWalls = true;
    if (isFloorName(child.name)) {
      floorBounds.expandByObject(child);
      hasFloor = true;
    }
  });

  const bounds = new THREE.Box3().setFromObject(room);
  const size = bounds.getSize(new THREE.Vector3());
  const center = bounds.getCenter(new THREE.Vector3());
  const floorSize = hasFloor ? floorBounds.getSize(new THREE.Vector3()) : null;

  // Complete source rooms share an explicit floor frame with native Unity.
  // Decorations, wall thickness and basement stairs must not shift the origin.
  if (frameMin && frameMax) {
    const frame = new THREE.Box3().setFromPoints([
      frameMin.getWorldPosition(new THREE.Vector3()),
      frameMax.getWorldPosition(new THREE.Vector3()),
    ]);
    const s = frame.getSize(new THREE.Vector3());
    const c = frame.getCenter(new THREE.Vector3());
    return { width: s.x, depth: s.z, height: s.y, cx: c.x, cy: frame.min.y,
      cz: c.z, hasFloor, hasWalls, hasCanonicalFrame: true };
  }

  return {
    width: floorSize?.x || size.x,
    depth: floorSize?.z || size.z,
    height: size.y,
    cx: center.x,
    cy: bounds.min.y,
    cz: center.z,
    hasFloor,
    hasWalls,
  };
}

export function getRoomShellSize(info: RoomModelInfo): RoomShellSize {
  if (info.hasCanonicalFrame) return { width: info.width, depth: info.depth, height: info.height };
  // @deprecated Generated walls/floors are a temporary compatibility path for
  // incomplete bundled examples. Coordinate and placement logic must not rely
  // on this shell so it can be removed when the demo assets are replaced.
  //
  // No padding: the previous 1.2 m inflation on floor-less models made the room
  // (and therefore the drag bounds) noticeably larger than the furniture area.
  return {
    width: Math.max(info.width, 3.5),
    depth: Math.max(info.depth, 3.5),
    // Generated demo walls represent a normal residential storey. Using the
    // prop bounds here made basement stairs and tall decorations create walls
    // up to 4.5 m high.
    height: info.hasWalls ? Math.max(info.height, 2.8) : 2.8,
  };
}
