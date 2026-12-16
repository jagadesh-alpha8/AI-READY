import type { PageKey } from '../utils/access';
import { FOLLOW_UP_ABOUT } from '../utils/wording.ts';

/**
 * The website's sections (merged design of 27 Nov 2026: Harsha's consolidated workspaces holding our result
 * screens). Each tab is one of the existing screens.
 * - `staff`: a tab, or a whole section, for InGage staff only.
 * - `hidden`: a screen that belongs to the section (its heading and menu item) but has no tab, such as the search
 *   that the top bar opens.
 * - `title`/`text`: the heading for that tab, when it differs from the section's.
 * - `beta`: marked Beta on the tab and in the heading.
 */
export interface Tab { page: PageKey; label: string; staff?: boolean; hidden?: boolean; beta?: boolean; title?: string; text?: string }
export interface Section { key: string; icon: string; label: string; eyebrow: string; title: string; text: string; tabs: Tab[]; staff?: boolean }

export const SECTIONS: Section[] = [
  { key: 'overview', icon: 'grid', label: 'Overview', eyebrow: 'Your workspace', title: 'Your AI readiness',
    text: 'Where you stand, and the one thing to do next.', tabs: [{ page: 'overview', label: 'Overview' }] },
  { key: 'institution', icon: 'building', label: 'Institution', eyebrow: 'Your institution', title: 'Your institution',
    text: 'One profile of your institution, and the people taking part.',
    tabs: [{ page: 'profile', label: 'Profile' }, { page: 'team', label: 'People' },
      { page: 'sprint', label: 'Assessment setup', staff: true }, { page: 'guide', label: 'Setup checklist', staff: true }] },
  { key: 'documents', icon: 'folder', label: 'Documents', eyebrow: 'Your documents', title: 'Your documents',
    text: 'The documents you sent, and a search across them.',
    // Q6 (4 Dec 2026): Requests, Facts to check and Conflicts and gaps are staff-only until they are rebuilt.
    // Processing sits right after Documents: documents are read before anything below can be checked.
    // Requested from you is the IQAC Coordinator's own (utils/access.ts): staff do not see it.
    tabs: [{ page: 'uploads', label: 'Documents' }, { page: 'assigned', label: 'Requested from you', title: 'Evidence requested from you',
      text: 'What InGage needs from you to check a figure, by when, and what you have sent.' },
      { page: 'assignedwork', label: 'Assigned to you', title: 'Assigned to you',
        text: 'Facts and conflicts InGage assigned to you: the values, where each was found, and the document to send.' },
      { page: 'processing', label: 'Processing', staff: true },
      { page: 'requests', label: 'Requests', staff: true },
      { page: 'review', label: 'Facts to check', staff: true }, { page: 'gaps', label: 'Conflicts and gaps', staff: true },
      { page: 'verification', label: 'Verification', staff: true },
      { page: 'aiqif', label: 'AI-QIF mapping', staff: true }, { page: 'evidence', label: 'Catalogue', staff: true },
      { page: 'copilot', label: 'Search your documents', hidden: true, title: 'Search your documents',
        text: 'Find passages in the documents you sent. Every passage names its document and page.' }] },
  { key: 'assessment', icon: 'assessment', label: 'Assessment', eyebrow: 'Your assessment', title: 'Follow-up questions',
    text: `${FOLLOW_UP_ABOUT} An answer counts when a document supports it.`,
    // One row of tabs (Assessment-3): the questions, the answers, and sending a missed document.
    tabs: [{ page: 'questionnaire', label: 'Follow-up questions' },
      { page: 'answers', label: 'Your answers', title: 'Your answers', text: 'Every follow-up question you have answered, and what came of each answer.' },
      { page: 'missed', label: 'Send a document we missed', title: 'Send a document we missed',
        text: 'A document you think the assessment missed. It is read against the areas you choose, and any others it bears on.' },
      { page: 'assessment', label: 'Run and publish', staff: true, title: 'Run and publish', text: 'Run the assessment, and choose which result the college sees.' },
      // Baseline approval is not an AI-READY step (16 Dec 2026): the tab is hidden; its screen and address still work.
      { page: 'baseline', label: 'Baseline approval', staff: true, hidden: true }] },
  { key: 'results', icon: 'chart', label: 'Results', eyebrow: 'Your result', title: 'The nine areas',
    text: '',   // No intro line under the heading (15 Dec 2026).
    tabs: [{ page: 'areas', label: 'Areas' },
      { page: 'reports', label: 'Reports', title: 'Your reports', text: 'The leadership report and the detailed report, as PDF files.' },
      // The old Summary repeated the Overview (merged design, 27 Nov); its address still works.
      { page: 'cri', label: 'Summary', hidden: true }] },
  { key: 'plan', icon: 'route', label: 'Plan', eyebrow: 'Your plan', title: 'Your plan',
    // Merged 4 Dec 2026 (Q5; design claude/ai-ready-plan-tab-design-spec-4-dec.md): Steps is the top of Your plan.
    text: 'Start with the nine first steps. The full plan below them lists every task for the time scale you choose. Goals and tasks puts a person and a date on those same tasks.',
    tabs: [{ page: 'plan', label: 'Your plan', title: 'Your plan' },
      { page: 'goals', label: 'Goals and tasks', title: 'Goals and tasks',
        text: 'The tasks of your plan, with a person and a date on each. They are the same tasks, in the same words, as in Your plan.' },
      { page: 'plancompare', label: 'Check your own plan', beta: true, title: 'Check your own plan',
        text: 'Paste your own AI plan: what in it would count, what would not yet, and what we would change, keeping your budget, timetable and scope. A limited number of checks per assessment.' },
      // The old Steps tab opens Your plan (App.tsx); its address still works.
      { page: 'actions', label: 'Steps', hidden: true },
      { page: 'pathway', label: 'Your pathway', hidden: true }] },
  { key: 'benchmarks', icon: 'target', label: 'Benchmarks', eyebrow: 'InGage staff', title: 'Benchmarks', staff: true,
    text: 'How the institution compares, the mapping to regulators, and the benchmark library.',
    tabs: [{ page: 'benchmark', label: 'Benchmark comparison' }, { page: 'compliance', label: 'Compliance' },
      { page: 'benchmarkstudio', label: 'Benchmark Studio' }] },
  { key: 'manage', icon: 'settings', label: 'Manage', eyebrow: 'InGage staff', title: 'Manage the platform', staff: true,
    text: 'Institutions, assessment standards and platform settings.',
    tabs: [{ page: 'institutions', label: 'Institutions' }, { page: 'onboarding', label: 'New institution' },
      { page: 'assessmentsetup', label: 'Assessment standards' }, { page: 'admin', label: 'Platform settings' }] },
  { key: 'help', icon: 'help', label: 'Help', eyebrow: 'Support', title: 'Help and guidance',
    text: 'How the assessment works, and where to find each part of it.', tabs: [{ page: 'help', label: 'Help' }] },
];

/** The tabs a person sees: staff tabs only for staff, never the hidden ones. */
export const visibleTabs = (section: Section, staff: boolean) => section.tabs.filter((t) => !t.hidden && (staff || !t.staff));

export function sectionOf(page: PageKey): Section {
  return SECTIONS.find((s) => s.tabs.some((t) => t.page === page)) ?? SECTIONS[0];
}

export const tabOf = (page: PageKey) => sectionOf(page).tabs.find((t) => t.page === page);
