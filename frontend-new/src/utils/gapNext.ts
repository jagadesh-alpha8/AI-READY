/**
 * Conflicts and gaps (flow audit, Section D, 16 Dec 2026): a gap's priority in words and the next step for the
 * reviewer, from what the gaps API already returns (`priority`, `gap_type`, `status`, `evidence_state`,
 * `resolve_blocked_reason`). Presentation only: the server's priority and closure rules are unchanged.
 */
import type { PageKey } from './access.ts';

export interface GapLike {
  gap_type: string;
  priority: string;
  status: string;
  resolve_blocked_reason?: string;
  evidence_state?: { state: string; label: string; reason: string; next_action: string } | null;
}

/** Gap statuses that are still open work (backend GapItem.ACTIVE_STATUSES). */
export const ACTIVE_GAP_STATUSES = new Set(['open', 'in_progress', 'needs_replacement']);

/** The API's priority, as its own word: Blocking, High, Medium or Optional. */
export const PRIORITY_LABEL: Record<string, string> = {
  blocking: 'Blocking', high: 'High', medium: 'Medium', optional: 'Optional',
};
export const priorityLabel = (p: string) => PRIORITY_LABEL[p] || p;

export const isOpenConflict = (g: GapLike) => g.gap_type === 'conflict' && ACTIVE_GAP_STATUSES.has(g.status);

/** Where the evidence for an uploadable gap stands, in the reviewer's words (from `evidence_state.state`). */
export const EVIDENCE_LABEL: Record<string, string> = {
  still_open: 'No evidence yet',
  evidence_requested: 'Evidence requested',
  uploaded: 'Evidence linked',
  processing: 'Processing',
  processing_failed: 'Processing failed',
  awaiting_review: 'Awaiting review',
  resolved: 'Resolved',
  closed: 'Closed',
};

export type StepTone = 'good' | 'warn' | 'bad' | 'neutral';
export interface NextStep {
  /** Short state, for a pill. */
  label: string;
  tone: StepTone;
  /** What to do now. */
  text: string;
  /** The server's reason, shown on hover (processing failures). */
  detail?: string;
  /** A page that does it, when there is one. */
  link?: { page: PageKey; label: string };
}

/** The next step for a gap, or null when the gap needs no guidance beyond its actions. */
export function nextStep(g: GapLike): NextStep | null {
  if (!ACTIVE_GAP_STATUSES.has(g.status)) return null;
  if (g.gap_type === 'conflict') {
    return {
      label: 'Open conflict', tone: g.priority === 'blocking' || g.priority === 'high' ? 'bad' : 'warn',
      text: 'Pick the right value.',
    };
  }
  const e = g.evidence_state;
  if (!e) return null;
  const label = EVIDENCE_LABEL[e.state] || e.label;
  switch (e.state) {
    case 'still_open':
      return { label, tone: 'neutral', text: 'Upload or assign.' };
    case 'evidence_requested':
      return { label, tone: 'neutral', text: 'Waiting for the assignee.' };
    case 'uploaded':
      return { label, tone: 'neutral', text: 'Waiting to be processed.' };
    case 'processing':
      return { label, tone: 'neutral', text: 'Being read. Check back soon.' };
    case 'processing_failed':
      return {
        label, tone: 'bad', text: 'Re-process it, or upload a readable copy.', detail: e.reason || undefined,
        link: { page: 'processing', label: 'Open Processing' },
      };
    case 'awaiting_review':
      if (g.gap_type === 'missing_document') {
        return {
          label, tone: 'warn',
          text: 'Confirm its category in Documents.',
          link: { page: 'uploads', label: 'Open Documents' },
        };
      }
      return {
        label, tone: 'warn',
        text: 'Check the value and its source, then confirm or correct.',
        link: { page: 'review', label: 'Open Facts to check' },
      };
    default:
      return e.next_action ? { label, tone: 'neutral', text: e.next_action } : null;
  }
}
