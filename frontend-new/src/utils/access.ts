/**
 * Who sees which screen and action in this frontend.
 *
 * Copied, not imported, from frontend/src/utils/access.ts (MENU_ROLES / ACTION_ROLES) so this app stays
 * isolated; keep the two in step when a rule changes. The server stays the authority and refuses anything
 * this file lets through by mistake: this only stops the UI offering what a role cannot do.
 */
import type { UserRole } from '../types/api';

type Roles = readonly UserRole[] | 'all';

const STAFF = ['super_admin', 'consultant'] as const;
const ALL_ROLES: readonly UserRole[] = ['super_admin', 'consultant', 'iqac_coordinator'];

export const ROLE_LABELS: Record<UserRole, string> = {
  super_admin: 'Super Admin',
  consultant: 'InGage Consultant',
  iqac_coordinator: 'IQAC Coordinator',
};

export const roleLabel = (role: string | null | undefined): string =>
  (role && ROLE_LABELS[role as UserRole]) || (role || '').replace(/_/g, ' ');

/** Same keys and roles as the existing frontend's ACTION_ROLES. */
export const ACTION_ROLES = {
  'sprint.manage': ALL_ROLES,
  'documents.contribute': ALL_ROLES,
  // Q6 (4 Dec 2026): the server closes facts, verification, corrections, gaps and evidence requests to colleges
  // (accounts.permissions.StaffUntilCollegeScreensRebuilt, unless COLLEGE_REVIEW_SCREENS is set), so a college is not
  // offered these actions anywhere (Section A of the flow audit, 16 Dec 2026).
  'facts.review': STAFF,
  'gaps.resolve': STAFF,
  'recommendations.generate': ALL_ROLES,
  'institution.edit': ALL_ROLES,
  'institution.create': STAFF,
  'users.manage': ['super_admin', 'iqac_coordinator'],
  'ai.usage': STAFF,
  'benchmarks.studio': STAFF,
  /** Creating assessment cycles and generating the improvement plan (apps/assessments: staff). */
  'assessments.manage': STAFF,
} as const satisfies Record<string, Roles>;

export type Action = keyof typeof ACTION_ROLES;

/**
 * Screens of the Maturity Roadmap, each tied to the existing menu rule it corresponds to
 * (comment = the existing MENU_ROLES key).
 *
 * This is what the route guard (App.tsx `Protected`) enforces, so a typed or bookmarked address, a reload and in-app
 * navigation all follow it. Every tab the menu marks `staff` (workspace/sections.ts) must be STAFF here, and every
 * STAFF page must be a staff tab or in a staff section (access.test.ts checks both), so the menu and the guard cannot
 * drift apart again (flow audit, Section A, 16 Dec 2026: college users could open 13 staff pages by address).
 */
export const PAGE_ROLES = {
  overview: 'all', // dashboard
  onboarding: STAFF, // Manage › New institution (institution-dna + sprint-setup actions)
  profile: 'all', // institution-dna
  sprint: STAFF, // Institution › Assessment setup (sprint-setup)
  // Q6 (4 Dec 2026): Requests, Facts to check and Conflicts and gaps are InGage staff's until they are rebuilt for
  // colleges (after the demo). The server holds them back too (chat A); this only stops the menu offering them.
  requests: STAFF, // evidence-requests
  uploads: ALL_ROLES, // sprint-upload / sprint-monitor
  evidence: STAFF, // Documents › Catalogue (evidence-intelligence; reads the facts closed to colleges)
  review: STAFF, // sprint-facts (Q6)
  assessment: STAFF, // Assessment › Run and publish (sprint-score)
  benchmark: STAFF, // Benchmarks › Benchmark comparison (benchmark-assessment)
  gaps: STAFF, // sprint-gaps (Q6)
  cri: 'all', // cri-benchmark-intelligence / sprint-score
  pathway: 'all', // benchmark-assessment
  plan: 'all', // transformation-plan
  goals: ALL_ROLES, // goals-tasks
  reports: 'all', // sprint-report
  copilot: 'all', // ai-copilot
  compliance: STAFF, // Benchmarks › Compliance (compliance-mapping)
  team: 'all', // admin-settings (role matrix for all; user list for users.manage)
  benchmarkstudio: STAFF, // benchmark-studio
  admin: STAFF, // Manage › Platform settings (admin-settings)
  help: 'all',
  // --- A2 architecture screens (menus added on top of the roadmap's; none of the screens above changed) ---
  guide: STAFF, // Institution › Setup checklist (auth/guide-*)
  processing: STAFF, // Documents › Processing (sprint-monitor: Drive import, processing summary, search index, AI usage
  verification: STAFF, // Documents › Verification (sprint-facts: verification, guided review, corrections
  aiqif: STAFF, // Documents › AI-QIF mapping (sprint-facts: AI-QIF indicator tags (expert queue: Super Admin)
  baseline: STAFF, // Assessment › Baseline approval (baseline-approval)
  questionnaire: ALL_ROLES, // A2 second layer: review items, follow-up questions, additional evidence
  answers: ALL_ROLES, // the follow-up answers given so far (merged website design, 27 Nov)
  missed: ALL_ROLES, // "Send a document we missed", its own tab since 4 Dec 2026 (Assessment-3)
  actions: 'all', // ai-recommendations: grounded advice and action tracking
  plancompare: 'all', // transformation-plan: compare a written plan with the assessment
  institutions: STAFF, // institution management
  apistatus: STAFF, // Manage › System status, hidden in the demo build: which screens are live, partly sample or waiting for a backend decision
  assessmentsetup: STAFF, // plan templates, score rules, college profiles
  areas: 'all', // results: the nine readiness areas (workspace design)
  /** Documents › Requested from you: the IQAC Coordinator's own evidence requests (flow audit, Section B). Staff work
   * on the same requests under Requests. */
  assigned: ['iqac_coordinator'],
} as const satisfies Record<string, Roles>;

export type PageKey = keyof typeof PAGE_ROLES;

function allowed(roles: Roles, role: UserRole | undefined): boolean {
  if (!role) return false;
  return roles === 'all' || (roles as readonly string[]).includes(role);
}

export const canDo = (role: UserRole | undefined, action: Action) => allowed(ACTION_ROLES[action], role);
export const canSeePage = (role: UserRole | undefined, page: PageKey, demo = false) =>
  !(demo && page === 'apistatus') && allowed(PAGE_ROLES[page], role);

/** What the route guard does for a page: wait while the session (and so the role) loads, send a signed-out visitor
 * to sign in, and render the page only for a role that may see it; nothing of a page renders, and none of its
 * requests start, before this says 'show'. `demo`: the demo build also hides System status. */
export type PageGate = 'loading' | 'login' | 'show' | 'denied';
export function pageGate(user: { role?: UserRole } | null | undefined, loading: boolean, page: PageKey, demo = false): PageGate {
  if (loading) return 'loading';
  if (!user) return 'login';
  return canSeePage(user.role, page, demo) ? 'show' : 'denied';
}
export const isStaff = (role: UserRole | undefined) => !!role && (STAFF as readonly string[]).includes(role);
