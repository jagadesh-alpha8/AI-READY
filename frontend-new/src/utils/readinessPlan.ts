import type { DimensionStanding, PlanStatus, PlanStep, PracticeStatus, ReadinessGoal, ReadinessTask } from '../types/api';
import type { Tone } from './format';
import { status } from './glossary.ts';

/** The words the Goals and tasks screen uses; kept here so the screen and its tests agree. */

export const PLAN_STATUSES: { value: PlanStatus; label: string }[] = [
  { value: 'planned', label: 'Planned' },
  { value: 'active', label: 'Active' },
  { value: 'blocked', label: 'Deferred' },   // stored as "blocked"; "Deferred" since 4 Dec 2026
  { value: 'complete', label: 'Complete' },
];

/** "AI Leadership and Investment", not "Pillar 1: AI Leadership and Investment" beside its numeral (spec 4). */
export const pillarTitle = (title: string) => title.replace(/^(Pillar|Area) \d+\s*[:·-]\s*/, '');

/** A goal's name where no numeral stands beside it (a dialog's title): "Area 1: AI Leadership and Investment". The
 * stored title still begins "Pillar 1:", from before the areas were renamed (4 Dec 2026); the dialogs printed it. */
export const goalTitle = (goal: Pick<ReadinessGoal, 'number' | 'title'>) =>
  (goal.number ? `Area ${goal.number}: ${pillarTitle(goal.title)}` : pillarTitle(goal.title));

/** A practice's standing in the newest published result. */
export const PRACTICE_WORDS: Record<PracticeStatus, string> = {
  shown: status('shown'),
  partly: status('partly'),
  not_shown: status('missing'),
  unknown: 'No published result',
};

export const practiceTone = (status: PracticeStatus): Tone =>
  status === 'shown' ? 'good' : status === 'partly' ? 'warn' : 'neutral';

/** A plan phase in plain words (4 Dec 2026): "Foundations" and "Putting them into practice" read as our jargon to
 * someone who has not seen the framework. The stored names stay as they are; only the words shown change. */
const PHASE_WORDS: Record<string, string> = {
  Foundations: 'Setting things up',
  'Putting them into practice': 'Putting them to regular use',
  'Measuring results': 'Checking the results',
};
export const phaseWords = (name: string) => PHASE_WORDS[name] ?? name;

/** "Stage 1 result" or "final result", as the rest of the site names the two stages. */
export const stageName = (stage: string | null | undefined) => (stage === 'final' ? 'final result' : 'Stage 1 result');

/** "2 of 5 practices in place". */
export function practicesLine(goal: Pick<ReadinessGoal, 'practices' | 'practices_shown'>): string {
  const n = goal.practices.length;
  return `${goal.practices_shown} of ${n} requirement${n === 1 ? '' : 's'} in place`;
}

/** A pillar's line on Goals and tasks (3 Dec 2026): its tasks done out of the plan's tasks for it, and how many of
 * the pillar's practices were in place at the last assessment, out of all of them (24), never out of those still
 * open. */
export function tasksLine(goal: Pick<ReadinessGoal, 'tasks' | 'dimensions'>, inPace: number): string {
  const done = goal.tasks.filter((t) => !t.later && t.status === 'complete').length;
  const dims = goal.dimensions || [];
  const total = dims.reduce((n, d) => n + d.practices, 0);
  const inPlace = dims.reduce((n, d) => n + d.evidenced, 0);
  // No "0 of 0 tasks done" for a pillar with nothing in the chosen time scale; "1 … was in place" (Plan-16).
  const tasks = inPace ? `${done} of ${inPace} task${inPace === 1 ? '' : 's'} done` : 'Nothing in your time scale';
  return total ? `${tasks} · at the last assessment, ${inPlace} of this area's ${total} requirements ${inPlace === 1 ? 'was' : 'were'} in place` : tasks;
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
      group = { key, title: task.later ? 'Later: beyond your time scale' : task.phase || 'Your own tasks', later: task.later, tasks: [] };
      groups.push(group);
    }
    group.tasks.push(task);
  }
  return groups.sort((a, b) => Number(a.later) - Number(b.later));
}

/** A step as {step, submit}: plans written before 2 Dec 2026 hold plain strings. */
export function stepParts(step: PlanStep): { step: string; submit: string } {
  return typeof step === 'string' ? { step, submit: '' } : { step: step.step, submit: step.submit || '' };
}

/** "Foundations reached; next: putting them into practice", "Not yet at foundations", "All three stages evidenced". */
export function standingLine(d: Pick<DimensionStanding, 'reached' | 'reached_name' | 'next' | 'next_name'>): string {
  if (!d.reached) return `Not yet at ${d.next_name.toLowerCase()}`;
  if (!d.next) return 'All three levels in place';
  return `${d.reached_name} reached; next: ${d.next_name.toLowerCase()}`;
}

/** A stage's standing in the practice words: evidenced, partly evidenced, not evidenced. */
export const stageStatus = (s: 'evidenced' | 'partly' | 'not_evidenced'): PracticeStatus =>
  s === 'evidenced' ? 'shown' : s === 'partly' ? 'partly' : 'not_shown';

/** "After: Adopt a policy" or "After: Adopt a policy, and 2 more". */
export function afterLine(after: string[] | undefined): string {
  if (!after?.length) return '';
  const first = after[0].replace(/\.$/, '');
  // Every task it comes after, not "…, and 2 more" with no way to see them (Plan-13, 4 Dec 2026).
  const all = after.map((x) => x.replace(/\.$/, ''));
  return all.length === 1 ? `After: ${first}` : `After: ${all.slice(0, -1).join('; ')}; and ${all[all.length - 1]}`;
}
