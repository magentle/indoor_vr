import * as THREE from 'three';

/**
 * Room envelope culling for the planner's orbiting camera.
 *
 * Bundled scan models differ a lot: most of them only contain props, but a few
 * (`Bathroom_downstairs`, `BIGROOM`, `GuestRoomBox`, `RoomBox`, `Basement_props`)
 * ship a closed shell — floor, ceiling and four walls. Viewed from outside such a
 * box hides every piece of furniture inside it.
 *
 * The planner therefore keeps only the envelope seen in a doll-house view:
 * the floor plus the two walls on the far side of the room, i.e. exactly three
 * surfaces from any orbit angle. The ceiling is always hidden and the two walls
 * between the camera and the room centre are hidden as well.
 */

export type Side = 'left' | 'right' | 'back' | 'front';

export const SIDE_OPPOSITE: Record<Side, Side> = {
  left: 'right',
  right: 'left',
  back: 'front',
  front: 'back',
};

const CEILING_PATTERN = /ceil|roof/i;
const FLOOR_PATTERN = /floor|ground/i;
const WALL_PATTERN = /wall/i;
const ATTACHMENT_PATTERN = /decal|window|door|frame|molding|trim|glass|baseboard|skirting/i;
/** Ceiling lamps are named `Lamp_ceiling_circle` — they are props, not structure. */
const PROP_EXCEPTION_PATTERN = /lamp|light|chandelier|sconce|bulb|fixture|speaker|camera/i;

const THIN_RATIO = 0.6;
const ORBIT_EPSILON = 0.15;

export interface HideAxis {
  x: -1 | 0 | 1;
  z: -1 | 0 | 1;
}

export interface EnvelopeParts {
  /** Always hidden: ceilings, roof beams and Blender visualization helpers. */
  hidden: THREE.Object3D[];
  /** Wall panels and their attachments (windows, doors, decals, moldings). */
  sides: Record<Side, THREE.Object3D[]>;
  /** World-space bounds of the collected shell geometry. */
  bounds: THREE.Box3;
  axis: HideAxis;
  /** Cache of the last applied decision so per-frame calls stay cheap. */
  lastKey: string;
}

const matches = (pattern: RegExp, name: string) => pattern.test(name);
const isPropException = (name: string) => matches(PROP_EXCEPTION_PATTERN, name);

/** True when the object name identifies room structure rather than furniture. */
export function isEnvelopeCandidate(name: string): boolean {
  if (!name) return false;
  if (isPropException(name)) return false;
  return matches(WALL_PATTERN, name) || matches(ATTACHMENT_PATTERN, name) || matches(CEILING_PATTERN, name);
}

/**
 * Assigns one wall panel (or wall attachment) to the room side it belongs to.
 * Thin panels are classified by their thin axis; corner and column pieces are
 * assigned to whichever boundary they sit closest to.
 */
export function resolveSide(box: THREE.Box3, bounds: THREE.Box3): Side {
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  const boundsCenter = bounds.getCenter(new THREE.Vector3());

  const candidates: Array<[Side, number]> = [];
  const ratio = size.z <= 1e-4 ? Infinity : size.x / size.z;

  if (ratio < THIN_RATIO) {
    candidates.push(['left', Math.abs(center.x - bounds.min.x)]);
    candidates.push(['right', Math.abs(bounds.max.x - center.x)]);
  } else if (ratio > 1 / THIN_RATIO) {
    candidates.push(['back', Math.abs(center.z - bounds.min.z)]);
    candidates.push(['front', Math.abs(bounds.max.z - center.z)]);
  } else {
    candidates.push(
      ['left', Math.abs(center.x - bounds.min.x)],
      ['right', Math.abs(bounds.max.x - center.x)],
      ['back', Math.abs(center.z - bounds.min.z)],
      ['front', Math.abs(bounds.max.z - center.z)],
    );
  }
  void boundsCenter;

  candidates.sort((a, b) => a[1] - b[1]);
  return candidates[0][0];
}

function emptySides(): Record<Side, THREE.Object3D[]> {
  return { left: [], right: [], back: [], front: [] };
}

/**
 * Collects the room shell inside `root`. Returns null when the model has no
 * structural geometry at all, which is the case for most bundled examples.
 */
export function collectEnvelopeParts(root: THREE.Object3D): EnvelopeParts | null {
  root.updateMatrixWorld(true);

  const candidates: THREE.Object3D[] = [];
  root.traverse((child) => {
    if (!(child instanceof THREE.Mesh)) return;
    if (!child.visible) return;
    if (isEnvelopeCandidate(child.name)) candidates.push(child);
  });

  if (candidates.length === 0) return null;

  const isCeiling = (object: THREE.Object3D) => matches(CEILING_PATTERN, object.name);
  const panels = candidates.filter((child) => !isCeiling(child));
  const ceilings = candidates.filter(isCeiling);

  // `Basement_props` only ships a beamed ceiling: nothing to side-classify, but
  // the beams still hide the room from above and have to go.
  if (panels.length === 0 && ceilings.length === 0) return null;

  const bounds = new THREE.Box3();
  (panels.length > 0 ? panels : candidates).forEach((child) => bounds.expandByObject(child));
  if (bounds.isEmpty()) return null;

  const parts: EnvelopeParts = {
    hidden: [],
    sides: emptySides(),
    bounds,
    axis: { x: 1, z: 1 },
    lastKey: '',
  };

  for (const child of candidates) {
    if (isCeiling(child)) {
      parts.hidden.push(child);
      continue;
    }
    if (matches(FLOOR_PATTERN, child.name)) {
      // Floors stay visible: furniture is placed on them and the user clicks them.
      continue;
    }
    const box = new THREE.Box3().setFromObject(child);
    if (box.isEmpty()) continue;
    parts.sides[resolveSide(box, bounds)].push(child);
  }

  return parts;
}

/**
 * Decides which two sides sit between the camera and the room, i.e. the sides
 * that must be hidden. When the camera is almost directly above the room centre
 * the previous decision is kept so the envelope does not flicker while orbiting.
 */
export function resolveHiddenSides(
  camera: { x: number; z: number },
  bounds: THREE.Box3,
  axis: HideAxis,
  epsilon = ORBIT_EPSILON,
): Side[] {
  const center = bounds.getCenter(new THREE.Vector3());
  const dx = camera.x - center.x;
  const dz = camera.z - center.z;

  if (Math.abs(dx) > epsilon) axis.x = dx > 0 ? 1 : -1;
  if (Math.abs(dz) > epsilon) axis.z = dz > 0 ? 1 : -1;

  return [
    axis.x > 0 ? 'right' : 'left',
    axis.z > 0 ? 'front' : 'back',
  ];
}

/** Applies envelope visibility. Pass no camera to just re-apply the last axis. */
export function applyEnvelopeVisibility(
  parts: EnvelopeParts,
  cameraPosition?: { x: number; z: number },
): Side[] {
  const hidden: Side[] = cameraPosition
    ? resolveHiddenSides(cameraPosition, parts.bounds, parts.axis)
    : [parts.axis.x > 0 ? 'right' : 'left', parts.axis.z > 0 ? 'front' : 'back'];

  const key = hidden.join(',');
  if (key === parts.lastKey) return hidden;
  parts.lastKey = key;

  for (const object of parts.hidden) object.visible = false;

  (Object.keys(parts.sides) as Side[]).forEach((side) => {
    const visible = !hidden.includes(side);
    for (const object of parts.sides[side]) object.visible = visible;
  });

  return hidden;
}
