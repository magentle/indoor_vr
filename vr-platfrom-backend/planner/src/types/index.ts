export interface FurnitureCategory {
  category: string;
  style: string;
  material: string | null;
  model_id: string;
  super_category?: string;
  'super-category'?: string;
  theme: string | null;
}

export interface FurnitureData {
  model_id: string;
  image: string;
  server_url?: string;
  category: FurnitureCategory;
}

export interface FurnitureProperties {
  lightEnabled?: boolean;
  gravity: boolean;
  upright: boolean;
  attachment: 'free' | 'floor' | 'wall' | 'ceiling';
  wallSide: 'xMin' | 'xMax' | 'zMin' | 'zMax';
}

export interface PlacedFurniture extends FurnitureData {
  properties?: FurnitureProperties;
  instanceId: string;
  size?: [number, number, number];
  position: [number, number, number];
  rotation?: [number, number, number];
  objectId?: string;
  ownerId?: string;
  isRemote?: boolean;
  scene?: string;
  version?: number;
}

export interface CollabFurniture {
  properties?: FurnitureProperties;
  objectId: string;
  prefab: string;
  pos: { x: number; y: number; z: number };
  rot: { x: number; y: number; z: number; w: number };
  scale: { x: number; y: number; z: number };
  version: number;
}

/**
 * Props baked into a preset room shell. Clients hide all of them and then
 * materialise the rows that still exist, so a prop deleted by one user stays
 * gone for everyone who joins later: the shell GLB itself is immutable.
 */
export interface DemoShellProps {
  sceneId: string;
  locators: string[];
  /** Prop locator -> locators of the nodes the exporter placed beside it. */
  parts?: Record<string, string[]>;
}

export interface PresenceUser {
  pose?: PlayerPose | null;
  userId: string | null;
  username: string;
  clientId: string;
  clientType: 'web' | 'unity';
}

export interface RoomInfo {
  id: string;
  name: string;
  scene_id: string;
  scene_name?: string | null;
  scene_is_system?: boolean;
  created_by: string;
  is_system?: boolean;
  online_count: number;
  /**
   * Persisted floor plan of the AI blank room. Null/absent means it was never
   * resized, so the client defaults apply. Scanned rooms never set these.
   */
  room_width?: number | null;
  room_depth?: number | null;
  room_height?: number | null;
  created_at: string;
}

export interface SceneInfo {
  id: string;
  name: string;
  status: 'uploaded' | 'processing' | 'completed' | 'failed';
  isSystem: boolean;
  metadata?: {
    demoId?: string;
    floor?: string;
    position?: [number, number, number];
  } | null;
  originalFilename: string;
  createdAt: string;
}

export interface LayoutInfo {
  id: string;
  room_id: string;
  name: string;
  description?: string | null;
  furniture_data: CollabFurniture[];
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface AIRoomDimensions {
  width: number;
  depth: number;
  height: number;
}

export interface AILayoutResult {
  conversation_id: string | null;
  summary: string;
  design_decisions: string[];
  skipped: string[];
  furniture_count: number;
  room: AIRoomDimensions;
  /** Upstream status, e.g. "complete" or "partial". */
  status: string;
  /** False when the upstream ran out of its own budget mid-generation. */
  complete: boolean;
}

export type OutgoingCollabMessage = Record<string, unknown> & { type: string };

export type CollabMessage =
  | { type: 'furniture_rollback'; payload: CollabFurniture; message: string }
  | ({ type: 'player_pose'; srvTs: number } & PresenceUser)
  | { type: 'welcome'; userId: string | null; clientId: string; roomId: string; checkpointSeconds?: number }
  | { type: 'pong'; ts: number }
  | {
      type: 'sync_full';
      state: CollabFurniture[];
      srvTs: number;
      demo?: DemoShellProps;
      /** Present once the room has a persisted floor plan (AI blank room). */
      room?: AIRoomDimensions;
    }
  | { type: 'presence_full'; users: PresenceUser[] }
  | ({ type: 'user_online'; srvTs: number } & PresenceUser)
  | ({ type: 'user_offline'; srvTs: number } & PresenceUser)
  | { type: 'create_furniture'; from: string; payload: CollabFurniture; srvTs: number }
  | { type: 'drag_update'; from: string; payload: CollabFurniture; srvTs: number }
  | { type: 'delete_furniture'; from: string; payload: { objectId: string }; srvTs: number }
  | { type: 'furniture_locked'; objectId: string; by: string }
  | { type: 'furniture_unlocked'; objectId: string }
  | { type: 'room_deleted'; roomId: string; message: string }
  | { type: 'error'; code?: string; message: string; objectId?: string; by?: string; payload?: CollabFurniture };

export interface PosePart { pos: {x:number;y:number;z:number}; rot:{x:number;y:number;z:number;w:number} }
export interface PlayerPose {head:PosePart;left:PosePart|null;right:PosePart|null}
