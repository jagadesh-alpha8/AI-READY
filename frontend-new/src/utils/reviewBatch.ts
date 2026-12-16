/**
 * Facts to settle (the review batch, GET /sprints/{id}/review-batch): counts and markers shared by Facts to settle
 * and Run and publish (16 Dec 2026). Presentation only; the batch's rules (25 main questions, never refilled;
 * optional held-back questions) stay on the server.
 */

interface CaseLike { id: string; state: string; initial?: boolean }
interface BatchLike { cases: CaseLike[]; overflow?: CaseLike[]; decisions: Record<string, { action: string }> }

/** The main list: unanswered, and the two decisions that leave a value unknown (kept apart from unanswered). */
export function reviewTally(b: BatchLike | null | undefined) {
  const main = b?.cases || [];
  const action = (c: CaseLike) => b?.decisions[c.id]?.action;
  return {
    unanswered: main.filter((c) => !b?.decisions[c.id] && c.state !== 'decided').length,
    deferred: main.filter((c) => action(c) === 'defer').length,
    cannotEstablish: main.filter((c) => action(c) === 'cannot_establish').length,
  };
}

/** A question added by "Add optional follow-up questions" after the review started (its id names a revision). */
export const isNewQuestion = (c: { id: string }) => c.id.includes(':revision:');
