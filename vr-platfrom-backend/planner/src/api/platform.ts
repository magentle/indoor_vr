import request from './request';
import type { LayoutInfo, RoomInfo, SceneInfo } from '../types';

export interface AuthResponse {
  token: string;
  user: { id: string; username: string; email: string };
}

export const login = (identifier: string, password: string) =>
  request.post<unknown, AuthResponse>('/api/auth/login', { identifier, password });

export const register = (username: string, email: string, password: string) =>
  request.post<unknown, AuthResponse>('/api/auth/register', { username, email, password });

export const listRooms = async (signal?: AbortSignal) =>
  (await request.get<unknown, { data: RoomInfo[] }>('/api/rooms', { signal })).data;

export const createRoom = (name: string, sceneId: string) =>
  request.post<unknown, RoomInfo>('/api/rooms', { name, scene_id: sceneId });

export const deleteRoom = (roomId: string) =>
  request.delete(`/api/rooms/${roomId}`);

export const listScenes = () => request.get<unknown, SceneInfo[]>('/api/scenes');

export const uploadScene = (file: File, name: string) => {
  const body = new FormData();
  body.append('file', file);
  body.append('name', name);
  return request.post<unknown, SceneInfo>('/api/upload', body, {
    timeout: 120000,
  });
};

export const listLayouts = async (roomId: string) =>
  (await request.get<unknown, { data: LayoutInfo[] }>(`/api/rooms/${roomId}/layouts`)).data;

export const saveLayout = (roomId: string, name: string) =>
  request.post<unknown, LayoutInfo>(`/api/rooms/${roomId}/layouts`, { name });

export const applyLayout = (layoutId: string) =>
  request.post(`/api/layouts/${layoutId}/apply`);

export const overwriteLayout = (layoutId: string) =>
  request.post<unknown, LayoutInfo>(`/api/layouts/${layoutId}/overwrite`);

export const deleteLayout = (layoutId: string) =>
  request.delete(`/api/layouts/${layoutId}`);
