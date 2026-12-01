import { create } from 'zustand';
import type {
  FurnitureData,
  PlacedFurniture,
  PresenceUser,
  RoomInfo,
} from '../types';
import {
  findValidPlacement,
  storeObstaclesToPlacement,
  toCollisionBoxes,
} from '../scene/furniturePlacement';
import { DEFAULT_ROOM_SIZE, isBlankRoom } from '../constants/rooms';

export interface UserInfo {
  id: string;
  username: string;
  email?: string;
}

export interface StaticObstacle {
  id: string;
  x: number;
  y: number;
  z: number;
  w: number;
  h: number;
  d: number;
}

type ViewMode = 'dollhouse' | 'top' | 'front' | 'back' | 'left' | 'right';

interface AppState {
  token: string | null;
  user: UserInfo | null;
  isAuthModalOpen: boolean;
  setAuthModalOpen: (open: boolean) => void;
  loginSuccess: (token: string, user: UserInfo) => void;
  logout: () => void;

  activeRoom: RoomInfo | null;
  enterRoom: (room: RoomInfo) => void;
  leaveRoom: () => void;

  furnitureList: FurnitureData[];
  setFurnitureList: (list: FurnitureData[]) => void;
  cameraMode: 'dollhouse' | 'top' | 'side';
  setCameraMode: (mode: 'dollhouse' | 'top' | 'side') => void;
  isSidebarOpen: boolean;
  toggleSidebar: () => void;

  placedItems: PlacedFurniture[];
  replacePlacedItems: (items: PlacedFurniture[]) => void;
  addPlacedItem: (item: PlacedFurniture) => void;
  upsertPlacedItem: (item: PlacedFurniture) => void;
  removeLastItem: () => void;
  updateItemPosition: (id: string, position: [number, number, number]) => void;
  updateItemRotation: (id: string, rotation: [number, number, number]) => void;
  updateItemSize: (id: string, size: [number, number, number]) => void;
  duplicateItem: (id: string) => void;
  rotateItem: (id: string) => void;
  removePlacedItem: (id: string) => void;
  selectedItemId: string | null;
  setSelectedItemId: (id: string | null) => void;

  staticObstacles: StaticObstacle[];
  setStaticObstacles: (obstacles: StaticObstacle[]) => void;
  isDragging: boolean;
  setIsDragging: (dragging: boolean) => void;
  viewMode: ViewMode;
  setViewMode: (mode: ViewMode) => void;
  roomWidth: number;
  roomDepth: number;
  roomHeight: number;
  setRoomSize: (width: number, depth: number, height: number) => void;

  currentScene: string;
  savedScenes: Record<string, PlacedFurniture[]>;
  saveCurrentScene: () => void;
  setCurrentScene: (scene: string) => void;
  addToSavedScene: (scene: string, item: PlacedFurniture) => void;
  /** True while the room being switched to is still loading — drives the overlay in RoomScene. */
  sceneLoading: boolean;
  setSceneLoading: (loading: boolean) => void;

  clientId: string | null;
  setClientId: (id: string | null) => void;
  collabConnected: boolean;
  setCollabConnected: (connected: boolean) => void;
  collabEnabled: boolean;
  setCollabEnabled: (enabled: boolean) => void;
  onlineUsers: number;
  setOnlineUsers: (count: number) => void;
  presence: PresenceUser[];
  setPresence: (users: PresenceUser[]) => void;
  lockedBy: Record<string, string>;
  setFurnitureLock: (objectId: string, clientId: string | null) => void;

  activeSidebarTab: 'add' | 'recommend' | 'ai';
  setActiveSidebarTab: (tab: 'add' | 'recommend' | 'ai') => void;
  currentRecommendItem: FurnitureData | null;
  setCurrentRecommendItem: (item: FurnitureData | null) => void;
  aiConversationId: string | null;
  setAiConversationId: (id: string | null) => void;
}

const persistedUser = (() => {
  try {
    return JSON.parse(localStorage.getItem('app_user') || 'null');
  } catch {
    return null;
  }
})();

const useStore = create<AppState>((set) => ({
  token: localStorage.getItem('app_token'),
  user: persistedUser,
  isAuthModalOpen: false,
  setAuthModalOpen: (isAuthModalOpen) => set({ isAuthModalOpen }),
  loginSuccess: (token, user) => {
    localStorage.setItem('app_token', token);
    localStorage.setItem('app_user', JSON.stringify(user));
    set({ token, user, isAuthModalOpen: false });
  },
  logout: () => {
    localStorage.removeItem('app_token');
    localStorage.removeItem('app_user');
    set({
      token: null,
      user: null,
      activeRoom: null,
      collabEnabled: false,
      placedItems: [],
    });
  },

  activeRoom: null,
  enterRoom: (activeRoom) =>
    set({
      activeRoom,
      // A blank room keeps its persisted floor plan on the server. Apply it
      // before the socket's `sync_full` arrives, and fall back to the defaults
      // when it was never resized so a previous blank room's size cannot leak.
      ...(isBlankRoom(activeRoom.scene_id)
        ? {
            roomWidth: activeRoom.room_width ?? DEFAULT_ROOM_SIZE.width,
            roomDepth: activeRoom.room_depth ?? DEFAULT_ROOM_SIZE.depth,
            roomHeight: activeRoom.room_height ?? DEFAULT_ROOM_SIZE.height,
          }
        : {}),
      currentScene: '__formal_room__',
      placedItems: [],
      selectedItemId: null,
      collabEnabled: true,
      // ScanRoom loads the room over the network, so the overlay stays up until
      // it reports the room is in the scene.
      sceneLoading: true,
    }),
  leaveRoom: () =>
    set({
      activeRoom: null,
      collabEnabled: false,
      collabConnected: false,
      clientId: null,
      presence: [],
      onlineUsers: 0,
      lockedBy: {},
      placedItems: [],
      selectedItemId: null,
      sceneLoading: false,
    }),

  furnitureList: [],
  setFurnitureList: (furnitureList) => set({ furnitureList }),
  cameraMode: 'dollhouse',
  setCameraMode: (cameraMode) => set({ cameraMode }),
  isSidebarOpen: true,
  toggleSidebar: () => set((state) => ({ isSidebarOpen: !state.isSidebarOpen })),

  placedItems: [],
  replacePlacedItems: (placedItems) => set({ placedItems, selectedItemId: null }),
  addPlacedItem: (item) =>
    set((state) => ({
      placedItems: [...state.placedItems, { ...item, rotation: item.rotation || [0, 0, 0] }],
    })),
  upsertPlacedItem: (item) =>
    set((state) => {
      const index = state.placedItems.findIndex(
        (current) => (current.objectId || current.instanceId) === (item.objectId || item.instanceId),
      );
      if (index < 0) return { placedItems: [...state.placedItems, item] };
      const placedItems = [...state.placedItems];
      placedItems[index] = { ...placedItems[index], ...item, size: placedItems[index].size };
      return { placedItems };
    }),
  removeLastItem: () => set((state) => ({ placedItems: state.placedItems.slice(0, -1) })),
  updateItemPosition: (id, position) =>
    set((state) => ({
      placedItems: state.placedItems.map((item) =>
        item.instanceId === id ? { ...item, position } : item,
      ),
    })),
  updateItemRotation: (id, rotation) =>
    set((state) => ({
      placedItems: state.placedItems.map((item) =>
        item.instanceId === id ? { ...item, rotation } : item,
      ),
    })),
  updateItemSize: (id, size) =>
    set((state) => ({
      placedItems: state.placedItems.map((item) =>
        item.instanceId === id ? { ...item, size } : item,
      ),
    })),
  duplicateItem: (id) =>
    set((state) => {
      const original = state.placedItems.find((item) => item.instanceId === id);
      if (!original) return state;
      const instanceId = crypto.randomUUID();
      const size = original.size || ([1, 1, 1] as [number, number, number]);
      const position = findValidPlacement(
        size,
        original.position[1] >= state.roomHeight - 0.5,
        { width: state.roomWidth, depth: state.roomDepth, height: state.roomHeight },
        // 复制源本身不参与碰撞，否则新位置一定会和它自己重叠
        toCollisionBoxes(
          state.placedItems.filter((item) => item.instanceId !== id),
        ),
        toCollisionBoxes(storeObstaclesToPlacement(state.staticObstacles)),
      );
      const copy: PlacedFurniture = {
        ...original,
        instanceId,
        objectId: instanceId,
        position,
        rotation: original.rotation || [0, 0, 0],
      };
      return { placedItems: [...state.placedItems, copy], selectedItemId: instanceId };
    }),
  rotateItem: (id) =>
    set((state) => ({
      placedItems: state.placedItems.map((item) => {
        if (item.instanceId !== id) return item;
        // 每次顺时针旋转 90 度
        const currentRotY = item.rotation ? item.rotation[1] : 0;
        return { ...item, rotation: [0, currentRotY + Math.PI / 2, 0] };
      }),
    })),
  removePlacedItem: (id) =>
    set((state) => ({
      placedItems: state.placedItems.filter(
        (item) => item.instanceId !== id && item.objectId !== id,
      ),
      selectedItemId: state.selectedItemId === id ? null : state.selectedItemId,
    })),
  selectedItemId: null,
  setSelectedItemId: (selectedItemId) => set({ selectedItemId }),

  staticObstacles: [],
  setStaticObstacles: (staticObstacles) => set({ staticObstacles }),
  isDragging: false,
  setIsDragging: (isDragging) => set({ isDragging }),
  viewMode: 'dollhouse',
  setViewMode: (viewMode) => set({ viewMode }),
  roomWidth: DEFAULT_ROOM_SIZE.width,
  roomDepth: DEFAULT_ROOM_SIZE.depth,
  roomHeight: DEFAULT_ROOM_SIZE.height,
  setRoomSize: (roomWidth, roomDepth, roomHeight) =>
    set({ roomWidth, roomDepth, roomHeight }),

  currentScene: 'Bedroom_girl',
  savedScenes: {},
  sceneLoading: false,
  setSceneLoading: (sceneLoading) => set({ sceneLoading }),
  saveCurrentScene: () =>
    set((state) => ({
      savedScenes: { ...state.savedScenes, [state.currentScene]: [...state.placedItems] },
    })),
  setCurrentScene: (currentScene) =>
    set((state) => ({
      savedScenes: { ...state.savedScenes, [state.currentScene]: [...state.placedItems] },
      currentScene,
      placedItems: state.savedScenes[currentScene] || [],
      selectedItemId: null,
      // RoomScene clears this once the new model is in the scene.
      sceneLoading: true,
    })),
  addToSavedScene: (scene, item) =>
    set((state) => ({
      savedScenes: {
        ...state.savedScenes,
        [scene]: [...(state.savedScenes[scene] || []), item],
      },
    })),

  clientId: null,
  setClientId: (clientId) => set({ clientId }),
  collabConnected: false,
  setCollabConnected: (collabConnected) => set({ collabConnected }),
  collabEnabled: false,
  setCollabEnabled: (collabEnabled) => set({ collabEnabled }),
  onlineUsers: 0,
  setOnlineUsers: (onlineUsers) => set({ onlineUsers }),
  presence: [],
  setPresence: (presence) => set({ presence, onlineUsers: presence.length }),
  lockedBy: {},
  setFurnitureLock: (objectId, clientId) =>
    set((state) => {
      const lockedBy = { ...state.lockedBy };
      if (clientId) lockedBy[objectId] = clientId;
      else delete lockedBy[objectId];
      return { lockedBy };
    }),

  activeSidebarTab: 'add',
  setActiveSidebarTab: (activeSidebarTab) => set({ activeSidebarTab }),
  currentRecommendItem: null,
  setCurrentRecommendItem: (currentRecommendItem) => set({ currentRecommendItem }),
  aiConversationId: null,
  setAiConversationId: (aiConversationId) => set({ aiConversationId }),
}));

window.addEventListener('planner-auth-expired', () => useStore.getState().logout());

export default useStore;
