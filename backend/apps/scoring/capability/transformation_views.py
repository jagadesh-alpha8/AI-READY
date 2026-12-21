"""The transformation plan on "Choose a pace" (transformation_plan.py).

GET  /sprints/<sprint>/capability-runs/<run>/transformation-plan[?pace=Immediate|Progressive|Gradual]
     The three durations (label, what each covers, projected score and tier) and, with ?pace, that duration's plan:
     the written plan when there is one, else the outline the code alone gives (written: false). status says where
     the writing stands: written, writing, waiting (another job of this assessment is running), failed, not_started
     or unavailable (writing switched off).
POST same (empty body)
     Write the plan for this result if it has not been written: one 'plan' job (second_layer_jobs.run_plan), started
     once; a later POST, or a click on another duration, reads what is stored and starts nothing. A failed job may be
     started again. With second-layer jobs switched off, the plan is stored at once from the code alone (every task
     on its plain form), so Goals and tasks still has a plan to work from.

Colleges can preview published plans. Only InGage staff may request generation.
"""
from django.http import HttpResponse
from django.utils.text import slugify
from rest_framework import serializers
from rest_framework.exceptions import APIException
from rest_framework.response import Response

from .views import RunView


def _target(run):
    """(provisional run the job belongs to, options) for the result `run`: a final result's plan is written by a job
    on its provisional run with options.final, as its explanations and next steps are."""
    from apps.scoring.models import CapabilityRun
    from .layer2_service import is_final
    if is_final(run):
        return CapabilityRun.objects.get(pk=run.inputs['second_layer']['provisional_run_id']), {'final': True}
    return run, {'final': False}


def _jobs(run):
    from apps.scoring.models import SecondLayerJob
    owner, options = _target(run)
    rows = SecondLayerJob.objects.filter(run=owner, operation='plan', options__final=options['final'])
    return owner, options, rows


def _steps_missing(run, owner, options):
    """True while the result's next steps are unwritten and no attempt to write them for the plan has finished."""
    from apps.scoring.models import SecondLayerJob
    from .next_steps import stored as stored_steps
    from .transformation_plan import _completed_event
    event = _completed_event(run)
    if event is None or stored_steps(run.pk, event.pk)[1] is not None:
        return False
    tried = SecondLayerJob.objects.filter(run=owner, idempotency_key=f'steps-for-plan-{run.pk}').first()
    return tried is None


def plan_status(run):
    """(status, job or None, stored row or None)."""
    from apps.scoring.models import SecondLayerJob
    from .second_layer_jobs import ACTIVE, enabled
    from .transformation_plan import stored
    row, _ = stored(run.pk)
    if row is not None:
        return 'written', row.job, row
    owner, _, jobs = _jobs(run)
    active = jobs.filter(status__in=ACTIVE).first()
    if active is not None:
        return 'writing', active, None
    if not enabled():
        return 'unavailable', None, None
    steps = SecondLayerJob.objects.filter(run=owner, idempotency_key=f'steps-for-plan-{run.pk}').first()
    if steps and steps.status in ACTIVE:
        return 'writing', steps, None
    if SecondLayerJob.objects.filter(run=owner, status__in=ACTIVE).exists():
        return 'waiting', None, None
    last = jobs.order_by('-created_at').first()
    last = last or steps
    if last is not None and last.status in ('failed', 'cancelled'):
        return 'failed', last, None
    return 'not_started', None, None


def _answer(run, pace):
    from .transformation_plan import PACES, durations, view
    status, job, row = plan_status(run)
    body = {'run_id': str(run.pk), 'status': status, 'durations': durations(run.pk),
            'job': ({'id': str(job.pk), 'status': job.status, 'error_code': job.error_code,
                     'detail': job.detail if job.error_code == 'not_ready' else ''} if job else None)}
    if pace:
        if pace not in {p[0] for p in PACES}:
            raise serializers.ValidationError({'pace': 'One of Immediate, Progressive, Gradual.'})
        body['plan'] = view(run.pk, pace, row.payload if row else None)
    return body


class TransformationPlanView(RunView):
    def get(self, request, sprint_id, run_id):
        execution = self.authorized(request, sprint_id, run_id)
        if execution.status != 'completed':
            raise serializers.ValidationError('The plan is made from a completed assessment.')
        return Response(_answer(execution.run, request.query_params.get('pace')))

    def post(self, request, sprint_id, run_id):
        from .publication import require_staff
        require_staff(request.user)
        from apps.scoring.models import CapabilityTransformationPlan
        from .execution import AssessmentConflict, AssessmentDisabled
        from .second_layer_jobs import start
        from .transformation_plan import build_target, write
        execution = self.authorized(request, sprint_id, run_id)
        if execution.status != 'completed':
            raise serializers.ValidationError('The plan is made from a completed assessment.')
        if request.data:
            raise serializers.ValidationError('This endpoint takes an empty body.')
        run = execution.run
        status, _, _ = plan_status(run)
        if status == 'unavailable':
            # Writing is switched off: store the plan the code alone gives, once, so Goals and tasks has one.
            target = build_target(run)
            written = write(target, None)
            CapabilityTransformationPlan.objects.create(run=run, event_id=target['event_id'],
                                                        version=written['version'], model='', payload=written)
        elif status in ('not_started', 'failed'):
            owner, options, jobs = _jobs(run)
            # Each pillar's first task is its recommended next step, word for word (audit, 2 Dec 2026): when the steps
            # have not been written yet, the staff request covers both jobs. The worker starts the plan
            # once the steps are saved, even if the staff member closes the page.
            operation, key = 'plan', f'plan-{run.pk}-{jobs.count()}'
            if _steps_missing(run, owner, options):
                operation, key = 'next_steps', f'steps-for-plan-{run.pk}'
            try:
                start(run=owner, operation=operation, user=request.user, key=key, options=options)
            except AssessmentConflict:
                pass   # another job of this assessment is running: the screen asks again shortly ("waiting")
            except AssessmentDisabled:
                pass
        return Response(_answer(run, request.query_params.get('pace')), status=202)


class PlanNotChosen(APIException):
    status_code = 403
    default_detail = 'The plan can be downloaded once a time scale has been chosen.'
    default_code = 'plan_not_chosen'


class PlanNotWritten(APIException):
    status_code = 409
    default_detail = 'The plan has not been prepared yet.'
    default_code = 'plan_not_written'


class TransformationPlanPdfView(RunView):
    """GET /sprints/<sprint>/capability-runs/<run>/transformation-plan/pdf?pace=Immediate|Progressive|Gradual[&file=html]

    One time scale's plan as a PDF in the reports' layout (plan_pdf.py). InGage staff may download it at any time (an
    outline, marked so, before the plan is written); a college once its time scale is chosen and fixed (Goals and
    tasks), and then any of the three. Reading only: nothing is written or charged."""

    def get(self, request, sprint_id, run_id):
        from apps.assessments.models import ReadinessPlan
        from apps.assessments.readiness_plan import chosen as is_chosen
        from .publication import is_staff
        from .transformation_plan import PACES, durations, view
        execution = self.authorized(request, sprint_id, run_id)
        if execution.status != 'completed':
            raise serializers.ValidationError('The plan is made from a completed assessment.')
        pace = request.query_params.get('pace')
        if pace not in {p[0] for p in PACES}:
            raise serializers.ValidationError({'pace': 'One of Immediate, Progressive, Gradual.'})
        file_format = request.query_params.get('file', 'pdf')
        if file_format not in {'pdf', 'html'}:
            raise serializers.ValidationError({'file': 'Choose pdf or html.'})
        staff = is_staff(request.user)
        readiness = ReadinessPlan.objects.filter(sprint_id=execution.sprint_id).select_related('pace_chosen_by').first()
        chosen = is_chosen(readiness)
        if not staff and not chosen:
            raise PlanNotChosen()
        run = execution.run
        status, _, row = plan_status(run)
        if row is None and not staff:
            raise PlanNotWritten()
        chosen_info = {'pace': readiness.pace, 'at': readiness.pace_chosen_at} if chosen else None
        from apps.demo_mask import mask
        from .report_views import cache_get, cache_set
        from .run_view import code_fingerprint
        from .storage import digest
        key = 'transformation-plan-' + file_format + ':' + digest([
            str(run.pk), str(row.pk) if row else None, pace, chosen_info and chosen_info['pace'],
            chosen_info and str(chosen_info['at']), code_fingerprint(), bool(mask.active())])
        kept = cache_get(key)
        if kept is None:
            from .plan_pdf import context, render
            payload = view(run.pk, pace, row.payload if row else None)
            if payload is None:
                raise PlanNotWritten('The plan cannot be made from this assessment.')
            ctx = context(run, pace, payload, durations(run.pk), chosen_info, draft=row is None)
            if mask.active():   # the demo name mask (report_views.produce): never the institution's names
                ctx.update(mask.data({'institution': ctx['institution'], 'plan': ctx['plan'], 'pillars': ctx['pillars']}))
            content, served = render(ctx, file_format)
            kept = {'content': content, 'format': served}
            cache_set(key, kept)
        from .transformation_plan import TIME_SCALES
        institution = getattr(execution.sprint, 'institution', None)
        name = slugify(f"{getattr(institution, 'name', '') or 'institution'} transformation plan "
                       f"{TIME_SCALES[pace]['name']}") or 'transformation-plan'
        served = kept['format']
        response = HttpResponse(kept['content'], content_type='application/pdf' if served == 'pdf' else 'text/html; charset=utf-8')
        response['Content-Disposition'] = f'attachment; filename="{name}.{served}"'
        response['Cache-Control'] = 'private, no-store'
        response['X-Content-Type-Options'] = 'nosniff'
        response['Content-Security-Policy'] = "default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'"
        if row is None:
            response['X-Report-Draft'] = '1'
        return response
