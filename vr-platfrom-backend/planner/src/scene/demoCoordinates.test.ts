import { describe, expect, it } from 'vitest';
import { webToWirePosition, wireToWebPosition } from './demoCoordinates';

describe('demo wire ↔ web pose bridge', () => {
  it('只做 x 镜像：wire 位姿已经是房间地面坐标系', () => {
    // Bedroom_girl 0.1.5 in the manifest — frame-relative, not AABB-relative.
    const wire = { x: 2.8887, y: 1.4365, z: 1.148 };
    expect(wireToWebPosition(wire)).toEqual([-2.8887, 1.4365, 1.148]);
    expect(webToWirePosition({ x: -2.8887, y: 1.4365, z: 1.148 })).toEqual(wire);
  });

  it('地面家具的 wire 高度就是 Web 高度，不再扣地板厚度', () => {
    // A floor prop sits at wire y = 0 because the manifest measures from the
    // walking surface. A -0.5 compensation here is what sank lobby rooms.
    expect(wireToWebPosition({ x: 1, y: 0, z: 2 })).toEqual([-1, 0, 2]);
  });

  it('往返不失真', () => {
    const wire = { x: -1.2345, y: 0.6789, z: 3.21 };
    const web = wireToWebPosition(wire);
    expect(webToWirePosition({ x: web[0], y: web[1], z: web[2] })).toEqual(wire);
  });
});
