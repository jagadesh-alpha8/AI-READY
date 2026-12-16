import { test } from 'node:test';
import assert from 'node:assert/strict';

import { ACTION_ROLES, PAGE_ROLES, canDo, canSeePage, pageGate, type PageKey } from './access.ts';
import { SECTIONS, visibleTabs } from '../workspace/sections.ts';

// Flow audit, Section A (16 Dec 2026): a college user could open staff pages by typing their address. The route guard
// (App.tsx `Protected`) now asks `pageGate`, which reads the same PAGE_ROLES the menu and the buttons read.

const college = { role: 'iqac_coordinator' as const };
const consultant = { role: 'consultant' as const };
const superAdmin = { role: 'super_admin' as const };

/** Every page the menu offers to InGage staff only: a staff tab, or any tab of a staff section. */
const STAFF_PAGES = SECTIONS.flatMap((s) => s.tabs.filter((t) => s.staff || t.staff).map((t) => t.page));
/** Every page a college reaches from the menu: the tabs it sees, and the hidden ones inside its own sections. */
const COLLEGE_PAGES = SECTIONS.filter((s) => !s.staff).flatMap((s) => s.tabs.filter((t) => !t.staff).map((t) => t.page));

test('the staff-only pages are the ones the audit found, and more', () => {
  for (const page of ['assessment', 'baseline', 'admin', 'onboarding', 'processing', 'verification', 'aiqif', 'evidence',
    'sprint', 'guide', 'benchmark', 'compliance', 'requests', 'review', 'gaps', 'benchmarkstudio',
    'institutions', 'assessmentsetup'] as PageKey[]) {
    assert.ok(STAFF_PAGES.includes(page), `${page} is a staff tab in the menu`);
  }
});

test('every staff tab in the menu is closed to a college by the route rule too', () => {
  for (const page of STAFF_PAGES) {
    assert.equal(canSeePage(college.role, page), false, `college opens ${page}`);
    assert.equal(canSeePage(consultant.role, page), true, `consultant is refused ${page}`);
    assert.equal(canSeePage(superAdmin.role, page), true, `super admin is refused ${page}`);
  }
});

test('every page closed to a college is a staff tab, so the rule and the menu say the same', () => {
  for (const page of Object.keys(PAGE_ROLES) as PageKey[]) {
    if (!canSeePage(college.role, page)) assert.ok(STAFF_PAGES.includes(page), `${page} is closed but not marked staff`);
  }
});

test('a college keeps every page of its own menu', () => {
  for (const page of COLLEGE_PAGES) assert.equal(canSeePage(college.role, page), true, page);
  for (const page of ['overview', 'profile', 'team', 'uploads', 'copilot', 'questionnaire', 'answers', 'missed', 'areas',
    'reports', 'plan', 'goals', 'plancompare', 'help'] as PageKey[]) {
    assert.equal(canSeePage(college.role, page), true, page);
  }
});

test('the menu a college sees holds only pages the route lets it open', () => {
  for (const s of SECTIONS) {
    for (const t of visibleTabs(s, false)) {
      if (!s.staff) assert.ok(canSeePage(college.role, t.page), `${s.key} › ${t.page}`);
    }
  }
});

test('a typed address or a reload: nothing shows while the role loads, then a college is refused', () => {
  for (const page of STAFF_PAGES) {
    // Fresh load: the session is still loading, so the guard waits and the page does not render or fetch.
    assert.equal(pageGate(null, true, page), 'loading');
    assert.equal(pageGate(college, true, page), 'loading');
    // Signed out: to the sign-in page.
    assert.equal(pageGate(null, false, page), 'login');
    // Once the role is known.
    assert.equal(pageGate(college, false, page), 'denied', `college: ${page}`);
    assert.equal(pageGate(consultant, false, page), 'show', `consultant: ${page}`);
    assert.equal(pageGate(superAdmin, false, page), 'show', `super admin: ${page}`);
  }
});

test('a college page still opens for a college', () => {
  for (const page of ['overview', 'uploads', 'questionnaire', 'reports', 'plan'] as PageKey[]) {
    assert.equal(pageGate(college, false, page), 'show', page);
  }
});

test('actions follow the server: facts and gaps are staff only (Q6); a college keeps its own actions', () => {
  // accounts.permissions.StaffUntilCollegeScreensRebuilt closes facts, corrections, gaps and evidence requests.
  for (const action of ['facts.review', 'gaps.resolve', 'institution.create', 'assessments.manage', 'ai.usage',
    'benchmarks.studio'] as (keyof typeof ACTION_ROLES)[]) {
    assert.equal(canDo(college.role, action), false, action);
    assert.equal(canDo(consultant.role, action), true, action);
  }
  // CanContribute, CanManageSprint (follow-up answers, sending documents), the institution profile, user admin.
  for (const action of ['documents.contribute', 'sprint.manage', 'institution.edit', 'users.manage',
    'recommendations.generate'] as (keyof typeof ACTION_ROLES)[]) {
    assert.equal(canDo(college.role, action), true, action);
  }
});

test('Requested from you is the IQAC Coordinator\'s own page, in the Documents menu (Section B)', () => {
  assert.equal(pageGate(college, false, 'assigned'), 'show');
  assert.equal(pageGate(consultant, false, 'assigned'), 'denied');
  assert.equal(pageGate(superAdmin, false, 'assigned'), 'denied');
  const documents = SECTIONS.find((s) => s.key === 'documents')!;
  // A college sees it right after Documents; staff, whose menu filters by the same rule, do not.
  assert.deepEqual(visibleTabs(documents, false).filter((t) => canSeePage(college.role, t.page)).map((t) => t.page),
    ['uploads', 'assigned', 'assignedwork']);
  assert.ok(!visibleTabs(documents, true).filter((t) => canSeePage(consultant.role, t.page)).some((t) => t.page === 'assigned'));
});

test('Assigned to you: only the IQAC Coordinator opens it; staff keep their own screens', () => {
  assert.equal(pageGate(college, false, 'assignedwork'), 'show');
  assert.equal(pageGate(consultant, false, 'assignedwork'), 'denied');
  assert.equal(pageGate(superAdmin, false, 'assignedwork'), 'denied');
});
