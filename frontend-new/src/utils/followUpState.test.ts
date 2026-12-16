import { test } from 'node:test';
import assert from 'node:assert/strict';
import { followUpState, planningHint } from './followUpState.ts';
import { closedWithout, isAnswerable, isNewQuestion, reviewTally } from './reviewBatch.ts';

const job = (status: string, extra: Record<string, unknown> = {}, created_at = '2026-12-01T10:00:00Z') =>
  ({ operation: 'questions', status, created_at, ...extra });

test('follow-up state: from progress and the newest planning job', () => {
  assert.equal(followUpState(undefined, []), 'not_planned');
  assert.equal(followUpState({ questions: 0 }, [job('queued')]), 'queued');
  assert.equal(followUpState({ questions: 0 }, [job('running')]), 'running');
  assert.equal(followUpState({ questions: 0 }, [job('failed')]), 'failed');
  assert.equal(followUpState({ questions: 0 }, [job('cancelled')]), 'failed');
  assert.equal(followUpState({ questions: 12 }, [job('completed', { result: { questions: 12 } })]), 'ready');
  assert.equal(followUpState({ questions: 12, final_run_id: 'f1' }, []), 'closed');
  assert.equal(followUpState({ questions: 0, closed: true }, []), 'closed');
  // Other operations never count as planning.
  assert.equal(followUpState({ questions: 0 }, [{ operation: 'explain', status: 'running', created_at: 'x' }]), 'not_planned');
  // The newest planning job wins.
  assert.equal(followUpState({ questions: 0 }, [job('failed', {}, '2026-12-01'), job('running', {}, '2026-12-02')]), 'running');
});

test('"No questions needed" only after a successful planning job with zero questions', () => {
  assert.equal(followUpState({ questions: 0 }, [job('completed', { result: { questions: 0 } })]), 'none_needed');
  assert.notEqual(followUpState({ questions: 0 }, [job('completed', { result: null })]), 'none_needed');
  assert.notEqual(followUpState({ questions: 0 }, [job('failed', { result: { questions: 0 } })]), 'none_needed');
  assert.notEqual(followUpState({ questions: 0 }, []), 'none_needed');
});

test('planning hint: automatic planning only with automatic publishing; manual publishing never plans', () => {
  assert.match(planningHint(true), /on here/);
  assert.match(planningHint(false), /off here.*Plan follow-up questions/);
  assert.match(planningHint(null), /only when automatic publishing is on/);
  for (const v of [true, false, null]) assert.match(planningHint(v), /by hand/);
});

test('review tally keeps Deferred and Cannot establish apart from unanswered', () => {
  const b = {
    cases: [{ id: 'a', state: 'awaiting' }, { id: 'b', state: 'defer' }, { id: 'c', state: 'cannot_establish' }, { id: 'd', state: 'confirm' }],
    overflow: [{ id: 'e:revision:1', state: 'awaiting' }],
    decisions: { b: { action: 'defer' }, c: { action: 'cannot_establish' }, d: { action: 'confirm' } },
  };
  assert.deepEqual(reviewTally(b), { unanswered: 1, deferred: 1, cannotEstablish: 1, settledElsewhere: 0, changed: 0 });
  assert.equal(reviewTally(null).unanswered, 0);
  assert.equal(isNewQuestion(b.overflow[0]), true);
  assert.equal(isNewQuestion(b.cases[0]), false);
});

test('a question whose facts changed is closed, not unanswered, and never blocks the queue', () => {
  const b = {
    cases: [{ id: 'a', state: 'awaiting' }, { id: 'b', state: 'resolved_elsewhere' }, { id: 'c', state: 'stale' }, { id: 'd', state: 'defer' }],
    decisions: { d: { action: 'defer' } },
  };
  assert.deepEqual(reviewTally(b), { unanswered: 1, deferred: 1, cannotEstablish: 0, settledElsewhere: 1, changed: 1 });
  assert.deepEqual(b.cases.filter((c) => isAnswerable(b, c)).map((c) => c.id), ['a']);
  assert.equal(closedWithout(b, b.cases[1]), 'resolved_elsewhere');
  assert.equal(closedWithout(b, b.cases[2]), 'stale');
  // A recorded decision is a decision, whatever the facts did later.
  assert.equal(closedWithout(b, b.cases[3]), null);
});
