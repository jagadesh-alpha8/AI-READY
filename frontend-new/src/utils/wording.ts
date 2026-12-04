/**
 * Sentences that must read the same on every page that says them (first-time reader walkthrough, 4 Dec 2026). The
 * reports carry the same sentences (chat C takes them from here).
 */

/** What the follow-up questions are about (Global-4): the site and the leadership report had opposite accounts. */
export const FOLLOW_UP_ABOUT =
  'The questions ask how far something your documents showed really goes (how widely, how often, who leads it), and about some things the documents did not show.';

/**
 * How the score works: the scoring box, word for word from claude/ai-ready-how-the-score-works-4-dec.md, section 1
 * (chat A, 4 Dec 2026). The reports print the same box (chat C). Resolves Global-1, Global-2 and Detailed-2.
 */
export const SCORE_BOX_TITLE = 'How the score works';
export const SCORE_BOX: string[] = [
  'Each pillar has four indicators, and each indicator has six requirements: two for Foundations (it is set up), two for In practice (it is being used) and two for Results (its results are reviewed).',
  'A requirement in place earns full credit. A requirement partly in place earns part of the credit, depending on how much of it the documents show. A requirement not found earns nothing.',
  "An indicator's score is the credit its six requirements earn, out of 100. Each requirement is worth about 17 points of its indicator.",
  "A pillar's score combines its four indicators, and the overall score combines all 36. Most indicators count in full. Eight come in four pairs that cover overlapping ground, and each of those counts half, so nothing is counted twice. Pillars 3, 5, 6 and 8 hold such indicators, so they count for a little less in the overall score than the other five.",
  'At Stage 1, a quarter of the credit for each requirement in place is held until a follow-up answer, with a document, shows how widely and how regularly it is done. A requirement that is nearly in place has a smaller part held.',
  'Scores are rounded to whole numbers, and the rating tier follows the rounded score.',
];

/** The two-sentence form, where space is short (the Overview's footnote, the Results page), with a link to Help. */
export const SCORE_SHORT =
  "A pillar's score is the credit its requirements earn, out of 100: full credit for each requirement in place, part credit for each partly in place. At Stage 1 a quarter of the credit for each requirement in place is held until the follow-up answers confirm it.";

/** Each pillar's share of the overall score, and the four pairs of half-weight indicators (the note, section 1). */
export const PILLAR_SHARES: [string, string][] = [
  ['1, 2, 4, 7, 9', '12.5% each'], ['8', '10.9%'], ['3, 6', '9.4% each'], ['5', '7.8%'],
];
export const HALF_PAIRS =
  'The four pairs of half-weight indicators: 3.2 and 5.1 (AI learning provided to students); 3.4 and 5.3 (student AI projects); 6.1 and 6.4 (computing for learning); 5.4 and 8.3 (career pathways).';

/** Beside the rating when a Stage 1 score is within 2 points of a tier line (Q1; the server sets near_boundary). */
export const boundaryText = (b: { lower: string; upper: string }) =>
  `On the line between ${b.lower} and ${b.upper}. The final result, after the follow-up questions, settles it.`;
