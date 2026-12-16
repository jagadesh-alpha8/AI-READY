"""Whether a run's report text is being written now, or its last attempt failed (Results › Reports, college view,
16 Dec 2026). The reports' text is written by second-layer jobs (second_layer_jobs.py): `explain` and `next_steps`,
kept on the provisional run, with options.final for a final result. Only two booleans leave this module: nothing
about the job (ids, errors, costs) reaches a college."""

REPORT_OPERATIONS = ('explain', 'next_steps')


def preparation(execution):
    """{'running': a writing job is queued or running for this run's reports, 'failed': the newest one failed}."""
    from apps.scoring.models import SecondLayerJob
    from .publication import _stage_of
    from .second_layer_jobs import ACTIVE
    stage, provisional = _stage_of(execution.run_id)
    final = stage == 'final'
    # A handful of jobs per run; filtered here because a JSON key lookup excludes jobs without the key in SQL.
    rows = (SecondLayerJob.objects.filter(run_id=provisional if final else execution.run_id,
                                          operation__in=REPORT_OPERATIONS)
            .order_by('-created_at').values_list('status', 'options'))
    jobs = [status for status, options in rows if bool((options or {}).get('final')) == final]
    return {'running': any(s in ACTIVE for s in jobs), 'failed': bool(jobs) and jobs[0] == 'failed'}
