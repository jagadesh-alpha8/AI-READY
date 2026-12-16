import { test } from 'node:test';
import assert from 'node:assert/strict';
import { visibleGuide } from './guideSteps.ts';

const steps = [
  { id: 'live_cri', number: 7, status: 'completed', block_reason: null },
  { id: 'baseline_approval', number: 8, status: 'not_started', block_reason: null },
  { id: 'recommendations', number: 9, status: 'not_started', block_reason: 'Baseline approval is recommended to lock recommendations (Step 8).' },
  { id: 'transformation_plan', number: 10, status: 'not_started', block_reason: 'View or calculate Live CRI first (Step 7).' },
  { id: 'reports', number: 11, status: 'not_started', block_reason: 'Generating a formal Discovery Report requires an approved baseline (Step 8).' },
];

test('the hidden Baseline step: left out, numbers closed up, its messages dropped', () => {
  const g = visibleGuide(steps, 'baseline_approval');
  assert.deepEqual(g.steps.map((s) => [s.id, s.shownNumber]), [['live_cri', 1], ['recommendations', 2], ['transformation_plan', 3], ['reports', 4]]);
  assert.equal(g.steps[1].block_reason, null);
  assert.equal(g.steps[3].block_reason, null);
  assert.equal(g.steps[2].block_reason, 'View or calculate Live CRI first (Step 1).');
  // "Current step" moves to the next open step that is shown.
  assert.equal(g.currentId, 'recommendations');
});

test('a shown current step stays current', () => {
  assert.equal(visibleGuide(steps, 'reports').currentId, 'reports');
});
