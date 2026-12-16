import assert from 'node:assert/strict';
import test from 'node:test';
import { cardStatus, stageRuns } from './collegeReports.ts';

const stage1 = { run_id: 'p1', stage: 'provisional' as const, provisional_run_id: null, published_at: '2026-12-01T10:00:00Z' };
const final = { run_id: 'f1', stage: 'final' as const, provisional_run_id: 'p1', published_at: '2026-12-10T10:00:00Z' };
const r = (data: { ready: boolean; preparation?: { running: boolean; failed: boolean } } | null, extra = {}) =>
  ({ loading: false, error: null, data, ...extra });

test('runs: nothing published, Stage 1 published, final published (Stage 1 stays open), withdrawn', () => {
  assert.deepEqual(stageRuns(null), { stage1: { runId: '', publishedAt: null }, final: { runId: '', publishedAt: null } });
  assert.deepEqual(stageRuns(stage1), { stage1: { runId: 'p1', publishedAt: stage1.published_at }, final: { runId: '', publishedAt: null } });
  assert.deepEqual(stageRuns(final), { stage1: { runId: 'p1', publishedAt: null }, final: { runId: 'f1', publishedAt: final.published_at } });
});

test('status: open only when published and ready', () => {
  const idle = { running: false, failed: false };
  assert.equal(cardStatus(false, false, '', r({ ready: true, preparation: idle })), 'waiting');   // ready, not published
  assert.equal(cardStatus(false, false, 'p1', r({ ready: true, preparation: idle })), 'available');
  assert.equal(cardStatus(false, false, 'p1', r({ ready: false, preparation: { running: true, failed: false } })), 'preparing');
  assert.equal(cardStatus(false, false, 'p1', r({ ready: false, preparation: { running: false, failed: true } })), 'unavailable');
  assert.equal(cardStatus(false, false, 'p1', r({ ready: false, preparation: idle })), 'unavailable');   // missing or out of date
  assert.equal(cardStatus(false, false, 'p1', r({ ready: false })), 'not_ready');   // progress unknown: neutral
});

test('status: loading and failures never read as available or waiting', () => {
  assert.equal(cardStatus(true, false, '', r(null)), 'error');
  assert.equal(cardStatus(false, true, '', r(null)), 'checking');
  assert.equal(cardStatus(false, false, 'p1', r(null, { loading: true })), 'checking');
  assert.equal(cardStatus(false, false, 'p1', r(null, { error: new Error('x') })), 'error');
});
