import type { ScreenPractice } from '../types/capability';

/** "1 evidenced, 4 partly evidenced, 1 not evidenced": a dimension's six practices in words, with the status words
 * the reports use (glossary-2, 1 Dec 2026). */
export function countsInWords(practices: Pick<ScreenPractice, 'status'>[]) {
  const n = (s: string) => practices.filter((p) => p.status === s).length;
  return [[n('shown'), 'evidenced'], [n('partly'), 'partly evidenced'], [n('missing'), 'not evidenced']]
    .filter(([c]) => c).map(([c, w]) => `${c} ${w}`).join(', ');
}

