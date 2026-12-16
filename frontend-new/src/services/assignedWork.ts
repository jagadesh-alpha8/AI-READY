import { http } from './http';

/** Assigned to you (16 Dec 2026): facts and gaps (conflicts included) assigned to the signed-in IQAC Coordinator.
 * GET /assigned-to-me lists only those, in the user's own college (backend apps/facts/assigned_work.py). */
export interface AssignedValue { side: string; value: unknown; document_name: string | null; page: string | null; snippet: string | null }
export interface AssignedItem {
  kind: 'fact' | 'gap'; id: string; title: string; type: string; type_label: string;
  status: string; status_label: string; open: boolean; priority: string; area: string;
  due_date: string | null; assigned_at: string | null; sprint_id: string; can_upload_evidence: boolean;
  /** Detail only. */
  note?: string; assigned_by?: string; description?: string; values?: AssignedValue[];
}
export interface AssignedCounts { total: number; open: number; open_conflicts: number; open_facts: number; open_other: number }
export interface AssignedList { counts: AssignedCounts; results: AssignedItem[] }

export const listAssignedWork = (filters: { kind?: string; type?: string; state?: string } = {}) =>
  http.get<AssignedList>('/assigned-to-me', { params: Object.fromEntries(Object.entries(filters).filter(([, v]) => v)) });
export const getAssignedWork = (kind: 'fact' | 'gap', id: string) => http.get<AssignedItem>(`/assigned-to-me/${kind}/${id}`);
export const uploadAssignedGapEvidence = (id: string, file: File) => {
  const body = new FormData();
  body.append('file', file);
  return http.post<{ item: AssignedItem; document_id: string; reused: boolean }>(`/assigned-to-me/gap/${id}/upload-evidence`, body);
};
