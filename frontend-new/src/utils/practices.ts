import type { ScreenPractice } from '../types/capability';
import { status } from './glossary.ts';

/** "2 in place · 4 partly in place · 0 not found": requirements counted in words, always all three and in this order,
 * with the status words the reports use (glossary-4, 3 Dec 2026; one pattern everywhere, Results-10, 4 Dec 2026). */
export function countsInWords(practices: Pick<ScreenPractice, 'status'>[]) {
  const n = (s: string) => practices.filter((p) => p.status === s).length;
  return countLine(n('shown'), n('partly'), n('missing'));
}

/** The same line from three counts (a pillar's, or the whole result's). */
export function countLine(inPlace: number, partly: number, missing: number) {
  const w = (k: 'shown' | 'partly' | 'missing') => status(k).toLowerCase();
  return `${inPlace} ${w('shown')} · ${partly} ${w('partly')} · ${missing} ${w('missing')}`;
}

/**
 * A source in one style on every screen (Global-10, 4 Dec 2026): "Self-Study Report, pages 140 and 141", never "p." or
 * "pp.", and one document named once with its pages together ("Self-Study Report, p. 141, Self-Study Report, p. 140"
 * becomes "Self-Study Report, pages 140 and 141"). Text it cannot read as a list of sources is returned as it came.
 */
export function plainSource(text: string | null | undefined): string {
  const raw = String(text || '').trim();
  if (!raw) return '';
  const expanded = raw.replace(/,\s*pp\.\s*/g, ', pages ').replace(/,\s*p\.\s*/g, ', page ');
  // Split into "Document, page(s) …" pieces: a piece starts where a new document name follows a page number.
  const pieces = expanded.split(/;\s*|(?<=\d),\s+(?=[A-Z][^,]*,\s*pages?\s)/);
  const byDoc = new Map<string, string[]>();
  for (const piece of pieces) {
    const m = piece.match(/^(.*?),\s*pages?\s+(.+)$/);
    if (!m) return expanded;
    const pages = m[2].split(/\s*(?:,|and|&)\s*/).map((x) => x.trim()).filter(Boolean);
    const got = byDoc.get(m[1].trim()) || [];
    for (const pg of pages) if (!got.includes(pg)) got.push(pg);
    byDoc.set(m[1].trim(), got);
  }
  const num = (x: string) => (/^\d+$/.test(x) ? Number(x) : Number.MAX_SAFE_INTEGER);
  return [...byDoc.entries()].map(([doc, pages]) => {
    const sorted = [...pages].sort((a, b) => num(a) - num(b));
    if (sorted.length === 1) return `${doc}, page ${sorted[0]}`;
    return `${doc}, pages ${sorted.slice(0, -1).join(', ')} and ${sorted[sorted.length - 1]}`;
  }).join('; ');
}


/** A requirement's level, from the last letter group of its id ("AIQIF-C1.1.F2" is Foundations): F, A or O. */
export function levelOf(id: string): 'F' | 'A' | 'O' | null {
  const letter = (id.split('.').pop() || '').charAt(0);
  return letter === 'F' || letter === 'A' || letter === 'O' ? letter : null;
}

/** "1 of 2 in place · 1 partly": a level's two requirements counted (Plan-7, 4 Dec 2026), not one result word for two. */
export function levelCount(statuses: string[]): string {
  const inPlace = statuses.filter((s) => s === 'shown').length;
  const partly = statuses.filter((s) => s === 'partly').length;
  return `${inPlace} of ${statuses.length} in place${partly ? ` · ${partly} partly` : ''}`;
}
