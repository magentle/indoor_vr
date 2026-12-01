/** Local interaction fixtures only. Never persisted or sent to the collaboration API. */
export const previewRooms = [
  { id: 'bedroom', name: '少女卧室', scene: 'Bedroom_girl', detail: '熟悉移动与家具操作', kind: '示例空间' },
  { id: 'kitchen', name: '明亮厨房', scene: 'Kitchen', detail: '体验厨房空间布置', kind: '示例空间' },
  { id: 'dining', name: '温馨餐厅', scene: 'Dining_room', detail: '探索餐桌与座椅搭配', kind: '示例空间' },
  { id: 'shared-a', name: '一起布置客厅', scene: '协作房间 A', detail: '公共房间入口演示', kind: '模拟公共房间' },
  { id: 'shared-b', name: '我们的设计空间', scene: '协作房间 B', detail: '公共房间入口演示', kind: '模拟公共房间' },
] as const;

export type FurnitureKind = 'chair' | 'sofa' | 'table';
export type PreviewPage = 'home' | 'rooms' | 'menu' | 'furniture' | 'layouts' | 'confirm-load';
export interface PreviewLayout { id: number; name: string; furniture: FurnitureKind[] }
interface PreviewRoomState { furniture: FurnitureKind[]; layouts: PreviewLayout[] }
export interface PreviewState {
  page: PreviewPage;
  roomId: string | null;
  rooms: Record<string, PreviewRoomState>;
  hidden: boolean;
  pendingLayout: number | null;
  notice: string;
}
export type PreviewAction =
  | { type: 'navigate'; page: Exclude<PreviewPage, 'confirm-load'> }
  | { type: 'enter'; roomId: string }
  | { type: 'add'; kind: FurnitureKind }
  | { type: 'save' }
  | { type: 'choose-layout'; id: number }
  | { type: 'confirm-load' }
  | { type: 'back' }
  | { type: 'toggle-menu' }
  | { type: 'leave' };

export function createPreviewState(): PreviewState {
  return { page: 'home', roomId: null, rooms: {}, hidden: false, pendingLayout: null, notice: '' };
}
const initialRoom = (): PreviewRoomState => ({
  furniture: ['sofa', 'table'],
  layouts: [{ id: 1, name: '初始布局', furniture: ['sofa', 'table'] }],
});

export function previewReducer(state: PreviewState, action: PreviewAction): PreviewState {
  const room = state.roomId ? state.rooms[state.roomId] : undefined;
  const updateRoom = (next: PreviewRoomState, notice: string): PreviewState => ({
    ...state, rooms: { ...state.rooms, [state.roomId!]: next }, notice,
  });
  switch (action.type) {
    case 'navigate':
      if (!room && !['home', 'rooms'].includes(action.page)) return state;
      return { ...state, page: action.page, pendingLayout: null, notice: '', hidden: false };
    case 'enter':
      if (!previewRooms.some((entry) => entry.id === action.roomId)) return state;
      return { ...state, roomId: action.roomId, page: 'menu', hidden: false, pendingLayout: null,
        rooms: { ...state.rooms, [action.roomId]: state.rooms[action.roomId] ?? initialRoom() }, notice: '已进入演示空间' };
    case 'add':
      return room ? updateRoom({ ...room, furniture: [...room.furniture, action.kind] }, '已添加到演示布局') : state;
    case 'save': {
      if (!room) return state;
      const id = Math.max(0, ...room.layouts.map((layout) => layout.id)) + 1;
      const name = `布局 ${String(id - 1).padStart(2, '0')}`;
      return updateRoom({ ...room, layouts: [{ id, name, furniture: [...room.furniture] }, ...room.layouts] }, `已保存「${name}」· 仅本次预览有效`);
    }
    case 'choose-layout':
      return room?.layouts.some((layout) => layout.id === action.id)
        ? { ...state, pendingLayout: action.id, page: 'confirm-load', notice: '' } : state;
    case 'confirm-load': {
      const layout = room?.layouts.find((entry) => entry.id === state.pendingLayout);
      if (!room || !layout || state.page !== 'confirm-load') return state;
      return { ...updateRoom({ ...room, furniture: [...layout.furniture] }, `已加载「${layout.name}」`), page: 'menu', pendingLayout: null };
    }
    case 'back':
      if (state.hidden) return { ...state, hidden: false, page: 'menu' };
      if (state.page === 'confirm-load') return { ...state, page: 'layouts', pendingLayout: null };
      if (state.page === 'menu') return { ...state, hidden: true };
      return { ...state, page: room ? 'menu' : 'home', notice: '', pendingLayout: null };
    case 'toggle-menu':
      return room ? { ...state, hidden: !state.hidden, page: 'menu', pendingLayout: null, notice: '' } : state;
    case 'leave':
      return { ...state, roomId: null, page: 'home', hidden: false, pendingLayout: null, notice: '已离开 · 演示布局保留至页面刷新' };
  }
}
