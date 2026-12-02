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

/** Who leads a task: the person named as responsible, else the office the plan suggests (marked when it is only a
 * suggestion, not an office named in the college's own documents). */
export function whoLeads(task: Pick<ReadinessTask, 'owner' | 'suggested_lead' | 'lead_is_suggested'>): { name: string; suggested: boolean } {
  if (task.owner.trim()) return { name: task.owner.trim(), suggested: false };
  return { name: task.suggested_lead || 'Not yet named', suggested: !!task.suggested_lead && task.lead_is_suggested };
}

/** "Months 1–4", "Month 6". */
export const monthsLabel = (from: number, to: number) => (from === to ? `Month ${from}` : `Months ${from}–${to}`);

/** A goal's tasks grouped as the screen lists them: by phase within the pace, then everything beyond it. */
export function tasksByPhase(tasks: ReadinessTask[]): { key: string; title: string; later: boolean; tasks: ReadinessTask[] }[] {
  const groups: { key: string; title: string; later: boolean; tasks: ReadinessTask[] }[] = [];
  for (const task of orderedTasks(tasks)) {
    const key = task.later ? 'later' : task.phase || 'other';
    let group = groups.find((g) => g.key === key);
    if (!group) {
      group = { key, title: task.later ? 'Later: beyond your pace' : task.phase || 'Your own tasks', later: task.later, tasks: [] };
      groups.push(group);
    }
    group.tasks.push(task);
  }
  return groups.sort((a, b) => Number(a.later) - Number(b.later));
}
