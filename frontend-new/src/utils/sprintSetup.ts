/**
 * Assessment setup page (pages/SprintSetup.tsx), its own calculations (16 Dec 2026). Nothing here is stored: the
 * page's progress is derived from the journey, never written back to the sprint's stored completion_percentage.
 */

// -- Dates -------------------------------------------------------------------------------------------------------

/** Today as YYYY-MM-DD in the viewer's own time zone (toISOString would give the UTC day: before 05:30 in India,
 * yesterday). */
export function localToday(now: Date = new Date()): string {
  const p = (n: number) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${p(now.getMonth() + 1)}-${p(now.getDate())}`;
}

const ISO_DAY = /^(\d{4})-(\d{2})-(\d{2})$/;

/** A YYYY-MM-DD calendar day as a day count, or null if it is not one. Read as a calendar day: no time zone. */
export function dayNumber(day: string | null | undefined): number | null {
  const m = day ? ISO_DAY.exec(day) : null;
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  const t = Date.UTC(y, mo - 1, d);
  const back = new Date(t);
  if (back.getUTCFullYear() !== y || back.getUTCMonth() !== mo - 1 || back.getUTCDate() !== d) return null;
  return Math.round(t / 86400000);
}

/** The reason a start/target pair cannot be saved, or null. */
export function datesError(start: string, target: string): string | null {
  if (start && dayNumber(start) === null) return 'Enter the start date as a full date.';
  if (target && dayNumber(target) === null) return 'Enter the target date as a full date.';
  const a = dayNumber(start);
  const b = dayNumber(target);
  if (a !== null && b !== null && b < a) return 'The target date cannot be before the start date.';
  return null;
}

export interface PlanDates {
  state: 'missing' | 'start_only' | 'target_only' | 'invalid' | 'ok';
  /** Calendar days, counting both the start and the target day (a same-day plan is 1 day). */
  duration: number | null;
  /** Days left until the target day (0 = due today); null when overdue or unknown. */
  remaining: number | null;
  /** Days past the target day; null when not overdue or unknown. */
  overdue: number | null;
}

export function planDates(start: string | null, target: string | null, today: string): PlanDates {
  const a = dayNumber(start);
  const b = dayNumber(target);
  const t = dayNumber(today);
  const none = { duration: null, remaining: null, overdue: null };
  if (a === null && b === null) return { state: 'missing', ...none };
  if (a !== null && b !== null && b < a) return { state: 'invalid', ...none };
  const left = b !== null && t !== null ? b - t : null;
  const timing = { remaining: left !== null && left >= 0 ? left : null, overdue: left !== null && left < 0 ? -left : null };
  if (a === null) return { state: 'target_only', duration: null, ...timing };
  if (b === null) return { state: 'start_only', ...none };
  return { state: 'ok', duration: b - a + 1, ...timing };
}

const days = (n: number) => `${n} day${n === 1 ? '' : 's'}`;

/** The duration card: its value and note. */
export function durationText(p: PlanDates): { value: string; note: string } {
  const note = p.overdue !== null ? `${days(p.overdue)} past the target date`
    : p.remaining === 0 ? 'Due today' : p.remaining !== null ? `${days(p.remaining)} remaining` : '';
  switch (p.state) {
    case 'missing': return { value: '—', note: 'Set the start and target dates below' };
    case 'start_only': return { value: '—', note: 'Set the target date below' };
    case 'target_only': return { value: '—', note: note || 'Set the start date below' };
    case 'invalid': return { value: '—', note: 'The target date is before the start date' };
    default: return { value: days(p.duration!), note };
  }
}

// -- Progress ----------------------------------------------------------------------------------------------------

/** Completed journey steps as a share: 20% a step (Set up, Documents, Stage 1 result published, follow-up
 * completed, final result published). `current` is utils/journeySteps.journeyOf's index of the current step, which
 * already holds a staff preview at its step (a preview is never counted as published). */
export function journeyPercent(current: number, steps: number): number {
  const done = Math.max(0, Math.min(current, steps));
  return Math.round((done / steps) * 100);
}

// -- Owners and decisions ----------------------------------------------------------------------------------------

export interface AssigneeRow { user_id: string | null; total: number }

/** Distinct people with outstanding work (each user id once, whatever their role) and the unassigned items. */
export function evidenceOwners(rows: AssigneeRow[] | undefined): { people: number; unassigned: number } | null {
  if (!rows) return null;
  const people = new Set(rows.filter((r) => r.user_id && r.total > 0).map((r) => r.user_id));
  const unassigned = rows.filter((r) => !r.user_id).reduce((n, r) => n + r.total, 0);
  return { people: people.size, unassigned };
}

export interface Decisions {
  total: number; pending_facts: number; conflicts: number; missing_documents: number; other_gaps: number;
  overdue: number; linked_records: number;
}

/** "3 facts to check · 1 conflict · 2 missing documents · 1 other gap", leaving out the zeros. */
export function decisionsBreakdown(d: Decisions): string {
  const part = (n: number, one: string, many: string) => (n ? `${n} ${n === 1 ? one : many}` : '');
  return [part(d.pending_facts, 'fact to check', 'facts to check'), part(d.conflicts, 'conflict', 'conflicts'),
    part(d.missing_documents, 'missing document', 'missing documents'), part(d.other_gaps, 'other gap', 'other gaps')]
    .filter(Boolean).join(' · ') || 'Nothing open';
}

// -- Checklist ---------------------------------------------------------------------------------------------------

/** A checklist item: done, not done, still loading, or unknown (its data could not be loaded). */
export type CheckState = 'done' | 'todo' | 'loading' | 'unknown';

export function checkState(loading: boolean, failed: boolean, done: boolean | null): CheckState {
  if (failed) return 'unknown';
  if (loading || done === null) return 'loading';
  return done ? 'done' : 'todo';
}

/** Scope counts only with real text: spaces and line breaks alone are not a scope. */
export const hasScope = (text: string | null | undefined) => !!text && text.trim().length > 0;
