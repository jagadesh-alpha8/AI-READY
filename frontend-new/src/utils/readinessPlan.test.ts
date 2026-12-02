import { test } from 'node:test';
import assert from 'node:assert/strict';

import { monthsLabel, orderedTasks, practicesLine, practiceTone, stageName, tasksByPhase, whoLeads, PRACTICE_WORDS } from './readinessPlan.ts';

const task = (id: string, status: 'planned' | 'active' | 'blocked' | 'complete', phase: string | null = 'Foundations', later = false) => ({
  id, title: id, detail: '', builds_on: '', suggested_lead: '', lead_is_suggested: false, recommended: false,
  written: true, steps: [], spending: false, stage: null, phase, later, owner: '', due_date: null, status, status_label: status, evidence_due: '',
  practice_ids: [], completes: [], dated_by_pace: true, overdue: false,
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

test('the person responsible leads; else the office the plan names, marked when it is only a suggestion', () => {
  assert.deepEqual(whoLeads({ owner: ' Dr Rao ', suggested_lead: 'the IQAC', lead_is_suggested: false }), { name: 'Dr Rao', suggested: false });
  assert.deepEqual(whoLeads({ owner: '', suggested_lead: 'the IQAC', lead_is_suggested: false }), { name: 'the IQAC', suggested: false });
  assert.deepEqual(whoLeads({ owner: '', suggested_lead: 'the office responsible for IT and data', lead_is_suggested: true }),
    { name: 'the office responsible for IT and data', suggested: true });
  assert.deepEqual(whoLeads({ owner: '', suggested_lead: '', lead_is_suggested: false }), { name: 'Not yet named', suggested: false });
});

test('months', () => {
  assert.equal(monthsLabel(1, 4), 'Months 1–4');
  assert.equal(monthsLabel(6, 6), 'Month 6');
});

test('tasks are grouped by phase in the pace, then the work beyond it last', () => {
  const groups = tasksByPhase([task('a', 'planned', 'Measuring results', true), task('b', 'planned', 'Foundations'),
    task('c', 'complete', 'Foundations'), task('d', 'planned', 'Putting them into practice'), task('e', 'planned', null)]);
  assert.deepEqual(groups.map((g) => g.title), ['Foundations', 'Putting them into practice', 'Your own tasks', 'Later: beyond your pace']);
  assert.deepEqual(groups[0].tasks.map((t) => t.id), ['b', 'c']);
  assert.ok(groups[3].later);
});
