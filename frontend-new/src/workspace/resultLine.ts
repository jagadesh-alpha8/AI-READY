import { date } from '../utils/format';

/** The line under the institution's name in the sidebar (Global-9, 4 Dec 2026): which result the college is
 * looking at and its date ("Stage 1 result · 27 Nov 2026"), never the assessment's internal working name. */
export function resultLine(stage: 'provisional' | 'final' | null, when: string | null | undefined): string {
  if (!stage) return 'Assessment under way';
  const name = stage === 'final' ? 'Final result' : 'Stage 1 result';
  return when ? `${name} · ${date(when)}` : name;
}
