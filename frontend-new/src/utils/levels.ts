/**
 * Readiness levels: stars and a name for every score. One star per 20 points, so every college has a level, the
 * lowest included (Bronze, Silver, Gold, Platinum, Diamond; the names live in the glossary).
 * The bands are provisional until calibrated across colleges; the back end uses the same table
 * (the glossary, utils/glossary.ts): change the names and meanings there.
 */
import { TIERS } from './glossary.ts';
export interface Level { stars: number; name: string; from: number; meaning: string }

export const LEVELS: Level[] = TIERS.map(({ stars, name, from, meaning }) => ({ stars, name, from, meaning }));

/** The score as it is printed: a whole number, rounded half up (the back end's presentation.whole). */
export const printed = (score: number | null | undefined) => Math.round(Math.max(0, Math.min(100, score ?? 0)));

/**
 * The level of a score as printed: taken from the whole number the reader sees (19.65 prints "20", so Silver), so a
 * number and its level never disagree; the points to the next level are counted from it too (the back end's
 * presentation.level). Taken from the unrounded score, Run and publish showed "20 · Bronze" (22 Dec 2026).
 */
export function levelFor(score: number | null | undefined): Level & { next: Level | null; pointsToNext: number } {
  const s = printed(score);
  const index = LEVELS.reduce((found, level, i) => (s >= level.from ? i : found), 0);
  const next = LEVELS[index + 1] ?? null;
  return { ...LEVELS[index], next, pointsToNext: next ? next.from - s : 0 };
}

/** "★★☆☆☆" for screen readers and plain text; the Stars component draws them. */
export const starText = (stars: number) => '★'.repeat(stars) + '☆'.repeat(5 - stars);

/** Scores as people read them: whole numbers. */
export const whole = (n: number | null | undefined) => (n == null || !Number.isFinite(n) ? '—' : String(Math.round(n)));
