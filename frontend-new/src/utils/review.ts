/**
 * Facts to check (flow audit, Section C, 16 Dec 2026): small rules shared by the review screens, from fields the API
 * already returns. Presentation only.
 */

/** High risk, as the verification rules rated it (`verification.risk_level`), only when the API returned it. */
export const isHighRisk = (f: { verification?: { risk_level?: string } | null }) => f.verification?.risk_level === 'high';

/** Who made a recorded review decision, from its `decision_source` (never guessed from a name). */
export function decidedBy(h: { decision_source?: string; user_name: string }): string {
  if (h.decision_source === 'rule') return 'the verification rules';
  if (h.decision_source === 'precedent') return 'the system, following an earlier reviewer decision';
  // 'person' or '' (a person; rows from before the source was recorded).
  return h.user_name || 'a reviewer (name not recorded)';
}

/** Who made a fact's current decision, from its `decided_by` (finding 11): the rules, never the system account's name. */
export function factDecidedBy(f: { decided_by?: { source: string; name: string } | null }): string {
  if (!f.decided_by) return '';
  return decidedBy({ decision_source: f.decided_by.source, user_name: f.decided_by.name });
}

/** Whether a decision was made automatically rather than by a person. */
export const isAutomatic = (h: { decision_source?: string }) => h.decision_source === 'rule' || h.decision_source === 'precedent';

/** The review statuses a reviewer can list (GET /sprints/{id}/facts?status=...); To check is the default queue. */
export const REVIEW_FILTERS = [
  { key: 'extracted', label: 'To check' },
  { key: 'confirmed', label: 'Confirmed' },
  { key: 'corrected', label: 'Corrected' },
  { key: 'rejected', label: 'Rejected' },
] as const;
export type ReviewFilter = (typeof REVIEW_FILTERS)[number]['key'];

/** Below this the server leaves a fact to an individual review (GAP_LOW_CONFIDENCE_THRESHOLD, default 0.7). */
export const BULK_MIN_CONFIDENCE = 0.7;

/**
 * Why a fact cannot be confirmed in bulk, from the fields the list already has, or null when it can (workflow audit,
 * 17 Dec 2026, finding 9). The server checks again and may still skip a fact (an open evidence request, a conflict,
 * another role's decision); this only keeps known ineligible rows out of the selection.
 */
export function bulkBlock(f: { verification?: { risk_level?: string } | null; source_snippet?: string | null; confidence_score?: number | null }): string | null {
  if (isHighRisk(f)) return 'High risk: review it on its own';
  if (!(f.source_snippet || '').trim()) return 'No source quote: review it on its own';
  if (typeof f.confidence_score === 'number' && f.confidence_score < BULK_MIN_CONFIDENCE) return 'Low confidence: review it on its own';
  return null;
}
