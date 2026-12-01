export type PlannerPage = 'lobby' | 'start-preview' | 'vr-preview' | 'editor' | 'demo';

/** Keep room state authoritative; the hash only chooses the lobby variant. */
export function resolvePlannerPage(hash: string, hasActiveRoom: boolean): PlannerPage {
  if (hash === '#/demo') return 'demo';
  if (hasActiveRoom) return 'editor';
  if (hash === '#/vr-preview') return 'vr-preview';
  if (hash === '#/start-preview') return 'start-preview';
  return 'lobby';
}
