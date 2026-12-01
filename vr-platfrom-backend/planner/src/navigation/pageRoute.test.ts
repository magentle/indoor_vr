import { describe, expect, it } from 'vitest';
import { resolvePlannerPage } from './pageRoute';

describe('planner page routing', () => {
  it('preserves the existing default lobby', () => {
    expect(resolvePlannerPage('#/', false)).toBe('lobby');
    expect(resolvePlannerPage('', false)).toBe('lobby');
    expect(resolvePlannerPage('#/unknown', false)).toBe('lobby');
  });
  it('only shows the preview at its explicit route', () => {
    expect(resolvePlannerPage('#/start-preview', false)).toBe('start-preview');
    expect(resolvePlannerPage('#/vr-preview', false)).toBe('vr-preview');
    expect(resolvePlannerPage('#/vr-preview', true)).toBe('editor');
  });
  it('enters the same editor from either lobby and returns without changing the hash', () => {
    for (const hash of ['#/', '#/start-preview']) {
      expect(resolvePlannerPage(hash, true)).toBe('editor');
      expect(resolvePlannerPage(hash, false)).toBe(hash === '#/' ? 'lobby' : 'start-preview');
    }
  });
  it('preserves demo priority so existing room cleanup can run', () => {
    expect(resolvePlannerPage('#/demo', true)).toBe('demo');
    expect(resolvePlannerPage('#/demo', false)).toBe('demo');
  });
});
