import { beforeEach, describe, expect, it, vi } from 'vitest';
import { renderToStaticMarkup } from 'react-dom/server';
import type { RoomInfo } from '../../types';

const mocks = vi.hoisted(() => ({
  state: {
    token: null as string | null,
    user: null as { id: string; username: string } | null,
    setAuthModalOpen: () => {}, enterRoom: () => {}, logout: () => {},
  },
  rooms: { rooms: [] as RoomInfo[], loading: false, error: '', refresh: () => {} },
  health: { status: 'online', retry: () => {} },
}));

vi.mock('../../store/useStore', () => ({
  default: Object.assign((selector: (state: typeof mocks.state) => unknown) => selector(mocks.state), { getState: () => mocks.state }),
}));
vi.mock('./useStartData', () => ({ useStartRooms: () => mocks.rooms, useStartHealth: () => mocks.health }));
vi.mock('../AuthModal', () => ({ default: () => null }));

import StartPreview from './StartPreview';

describe('start preview rendering', () => {
  beforeEach(() => {
    vi.stubGlobal('location', { origin: 'http://localhost:15005' });
    mocks.state.token = null;
    mocks.state.user = null;
    mocks.rooms.rooms = [];
    mocks.rooms.loading = false;
    mocks.rooms.error = '';
    mocks.health.status = 'online';
  });

  it('keeps existing lobby and demo links and gates public rooms when signed out', () => {
    const html = renderToStaticMarkup(<StartPreview />);
    expect(html).toContain('href="#/"');
    expect(html).toContain('href="#/demo"');
    expect(html).toContain('登录并探索房间');
    expect(html).toMatch(/disabled=""[^>]*>加入所选房间/);
    expect(html).toContain('非实时场景');
  });

  it('shows a meaningful empty state after signing in', () => {
    mocks.state.token = 'test-token';
    mocks.state.user = { id: 'test-user', username: '预览测试' };
    const html = renderToStaticMarkup(<StartPreview />);
    expect(html).toContain('留白，也是一种开始');
    expect(html).toContain('创建一个房间');
    expect(html).not.toContain('登录并探索房间');
  });

  it('renders server rooms and online counts without inventing membership', () => {
    mocks.state.token = 'test-token';
    mocks.rooms.rooms = [{ id: 'room-a', name: '共同设计 <A>', scene_id: 'scene-a', scene_name: 'Kitchen', online_count: 3, created_by: 'owner', created_at: '2026-09-03' }];
    const html = renderToStaticMarkup(<StartPreview />);
    expect(html).toContain('共同设计 &lt;A&gt;');
    expect(html).toContain('3 位成员在线');
    expect(html).toContain('Kitchen');
    expect(html).toContain('aria-pressed="false"');
    expect(html).not.toContain('留白，也是一种开始');
  });

  it('separates request failures from an empty room list', () => {
    mocks.state.token = 'test-token';
    mocks.rooms.error = '测试网络错误';
    const html = renderToStaticMarkup(<StartPreview />);
    expect(html).toContain('暂时无法获取房间');
    expect(html).toContain('role="alert"');
    expect(html).not.toContain('留白，也是一种开始');
  });

  it('shows loading feedback and disables refresh during requests', () => {
    mocks.state.token = 'test-token';
    mocks.rooms.loading = true;
    const html = renderToStaticMarkup(<StartPreview />);
    expect(html).toContain('正在发现空间');
    expect(html).toContain('aria-busy="true"');
    expect(html).toMatch(/aria-label="刷新房间" disabled=""/);
  });

  it('does not confuse API reachability with an active VR connection', () => {
    mocks.health.status = 'offline';
    const html = renderToStaticMarkup(<StartPreview />);
    expect(html).toContain('后端暂不可达');
    expect(html).not.toContain('VR 已连接');
  });
});
