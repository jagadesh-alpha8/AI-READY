"""The transformation plan as a PDF, in the reports' own layout (report_v6_css.html): one time scale's plan, from the same
view the "Choose a pace" screen shows (transformation_plan.view), rendered with WeasyPrint like the reports.

Who may download it (transformation_views.TransformationPlanPdfView): InGage staff at any time; a college once its time
scale is chosen and fixed (assessments/readiness_plan.chosen), any of the three time scales."""
from django.template.loader import render_to_string
from django.utils import timezone

#: A practice's status in the plan view, as the reports name it ({% status %}: shown, partly, missing).
STATUS_KEYS = {'shown': 'shown', 'evidenced': 'shown', 'partly': 'partly'}


def _stop(text):
    t = (text or '').strip()
    return t if not t or t[-1] in '.!?' else f'{t}.'


def context(run, pace, payload, durations, chosen=None, draft=False):
    """The template's context for one time scale. payload: transformation_plan.view's answer for `pace`; durations:
    transformation_plan.durations; chosen: the college's chosen time scale ({'pace', 'at', 'by'}) or None."""
    from .report_views import assessment_stage
    from .transformation_plan import PACES, PHASE_NAMES, TIME_SCALES
    event = run.events.filter(state='completed', payload__result__isnull=False).last()
    stage = assessment_stage(run, event) if event is not None else {'stage': 'provisional'}
    pillars = []
    for p in payload['pillars']:
        phases = []
        for t in p['tasks']:
            if not phases or phases[-1]['name'] != t['phase']:
                aims = [a['text'] for a in p['aims'] if a['phase'] == t['phase']]
                phases.append({'name': t['phase'], 'stage': t['stage'], 'months': t['months'], 'aim': aims[0] if aims else '',
                               'tasks': []})
            phases[-1]['tasks'].append({
                **t, 'number': p['tasks'].index(t) + 1, 'action': _stop(t.get('action')),
                'lead': (t.get('owner') or {}).get('name') or '',
                'steps': [s if isinstance(s, dict) else {'step': s, 'submit': ''} for s in t.get('steps') or []],
                'practices': [{**x, 'key': STATUS_KEYS.get(x.get('status'), 'missing')} for x in t.get('practices') or []]})
        pillars.append({**p, 'phases': phases, 'practice_count': sum(len(t['practices']) for t in p['tasks'])})
    phases_of = {name: [{'name': PHASE_NAMES[s], 'from': a, 'to': b} for s, a, b in phases]
                 for name, _, _, phases in PACES}
    scales = []
    for d in sorted(durations, key=lambda d: d['months']):
        scales.append({**d, 'name': TIME_SCALES[d['pace']]['name'], 'on': d['pace'] == pace,
                       'phases': phases_of.get(d['pace'], []),
                       'chosen': bool(chosen and chosen.get('pace') == d['pace'])})
    if chosen:
        chosen = {**chosen, 'name': TIME_SCALES.get(chosen.get('pace'), {}).get('name', '')}
    later = {'Immediate': 'the medium-term and long-term plans', 'Progressive': 'the long-term plan'}.get(pace, 'a longer time scale')
    institution = getattr(run.sprint, 'institution', None)
    return {'institution': getattr(institution, 'name', '') or str(institution or ''),'run': run, 'stage1': stage.get('stage') != 'final',
            'plan': payload, 'name': TIME_SCALES[pace]['name'], 'word': TIME_SCALES[pace]['word'],
            'pillars': pillars, 'scales': scales, 'chosen': chosen, 'later': later, 'draft': draft,
            'areas': sum(1 for p in pillars if p['tasks']), 'result_date': run.created_at, 'exported': timezone.now()}


def render(ctx, file_format='pdf'):
    """(content, format served): the PDF, or the page itself where WeasyPrint cannot run (a machine without its
    system libraries), as the plan check does."""
    from .report_views import html_to_pdf
    page = render_to_string('scoring/report_plan.html', ctx)
    if file_format == 'html':
        return page, 'html'
    pdf = html_to_pdf(page)
    return (pdf, 'pdf') if pdf is not None else (page, 'html')
