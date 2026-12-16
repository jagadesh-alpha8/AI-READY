import { test } from 'node:test';
import assert from 'node:assert/strict';

import { PAGE_ROLES, type PageKey } from './access.ts';
import { JOURNEY, beforeResult, beforeResultLine, journeyOf, stepState } from './journeySteps.ts';
import { countsInWords, levelCount, levelOf, plainSource } from './practices.ts';
import { answerState, littleAfter } from './answers.ts';
import { SECTIONS, sectionOf, tabOf, visibleTabs } from '../workspace/sections.ts';

test('every page belongs to one section of the merged website design', () => {
  for (const page of Object.keys(PAGE_ROLES) as PageKey[]) {
    const holders = SECTIONS.filter((s) => s.tabs.some((t) => t.page === page));
    assert.equal(holders.length, 1, page);
  }
  assert.deepEqual(SECTIONS.filter((s) => !s.staff).map((s) => s.label),
    ['Overview', 'Institution', 'Documents', 'Assessment', 'Results', 'Plan', 'Help']);
  assert.deepEqual(SECTIONS.filter((s) => s.staff).map((s) => s.label), ['Benchmarks', 'Manage']);
});

test('a college sees no staff tabs, no hidden tabs, and Results has no Summary', () => {
  for (const s of SECTIONS) for (const t of visibleTabs(s, false)) assert.ok(!t.staff && !t.hidden, `${s.key}: ${t.page}`);
  assert.deepEqual(visibleTabs(sectionOf('areas'), false).map((t) => t.label), ['Areas', 'Reports']);
  assert.deepEqual(visibleTabs(sectionOf('questionnaire'), false).map((t) => t.label), ['Follow-up questions', 'Your answers', 'Send a document we missed']);
  // Q6 (4 Dec 2026): Requests, Facts to check and Conflicts and gaps are staff-only until they are rebuilt.
  // Section B (16 Dec 2026): the college's own evidence requests sit right after Documents.
  assert.deepEqual(visibleTabs(sectionOf('uploads'), false).map((t) => t.label), ['Documents', 'Requested from you', 'Assigned to you']);
  for (const page of ['requests', 'review', 'gaps'] as PageKey[]) assert.ok(!(PAGE_ROLES[page] as readonly string[]).includes('iqac_coordinator'), page);
  // Goals and tasks is the college's own working plan since 2 Dec (apps/assessments/readiness_plan.py).
  assert.deepEqual(visibleTabs(sectionOf('actions'), false).map((t) => t.label), ['Your plan', 'Goals and tasks', 'Check your own plan']);
  assert.ok(visibleTabs(sectionOf('questionnaire'), true).some((t) => t.page === 'assessment'));
  assert.equal(tabOf('plancompare')?.beta, true);
  assert.equal(sectionOf('copilot').key, 'documents');
});

test('the progress bar follows the assessment', () => {
  const sprint = { id: 's' };
  const at = (run: { shown: boolean; final: boolean; making: boolean; draft?: boolean }, closed = false) => JOURNEY[journeyOf(sprint, run, closed)]?.label ?? 'done';
  assert.equal(journeyOf(null, { shown: false, final: false, making: false }, false), 0);
  assert.equal(at({ shown: false, final: false, making: false }), 'Documents');
  assert.equal(at({ shown: false, final: false, making: true }), 'Stage 1 result');
  assert.equal(at({ shown: true, final: false, making: false }), 'Follow-up questions');
  assert.equal(at({ shown: true, final: false, making: false }, true), 'Final result');
  assert.equal(at({ shown: true, final: true, making: false }), 'done');
  // Staff looking at an unpublished result: its step is current, not done.
  assert.equal(at({ shown: true, final: false, making: false, draft: true }), 'Stage 1 result');
  assert.equal(at({ shown: true, final: true, making: false, draft: true }), 'Final result');
});

test('the Assessment setup timeline marks each step done, current or to come', () => {
  const sprint = { id: 's' };
  const states = (current: number) => JOURNEY.map((_, i) => stepState(i, current)).join(' ');
  // Stage 1 shown, follow-up questions open.
  assert.equal(states(journeyOf(sprint, { shown: true, final: false, making: false }, false)), 'done done done current todo');
  // Follow-up closed, the final result being prepared.
  assert.equal(states(journeyOf(sprint, { shown: true, final: false, making: false }, true)), 'done done done done current');
  // Final result out: every step done.
  assert.equal(states(journeyOf(sprint, { shown: true, final: true, making: false }, false)), 'done done done done done');
  // Stage 1 being made.
  assert.equal(states(journeyOf(sprint, { shown: false, final: false, making: true }, false)), 'done done current todo todo');
  assert.ok(!JOURNEY.some((s) => /baseline/i.test(s.label)));
});

test('the sidebar never tells a college that has not started that its assessment is under way', () => {
  const line = (hasSprint: boolean, run: { shown: boolean; final: boolean; making: boolean }, preparing = false) =>
    beforeResultLine(beforeResult(hasSprint, journeyOf(hasSprint ? { id: 's' } : null, run, false), preparing));
  const idle = { shown: false, final: false, making: false };
  assert.equal(line(false, idle), 'Assessment not set up yet');
  assert.equal(line(true, idle), 'Sending your documents');
  assert.equal(line(true, { ...idle, making: true }), 'Assessment under way');
  assert.equal(line(true, idle, true), 'Your result is being prepared');
});

test('a topic is counted in words, never as dots', () => {
  const p = (status: 'shown' | 'partly' | 'missing') => ({ status });
  assert.equal(countsInWords([p('shown'), p('partly'), p('partly'), p('missing')]), '1 in place · 2 partly in place · 1 not found');
  assert.equal(countsInWords([p('missing'), p('missing')]), '0 in place · 0 partly in place · 2 not found');
});

test('the follow-up list marks where answers stop adding much', () => {
  const qs = (...pts: number[]) => pts.map((points_at_stake) => ({ points_at_stake }));
  assert.equal(littleAfter(qs(5, 3, 1, 0.5, 0.3, 0.2)), 3);   // 9 of 10 points by the third question
  assert.equal(littleAfter(qs(1, 1)), -1);                     // nothing comes after the last question
  assert.equal(littleAfter(qs(0, 0)), -1);
  assert.equal(answerState({ kind: 'answer', choice: 'not_yet', status: 'checked', supported: null }).label, 'Not yet in place');
  assert.equal(answerState({ kind: 'answer', choice: 'yes', status: 'pending', supported: null }).label, 'Being checked against your documents');
});

test('sources read one way on every screen (Global-10)', () => {
  assert.equal(plainSource('Self-Study Report, p. 141, Self-Study Report, p. 140'), 'Self-Study Report, pages 140 and 141');
  assert.equal(plainSource('Self-Study Report, pp. 135 and 138'), 'Self-Study Report, pages 135 and 138');
  assert.equal(plainSource('Self-Study Report, pages 102 and 149; Criteria 6 (d), page 1'), 'Self-Study Report, pages 102 and 149; Criteria 6 (d), page 1');
  assert.equal(plainSource('Self-Study Report, page 9'), 'Self-Study Report, page 9');
  assert.equal(plainSource('AICTE Approval University Affiliation, p. 26'), 'AICTE Approval University Affiliation, page 26');
  assert.equal(plainSource('A note with no page'), 'A note with no page');
  assert.equal(plainSource(''), '');
});

test('a level counts its two requirements (Plan-7)', () => {
  assert.equal(levelOf('AIQIF-C1.1.F2'), 'F');
  assert.equal(levelOf('AIQIF-C1.1.O1'), 'O');
  assert.equal(levelOf('AIQIF-C1.1'), null);
  assert.equal(levelCount(['shown', 'partly']), '1 of 2 in place · 1 partly');
  assert.equal(levelCount(['missing', 'missing']), '0 of 2 in place');
});
