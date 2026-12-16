import { date } from '../utils/format';
import { beforeResultLine, type BeforeResult } from '../utils/journeySteps';

export { beforeResult } from '../utils/journeySteps';

/** The line under the institution's name in the sidebar (Global-9, 4 Dec 2026): which result the college is
 * looking at and its date ("Stage 1 result · 27 Nov 2026"), never the assessment's internal working name. Before
 * there is a result, where the college stands (utils/journeySteps.beforeResultLine). */
export function resultLine(stage: 'provisional' | 'final' | null, when: string | null | undefined, before: BeforeResult = 'under_way'): string {
  if (!stage) return beforeResultLine(before);
  const name = stage === 'final' ? 'Final result' : 'Stage 1 result';
  return when ? `${name} · ${date(when)}` : name;
}
