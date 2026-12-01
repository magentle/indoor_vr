import { useEffect } from 'react';
import * as THREE from 'three';
import collabClient from '../api/collab';
import useStore from '../store/useStore';
import {clearPoses,receivePose,removePose} from '../store/poseStore';
import { forgetBakedProps, setBakedProps } from '../scene/roomShellRegistry';
import { wireToWebPosition, webToWirePosition } from '../scene/demoCoordinates';
import { DEFAULT_ROOM_SIZE, isBlankRoom } from '../constants/rooms';

import type {
  CollabFurniture,
  FurnitureProperties,
  PlacedFurniture,
  PresenceUser,
} from '../types';
import { defaultProperties } from '../scene/furnitureProperties';

export function serverToPlaced(item: CollabFurniture): PlacedFurniture {
  const quaternion = new THREE.Quaternion(
    item.rot.x,
    -item.rot.y,
    -item.rot.z,
    item.rot.w,
  );
  const euler = new THREE.Euler().setFromQuaternion(quaternion, 'XYZ');
  return {
    model_id: item.prefab,
    image: '',
    category: {
      category: item.prefab,
      style: '',
      material: null,
      model_id: item.prefab,
      super_category: '',
      theme: null,
    },
    instanceId: item.objectId,
    objectId: item.objectId,
    isRemote: true,
    // Demo wire poses are room-local already (manifest floor frame); only the
    // x handedness differs between Unity and glTF.
    position: wireToWebPosition(item.pos),
    rotation: [euler.x, euler.y, euler.z],
    version: item.version,
    properties: { ...defaultProperties, ...item.properties },
  };
}

export function webTransform(
  position: { x: number; y: number; z: number },
  rotation: { x: number; y: number; z: number },
) {
  const webQuaternion = new THREE.Quaternion().setFromEuler(
    new THREE.Euler(rotation.x, rotation.y, rotation.z, 'XYZ'),
  );
  return {
    pos: webToWirePosition(position),
    rot: {
      x: webQuaternion.x,
      y: -webQuaternion.y,
      z: -webQuaternion.z,
      w: webQuaternion.w,
    },
  };
}

export function useCollabSync() {
  const enabled = useStore((state) => state.collabEnabled);
  const token = useStore((state) => state.token);
  const room = useStore((state) => state.activeRoom);

  useEffect(() => {
    // Both are session state: poses belong to the clients that were in the room,
    // and the baked snapshot names the room's own scene. Anything the previous
    // session left behind must not bind to the shell that comes next — a stale
    // snapshot would hide props in a room it never described.
    clearPoses();
    forgetBakedProps();
    if (!enabled || !token || !room) {
      collabClient.disconnect();
      useStore.setState({
        collabConnected: false,
        clientId: null,
        presence: [],
        onlineUsers: 0,
        lockedBy: {},
      });
      return;
    }

    collabClient.connect(token, room.id, {
      onOpen: () => useStore.setState({ collabConnected: true }),
      onClose: () => {clearPoses();forgetBakedProps();useStore.setState({ collabConnected: false,clientId:null });},
      onError: () => useStore.setState({ collabConnected: false }),
      onMessage: (message) => {
        const state = useStore.getState();
        switch (message.type) {
          case 'player_pose':
            if(message.clientId!==state.clientId)receivePose(message);
            break;
          case 'welcome':
            state.setClientId(message.clientId);
            break;
          case 'sync_full':
            // The shell is immutable, so hide every prop the server reports as
            // baked before materialising the rows that still exist. Otherwise a
            // prop another user deleted would reappear on reload.
            if (message.demo) {
              setBakedProps(message.demo.sceneId, message.demo.locators, message.demo.parts);
            }
            // The server only sends `room` for a blank room that was resized by
            // an AI layout; scanned rooms keep the size ScanRoom measures.
            if (message.room) {
              state.setRoomSize(message.room.width, message.room.depth, message.room.height);
            } else if (isBlankRoom(state.activeRoom?.scene_id)) {
              state.setRoomSize(
                DEFAULT_ROOM_SIZE.width,
                DEFAULT_ROOM_SIZE.depth,
                DEFAULT_ROOM_SIZE.height,
              );
            }
            state.replacePlacedItems(message.state.map(serverToPlaced));
            break;
          case 'create_furniture':
          case 'drag_update':
            if (message.from === state.clientId) break;
            state.upsertPlacedItem(serverToPlaced(message.payload));
            break;
          case 'furniture_rollback':
            state.upsertPlacedItem(serverToPlaced(message.payload));
            window.dispatchEvent(new CustomEvent('furniture-rollback', { detail: message.payload.objectId }));
            console.warn(message.message);
            break;
          case 'delete_furniture':
            if (message.from === state.clientId) break;
            state.removePlacedItem(message.payload.objectId);
            break;
          case 'presence_full':
            state.setPresence(message.users);
            clearPoses();message.users.filter(u=>u.clientId!==state.clientId).forEach(receivePose);
            break;
          case 'user_online': {
            const users = state.presence.filter((user) => user.clientId !== message.clientId);
            state.setPresence([...users, message as PresenceUser]);
            break;
          }
          case 'user_offline':
            removePose(message.clientId);
            state.setPresence(state.presence.filter((user) => user.clientId !== message.clientId));
            break;
          case 'furniture_locked':
            state.setFurnitureLock(message.objectId, message.by);
            break;
          case 'furniture_unlocked':
            state.setFurnitureLock(message.objectId, null);
            break;
          case 'room_deleted':
            alert('房间已被创建者删除');
            state.leaveRoom();
            break;
          case 'error':
            if (message.payload) {
              state.upsertPlacedItem(serverToPlaced(message.payload));
              if (message.objectId && message.by) state.setFurnitureLock(message.objectId, message.by);
              window.dispatchEvent(new CustomEvent('furniture-rollback', { detail: message.payload.objectId }));
            }
            console.warn(`[Collab] ${message.code || 'error'}: ${message.message}`);
            break;
        }
      },
    });

    return () => {collabClient.disconnect();clearPoses();forgetBakedProps();};
  }, [enabled, token, room?.id]);
}

export function sendCreateFurniture(
  prefab: string,
  position: { x: number; y: number; z: number },
  rotation: { x: number; y: number; z: number },
  objectId: string,
  properties?: FurnitureProperties,
) {
  const transform = webTransform(position, rotation);
  collabClient.send({
    type: 'create_furniture',
    objectId,
    prefab,
    ...(properties ? { properties } : {}),
    ...transform,
    scale: { x: 1, y: 1, z: 1 },
  });
}

export function sendDragStart(objectId: string) {
  collabClient.send({ type: 'drag_start', objectId });
}

export function sendDragUpdate(
  objectId: string,
  position: { x: number; y: number; z: number },
  rotation: { x: number; y: number; z: number },
) {
  const item = useStore.getState().placedItems.find(item => (item.objectId || item.instanceId) === objectId);
  const transform = webTransform(position, rotation);
  collabClient.send({
    type: 'drag_update',
    properties: item?.properties ?? defaultProperties,
    objectId,
    ...transform,
    scale: { x: 1, y: 1, z: 1 },
  });
}

export function sendDragEnd(objectId: string) {
  collabClient.send({ type: 'drag_end', objectId });
}

export function sendDeleteFurniture(objectId: string) {
  collabClient.send({ type: 'delete_furniture', objectId });
}
