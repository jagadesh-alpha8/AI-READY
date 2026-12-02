import { test } from 'node:test';
import assert from 'node:assert/strict';

import { orderedTasks, practicesLine, practiceTone, stageName, whoLeads, PRACTICE_WORDS } from './readinessPlan.ts';

const task = (id: string, status: 'planned' | 'active' | 'blocked' | 'complete') => ({
  id, title: id, owner: '', due_date: null, status, status_label: status, evidence_due: '', practice_id: null,
  dated_by_pace: true, overdue: false,
});

test('practice words match the reports (Evidenced / Partly evidenced / Not evidenced)', () => {
  assert.equal(PRACTICE_WORDS.shown, 'Evidenced');
  assert.equal(PRACTICE_WORDS.partly, 'Partly evidenced');
  assert.equal(PRACTICE_WORDS.not_shown, 'Not evidenced');
  assert.equal(practiceTone('shown'), 'good');
  assert.equal(practiceTone('not_shown'), 'neutral');
});

test('practices line counts and agrees in number', () => {
  const p = { id: 'x', label: '', looked_for: '', done_when: '', status: 'shown' as const, status_at_start: 'not_shown' as const };
  assert.equal(practicesLine({ practices: [p, p, p], practices_shown: 1 }), '1 of 3 practices evidenced');
  assert.equal(practicesLine({ practices: [p], practices_shown: 0 }), '0 of 1 practice evidenced');
});

test('stage names', () => {
  assert.equal(stageName('final'), 'final result');
  assert.equal(stageName('provisional'), 'Stage 1 result');
});

test('finished tasks go last, the rest keep their order', () => {
  const ordered = orderedTasks([task('a', 'complete'), task('b', 'planned'), task('c', 'active'), task('d', 'complete')]);
  assert.deepEqual(ordered.map((t) => t.id), ['b', 'c', 'a', 'd']);
});

test('the owner is the named person; the suggested lead stands in, marked as a suggestion', () => {
  assert.deepEqual(whoLeads({ owner: ' Dr Rao ', suggested_lead: 'Academic development lead' }), { name: 'Dr Rao', suggested: false });
  assert.deepEqual(whoLeads({ owner: '', suggested_lead: 'Academic development lead' }), { name: 'Academic development lead', suggested: true });
  assert.deepEqual(whoLeads({ owner: '', suggested_lead: '' }), { name: 'Not yet named', suggested: false });
});
