import { test } from 'node:test';
import assert from 'node:assert/strict';

import { goalTitle, pillarTitle, afterLine, monthsLabel, orderedTasks, practicesLine, tasksLine, practiceTone, stageName, standingLine, stageStatus, stepParts, tasksByPhase, whoLeads, PRACTICE_WORDS } from './readinessPlan.ts';

const task = (id: string, status: 'planned' | 'active' | 'blocked' | 'complete', phase: string | null = 'Foundations', later = false) => ({
  id, title: id, detail: '', builds_on: '', suggested_lead: '', lead_is_suggested: false, recommended: false,
  written: true, steps: [], spending: false, stage: null, phase, later, owner: '', due_date: null, status, status_label: status, evidence_due: '',
  practice_ids: [], completes: [], dated_by_pace: true, overdue: false,
});

test('practice words match the reports (In place / Partly in place / Not found)', () => {
  assert.equal(PRACTICE_WORDS.shown, 'In place');
  assert.equal(PRACTICE_WORDS.partly, 'Partly in place');
  assert.equal(PRACTICE_WORDS.not_shown, 'Not found');
  assert.equal(practiceTone('shown'), 'good');
  assert.equal(practiceTone('not_shown'), 'neutral');
});

test('practices line counts and agrees in number', () => {
  const p = { id: 'x', label: '', looked_for: '', done_when: '', status: 'shown' as const, status_at_start: 'not_shown' as const };
  assert.equal(practicesLine({ practices: [p, p, p], practices_shown: 1 }), '1 of 3 requirements in place');
  assert.equal(practicesLine({ practices: [p], practices_shown: 0 }), '0 of 1 requirement in place');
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
  assert.deepEqual(groups.map((g) => g.title), ['Foundations', 'Putting them into practice', 'Your own tasks', 'Later: beyond your time scale']);
  assert.deepEqual(groups[0].tasks.map((t) => t.id), ['b', 'c']);
  assert.ok(groups[3].later);
});

test('a step reads the same whether written before or after steps carried what to submit', () => {
  assert.deepEqual(stepParts('Draft the route.'), { step: 'Draft the route.', submit: '' });
  assert.deepEqual(stepParts({ step: 'Draft the route.', submit: 'the draft route' }), { step: 'Draft the route.', submit: 'the draft route' });
});

test('where a dimension stands, in words', () => {
  const d = (reached: 'F' | 'A' | 'O' | null, next: 'F' | 'A' | 'O' | null) => ({
    reached, next, reached_name: { F: 'Foundations', A: 'Putting them into practice', O: 'Measuring results' }[reached ?? 'F'],
    next_name: { F: 'Foundations', A: 'Putting them into practice', O: 'Measuring results' }[next ?? 'F'] });
  assert.equal(standingLine(d(null, 'F')), 'Not yet at foundations');
  assert.equal(standingLine(d('F', 'A')), 'Foundations reached; next: putting them into practice');
  assert.equal(standingLine(d('O', null)), 'All three levels in place');
  assert.equal(stageStatus('partly'), 'partly');
  assert.equal(stageStatus('not_evidenced'), 'not_shown');
});

test('what a task comes after', () => {
  assert.equal(afterLine([]), '');
  assert.equal(afterLine(['Adopt a policy.']), 'After: Adopt a policy');
  assert.equal(afterLine(['Adopt a policy.', 'Apply it.', 'Name a lead.']), 'After: Adopt a policy; Apply it; and Name a lead');
});

test('a pillar line counts tasks out of its tasks, and practices out of the whole pillar', () => {
  const t = (status: string, later = false) => ({ status, later }) as never;
  const dim = (evidenced: number) => ({ practices: 6, evidenced }) as never;
  const goal = { tasks: [t('complete'), t('planned'), t('complete', true)], dimensions: [dim(1), dim(1), dim(2), dim(1)] };
  assert.equal(tasksLine(goal as never, 2), "1 of 2 tasks done · at the last assessment, 5 of this area's 24 requirements were in place");
  assert.equal(tasksLine({ tasks: [], dimensions: [] } as never, 1), '0 of 1 task done');
  assert.equal(tasksLine({ tasks: [], dimensions: [] } as never, 0), 'Nothing in your time scale');
  assert.equal(tasksLine({ tasks: [], dimensions: [{ practices: 24, evidenced: 1 }] } as never, 0), "Nothing in your time scale · at the last assessment, 1 of this area's 24 requirements was in place");
});

test('a goal is named by its area, whatever prefix its stored title carries', () => {
  assert.equal(pillarTitle('Pillar 1: AI Leadership and Investment'), 'AI Leadership and Investment');
  assert.equal(goalTitle({ number: 1, title: 'Pillar 1: AI Leadership and Investment' }), 'Area 1: AI Leadership and Investment');
  assert.equal(goalTitle({ number: 4, title: 'Area 4 · AI Capability of Faculty and Staff' }), 'Area 4: AI Capability of Faculty and Staff');
  assert.equal(goalTitle({ number: 7, title: 'AI Research and Innovation' }), 'Area 7: AI Research and Innovation');
});
