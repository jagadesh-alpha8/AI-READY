/**
 * Facts to settle (the review batch, GET /sprints/{id}/review-batch): counts and markers shared by Facts to settle
 * and Run and publish (16 Dec 2026). Presentation only; the batch's rules (25 main questions, never refilled;
 * optional held-back questions) stay on the server.
 */

interface CaseLike { id: string; state: string; initial?: boolean }
interface BatchLike { cases: CaseLike[]; overflow?: CaseLike[]; decisions: Record<string, { action: string }> }

/**
 * A question with no decision whose facts changed after the review started (review_queue.view): the server refuses
 * every decision on it, Defer and Cannot establish included, so it is not open. `resolved_elsewhere`: its facts were
 * confirmed, corrected or rejected in Facts to check; `stale`: they changed in some other way (re-checked, re-read).
 */
export type Closed = 'resolved_elsewhere' | 'stale';
export function closedWithout(b: BatchLike | null | undefined, c: CaseLike): Closed | null {
  if (b?.decisions[c.id]) return null;
  return c.state === 'resolved_elsewhere' || c.state === 'stale' ? c.state : null;
}

/** Waiting for an answer: no decision, and its facts unchanged since the review started. */
export const isAnswerable = (b: BatchLike | null | undefined, c: CaseLike) =>
  !b?.decisions[c.id] && c.state !== 'decided' && !closedWithout(b, c);

/** The main list: unanswered, the two decisions that leave a value unknown, and the questions closed without a
 * decision (each kept apart from unanswered). */
export function reviewTally(b: BatchLike | null | undefined) {
  const main = b?.cases || [];
  const action = (c: CaseLike) => b?.decisions[c.id]?.action;
  return {
    unanswered: main.filter((c) => isAnswerable(b, c)).length,
    deferred: main.filter((c) => action(c) === 'defer').length,
    cannotEstablish: main.filter((c) => action(c) === 'cannot_establish').length,
    settledElsewhere: main.filter((c) => closedWithout(b, c) === 'resolved_elsewhere').length,
    changed: main.filter((c) => closedWithout(b, c) === 'stale').length,
  };
}

/** A question added by "Add optional follow-up questions" after the review started (its id names a revision). */
export const isNewQuestion = (c: { id: string }) => c.id.includes(':revision:');
