import { test } from 'node:test';
import assert from 'node:assert/strict';

import { levelFor, printed, whole } from './levels.ts';

test('a level is taken from the printed score, so the number and the level never disagree', () => {
  // ABC University's Stage 1 result: 19.65 prints "20". Run and publish showed "20 · Bronze" (22 Dec 2026).
  assert.equal(whole(19.65), '20');
  assert.equal(levelFor(19.65).name, 'Silver');
  assert.equal(levelFor(19.65).stars, 2);
  assert.equal(levelFor(19.65).next?.name, 'Gold');
  assert.equal(levelFor(19.65).pointsToNext, 20);
  // Just under the half: prints "19", so still Bronze, one point from Silver.
  assert.equal(whole(19.49), '19');
  assert.equal(levelFor(19.49).name, 'Bronze');
  assert.equal(levelFor(19.49).pointsToNext, 1);
  // Every boundary behaves the same way.
  for (const [score, name] of [[39.5, 'Gold'], [59.5, 'Platinum'], [79.5, 'Diamond'], [39.4, 'Silver'], [59.4, 'Gold'], [79.4, 'Platinum']] as const) {
    assert.equal(levelFor(score).name, name, `${score}`);
  }
});

test('whole scores, the ends of the scale and a missing score keep their level', () => {
  assert.equal(levelFor(0).name, 'Bronze');
  assert.equal(levelFor(20).name, 'Silver');
  assert.equal(levelFor(25.36).pointsToNext, 15);
  assert.equal(levelFor(100).name, 'Diamond');
  assert.equal(levelFor(100).next, null);
  assert.equal(levelFor(100).pointsToNext, 0);
  assert.equal(levelFor(null).name, 'Bronze');
  assert.equal(levelFor(undefined).name, 'Bronze');
  assert.equal(printed(140), 100);
  assert.equal(printed(-3), 0);
});
