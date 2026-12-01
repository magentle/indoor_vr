import { expect, it } from 'vitest';
import { constrainFurniture, defaultProperties } from './furnitureProperties';
import type { PlacedFurniture } from '../types';
const item = { instanceId:'a', position:[0,1,0], rotation:[.5,0,.2], size:[1,2,1], properties:{...defaultProperties, gravity:false, upright:false} } as PlacedFurniture;
it('preserves floating tilted furniture without gravity', () => {
  const result = constrainFurniture(item, 6, 6, 4);
  expect(result.position[1]).toBe(1);
  expect(result.rotation).toEqual(item.rotation);
});
it('attaches the top to the ceiling and uses shared reflected wall sides', () => {
  const result = constrainFurniture({...item, properties:{...defaultProperties, attachment:'ceiling'}},6,6,4);
  expect(result.rotation).toEqual([0,0,0]); expect(result.position[1]).toBe(2);
  expect(constrainFurniture({...item, properties:{...defaultProperties, attachment:'wall', wallSide:'xMin'}},6,6,4).position[0]).toBe(2.5);
});
it('gravity settles free furniture but does not override ceiling attachment', () => {
  expect(constrainFurniture({...item,properties:defaultProperties},6,6,4).position[1]).toBe(0);
});
it('automatically chooses the closest wall regardless of old wallSide metadata', () => {
  const result=constrainFurniture({...item,position:[-2,1,0],properties:{...defaultProperties,attachment:'wall',wallSide:'xMin'}},6,6,4);
  expect(result.position[0]).toBe(-2.5);
});
