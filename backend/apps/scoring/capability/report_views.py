"""Authenticated, pinned, inference-free capability exports; no baseline approval gate."""
import json
import logging

from django.core.serializers.json import DjangoJSONEncoder
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.template.loader import render_to_string
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException

from apps.scoring.models import RecommendationExecution
from .views import RunView
from .report_projection import held_note
from .recommendations import build_inputs
from .storage import digest
from .report_projection import build_report_view

logger = logging.getLogger(__name__)


class ReportUnavailable(APIException):
    status_code = 409
    default_detail = 'Select a completed assessment to export a capability report.'


class ReportDraft(APIException):
    status_code = 409
    default_detail = 'This report is still being written. It can be downloaded once its text has been written and checked.'
    default_code = 'report_draft'


class ReportStaffOnly(APIException):
    status_code = 403
    default_detail = 'This export is for InGage staff. Your reports are the leadership report and the detailed report.'
    default_code = 'report_staff_only'


class ReportIntegrityError(APIException):
    status_code = 409
    default_detail = 'The saved assessment and advice do not match. Select a matching saved version.'


def validate_report_identity(run, event, snapshot=None, completed=None):
    if digest(run.inputs) != run.inputs_hash or event.payload.get('inputs_hash') != run.inputs_hash:
        raise ReportIntegrityError()
    if snapshot is not None:
        plan = snapshot.inputs
        if (snapshot.run_id != run.pk or snapshot.assessment_event_id != event.pk or digest(plan) != snapshot.inputs_hash
                or plan.get('run_inputs_hash') != run.inputs_hash
                or plan.get('assessment_event_id') != event.pk
                or plan.get('assessment_hash') != digest(event.payload)):
            raise ReportIntegrityError()
        if completed is not None and completed.payload.get('inputs_hash') != snapshot.inputs_hash:
            raise ReportIntegrityError()


STAGE_ONE = 'Stage 1 result: Document Review'
FINAL = 'Final AI-READY Score'


def assessment_stage(run, event):
    """Whether this report shows the Stage 1 result (the provisional run: what the documents show before follow-up
    questions and additional evidence) or the final AI-READY Score published after them (layer2_service.publish_final).
    A college sees its tier only on the final score (Siddharth, 23 Nov): before the follow-ups part of the credit is
    held on purpose, so a tier on it would understate the college."""
    second = (run.inputs or {}).get('second_layer')
    result = event.payload.get('result', {})
    score = result.get('score')
    if second:
        lowered = [row['condition_id'] for row in second.get('lowerings') or []]
        unchanged = not second.get('targets') and second.get('provisional_score') == score
        if unchanged:
            note = (f"{FINAL}: the follow-up stage is closed and no answer changed the Stage 1 result "
                    f"({second.get('provisional_score')}). Credit still held for depth stays held.")
        else:
            note = (f"{FINAL}: includes the follow-up answers and evidence the institution sent after the Stage 1 "
                    f"result ({second.get('provisional_score')} at Stage 1, {score} final).")
        if lowered:
            note += (f" {len(lowered)} requirement{'s' if len(lowered) != 1 else ''} went down because documents the "
                     'institution sent show otherwise.')
        return {'stage': 'final', 'label': FINAL, 'tier_shown': True, 'closed': True,
                'provisional_run_id': second['provisional_run_id'],
                'provisional_score': second.get('provisional_score'), 'score': score, 'lowered': lowered,
                'unchanged': unchanged, 'note': note}
    from .layer2_service import final_run_id
    final = final_run_id(str(run.pk))
    held = result.get('depth_reserve') or {}
    up_to = held.get('evidence_score') if held.get('held_points') else None
    if final:
        note = f'{STAGE_ONE}. The final AI-READY Score has been created (run {final}).'   # created; published by staff (finding 5)
    else:
        note = (f'{STAGE_ONE}: what the documents show before the follow-up questions.'
                + (f' Follow-up answers backed by documents can raise it to {up_to:g}.' if up_to else '')
                + ' The final AI-READY Score and tier are published once the follow-up questions are complete.')
    return {'stage': 'provisional', 'label': STAGE_ONE, 'tier_shown': False, 'closed': bool(final),
            'final_run_id': final, 'score': score,
            'up_to': up_to, 'note': note}


def html_to_pdf(html):
    """The PDF of a report page, made from the same HTML (WeasyPrint), or None where WeasyPrint or its system
    libraries are not installed (a Windows machine without GTK): the caller then uses the older PDF renderer."""
    try:
        from weasyprint import HTML
    except Exception:   # ImportError, or OSError when pango is missing
        return None
    try:
        return HTML(string=html).write_pdf()
    except Exception:
        return None


class CapabilityReportView(RunView):
    def get(self, request, sprint_id, run_id):
        execution = self.authorized(request, sprint_id, run_id)
        run = execution.run
        event = run.events.filter(state='completed', payload__result__isnull=False).last()
        if event is None:
            raise ReportUnavailable()
        file_format = request.query_params.get('file', 'html')
        if file_format not in {'html', 'json', 'pdf'}:
            raise serializers.ValidationError({'file': 'Choose html, json or pdf.'})
        audience = request.query_params.get('audience', 'leadership')
        # summary and detailed: the reports designed for people (23 Nov, presentation.py); leadership and evidence:
        # the earlier reports, kept as InGage's technical appendix.
        if audience not in {'summary', 'detailed', 'leadership', 'evidence'}:
            raise serializers.ValidationError({'audience': 'Choose summary, detailed, leadership or evidence.'})
        # The draft gate (publication.py). A college login gets only the two reports written for people, as a page or
        # a PDF, and only once their text is written and checked; the technical appendix and the JSON (every model
        # packet and the reviewed evidence) are InGage's. Staff get every export; a summary or detailed report that
        # is not ready yet is marked Draft on every page.
        from .publication import is_staff, readiness
        staff = is_staff(request.user)
        if not staff and (audience not in {'summary', 'detailed'} or file_format == 'json'):
            raise ReportStaffOnly()
        draft = False
        if audience in {'summary', 'detailed'}:
            draft = not readiness(execution)['ready']
            if draft and not staff:
                raise ReportDraft()
        advice_id = request.query_params.get('recommendation_id')
        content, audience, kept = produce(run, event, audience, file_format, staff, draft, advice_id)
        return report_response(content, file_format, run, audience, cache=kept, draft=draft)



#: The formats kept on the server once made (3 Dec 2026): the page a college opens with "Open", not only the PDF.
#: Rebuilt on every request, run 4's page took over 90 s on live, so "Open" seemed to do nothing. JSON is staff-only
#: and holds every model packet: never kept.
KEPT_FORMATS = ('pdf', 'html')


class _Timer:
    """How long each part of making a report took, logged when the whole is slow, so a slow report names its slow part
    in the logs."""
    SLOW_MS = 5000

    def __init__(self, run_id, audience, file_format):
        import time
        self.now, self.run_id, self.what = time.monotonic, run_id, f'{audience} {file_format}'
        self.start = self.last = self.now()
        self.parts = []

    def mark(self, part):
        t = self.now()
        self.parts.append(f'{part} {int((t - self.last) * 1000)} ms')
        self.last = t

    def done(self):
        total = int((self.now() - self.start) * 1000)
        if total >= self.SLOW_MS:
            logger.warning('report slow: run %s %s took %d ms (%s)', self.run_id, self.what, total, ', '.join(self.parts))


def produce(run, event, audience, file_format, staff, draft, advice_id=None):
    """(content, audience served, 'hit' | 'miss' | None): one report, from the server's kept copy where there is one.
    Shared by the report view and prepare_reports, so a prepared report is exactly the one a click would make."""
    recommendation = None
    snapshot = completed = None
    if advice_id:
        advice_id = serializers.UUIDField().run_validation(advice_id)
        ledger = get_object_or_404(RecommendationExecution.objects.select_related('snapshot'),
                                  run=run, snapshot_id=advice_id)
        snapshot = ledger.snapshot
        completed = snapshot.events.filter(payload__kind='completed').last()
        recommendation = {'id': str(snapshot.pk), 'status': ledger.status, 'inputs_hash': snapshot.inputs_hash,
            'plan': snapshot.inputs, 'tailoring': completed.payload if completed else None,
            'workflow_at_export': list(snapshot.action_states.order_by('condition_id').values(
                'condition_id', 'owner', 'feasibility', 'status'))}
    validate_report_identity(run, event, snapshot, completed)
    from .explanations import attach, latest
    explanations = latest(run)   # beside the run, never in it: the integrity hashes above read event.payload
    stage = assessment_stage(run, event)
    from . import next_steps
    steps_id, steps = next_steps.stored(run.pk, event.pk)
    not_started = sorted(next_steps.not_started(run))
    key = (pdf_cache_key(run, event, audience, stage, recommendation, [str(steps_id), not_started, draft], file_format)
           if file_format in KEPT_FORMATS else None)
    cached = cache_get(key)
    if cached is not None:
        return cached['content'], cached['audience'], 'hit'
    timer = _Timer(run.pk, audience, file_format)
    payload = {'format_version': 'AIQIF-REPORT-0.2', 'exported_at': timezone.now(),
        'run_id': str(run.pk), 'assessment_event_id': event.pk, 'inputs_hash': run.inputs_hash,
        'profile': run.inputs['profile'], 'population': run.inputs['population'], 'rubric': run.inputs['rubric'],
        'reference_period': run.inputs['reference_period'], 'scope': run.inputs.get('scope'),
        'reviewed_evidence': run.inputs.get('reviewed_evidence'),
        'refines_run_id': run.inputs.get('refines_run_id'), 'source_manifest': run.inputs['manifest'],
        'assessment_protocol': run.inputs.get('assessment_protocol'),
        'retrieval_policy': run.inputs.get('retrieval_policy'),
        'assessment': attach(event.payload, explanations, closed=stage['closed']),
        'explanations_version': (explanations or {}).get('version'),
        'assessment_stage': stage, 'recommendation': recommendation,
        'next_steps': steps, 'not_started': not_started,
        'deterministic_plan': snapshot.inputs if recommendation else build_inputs(run, event, {}),
        'notice': 'Experimental internal methodology, not an external accreditation standard. Unknown evidence is not failure. '
                  'Tier pathways are conditional sufficient scenarios, not optimal or guaranteed. Workflow completion does not change scores; reassessment is required.'}
    from .diagnostics import explain
    payload['diagnostics'] = explain(run.inputs, event.payload)
    timer.mark('diagnostics')
    # From the copy with the explanations attached (payload['assessment']), so the evidence report can print each
    # requirement's and key indicator's explanation; the stored event is unchanged.
    attached = payload['assessment']
    records = {r['condition_id']: r for r in attached['records']}
    indicators = [{**i, 'requirements': [{**c, 'decision': records[c['id']]} for c in i['conditions']]}
                  for i in attached['result']['indicators']]
    result_view = event.payload['result']
    if result_view.get('score') is not None:
        # A single-score (part-credit) run: each key indicator's part-credit score and each requirement's credit
        # label, as the PDF prints them, instead of the strict ranges and states; and the tier as a score band.
        from .action_plan import stars_text, tier_for, tiers
        from .report_projection import CREDIT_LABELS, credit_status
        scores = {i['code']: i['score'] for i in (result_view.get('documented') or {}).get('indicators') or []}
        for indicator in indicators:
            indicator['part_score'] = scores.get(indicator['code'])
            for requirement in indicator['requirements']:
                decision = requirement['decision']
                requirement['credit_label'] = (f"{CREDIT_LABELS[credit_status(decision)]} "
                                               f"(credit {decision.get('credit') or 0:g})")
        band = tier_for(result_view['score'])
        payload['tier_band'] = {**band, 'stars_text': stars_text(band['stars']),
                                'points_to_next': round(band['points_to_next'], 2),
                                'bands': ', '.join(f'{name} {value:g}' for name, value in tiers())}
    plan_actions = payload['deterministic_plan']['actions']
    enriched = {a['condition_id']: a for a in (completed.payload['advice'] if completed else [])}
    actions = [{**a, 'advice': enriched.get(a['id'])} for a in plan_actions]
    payload['report_view'] = build_report_view(payload, actions)
    timer.mark('report view')
    if audience in {'summary', 'detailed'}:
        from .presentation import build
        from .quote_context import for_run as sentences_for
        try:
            view = build(payload, sentences_for(run, None, event.pk))
            payload['presentation'] = view
            timer.mark('presentation')
        except Exception:   # a run shaped in a way the new reports don't expect: serve the older report instead
            logger.exception('presentation failed for run %s; serving the older %s report', run.pk, audience)
            if not staff:   # the older reports are the technical appendix, never a college's
                raise ReportUnavailable('This report could not be prepared. InGage has been told.')
            audience = 'leadership' if audience == 'summary' else 'evidence'
    from apps.demo_mask import mask
    if mask.active():
        # Demo display mask (apps/demo_mask): the report is rendered from masked data, so its PDF never holds the
        # institution's names either. Stored data is unchanged; the integrity checks above read the stored run.
        payload, indicators, actions = mask.data(payload), mask.data(indicators), mask.data(actions)
        if 'presentation' in payload:
            view = payload['presentation']
    if file_format == 'json':
        content = json.dumps(payload, cls=DjangoJSONEncoder, ensure_ascii=False, indent=2)
    elif audience in {'summary', 'detailed'}:
        template = 'scoring/report_leadership.html' if audience == 'summary' else 'scoring/report_detailed.html'
        from .presentation import NOTHING_YET
        # The result's own date (Leadership-1, Results-15): the day the run was made, as the site's Reports tab and the
        # download's name give it, on the cover and in every footer; never the day the PDF happened to be made.
        content = render_to_string(template, {'v': view, 'exported': payload['exported_at'], 'draft': draft,
                                              'result_date': run.created_at,
                                              'nothing_yet': NOTHING_YET})
        timer.mark('page')
        if file_format == 'pdf':
            pdf = html_to_pdf(content)
            timer.mark('pdf')
            if pdf is None and audience == 'summary':
                from .leadership_pdf import render_leadership_pdf
                pdf = render_leadership_pdf(payload['report_view'])
            elif pdf is None:
                from .pdf_report import render_pdf
                pdf = render_pdf(payload, indicators, actions)
            content = pdf
    else:
        # Django autoescape handles all institution/source/model text; no raw HTML is marked safe.
        if file_format == 'pdf':
            if audience == 'leadership':
                from .leadership_pdf import render_leadership_pdf
                content = render_leadership_pdf(payload['report_view'])
            else:
                from .pdf_report import render_pdf
                content = render_pdf(payload, indicators, actions)
        else:
            template = 'scoring/leadership_report.html' if audience == 'leadership' else 'scoring/capability_report.html'
            content = render_to_string(template, {'report': payload, 'view': payload['report_view'],
                'result': event.payload['result'], 'indicators': indicators, 'actions': actions,
                'held_note': held_note(event.payload['result'].get('depth_reserve'), closed=stage['closed'])})
    if key:
        cache_set(key, {'content': content, 'audience': audience, 'draft': draft})
    timer.done()
    return content, audience, 'miss' if key else None



def prepare(run_id):
    """Make and keep a run's two reports for the college, page and PDF, once their text is written and checked, so
    the first "Open" or "Download PDF" is served from the kept copy. Returns how many were made afresh."""
    from apps.scoring.models import CapabilityExecution
    from .publication import readiness
    execution = (CapabilityExecution.objects.filter(run_id=run_id).select_related('run').first())
    if execution is None or not readiness(execution)['ready']:
        return 0
    run = execution.run
    event = run.events.filter(state='completed', payload__result__isnull=False).last()
    if event is None:
        return 0
    made = 0
    for audience in ('summary', 'detailed'):
        for file_format in KEPT_FORMATS:
            try:
                made += produce(run, event, audience, file_format, staff=False, draft=False)[2] == 'miss'
            except Exception:   # one report that cannot be made never stops the others; a click will say so
                logger.exception('could not prepare the %s %s report of run %s', audience, file_format, run_id)
    return made


def schedule_prepare(run_id):
    """Ask a worker to prepare a run's reports (prepare), at most once every few minutes per run. Never raises: a
    report that was not prepared is made on its first click, as before."""
    from django.conf import settings
    from django.core.cache import cache
    from django.db import transaction
    if not getattr(settings, 'CAPABILITY_PREPARE_REPORTS', True):
        return False
    try:
        if not cache.add(f'capability-report-prepare:{run_id}', 1, PREPARE_EVERY_SECONDS):
            return False
    except Exception:
        return False

    def send():
        try:
            from apps.scoring.tasks import prepare_reports
            prepare_reports.apply_async(args=[str(run_id)], retry=False)
        except Exception:
            logger.warning('could not ask for run %s reports to be prepared', run_id, exc_info=True)
    transaction.on_commit(send)
    return True


#: How often one run's reports may be asked for again (a page that keeps checking readiness asks at most this often).
PREPARE_EVERY_SECONDS = 300

def report_response(content, file_format, run, audience, cache=None, draft=False):
    response = HttpResponse(content, content_type={'json': 'application/json; charset=utf-8',
        'html': 'text/html; charset=utf-8', 'pdf': 'application/pdf'}[file_format])
    response['Content-Disposition'] = f'attachment; filename="capability-{run.pk}-{audience}.{file_format}"'
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    response['Content-Security-Policy'] = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
    if cache:
        response['X-Report-Cache'] = cache
    if draft:
        response['X-Report-Draft'] = '1'   # its text is not yet written and checked (publication.readiness)
    from apps.demo_mask import mask
    if mask.active():
        response['X-Name-Mask'] = 'applied'   # made from masked data (CapabilityReportView); see demo_mask.middleware
    return response


# --- the rendered PDFs, kept per run and version (issue 60 follow-up) ----------------------------------------------
# A report PDF took 9-11 s on live (WeasyPrint). It is kept on the server, under a key naming everything it is made
# from that can change: the completed event, the newest stored explanations and next steps, the follow-up stage
# (closed, final run, the "not yet in place" answers),
# the chosen advice and its workflow states, and the deployed code (run_view.code_fingerprint). A change to any of them
# makes a new PDF. The integrity check above still runs on every request. A kept PDF shows the time it was first made.
PDF_CACHE_SECONDS = 7 * 24 * 3600


def pdf_cache_key(run, event, audience, stage, recommendation, next_steps=None, file_format='pdf'):
    """The kept report's key: everything it is made from that can change, its format, and whether the demo name mask
    is on (a masked copy must never be served unmasked, or the reverse)."""
    from apps.demo_mask import mask
    from .run_view import _explanation_id, code_fingerprint
    return f'capability-report-{file_format}:' + digest([str(run.pk), event.pk, audience,
                                                          str(_explanation_id(run.pk, event.pk)), stage, recommendation,
                                                          next_steps, code_fingerprint(), bool(mask.active())])


def cache_get(key):
    if not key:
        return None
    from django.core.cache import cache
    try:
        return cache.get(key)
    except Exception:   # the cache server is down: render as before
        logger.warning('report cache unavailable', exc_info=True)
        return None


def cache_set(key, value):
    from django.core.cache import cache
    try:
        cache.set(key, value, PDF_CACHE_SECONDS)
    except Exception:
        logger.warning('report cache unavailable', exc_info=True)
