/**
 * Readiness levels: stars and a plain name for every score (Siddharth, 23 Nov: replaces Silver / Gold / Platinum /
 * Diamond, which read as commercial). One star per 20 points, so every college has a level, the lowest included.
 * The bands are provisional until calibrated across colleges; the back end uses the same table
 * (the glossary, utils/glossary.ts): change the names and meanings there.
 */
import { TIERS } from './glossary.ts';
export interface Level { stars: number; name: string; from: number; meaning: string }

export const LEVELS: Level[] = TIERS.map(({ stars, name, from, meaning }) => ({ stars, name, from, meaning }));

export function levelFor(score: number | null | undefined): Level & { next: Level | null; pointsToNext: number } {
  const s = Math.max(0, Math.min(100, score ?? 0));
  const index = LEVELS.reduce((found, level, i) => (s >= level.from ? i : found), 0);
  const next = LEVELS[index + 1] ?? null;
  return { ...LEVELS[index], next, pointsToNext: next ? Math.ceil(next.from - s) : 0 };
}

/** "★★☆☆☆" for screen readers and plain text; the Stars component draws them. */
export const starText = (stars: number) => '★'.repeat(stars) + '☆'.repeat(5 - stars);

/** Scores as people read them: whole numbers. */
export const whole = (n: number | null | undefined) => (n == null || !Number.isFinite(n) ? '—' : String(Math.round(n)));
