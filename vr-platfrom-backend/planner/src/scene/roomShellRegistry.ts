import * as THREE from 'three';

/**
 * Bridge between the room shell and the furniture layer.
 *
 * Preset rooms ship their props baked into the shell GLB. The collaboration
 * protocol publishes those props as ordinary furniture rows, and the `prefab`
 * of such a row is a locator — `demopart:<scene>:<child-index path>` — instead
 * of a catalogue model id. Resolving one needs the loaded shell, which lives in
 * ScanRoom/RoomBox, so the shell publishes itself here.
 *
 * Every locator the server reports as baked is hidden, not just the ones still
 * present as rows: the GLB is immutable, so a prop deleted by one user has to
 * disappear for everyone who joins later too.
 *
 * Some props own nodes that were exported *beside* them rather than under them
 * (Bathroom_downstairs keeps its cabinet doors next to the cabinet). Those
 * siblings are baked locators of their own, and the server sends the ownership
 * map so a materialised prop can bring them along. Guessing the map from names
 * is not safe — `Workdesk` vs `Workdesk_extension` and `Plate` vs `Plate_set`
 * are distinct props in the bundled scenes.
 */
export const DEMO_PREFAB_PREFIX = 'demopart:';

export function isDemoPrefab(prefab: string | null | undefined): boolean {
  return typeof prefab === 'string' && prefab.startsWith(DEMO_PREFAB_PREFIX);
}

const DEMO_SCENE_PREFIX = 'demo-';

/**
 * Canonical scene id for a shell.
 *
 * System scenes are stored as `demo-<demoId>` (`scripts/migrate.py`), so the
 * planner knows a preset room by `demo-Bedroom_girl` while the locators — and
 * therefore the server's `sync_full.demo.sceneId` — name it `Bedroom_girl`.
 * Folding the prefix away on both sides is what lets a published payload bind to
 * the shell that is actually loaded. The Unity client's `SceneMatches` folds the
 * same prefix, so all three ends agree on which scene a locator belongs to.
 */
export function demoSceneId(sceneId: string | null | undefined): string {
  return sceneId && sceneId.startsWith(DEMO_SCENE_PREFIX)
    ? sceneId.slice(DEMO_SCENE_PREFIX.length)
    : sceneId ?? '';
}

/** A baked prop as the shell holds it: the unit node plus the nodes it owns. */
export interface BakedProp {
  locator: string;
  node: THREE.Object3D;
  parts: THREE.Object3D[];
}

/** `unit locator -> locators of the nodes exported beside it`, from the server. */
export type BakedParts = Record<string, string[]>;

interface ShellEntry {
  sceneId: string;
  root: THREE.Object3D;
  /** Locators the server reported as baked props of this shell. */
  baked: Set<string>;
  parts: BakedParts;
  /** Shell nodes those locators resolved to; the obstacle scans must ignore them. */
  nodes: Set<THREE.Object3D>;
  hidden: number;
}

let entry: ShellEntry | null = null;
const listeners = new Set<() => void>();

/**
 * The last snapshot the server published, held outside the shell entry.
 *
 * `sync_full` goes out as soon as the socket joins, while a 20 MB room GLB is
 * still downloading, so the payload routinely arrives before there is a shell to
 * bind it to. Remembering it is what makes that order irrelevant.
 */
let pendingBaked: { sceneId: string; locators: string[]; parts: BakedParts } | null = null;

/** Bumped whenever the baked-prop set changes; furniture keys its memo on it. */
let bakedRevision = 0;

function notify() {
  listeners.forEach((listener) => listener());
}

export function subscribeRoomShell(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

export interface RoomShell {
  sceneId: string;
  root: THREE.Object3D;
  /** Changes when `setBakedProps` runs, so detached props re-resolve. */
  bakedRevision: number;
}

export function getRoomShell(): RoomShell | null {
  return entry
    ? { sceneId: entry.sceneId, root: entry.root, bakedRevision }
    : null;
}

/** Path segments of a locator belonging to `sceneId`, or null. */
function locatorPath(locator: string, sceneId: string): number[] | null {
  if (!isDemoPrefab(locator)) return null;
  const tail = locator.slice(DEMO_PREFAB_PREFIX.length);
  const separator = tail.indexOf(':');
  if (separator <= 0) return null;
  if (tail.slice(0, separator) !== sceneId) return null;
  const raw = tail.slice(separator + 1);
  if (!raw) return null;
  const segments = raw.split('.').map((step) => Number(step));
  if (segments.some((step) => !Number.isInteger(step) || step < 0)) return null;
  return segments;
}

/**
 * Walks child indices from the glTF scene root. glTFLoader keeps the glTF node
 * graph, so the path the offline manifest recorded resolves to the same node
 * here and in Unity.
 */
function findNodeByPath(root: THREE.Object3D, path: number[]): THREE.Object3D | null {
  let current: THREE.Object3D | undefined = root;
  for (const index of path) {
    if (!current || index >= current.children.length) return null;
    current = current.children[index];
  }
  return current ?? null;
}

function nodeFor(current: ShellEntry, locator: string): THREE.Object3D | null {
  const path = locatorPath(locator, current.sceneId);
  return path ? findNodeByPath(current.root, path) : null;
}

function hideBaked(current: ShellEntry) {
  current.nodes.clear();
  let hidden = 0;
  for (const locator of current.baked) {
    const node = nodeFor(current, locator);
    if (!node) continue;
    node.visible = false;
    current.nodes.add(node);
    hidden += 1;
  }
  current.hidden = hidden;
}

/**
 * Binds the remembered snapshot to the registered shell and hides its props.
 *
 * Both sides of the comparison are canonicalised, because the planner knows the
 * room by `demo-<demoId>` while the locators name the bare `<demoId>`.
 */
function applyBakedProps() {
  if (!entry) return;
  const payload = pendingBaked;
  if (payload && demoSceneId(payload.sceneId) === entry.sceneId) {
    entry.baked = new Set(
      payload.locators.map((locator) =>
        isDemoPrefab(locator) ? locator : `${DEMO_PREFAB_PREFIX}${entry!.sceneId}:${locator}`,
      ),
    );
    entry.parts = payload.parts ?? {};
    bakedRevision += 1;
  }
  hideBaked(entry);
  notify();
}

/**
 * Publishes the prepared shell. Called by the room components once their
 * hierarchy is ready, so locators can be measured against real world matrices.
 */
export function registerRoomShell(sceneId: string, root: THREE.Object3D) {
  const canonical = demoSceneId(sceneId);
  const same = entry?.sceneId === canonical;
  entry = {
    sceneId: canonical,
    root,
    baked: same ? entry!.baked : new Set(),
    parts: same ? entry!.parts : {},
    nodes: same ? entry!.nodes : new Set(),
    hidden: 0,
  };
  // Ancestors first: the shell root may sit under an offset group (RoomBox keeps
  // the centring on the parent), and detached props are measured in world space.
  root.updateWorldMatrix(true, false);
  // Re-applies the last snapshot: a payload that beat the model to the client
  // still hides its props, and a re-mount does not lose the set.
  applyBakedProps();
}

export function releaseRoomShell(root: THREE.Object3D) {
  if (entry?.root !== root) return;
  entry = null;
  notify();
}

/**
 * Locators of every prop baked into the room's shell, as reported by the server.
 * Accepts full locators (`demopart:<scene>:<path>`) and bare paths alike.
 */
export function setBakedProps(sceneId: string, locators: string[], parts: BakedParts = {}) {
  // Recorded even when no shell is loaded yet: the snapshot goes out when the
  // socket joins, so it usually arrives while the room GLB is still downloading.
  // The scene id it carries is the bare demo id, hence the canonicalisation.
  pendingBaked = { sceneId, locators, parts };
  applyBakedProps();
}

/**
 * Drops the remembered snapshot — for a client that left the room, and for tests
 * so one payload cannot leak into the next shell.
 */
export function forgetBakedProps() {
  pendingBaked = null;
}

/**
 * Returns the baked prop behind a locator — the unit node and the nodes exported
 * beside it — and hides their shell copies, so the room cannot draw the prop
 * twice. The nodes come back unmodified: callers detach copies.
 */
export function resolveBakedProp(locator: string): BakedProp | null {
  if (!entry) return null;
  const node = nodeFor(entry, locator);
  if (!node) return null;
  node.visible = false;

  const parts: THREE.Object3D[] = [];
  for (const partLocator of entry.parts[locator] ?? []) {
    const part = nodeFor(entry, partLocator);
    if (!part) continue;
    part.visible = false;
    parts.push(part);
  }
  return { locator, node, parts };
}

/** Number of shell nodes currently hidden by the baked-prop pass (diagnostics). */
export function bakedHiddenCount(): number {
  return entry?.hidden ?? 0;
}

/**
 * True when a shell object belongs to a prop the furniture layer draws instead.
 *
 * The mesh is still in the room hierarchy and still measured by the obstacle
 * scans, but it must not act as scenery: the row it backs is editable, and once
 * deleted the mesh stays in the immutable GLB for every later join.
 */
export function isBakedNode(object: THREE.Object3D | null | undefined): boolean {
  if (!entry || !object) return false;
  for (let node: THREE.Object3D | null = object; node; node = node.parent) {
    if (entry.nodes.has(node)) return true;
  }
  return false;
}

