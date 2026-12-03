import type { ScreenPractice } from '../types/capability';
import { status } from './glossary.ts';

/** "1 in place, 4 partly in place, 1 not found": a dimension's six practices in words, with the status words the
 * reports use (glossary-4, 3 Dec 2026). */
export function countsInWords(practices: Pick<ScreenPractice, 'status'>[]) {
  const n = (s: string) => practices.filter((p) => p.status === s).length;
  const w = (k: 'shown' | 'partly' | 'missing') => status(k).toLowerCase();
  return [[n('shown'), w('shown')], [n('partly'), w('partly')], [n('missing'), w('missing')]]
    .filter(([c]) => c).map(([c, w]) => `${c} ${w}`).join(', ');
}

