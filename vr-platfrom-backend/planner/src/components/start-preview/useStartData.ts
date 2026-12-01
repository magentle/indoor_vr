import { useEffect, useState } from 'react';
import { listRooms } from '../../api/platform';
import type { RoomInfo } from '../../types';

type RoomsState = { token: string | null; rooms: RoomInfo[]; loading: boolean; error: string };
const emptyRooms: RoomInfo[] = [];

export function useStartRooms(token: string | null) {
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<RoomsState>({ token: null, rooms: [], loading: false, error: '' });

  useEffect(() => {
    if (!token) {
      setState({ token: null, rooms: [], loading: false, error: '' });
      return;
    }
    const controller = new AbortController();
    setState((previous) => ({ token, rooms: previous.token === token ? previous.rooms : [], loading: true, error: '' }));
    void listRooms(controller.signal).then((rooms) => {
      if (!Array.isArray(rooms)) throw new Error('房间列表响应格式无效');
      if (!controller.signal.aborted) setState({ token, rooms, loading: false, error: '' });
    }).catch((error: unknown) => {
      if (!controller.signal.aborted) {
        setState({ token, rooms: [], loading: false, error: error instanceof Error ? error.message : '房间列表暂时无法加载' });
      }
    });
    return () => controller.abort();
  }, [token, revision]);

  // Do not render the previous account's response, even during effect cleanup.
  const current = token && state.token === token ? state : null;
  return {
    rooms: current?.rooms ?? emptyRooms,
    loading: token ? current?.loading ?? true : false,
    error: current?.error ?? '',
    refresh: () => setRevision((value) => value + 1),
  };
}

export function useStartHealth() {
  const [revision, setRevision] = useState(0);
  const [status, setStatus] = useState<'checking' | 'online' | 'offline'>('checking');
  useEffect(() => {
    const controller = new AbortController();
    let disposed = false;
    setStatus('checking');
    const timeout = window.setTimeout(() => controller.abort(), 8000);
    void fetch('/api/health', { signal: controller.signal, cache: 'no-store' })
      .then(async (response) => {
        if (!response.ok) throw new Error('Health check failed');
        const data = await response.json();
        if (!disposed) setStatus(data.status === 'ok' ? 'online' : 'offline');
      })
      .catch(() => { if (!disposed) setStatus('offline'); })
      .finally(() => window.clearTimeout(timeout));
    return () => { disposed = true; controller.abort(); window.clearTimeout(timeout); };
  }, [revision]);
  return { status, retry: () => setRevision((value) => value + 1) };
}
