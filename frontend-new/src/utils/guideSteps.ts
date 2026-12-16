/**
 * The setup checklist without the steps that are not part of AI-READY (16 Dec 2026: Baseline approval). The server's
 * guide still has every step: this renumbers what is shown, rewrites "(Step N)" in the server's messages to the shown
 * numbers, drops messages that only send people to a hidden step, and moves "Current step" off a hidden step.
 * Presentation only; nothing in the records changes.
 */
export const NOT_AI_READY = new Set(['baseline_approval']);

interface StepLike { id: string; number: number; status: string; block_reason?: string | null }

export function visibleGuide<S extends StepLike>(steps: S[], currentId: string | null | undefined) {
  const shown = steps.filter((s) => !NOT_AI_READY.has(s.id));
  const numberOf = new Map(shown.map((s, i) => [s.number, i + 1]));
  const hiddenNumbers = new Set(steps.filter((s) => NOT_AI_READY.has(s.id)).map((s) => s.number));
  const reason = (text: string | null | undefined): string | null => {
    if (!text) return null;
    // A message about a hidden step (e.g. "requires an approved baseline (Step 8)") no longer applies.
    if ([...text.matchAll(/\(Step (\d+)\)/g)].some((m) => hiddenNumbers.has(Number(m[1]))) || /baseline/i.test(text)) return null;
    return text.replace(/\(Step (\d+)\)/g, (all, n) => (numberOf.has(Number(n)) ? `(Step ${numberOf.get(Number(n))})` : all));
  };
  const open = (s: S) => s.status !== 'completed' && s.status !== 'skipped';
  const current = shown.some((s) => s.id === currentId) ? currentId
    : (() => {
      const at = steps.findIndex((s) => s.id === currentId);
      return (shown.find((s) => steps.indexOf(s) > at && open(s)) || shown.find(open))?.id ?? null;
    })();
  return {
    steps: shown.map((s, i) => ({ ...s, shownNumber: i + 1, block_reason: reason(s.block_reason) })),
    currentId: current ?? null,
  };
}
