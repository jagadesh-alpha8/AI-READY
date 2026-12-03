/** Small text helpers for labelled rows on the screens (3 Dec 2026). */

/** First letter up, a full stop at the end: a row's text reads as a sentence. */
export const asLine = (s: string | null | undefined) => {
  const t = (s || '').trim();
  if (!t) return '';
  const c = t[0].toUpperCase() + t.slice(1);
  return /[.!?]$/.test(c) ? c : `${c}.`;
};

const WORDS = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
/** "four suggested steps" */
export const countWords = (n: number, noun: string) => `${WORDS[n] ?? n} ${noun}${n === 1 ? '' : 's'}`;
