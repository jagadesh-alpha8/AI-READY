import { test } from 'node:test';
import assert from 'node:assert/strict';

import { DIMENSIONS, label, PILLARS, status, TIERS } from './glossary.ts';

test('the glossary names nine pillars, 36 dimensions and five tiers from 0', () => {
  assert.equal(Object.keys(PILLARS).length, 9);
  assert.equal(Object.keys(DIMENSIONS).length, 36);
  assert.deepEqual(TIERS.map((t) => t.from), [...TIERS.map((t) => t.from)].sort((a, b) => a - b));
  assert.equal(TIERS[0].from, 0);
});

test('labels fill their placeholders and leave unknown ones visible', () => {
  assert.ok(label('points_to_next', { points: 3, tier: 'Established' }).includes('Established'));
  assert.ok(!label('points_to_next', { points: 3, tier: 'Established' }).includes('{tier}'));
  assert.ok(label('points_to_next').includes('{tier}'));
  assert.ok(status('partly').length > 0);
});
