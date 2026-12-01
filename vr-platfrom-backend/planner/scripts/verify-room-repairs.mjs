import fs from 'node:fs/promises';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import assert from 'node:assert/strict';

const io = new NodeIO().registerExtensions(ALL_EXTENSIONS);
const poses = JSON.parse(await fs.readFile(new URL('../../data/boundary-door-poses.json', import.meta.url), 'utf8'));
const manifest = JSON.parse(await fs.readFile(new URL('../../data/demo_furniture_manifest.json', import.meta.url), 'utf8'));
let doors = 0, locators = 0;
for (const [room, nativeDoors] of Object.entries(poses)) {
  const doc = await io.read(new URL(`../public/assets/models/${room}.glb`, import.meta.url).pathname.replace(/^\/(\w:)/, '$1'));
  const nodes = doc.getRoot().listNodes();
  for (const door of nativeDoors) {
    const node = nodes.find(n => n.getName() === door.name && Math.hypot(...n.getWorldTranslation().map((v, i) => v - door.matrix[i + 12])) < .001 && !n.getExtras().plannerRetiredStructure);
    assert(node, `${room}: missing native door ${door.name}`);
    assert(node.getMesh(), `${room}: missing door mesh`);
    assert(node.getWorldMatrix().every((value, i) => Math.abs(value - door.matrix[i]) < .001), `${room}: door rotation/scale mismatch ${door.name}`);
    doors++;
  }
  for (const item of manifest[room]?.items ?? []) {
    let node;
    for (const [i, step] of item.nodePath.split('.').map(Number).entries()) {
      node = (i === 0 ? doc.getRoot().listScenes()[0].listChildren() : node.listChildren())[step];
    }
    assert.equal(node?.getName(), item.name, `${room}: changed locator ${item.nodePath}`);
    locators++;
  }
}
console.log(`PASS: ${doors} native door poses and ${locators} saved furniture locators; all GLBs readable.`);
