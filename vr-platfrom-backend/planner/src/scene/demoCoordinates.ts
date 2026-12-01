/**
 * Wire ↔ Web pose bridge for the props baked into a preset room shell.
 *
 * The server's demo poses (`data/demo_furniture_manifest.json`, built by
 * `scripts/build_demo_furniture_manifest.py`) are already room-local: the
 * bottom centre of the prop's baked geometry, measured from the authored
 * `__RoomFrameMin`/`__RoomFrameMax` box — its centre in x/z and its **floor**
 * (min) y. Both clients re-centre the shell onto that same point before they
 * place anything, so the wire pose *is* the editor pose, and the only remaining
 * difference is handedness: Unity negates x, glTF does not.
 *
 * An older build compensated a legacy origin here — the complete GLB's
 * geometric AABB bottom, whose floor slab underside sits half a metre below the
 * walking surface. The manifest moved to the floor frame, the compensation was
 * left in place, and every preset prop of a lobby room sank by the slab
 * thickness while `#/demo` (which draws the baked props in place) stayed flush.
 * Unity's `DemoFurnitureVisualOffset` was the same leftover; both were removed
 * together, and `scripts/repair_demo_pose_convention.py` rebased the rooms that
 * had been seeded under the AABB convention.
 */
export function wireToWebPosition(position: { x: number; y: number; z: number }): [number, number, number] {
  return [-position.x, position.y, position.z];
}

export function webToWirePosition(position: { x: number; y: number; z: number }) {
  return { x: -position.x, y: position.y, z: position.z };
}
