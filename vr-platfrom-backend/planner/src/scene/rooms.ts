export interface RoomConfig {
  id: string;
  label: string;
  glbFile: string;
  position: [number, number, number];
  floor: string;
  floorLabel: string;
}

const LABEL = (name: string) => name.replace(/_/g, ' ');

const rooms: RoomConfig[] = [
  ...[
    ['Hotel_compact', '紧凑大床客房 · 27㎡'],
    ['Hotel_twin', '标准双床客房 · 36㎡'],
    ['Hotel_suite', '分区套房 · 51㎡'],
  ].map(([id, label]): RoomConfig => ({
    id, label, glbFile: `${id}.glb`, position: [0, 0, 0],
    floor: 'Hotel', floorLabel: '酒店样板',
  })),
  {
    id: 'Hotel_standard',
    label: '标准酒店客房 · 空房样板',
    glbFile: 'Hotel_standard.glb',
    position: [0, 0, 0],
    floor: 'Hotel',
    floorLabel: '酒店样板',
  },
  {
    id: 'ai_empty_room',
    label: 'AI 空白房间',
    glbFile: 'AI_empty_room.glb',
    position: [0, 0, 0],
    floor: 'AI',
    floorLabel: '空白模板',
  },
  // -1F
  {
    id: 'Basement_props',
    label: LABEL('Basement_props'),
    glbFile: 'Basement_props.glb',
    position: [0, -3, 0],
    floor: '-1F',
    floorLabel: '负一楼',
  },

  // 1F
  {
    id: 'Bathroom_downstairs',
    label: LABEL('Bathroom_downstairs'),
    glbFile: 'Bathroom_downstairs.glb',
    position: [-12, 0, 6],
    floor: '1F',
    floorLabel: '一楼',
  },
  {
    id: 'Dining_room',
    label: LABEL('Dining_room'),
    glbFile: 'Dining_room.glb',
    position: [8, 0, -4],
    floor: '1F',
    floorLabel: '一楼',
  },
  {
    id: 'Hallway_downstairs',
    label: LABEL('Hallway_downstairs'),
    glbFile: 'Hallway_downstairs.glb',
    position: [6, 0, -3],
    floor: '1F',
    floorLabel: '一楼',
  },
  {
    id: 'Kitchen',
    label: LABEL('Kitchen'),
    glbFile: 'Kitchen.glb',
    position: [1.5, 1.5, -7],
    floor: '1F',
    floorLabel: '一楼',
  },
  {
    id: 'Living_room',
    label: LABEL('Living_room'),
    glbFile: 'Living_room.glb',
    position: [8.5, 0, 1.5],
    floor: '1F',
    floorLabel: '一楼',
  },
  {
    id: 'TV_room',
    label: LABEL('TV_room'),
    glbFile: 'TV_room.glb',
    position: [-10.5, 1, -1.5],
    floor: '1F',
    floorLabel: '一楼',
  },

  // 2F
  {
    id: 'Bathroom_upstairs',
    label: LABEL('Bathroom_upstairs'),
    glbFile: 'Bathroom_upstairs.glb',
    position: [-2, 3, 4],
    floor: '2F',
    floorLabel: '二楼',
  },
  {
    id: 'Bedroom_girl',
    label: LABEL('Bedroom_girl'),
    glbFile: 'Bedroom_girl.glb',
    position: [7, 3, 2],
    floor: '2F',
    floorLabel: '二楼',
  },
  {
    id: 'Bedroom_master',
    label: LABEL('Bedroom_master'),
    glbFile: 'Bedroom_master.glb',
    position: [-10.5, 3, 4.5],
    floor: '2F',
    floorLabel: '二楼',
  },
  {
    id: 'Guest_room',
    label: LABEL('Guest_room'),
    glbFile: 'Guest_room.glb',
    position: [7, 3, -4],
    floor: '2F',
    floorLabel: '二楼',
  },
  {
    id: 'Guest_room_closet',
    label: LABEL('Guest_room_closet'),
    glbFile: 'Guest_room_closet.glb',
    position: [3, 3, -5.5],
    floor: '2F',
    floorLabel: '二楼',
  },
  {
    id: 'Hallway_upstairs',
    label: LABEL('Hallway_upstairs'),
    glbFile: 'Hallway_upstairs.glb',
    position: [-6, 3, 0.5],
    floor: '2F',
    floorLabel: '二楼',
  },
  {
    id: 'Laundry_room',
    label: LABEL('Laundry_room'),
    glbFile: 'Laundry_room.glb',
    position: [-2.5, 4, -5.5],
    floor: '2F',
    floorLabel: '二楼',
  },
  {
    id: 'Office',
    label: LABEL('Office'),
    glbFile: 'Office.glb',
    position: [-11, 3, -1],
    floor: '2F',
    floorLabel: '二楼',
  },
];

export const DEFAULT_ROOM = 'ai_empty_room';
export const floorOrder = ['AI', 'Hotel', '-1F', '1F', '2F'];

export function localToWorld(
  roomId: string,
  pos: [number, number, number],
): [number, number, number] {
  const r = rooms.find((x) => x.id === roomId);
  return r
    ? [pos[0] + r.position[0], pos[1] + r.position[1], pos[2] + r.position[2]]
    : pos;
}

export function worldToLocal(
  roomId: string,
  pos: { x: number; y: number; z: number },
): [number, number, number] {
  const r = rooms.find((x) => x.id === roomId);
  return r
    ? [pos.x - r.position[0], pos.y - r.position[1], pos.z - r.position[2]]
    : [pos.x, pos.y, pos.z];
}

export default rooms;
