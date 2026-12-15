/**
 * The names and terms a reader sees, shared with the back end: a copy of
 * backend/apps/scoring/capability/glossary_v1.json, made by scripts/sync_glossary.py (never edit the copy by hand).
 * Pillars, dimensions (the key indicators), rating tiers, practice statuses and the labels the reports and screens
 * share, so the website and the PDFs can't drift apart.
 */
import data from '../generated/glossary.json' with { type: 'json' };

export type StatusKey = 'shown' | 'partly' | 'missing' | 'missing_long' | 'not_started';
type LabelKey = keyof typeof data.labels;

export const GLOSSARY_VERSION = data.version;

/** {code: name} in rubric order. */
export const PILLARS: Record<string, string> = Object.fromEntries(data.pillars.map((p) => [p.code, p.name]));
/** {code: number}: pillars are numbered 1 to 9 everywhere a reader sees them. */
export const PILLAR_NUMBERS: Record<string, number> = Object.fromEntries(data.pillars.map((p) => [p.code, p.number]));
export const PILLAR_DEFINITIONS: Record<string, string> = Object.fromEntries(data.pillars.map((p) => [p.code, p.definition]));
/** The key indicators' names (topics until 30 Nov 2026). */
export const DIMENSIONS: Record<string, string> = Object.fromEntries(data.dimensions.map((d) => [d.code, d.name]));
export const DIMENSION_DEFINITIONS: Record<string, string> = Object.fromEntries(data.dimensions.map((d) => [d.code, d.definition]));
/** The rating tiers, lowest first: the medals Bronze to Diamond (15 Dec 2026), each with its earlier name ("plain",
 * shown in small text), its colour and its mark (a star, or a diamond for Diamond). */
export interface Tier { name: string; plain: string; colour: string; face: string; mark: string; from: number; stars: number; meaning: string }
export const TIERS: Tier[] = data.tiers;
/** {medal name: tier}, for a level name that arrives from the server. */
export const MEDALS: Record<string, Tier> = Object.fromEntries(TIERS.map((t) => [t.name, t]));

export const status = (key: StatusKey): string => data.status[key];

/** What each of the three results means, in a line (glossary-4, 3 Dec 2026): the key at the top of a page. */
export const STATUS_MEANINGS: Record<'shown' | 'partly' | 'missing', string> = data.status_meanings;

/** The three levels of a dimension, each with a short gloss ("Foundations: it is set up"). */
export const LEVELS: { key: 'F' | 'A' | 'O'; name: string; gloss: string }[] = data.levels as never;

/** A shared label with its {placeholders} filled: label('path_to_next', { tier: 'Established' }). */
export function label(key: LabelKey, values: Record<string, string | number> = {}): string {
  return data.labels[key].replace(/\{(\w+)\}/g, (m, k: string) => (k in values ? String(values[k]) : m));
}
