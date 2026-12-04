/** Small text helpers for labelled rows on the screens (3 Dec 2026). */

/** First letter up, a full stop at the end: a row's text reads as a sentence. */
export const asLine = (s: string | null | undefined) => {
  const t = (s || '').trim();
  if (!t) return '';
  const c = t[0].toUpperCase() + t.slice(1);
  return /[.!?]$/.test(c) ? c : `${c}.`;
};

/** First letter up, no full stop: a name or a short phrase in a row ("Suggested lead: the Chief Information Officer",
 * "Suggested size: one department, in the next semester"). A noun phrase with a full stop reads as cut off (4 Dec 2026). */
export const asName = (s: string | null | undefined) => {
  const t = (s || '').trim().replace(/\.$/, '');
  return t ? t[0].toUpperCase() + t.slice(1) : '';
};

const WORDS = ['no', 'one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight', 'nine', 'ten'];
/** "four suggested steps" */
export const countWords = (n: number, noun: string) => `${WORDS[n] ?? n} ${noun}${n === 1 ? '' : 's'}`;
