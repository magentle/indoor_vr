import { renderToStaticMarkup } from 'react-dom/server';
import { describe, expect, it } from 'vitest';
import VRPreview from './VRPreview';

describe('VR preview first screen', () => {
  it('limits the start panel to two actions and clearly labels the simulation', () => {
    const html = renderToStaticMarkup(<VRPreview />);
    expect((html.match(/<button/g) ?? [])).toHaveLength(2);
    expect(html).toContain('开始体验');
    expect(html).toContain('选择房间');
    expect(html).toContain('尚未接入 Unity / 真实联机');
    expect(html).toContain('演示数据 · 刷新重置');
    expect(html).toContain('href="#/start-preview"');
    expect(html).not.toContain('已连接');
    expect(html).not.toContain('<canvas');
    expect(html).not.toContain('<input');
  });
});
