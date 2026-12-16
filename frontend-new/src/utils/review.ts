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
