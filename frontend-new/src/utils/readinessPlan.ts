import type { PlanStatus, PracticeStatus, ReadinessGoal, ReadinessTask } from '../types/api';
import type { Tone } from './format';

/** The words the Goals and tasks screen uses; kept here so the screen and its tests agree. */

export const PLAN_STATUSES: { value: PlanStatus; label: string }[] = [
  { value: 'planned', label: 'Planned' },
  { value: 'active', label: 'Active' },
  { value: 'blocked', label: 'Blocked' },
  { value: 'complete', label: 'Complete' },
];

/** A practice's standing in the newest published result. */
export const PRACTICE_WORDS: Record<PracticeStatus, string> = {
  shown: 'Evidenced',
  partly: 'Partly evidenced',
  not_shown: 'Not evidenced',
  unknown: 'No published result',
};

export const practiceTone = (status: PracticeStatus): Tone =>
  status === 'shown' ? 'good' : status === 'partly' ? 'warn' : 'neutral';

/** "Stage 1 result" or "final result", as the rest of the site names the two stages. */
export const stageName = (stage: string | null | undefined) => (stage === 'final' ? 'final result' : 'Stage 1 result');

/** "2 of 5 practices evidenced". */
export function practicesLine(goal: Pick<ReadinessGoal, 'practices' | 'practices_shown'>): string {
  const n = goal.practices.length;
  return `${goal.practices_shown} of ${n} practice${n === 1 ? '' : 's'} evidenced`;
}

/** Tasks first that are not complete, in the plan's order; finished tasks last. */
export function orderedTasks(tasks: ReadinessTask[]): ReadinessTask[] {
  return [...tasks].sort((a, b) => Number(a.status === 'complete') - Number(b.status === 'complete'));
}

/** The person responsible, else the role the plan suggests, marked as a suggestion. */
export function whoLeads(goal: Pick<ReadinessGoal, 'owner' | 'suggested_lead'>): { name: string; suggested: boolean } {
  if (goal.owner.trim()) return { name: goal.owner.trim(), suggested: false };
  return { name: goal.suggested_lead || 'Not yet named', suggested: !!goal.suggested_lead };
}
