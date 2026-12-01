import { describe, expect, it } from 'vitest';
import { createPreviewState, previewReducer } from './previewState';

const entered = () => previewReducer(createPreviewState(), { type: 'enter', roomId: 'bedroom' });

describe('VR preview local interaction state', () => {
  it('starts without a real account or room and rejects room-dependent actions', () => {
    const state = createPreviewState();
    expect(state.roomId).toBeNull();
    for (const action of [{ type: 'save' }, { type: 'add', kind: 'chair' }, { type: 'toggle-menu' }, { type: 'enter', roomId: 'not-a-fixture' }, { type: 'navigate', page: 'menu' }] as const) {
      expect(previewReducer(state, action)).toBe(state);
    }
  });

  it('enters a room and adds furniture without changing the initial saved layout', () => {
    const original = entered();
    const next = previewReducer(original, { type: 'add', kind: 'chair' });
    expect(next.rooms.bedroom.furniture).toHaveLength(3);
    expect(original.rooms.bedroom.furniture).toHaveLength(2);
    expect(next.rooms.bedroom.layouts[0].furniture).toHaveLength(2);
  });

  it('automatically names saves and keeps independent snapshots', () => {
    let state = previewReducer(entered(), { type: 'save' });
    state = previewReducer(state, { type: 'add', kind: 'sofa' });
    state = previewReducer(state, { type: 'save' });
    expect(state.rooms.bedroom.layouts.map((layout) => layout.name)).toEqual(['布局 02', '布局 01', '初始布局']);
    expect(state.rooms.bedroom.layouts.map((layout) => layout.furniture.length)).toEqual([3, 2, 2]);
  });

  it('does not replace furniture until loading is explicitly confirmed', () => {
    const modified = previewReducer(entered(), { type: 'add', kind: 'chair' });
    const selected = previewReducer(modified, { type: 'choose-layout', id: 1 });
    expect(selected.page).toBe('confirm-load');
    expect(selected.rooms.bedroom.furniture).toHaveLength(3);
    const canceled = previewReducer(selected, { type: 'back' });
    expect(canceled.page).toBe('layouts');
    expect(canceled.pendingLayout).toBeNull();
    expect(previewReducer(canceled, { type: 'confirm-load' })).toBe(canceled);
    const loaded = previewReducer(selected, { type: 'confirm-load' });
    expect(loaded.rooms.bedroom.furniture).toEqual(['sofa', 'table']);
    expect(loaded.page).toBe('menu');
  });

  it('isolates rooms and retains demo edits after leaving until page refresh', () => {
    let state = previewReducer(entered(), { type: 'add', kind: 'chair' });
    state = previewReducer(state, { type: 'save' });
    state = previewReducer(state, { type: 'leave' });
    expect(state.roomId).toBeNull();
    state = previewReducer(state, { type: 'enter', roomId: 'kitchen' });
    expect(state.rooms.kitchen.furniture).toHaveLength(2);
    expect(state.rooms.kitchen.layouts).toHaveLength(1);
    expect(previewReducer(state, { type: 'choose-layout', id: 2 })).toBe(state);
    state = previewReducer(state, { type: 'enter', roomId: 'bedroom' });
    expect(state.rooms.bedroom.furniture).toHaveLength(3);
    expect(state.rooms.bedroom.layouts).toHaveLength(2);
    expect(createPreviewState().rooms).toEqual({});
  });

  it('supports back and menu toggling without leaving the room or dropping furniture', () => {
    let state = previewReducer(entered(), { type: 'navigate', page: 'furniture' });
    state = previewReducer(state, { type: 'back' });
    expect(state.page).toBe('menu');
    state = previewReducer(state, { type: 'back' });
    expect(state.hidden).toBe(true);
    state = previewReducer(state, { type: 'back' });
    expect(state.hidden).toBe(false);
    state = previewReducer(state, { type: 'toggle-menu' });
    expect(state.hidden).toBe(true);
    expect(state.roomId).toBe('bedroom');
    expect(state.rooms.bedroom.furniture).toHaveLength(2);
  });
});
