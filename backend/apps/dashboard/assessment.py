"""The AI-READY assessment columns of the dashboard's sprint list, for InGage staff.

For each sprint, the same result staff's sprint-result endpoint describes (apps.scoring.capability.views
.SprintResultView): the published capability run, else the newest completed one. Read in a few batched queries for a
whole page of sprints instead of one request per sprint. Nothing here decides anything: every value is read from the
existing assessment, follow-up and publication records, or from the helpers that own them (publication.readiness,
run_view.ensure, layer2_service.stage_closed). Legacy CRI and baseline records are not read.

Per sprint: {
  'stage': 'provisional' | 'final' | None (no completed run),
  'run_status': the newest run's status when no run has completed (queued, running, failed, ...), else None,
  'follow_up': {'answered', 'questions', 'percent' (None when there are no questions), 'closed'} or None,
  'score': the headline score (A2 `score`, else `exact_score`) or None; 'score_lower'/'score_upper': the recorded
           bounds when there is no single score,
  'report_ready': the draft gate's verdict (publication.readiness) or None without a completed run,
  'publication': 'published' | 'withdrawn' | 'not_published',
}
"""
from collections import defaultdict

from django.db.models import Count, Q

from apps.scoring.capability import publication
from apps.scoring.capability.layer2_service import stage_closed
from apps.scoring.capability.run_view import ensure
from apps.scoring.models import CapabilityExecution, CapabilityPublication, CapabilityRun, CapabilityRunView, DepthQuestion


def _num(value):
    if value is None or value == '':
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _views(run_ids):
    """{run_id: (stage, provisional_run_id, result fields or None)} for the shown runs: the stored display copies in one
    query, rebuilt through run_view.ensure only where a copy is missing or not finished (as SprintResultView reads it)."""
    from django.db.models.fields.json import KT
    rows = {str(r['run_id']): r for r in CapabilityRunView.objects.filter(run_id__in=run_ids).values(
        'run_id', 'stage', 'provisional_run_id', 'verified', 'event_id', 'assessment_hash',
        score=KT('assessment__result__score'), exact=KT('assessment__result__exact_score'),
        lower=KT('assessment__result__lower'), upper=KT('assessment__result__upper'))}
    out = {}
    for run_id in run_ids:
        row = rows.get(run_id)
        if row is None or row['event_id'] is None or not row['assessment_hash']:
            view = ensure(run_id)
            result = (view.assessment or {}).get('result') if view.verified else None
            out[run_id] = (view.stage, view.provisional_run_id, None if result is None else {
                'score': _num(result.get('score')), 'exact': _num(result.get('exact_score')),
                'lower': _num(result.get('lower')), 'upper': _num(result.get('upper'))})
            continue
        out[run_id] = (row['stage'], row['provisional_run_id'], {
            'score': _num(row['score']), 'exact': _num(row['exact']),
            'lower': _num(row['lower']), 'upper': _num(row['upper'])} if row['verified'] else None)
    return out


def _follow_up(refs):
    """{run_ref: {'answered', 'questions'}}: layer2_service.progress's two counts, for many runs in one query."""
    counts = (DepthQuestion.objects.filter(run_ref__in=refs).values('run_ref').order_by().annotate(
        questions=Count('id', filter=Q(linked_to__isnull=True) & ~Q(status=DepthQuestion.Status.LINKED)),
        answered=Count('id', filter=Q(linked_to__isnull=True) & ~Q(status=DepthQuestion.Status.OPEN))))
    return {r['run_ref']: {'questions': r['questions'], 'answered': r['answered']} for r in counts}


def _closed(refs):
    """The refs whose follow-up stage is closed (layer2_service.stage_closed): a final result made from them. One
    query; stage_closed itself only where a run has no display copy, as run_view.final_run_id falls back."""
    found = set(CapabilityRunView.objects.filter(provisional_run_id__in=refs)
                .values_list('provisional_run_id', flat=True))
    if CapabilityRun.objects.filter(view__isnull=True).exists():
        found |= {ref for ref in refs if ref not in found and stage_closed(ref)}
    return found


def summaries(sprint_ids):
    """{sprint_id (str): summary} for these sprints (module docstring)."""
    sprint_ids = [str(s) for s in sprint_ids]
    if not sprint_ids:
        return {}

    current = {}
    for row in (CapabilityPublication.objects.filter(sprint_id__in=sprint_ids).order_by('-id')
                .values('sprint_id', 'run_id')):
        current.setdefault(str(row['sprint_id']), row)

    newest, completed = {}, defaultdict(dict)
    for ex in (CapabilityExecution.objects.filter(sprint_id__in=sprint_ids).order_by('-created_at', '-run_id')
               .only('run_id', 'sprint_id', 'status', 'created_at')):
        sid = str(ex.sprint_id)
        newest.setdefault(sid, ex)
        if ex.status == 'completed':
            completed[sid].setdefault(str(ex.run_id), ex)

    shown = {}
    for sid in sprint_ids:
        runs = completed.get(sid) or {}
        published = current.get(sid)
        published_id = str(published['run_id']) if published and published['run_id'] else None
        # As SprintResultView: the published run, else the newest completed one (dict order is newest first).
        execution = runs.get(published_id) if published_id else next(iter(runs.values()), None)
        if execution is not None:
            shown[sid] = execution

    views = _views([str(ex.run_id) for ex in shown.values()])
    refs = {}
    for sid, ex in shown.items():
        stage, provisional, _ = views[str(ex.run_id)]
        ref = provisional if stage == 'final' else str(ex.run_id)
        if ref:
            refs[sid] = str(ref)
    follow_counts = _follow_up(set(refs.values()))
    closed_refs = _closed(set(refs.values()))

    out = {}
    for sid in sprint_ids:
        published = current.get(sid)
        state = ('not_published' if published is None else 'published' if published['run_id'] else 'withdrawn')
        ex = shown.get(sid)
        if ex is None:
            last = newest.get(sid)
            out[sid] = {'stage': None, 'run_status': last.status if last else None, 'follow_up': None,
                        'score': None, 'score_lower': None, 'score_upper': None,
                        'report_ready': None, 'publication': state}
            continue
        stage, _, result = views[str(ex.run_id)]
        stage = 'final' if stage == 'final' else 'provisional'
        follow = None
        ref = refs.get(sid)
        if ref:
            c = follow_counts.get(ref, {'questions': 0, 'answered': 0})
            follow = {'answered': c['answered'], 'questions': c['questions'],
                      'percent': round(100 * c['answered'] / c['questions']) if c['questions'] else None,
                      'closed': stage == 'final' or ref in closed_refs}
        score = None
        if result:
            score = result['score'] if result['score'] is not None else result['exact']
        out[sid] = {
            'stage': stage, 'run_status': None, 'follow_up': follow,
            'score': score,
            'score_lower': result['lower'] if result and score is None else None,
            'score_upper': result['upper'] if result and score is None else None,
            # The draft gate itself (cached by publication.readiness), never the stored sprint or Report status.
            'report_ready': bool(publication.readiness(ex)['ready']),
            'publication': state,
        }
    return out
