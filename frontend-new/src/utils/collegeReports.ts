/**
 * Results › Reports for a college login (16 Dec 2026): four cards, the leadership and detailed reports of the Stage 1
 * result and of the final result, each with its real status. A card opens only when its result is published to the
 * college AND its reports are ready (both, never one alone); the server enforces the same (publication.py).
 */

export interface PublishedLike {
  run_id: string;
  stage: 'provisional' | 'final';
  provisional_run_id: string | null;
  published_at: string;
}

/** The run behind each stage's reports, as published to the college. A published final result also opens its
 * Stage 1 run (publication.visible_run_ids). Withdrawn or never published: no run. */
export function stageRuns(published: PublishedLike | null | undefined): {
  stage1: { runId: string; publishedAt: string | null };
  final: { runId: string; publishedAt: string | null };
} {
  if (!published) return { stage1: { runId: '', publishedAt: null }, final: { runId: '', publishedAt: null } };
  if (published.stage === 'final') {
    return { stage1: { runId: published.provisional_run_id || '', publishedAt: null },
      final: { runId: published.run_id, publishedAt: published.published_at } };
  }
  return { stage1: { runId: published.run_id, publishedAt: published.published_at }, final: { runId: '', publishedAt: null } };
}

export type CardStatus = 'waiting' | 'checking' | 'preparing' | 'available' | 'unavailable' | 'not_ready' | 'error';

export interface ReadinessLike { ready: boolean; preparation?: { running: boolean; failed: boolean } }

/**
 * One card's status. `listFailed`: the publication could not be loaded. `runId` empty: nothing published for this
 * stage. Then the readiness of that run: still loading, failed, ready, being written (a writing job is queued or
 * running), or not ready with no job running (failed, missing or out of date).
 */
export function cardStatus(listFailed: boolean, listLoading: boolean, runId: string,
  readiness: { loading: boolean; error: unknown; data: ReadinessLike | null }): CardStatus {
  if (listFailed) return 'error';
  if (listLoading) return 'checking';
  if (!runId) return 'waiting';
  if (readiness.error) return 'error';
  if (!readiness.data) return 'checking';
  if (readiness.data.ready) return 'available';
  if (!readiness.data.preparation) return 'not_ready';   // an older server: progress unknown
  return readiness.data.preparation.running ? 'preparing' : 'unavailable';
}

export const CARD_STATUS: Record<CardStatus, { label: string; tone: 'neutral' | 'warn' | 'good' | 'bad' }> = {
  waiting: { label: 'Waiting for publication', tone: 'neutral' },
  checking: { label: 'Checking…', tone: 'neutral' },
  preparing: { label: 'Reports being prepared', tone: 'warn' },
  available: { label: 'Available', tone: 'good' },
  unavailable: { label: 'Report temporarily unavailable', tone: 'bad' },
  not_ready: { label: 'Not available yet', tone: 'neutral' },
  error: { label: 'Unable to load report status', tone: 'bad' },
};
