/**
 * A short form of a long description for a table cell (16 Dec 2026): its first sentence when that is short enough,
 * otherwise the first `max` characters cut at a word, with "…". `cut` says whether anything was left out.
 */
export function shortText(text: string, max = 140): { text: string; cut: boolean } {
  const t = (text || '').trim();
  if (t.length <= max) return { text: t, cut: false };
  const end = t.search(/[.;:](\s|$)/);
  if (end > 0 && end < max) return { text: t.slice(0, end + 1), cut: true };
  const at = t.lastIndexOf(' ', max);
  return { text: `${t.slice(0, at > max / 2 ? at : max).replace(/[\s,;:]+$/, '')}…`, cut: true };
}
