import { create } from 'zustand';
import type { PresenceUser, PlayerPose } from '../types';
export type TrackedUser = PresenceUser & { pose: PlayerPose; seen: number };
export const usePoseStore = create<{ users: Record<string, TrackedUser> }>(()=>({users:{}}));
export function clearPoses(){usePoseStore.setState({users:{}});}
export function removePose(id:string){usePoseStore.setState(s=>{const users={...s.users};delete users[id];return {users};});}
export function receivePose(user:PresenceUser){if(user.pose)usePoseStore.setState(s=>({users:{...s.users,[user.clientId]:{...user,pose:user.pose!,seen:performance.now()}}}));}
