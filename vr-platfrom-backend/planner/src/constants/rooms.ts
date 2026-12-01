/**
 * The procedurally drawn room an AI layout is allowed to resize.
 *
 * Scanned rooms are never resized: Web and Unity share their geometry through
 * the GLB, so the AI's floor plan is ignored there on the server as well.
 */
export const AI_BLANK_ROOM_SCENE_ID = 'demo-ai_empty_room';

/**
 * Dimensions used before a blank room has ever been resized. Must match the
 * backend's `sync_full` default (it omits the room block until a size is
 * persisted) and `app/services/empty_room_asset.py`.
 */
export const DEFAULT_ROOM_SIZE = { width: 6, depth: 6, height: 2.8 } as const;

export function isBlankRoom(sceneId: string | null | undefined): boolean {
  return sceneId === AI_BLANK_ROOM_SCENE_ID;
}
