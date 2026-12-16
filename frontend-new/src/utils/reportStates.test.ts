import { test } from 'node:test';
import assert from 'node:assert/strict';
import { reportStatesNote } from './reportStates.ts';

test('readiness and publication are independent, each combination says so', () => {
  assert.match(reportStatesNote(true, false), /ready.*only once this result is published/);
  assert.match(reportStatesNote(false, true), /sees this result but cannot download its reports until they are ready/);
  assert.match(reportStatesNote(false, false), /Neither ready nor published/);
  assert.match(reportStatesNote(true, true), /can open and download/);
  assert.equal(reportStatesNote(null, true), '');
});
