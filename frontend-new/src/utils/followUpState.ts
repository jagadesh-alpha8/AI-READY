/**
 * Where the follow-up questions of a Stage 1 result stand (16 Dec 2026), from the existing question progress
 * (GET .../questions `progress`) and second-layer jobs (GET .../second-layer/jobs). Presentation only.
 *
 * Not planned · Queued · Running · Failed · Ready · Closed, and "No questions needed" only when a planning job
 * completed successfully and planned zero questions.
 */

export type FollowUpState = 'not_planned' | 'queued' | 'running' | 'failed' | 'ready' | 'closed' | 'none_needed';

interface ProgressLike { questions?: number; final_run_id?: string | null; closed?: boolean }
interface JobLike {
  operation: string; status: string; created_at: string; result?: Record<string, unknown> | null;
  error_code?: string | null;
}

export const FOLLOW_UP_LABEL: Record<FollowUpState, string> = {
  not_planned: 'Not planned',
  queued: 'Queued',
  running: 'Running',
  failed: 'Failed',
  ready: 'Ready',
  closed: 'Closed',
  none_needed: 'No questions needed',
};

/** The newest question-planning job, if any. */
export function latestPlanning(jobs: JobLike[]): JobLike | null {
  return jobs.filter((j) => j.operation === 'questions')
    .reduce<JobLike | null>((a, j) => (!a || j.created_at > a.created_at ? j : a), null);
}

export function followUpState(progress: ProgressLike | null | undefined, jobs: JobLike[]): FollowUpState {
  if (progress?.final_run_id || progress?.closed) return 'closed';
  if ((progress?.questions ?? 0) > 0) return 'ready';
  const job = latestPlanning(jobs);
  if (!job) return 'not_planned';
  if (job.status === 'queued') return 'queued';
  if (job.status === 'running') return 'running';
  // A cancelled planning job did not plan anything: it counts as failed, with its reason shown beside it.
  if (job.status === 'failed' || job.status === 'cancelled') return 'failed';
  if (job.status === 'completed') {
    const planned = typeof job.result?.questions === 'number' ? (job.result.questions as number) : null;
    return planned === 0 ? 'none_needed' : 'ready';
  }
  return 'not_planned';
}

/**
 * How planning starts, in words that hold whichever way the server is set: automatic planning follows automatic
 * publishing only (capability/publication.py keep_going); publishing by hand does not plan questions.
 * `autoPublish` is the server's own report (the run list's `auto_publish`); null when it is not known.
 */
export function planningHint(autoPublish: boolean | null | undefined): string {
  if (autoPublish === true) {
    return 'Automatic publishing is on here, so questions are planned by themselves once the Stage 1 result publishes itself. '
      + 'If you publish a result by hand, start planning with “Plan follow-up questions”.';
  }
  if (autoPublish === false) {
    return 'Automatic publishing is off here, so questions are not planned by themselves: use “Plan follow-up questions”. '
      + 'Publishing a result by hand does not start planning.';
  }
  return 'Questions are planned by themselves only when automatic publishing is on and the Stage 1 result publishes itself. '
    + 'Otherwise use “Plan follow-up questions”; publishing a result by hand does not start planning.';
}
