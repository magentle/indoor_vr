/**
 * 家具列表的引用稳定性 —— DraggableFurniture 订阅粒度优化所依赖的不变量。
 *
 * 组件现在只订阅「自己这一条」（selector 里 find 自己的 instanceId），而不是
 * 整个 placedItems 数组。Zustand 用 Object.is 比较 selector 的返回值，所以这条
 * 优化的前提是：upsertPlacedItem 只替换发生变化的那一个元素，其余元素保持同一
 * 对象引用。否则 find 每次都会拿到新引用，组件照样全部重渲染。
 *
 * 这组测试把这个前提钉住，避免以后把 upsert 改成「整数组重建」时悄悄让优化失效。
 */
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { PlacedFurniture } from '../types';

const memoryStorage = (() => {
  const data = new Map<string, string>();
  return {
    getItem: (key: string) => data.get(key) ?? null,
    setItem: (key: string, value: string) => void data.set(key, value),
    removeItem: (key: string) => void data.delete(key),
    clear: () => data.clear(),
  };
})();

// useStore 在模块顶层读 localStorage、注册 window 监听，必须先打桩再动态 import。
vi.stubGlobal('localStorage', memoryStorage);
vi.stubGlobal('window', { addEventListener: () => {}, removeEventListener: () => {} });

const { default: useStore } = await import('./useStore');

function item(instanceId: string, x: number): PlacedFurniture {
  return {
    model_id: 'chair',
    image: '',
    category: {
      category: 'chair',
      style: '',
      material: null,
      model_id: 'chair',
      theme: null,
    },
    instanceId,
    objectId: instanceId,
    position: [x, 0, 0],
    rotation: [0, 0, 0],
    isRemote: false,
  };
}

const selfOf = (id: string) =>
  useStore.getState().placedItems.find((entry) => entry.instanceId === id);

describe('placedItems 的引用稳定性', () => {
  beforeEach(() => {
    useStore.setState({ placedItems: [] });
  });

  it('upsertPlacedItem 只替换目标项，其余项保持同一引用', () => {
    const a = item('a', 0);
    const b = item('b', 1);
    useStore.setState({ placedItems: [a, b] });

    useStore.getState().upsertPlacedItem({ ...a, position: [2, 0, 0] });

    const [nextA, nextB] = useStore.getState().placedItems;
    expect(nextA).not.toBe(a);
    expect(nextB).toBe(b);
  });

  it('目标项没变时，「只订阅自己」的 selector 取到同一引用（等同跳过重渲染）', () => {
    const a = item('a', 0);
    const b = item('b', 1);
    useStore.setState({ placedItems: [a, b] });

    const before = selfOf('b');
    useStore.getState().upsertPlacedItem({ ...a, position: [3, 0, 0] });
    const after = selfOf('b');

    // Object.is(after, before) === true 是 Zustand 跳过订阅者渲染的判据。
    expect(after).toBe(before);
  });

  it('目标项变化时，selector 返回新引用（本组件应当重渲染）', () => {
    const a = item('a', 0);
    useStore.setState({ placedItems: [a] });

    useStore.getState().upsertPlacedItem({ ...a, position: [4, 0, 0] });

    expect(selfOf('a')).not.toBe(a);
    expect(selfOf('a')?.position).toEqual([4, 0, 0]);
  });

  it('upsert 保留本地 size，不被服务端报文覆盖', () => {
    const a = { ...item('a', 0), size: [2, 1, 3] as [number, number, number] };
    useStore.setState({ placedItems: [a] });

    useStore.getState().upsertPlacedItem({ ...a, size: [1, 1, 1], position: [5, 0, 0] });

    expect(selfOf('a')?.size).toEqual([2, 1, 3]);
  });

  it('replacePlacedItems 是权威全量替换：数组与元素都换成新引用', () => {
    const a = item('a', 0);
    useStore.setState({ placedItems: [a] });

    const next = { ...a, position: [9, 0, 0] as [number, number, number] };
    useStore.getState().replacePlacedItems([next]);

    expect(useStore.getState().placedItems).toEqual([next]);
    expect(useStore.getState().placedItems[0]).toBe(next);
  });
});
