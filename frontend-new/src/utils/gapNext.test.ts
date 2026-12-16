import { test } from 'node:test';
import assert from 'node:assert/strict';

import { isOpenConflict, nextStep, priorityLabel } from './gapNext.ts';

// Flow audit, Section D (16 Dec 2026).
const ev = (state: string, reason = '') => ({ state, label: state, reason, next_action: 'Backend text' });

test('each priority is shown as the API gives it', () => {
  assert.deepEqual(['blocking', 'high', 'medium', 'optional'].map(priorityLabel), ['Blocking', 'High', 'Medium', 'Optional']);
});

test('open conflicts stand out and say what to do; closed ones do not', () => {
  for (const status of ['open', 'in_progress', 'needs_replacement']) {
    const g = { gap_type: 'conflict', priority: 'medium', status };
    assert.equal(isOpenConflict(g), true, status);
    assert.equal(nextStep(g)!.text, 'Pick the right value.');
  }
  assert.equal(nextStep({ gap_type: 'conflict', priority: 'high', status: 'open' })!.tone, 'bad');
  assert.equal(nextStep({ gap_type: 'conflict', priority: 'optional', status: 'open' })!.tone, 'warn');
  for (const status of ['resolved', 'unavailable', 'skipped']) {
    assert.equal(isOpenConflict({ gap_type: 'conflict', priority: 'high', status }), false);
    assert.equal(nextStep({ gap_type: 'conflict', priority: 'high', status }), null);
  }
});

test('after an upload: linked, processing, failed, awaiting review', () => {
  const md = (state: string, reason = '') => nextStep({ gap_type: 'missing_document', priority: 'high', status: 'open', evidence_state: ev(state, reason) })!;
  assert.equal(md('uploaded').label, 'Evidence linked');
  assert.equal(md('processing').label, 'Processing');
  const failed = md('processing_failed', 'OCR timed out');
  assert.equal(failed.label, 'Processing failed');
  assert.equal(failed.detail, 'OCR timed out');
  assert.equal(failed.link?.page, 'processing');
  const review = md('awaiting_review');
  assert.equal(review.label, 'Awaiting review');
  assert.match(review.text, /Confirm its category in Documents/);
  assert.equal(review.link?.page, 'uploads');
});

test('a low-confidence gap is sent to check the fact and its citation', () => {
  const s = nextStep({ gap_type: 'low_confidence', priority: 'medium', status: 'open', evidence_state: ev('awaiting_review') })!;
  assert.match(s.text, /value and its source, then confirm or correct/);
  assert.equal(s.link?.page, 'review');
});

test('a resolved gap needs no next step, and a gap with no evidence state shows none', () => {
  assert.equal(nextStep({ gap_type: 'missing_document', priority: 'high', status: 'resolved', evidence_state: ev('resolved') }), null);
  assert.equal(nextStep({ gap_type: 'unconfirmed_fact', priority: 'high', status: 'open' }), null);
});
