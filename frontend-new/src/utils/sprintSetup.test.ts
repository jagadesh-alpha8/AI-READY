import assert from 'node:assert/strict';
import test from 'node:test';
import { JOURNEY, journeyOf } from './journeySteps.ts';
import {
  checkState, datesError, dayNumber, decisionsBreakdown, durationText, evidenceOwners, hasScope, journeyPercent,
  localToday, planDates,
} from './sprintSetup.ts';

const sprint = { id: 's' };

test('progress: 20% for each completed step, from the journey', () => {
  assert.equal(journeyPercent(journeyOf(null, { shown: false, final: false, making: false }, false), JOURNEY.length), 0);
  assert.equal(journeyPercent(journeyOf(sprint, { shown: false, final: false, making: false }, false), JOURNEY.length), 20);
  assert.equal(journeyPercent(journeyOf(sprint, { shown: false, final: false, making: true }, false), JOURNEY.length), 40);
  assert.equal(journeyPercent(journeyOf(sprint, { shown: true, final: false, making: false }, false), JOURNEY.length), 60);
  assert.equal(journeyPercent(journeyOf(sprint, { shown: true, final: false, making: false }, true), JOURNEY.length), 80);
  assert.equal(journeyPercent(journeyOf(sprint, { shown: true, final: true, making: false }, true), JOURNEY.length), 100);
});

test('progress: a staff preview is never counted as published', () => {
  assert.equal(journeyPercent(journeyOf(sprint, { shown: true, final: true, making: false, draft: true }, true), JOURNEY.length), 80);
  assert.equal(journeyPercent(journeyOf(sprint, { shown: true, final: false, making: false, draft: true }, false), JOURNEY.length), 40);
  assert.equal(journeyPercent(99, JOURNEY.length), 100);
  assert.equal(journeyPercent(-1, JOURNEY.length), 0);
});

test('dates: the local calendar day, not the UTC one', () => {
  // 00:30 on 17 Dec in India is still 16 Dec in UTC; the local day is the 17th.
  const lateNight = new Date(2026, 11, 17, 0, 30);
  assert.equal(localToday(lateNight), '2026-12-17');
  assert.equal(localToday(new Date(2026, 0, 5, 23, 59)), '2026-01-05');
});

test('dates: duration, remaining and overdue in calendar days', () => {
  assert.deepEqual(planDates('2026-12-01', '2026-12-01', '2026-12-01'), { state: 'ok', duration: 1, remaining: 0, overdue: null });
  assert.deepEqual(planDates('2026-12-01', '2026-12-31', '2026-12-16'), { state: 'ok', duration: 31, remaining: 15, overdue: null });
  assert.deepEqual(planDates('2026-11-01', '2026-11-30', '2026-12-16'), { state: 'ok', duration: 30, remaining: null, overdue: 16 });
  assert.equal(planDates('2026-12-10', '2026-12-01', '2026-12-16').state, 'invalid');
  assert.equal(planDates(null, null, '2026-12-16').state, 'missing');
  assert.deepEqual(planDates('2026-12-01', null, '2026-12-16'), { state: 'start_only', duration: null, remaining: null, overdue: null });
  assert.deepEqual(planDates(null, '2026-12-20', '2026-12-16'), { state: 'target_only', duration: null, remaining: 4, overdue: null });
  // Across a month and a leap day.
  assert.equal(planDates('2028-02-28', '2028-03-01', '2028-02-01').duration, 3);
  assert.equal(durationText(planDates('2026-12-01', '2026-12-16', '2026-12-16')).note, 'Due today');
  assert.equal(durationText(planDates('2026-12-01', '2026-12-15', '2026-12-16')).note, '1 day past the target date');
  assert.equal(durationText(planDates('2026-12-10', '2026-12-01', '2026-12-16')).value, '—');
});

test('dates: a target before the start, or a part-typed date, cannot be saved', () => {
  assert.equal(datesError('2026-12-10', '2026-12-01'), 'The target date cannot be before the start date.');
  assert.equal(datesError('2026-12-01', '2026-12-01'), null);
  assert.equal(datesError('', ''), null);
  assert.equal(datesError('2026-02-30', ''), 'Enter the start date as a full date.');
  assert.equal(dayNumber('2026-13-01'), null);
});

test('owners: distinct people, and unassigned work apart', () => {
  assert.equal(evidenceOwners(undefined), null);
  assert.deepEqual(evidenceOwners([]), { people: 0, unassigned: 0 });
  assert.deepEqual(evidenceOwners([{ user_id: 'u1', total: 3 }, { user_id: 'u2', total: 1 }, { user_id: 'u1', total: 2 },
    { user_id: null, total: 7 }]), { people: 2, unassigned: 7 });
});

test('decisions: the breakdown leaves out the zeros', () => {
  const d = { total: 4, pending_facts: 1, conflicts: 2, missing_documents: 0, other_gaps: 1, overdue: 1, linked_records: 3 };
  assert.equal(decisionsBreakdown(d), '1 fact to check · 2 conflicts · 1 other gap');
  assert.equal(decisionsBreakdown({ ...d, pending_facts: 0, conflicts: 0, other_gaps: 0 }), 'Nothing open');
});

test('checklist: loading and failures are never shown as not done', () => {
  assert.equal(checkState(true, false, null), 'loading');
  assert.equal(checkState(false, true, null), 'unknown');
  assert.equal(checkState(false, false, false), 'todo');
  assert.equal(checkState(false, false, true), 'done');
  assert.equal(hasScope('   \n '), false);
  assert.equal(hasScope(' AI in teaching '), true);
});
