/**
 * Where each preset-room prop was baked in the shell.
 *
 * Captured while detaching the prop (see `detachBakedProp`), which measures the
 * same anchor the manifest records: bottom centre of the prop's own geometry,
 * yaw from the node's forward axis. Coordinates are room-local, exactly like the
 * poses the collaboration rows carry, so a captured pose can be handed straight
 * to `updateItemPosition`/`updateItemRotation` to put the prop back.
 *
 * Keyed by locator because the pose belongs to the immutable shell, not to any
 * one room: every room built from the same scene restores to the same spot, and
 * a fresh client can restore a prop that somebody else already moved.
 */
export interface DemoOriginalPose {
  position: [number, number, number];
  yaw: number;
}

const originalPoses = new Map<string, DemoOriginalPose>();

export function setDemoOriginalPose(locator: string, pose: DemoOriginalPose) {
  originalPoses.set(locator, pose);
}

export function getDemoOriginalPose(locator: string): DemoOriginalPose | null {
  return originalPoses.get(locator) ?? null;
}
