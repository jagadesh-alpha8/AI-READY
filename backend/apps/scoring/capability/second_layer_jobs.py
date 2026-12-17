"""Background jobs for the second assessment layer, metered against the provisional run's second-layer budget.

Five operations, one active job per provisional run at a time (they read and write the same questions, responses
and credit):

    questions  plan the follow-up questions (depth_service.create_questions); one model call per credited condition tried
    checks     check waiting answers and additional evidence (layer2_service.check_pending, check_additional);
               one model call per depth answer with passages found
    depth      judge the depth of credited evidence from checked answers (depth_service.judge_run)
    rejudge    re-judge credit on the provisional packets plus the new passages and publish the final result as a run
               refining the provisional one (layer2_service.rejudge_credit, publish_final), only with options.close,
               which closes the follow-up stage: it publishes even when nothing changed (a college that answers
               nothing, or only "don't know", still gets its final result, with the held credit still held), and
               afterwards no answer, evidence or job but explain is accepted. Without close it only reports what
               would change
    explain    write the score explanations for the provisional run, or with options.final for its final result
               (explanations.explain; one call per area, at most two); started on its own after a final result is
               published when SECOND_LAYER_EXPLAIN_AFTER_PUBLISH is on
    next_steps write the next steps for the provisional run, or with options.final for its final result
               (next_steps.write; one call per chosen action, a second only to fix the first, at most eighteen); with
               CAPABILITY_AUTO_PUBLISH on, next_steps and then explain start on their own, one after the other, after a
               Stage 1 run completes and after the final result is published (publication.keep_going)

Every model call goes through SecondLayerMeter: it is reserved against the job (which must still be running) and
against the run's SecondLayerBudget, whose limits are frozen when the first job starts (SECOND_LAYER_MAX_HTTP_CALLS
and SECOND_LAYER_MAX_COST_USD, or, when unset, the limits the provisional run's own assessment had). The per-request
settings (output tokens, timeout, reasoning effort, input bound) are the assessment's. Jobs save nothing once
cancelled: each one writes its result in a single transaction that first checks the job is still running.

Checks start on their own: an answer or additional evidence submitted through the API requests a checks job, a checks
job that finds items submitted while it ran starts another, and the periodic sweep (sweep_second_layer_checks) starts
one when a waiting item's documents have finished extraction since the last checks job.

The management commands (depth_questions, layer2_check_pending, depth_judge, layer2_rejudge) still call the same
functions directly and unmetered, with a cap on calls, for consultants working on a frozen export.
"""
import logging
import uuid

from celery import shared_task
from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Max
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.extraction.exceptions import ProviderQuotaExhausted
from apps.scoring.capability.model_choice import scoring_service as get_ai_service
from apps.extraction.services.router_pool import get_router_pool, use_lease
from apps.extraction.usage import usage_scope
from apps.scoring.models import (AdditionalEvidence, CapabilityRun, DepthQuestion, DepthResponse, SecondLayerBudget,
                                 SecondLayerEvent, SecondLayerJob)

from .depth_service import DepthError
from .execution import (AssessmentConflict, AssessmentDisabled, BudgetExceeded, ExecutionDeadlineExceeded,
                        ExecutionStopped, policy)
from .layer2 import Layer2Error
from .provider import MeteredService, UnpricedModel, UsageUnavailable
from .request_recovery import recoverable_failure
from .storage import digest

logger = logging.getLogger(__name__)
ACTIVE = ('queued', 'running')
# The jobs that write for a result (its provisional run, or with options.final its published final result), allowed
# after the follow-up stage has closed.
WRITING_FOR_RESULT = ('explain', 'next_steps', 'plan')
OPERATIONS = tuple(SecondLayerJob.Operation.values)
STALE_GRACE_SECONDS = 900   # beyond a job's own deadline, before a queued or running job is taken to have lost its worker


def enabled():
    return settings.SECOND_LAYER_JOBS_ENABLED


# ------------------------------------------------------------------ budget and policy


def budget_limits(run):
    """(max requests, max USD) for the run's second layer: the settings, else the run's own assessment limits, else
    (a run created outside the API, or before limits were frozen with runs) the deployment's assessment limits now."""
    from decimal import Decimal, InvalidOperation
    frozen = (run.inputs or {}).get('execution_policy') or {}
    calls = (settings.SECOND_LAYER_MAX_HTTP_CALLS or frozen.get('max_http_calls')
             or settings.CAPABILITY_MAX_HTTP_CALLS)
    cost = settings.SECOND_LAYER_MAX_COST_USD or frozen.get('max_cost_usd') or settings.CAPABILITY_MAX_COST_USD
    try:
        calls, cost = int(calls), Decimal(str(cost))
    except (TypeError, ValueError, InvalidOperation):
        raise AssessmentDisabled('The second-layer budget is not configured (SECOND_LAYER_MAX_HTTP_CALLS and '
                                 'SECOND_LAYER_MAX_COST_USD).')
    if not 1 <= calls <= 1000 or not cost.is_finite() or not 0 < cost <= 100:
        raise AssessmentDisabled('The second-layer budget configuration is invalid.')
    return calls, cost


def ensure_budget(run):
    calls, cost = budget_limits(run)
    budget, _ = SecondLayerBudget.objects.get_or_create(run=run, defaults={'max_http_calls': calls, 'max_cost_usd': cost})
    return budget


def job_policy(operation, budget):
    """The assessment's per-request settings, under this job's stage and the run's second-layer limits.

    The run's own frozen request settings (its execution_policy) when it has them, so a job started from a shell or
    process with other settings (a command run from another window) runs at the run's concurrency, reasoning effort,
    output allowance and timeout. A run without them takes this process's settings."""
    from .depth import PROMPT_VERSION as DEPTH_PROMPTS
    from .layer2 import VERSION as LAYER2_VERSION
    frozen = (budget.run.inputs or {}).get('execution_policy') or {}
    request = dict(frozen) if frozen.get('indicator_concurrency') and frozen.get('max_duration_seconds') \
        else policy(stage='assessment')
    duration = settings.SECOND_LAYER_MAX_DURATION_SECONDS or request['max_duration_seconds']
    if type(duration) is not int or not 60 <= duration <= 21600:
        raise AssessmentDisabled('SECOND_LAYER_MAX_DURATION_SECONDS is invalid.')
    return {**request, 'stage': 'second_layer_' + operation, 'max_duration_seconds': duration,
            'max_http_calls': budget.max_http_calls, 'max_cost_usd': str(budget.max_cost_usd),
            'budget': 'shared by every second-layer job of the run', 'layer2_version': LAYER2_VERSION,
            'depth_prompt_version': DEPTH_PROMPTS}


def depth_unjudged(run):
    """True when a checked depth answer is newer than the last completed depth judgment, so closing the follow-up stage
    is refused until "Judge evidence depth" runs again (workflow audit, 17 Dec 2026, finding 4: the screens show it)."""
    run_ref = str(getattr(run, 'pk', run))
    latest_answer = DepthResponse.objects.filter(question__run_ref=run_ref, question__kind=DepthQuestion.Kind.DEPTH,
                                                 status=DepthResponse.Status.CHECKED).aggregate(
        latest=Max('created_at'))['latest']
    if latest_answer is None:
        return False
    judged = SecondLayerJob.objects.filter(run_id=run_ref, operation='depth', status='completed').aggregate(
        latest=Max('finished_at'))['latest']
    return judged is None or judged < latest_answer


def clean_options(operation, options):
    if operation not in OPERATIONS:
        raise ValidationError({'operation': f'One of: {", ".join(OPERATIONS)}.'})
    options = options or {}
    if not isinstance(options, dict):
        raise ValidationError({'options': 'Must be an object.'})
    allowed = {'questions': {'replace'}, 'rejudge': {'publish', 'close'}, 'explain': {'final'},
               'next_steps': {'final'}, 'plan': {'final'}}.get(operation, set())
    unknown = set(options) - allowed
    if unknown:
        raise ValidationError({'options': f'Unknown for {operation}: {", ".join(sorted(unknown))}.'})
    out = {}
    for key, value in options.items():
        if not isinstance(value, bool):
            raise ValidationError({'options': f'{key} must be true or false.'})
        out[key] = value
    if operation == 'rejudge':
        # Only closing the follow-up stage publishes the final result (Siddharth, 23 Nov: the Final AI-READY Score and
        # tier only once the stage is closed). Without close, a re-judge reports what would change and publishes
        # nothing.
        out.setdefault('close', False)
        out.setdefault('publish', out['close'])
        if out['close'] and not out['publish']:
            raise ValidationError({'options': 'close publishes the final result, so it needs publish.'})
        if out['publish'] and not out['close']:
            raise ValidationError({'options': 'Publishing the final result closes the follow-up stage: send close: '
                                              'true (answers and evidence can no longer change it afterwards).'})
    if operation == 'questions':
        out.setdefault('replace', False)
    if operation in WRITING_FOR_RESULT:
        out.setdefault('final', False)
    return out


def explain_target(run, options):
    """The run an explain job writes for: the provisional run, or its published final result."""
    if not options.get('final'):
        return run
    from .layer2_service import final_run_id
    final = final_run_id(str(run.pk))
    if final is None:
        raise ValidationError('This assessment has no published final result yet.')
    return CapabilityRun.objects.get(pk=final)


def preflight(run, operation, options):
    """Cheap refusals before a job is queued (the job checks again when it saves)."""
    run_ref = str(run.pk)
    questions = DepthQuestion.objects.filter(run_ref=run_ref)
    if operation == 'questions':
        if questions.exists() and not options['replace']:
            raise ValidationError('This assessment already has follow-up questions; set options.replace to plan them '
                                  'again.')
        if options['replace'] and DepthResponse.objects.filter(question__run_ref=run_ref).exists():
            raise ValidationError('The institution has answered some questions; they can no longer be replaced.')
        from .layer2 import Layer2Error
        from .layer2_service import export_for_run, refuse_old_rule
        try:
            refuse_old_rule(export_for_run(run_ref))
        except Layer2Error as exc:
            raise ValidationError(str(exc))
    elif operation == 'depth' and not questions.exists():
        raise ValidationError('This assessment has no follow-up questions yet.')
    elif operation == 'checks' and not waiting(run_ref):
        raise ValidationError('Nothing is waiting for a check.')
    elif operation == 'rejudge' and options.get('close'):
        # Closing is final, so nothing the college sent may be left out of it.
        if waiting(run_ref):
            raise ValidationError('Some answers or documents are still being checked; close the follow-up stage once '
                                  'the checks have finished.')
        if depth_unjudged(run):
            raise ValidationError('Some depth answers have not been judged yet; run "Judge evidence depth" before '
                                  'closing the follow-up stage.')
    elif operation in WRITING_FOR_RESULT:
        target = explain_target(run, options)
        if not target.events.filter(state='completed', payload__result__isnull=False).exists():
            raise ValidationError('This assessment has not completed.')


def waiting(run_ref):
    return (DepthResponse.objects.filter(question__run_ref=run_ref, status=DepthResponse.Status.PENDING).exists()
            or AdditionalEvidence.objects.filter(run_ref=run_ref, status=AdditionalEvidence.Status.PENDING).exists())


# ------------------------------------------------------------------ lifecycle


def _expire_stale(run):
    now = timezone.now()
    for job in SecondLayerJob.objects.select_for_update().filter(run=run, status__in=ACTIVE):
        # A running job's own deadline counts from its start (the meter enforces it); a queued one's from its creation.
        limit = (job.policy or {}).get('max_duration_seconds', 21600) + STALE_GRACE_SECONDS
        if (now - (job.started_at or job.created_at)).total_seconds() > limit:
            _terminal(job, 'failed', 'worker_lost', 'The job outlived its deadline; its worker was lost.')


@transaction.atomic
def start(*, run, operation, user, key, options=None):
    """Queue one job. The same key returns the same job (a different request under it is a conflict)."""
    run = CapabilityRun.objects.select_for_update().get(pk=run.pk)
    options = clean_options(operation, options)
    signature = digest({'run': str(run.pk), 'operation': operation, 'options': options})
    existing = SecondLayerJob.objects.filter(run=run, idempotency_key=key).first()
    if existing:
        if existing.request_hash != signature:
            raise AssessmentConflict('This idempotency key names a different second-layer job.')
        return existing, False
    if not enabled():
        raise AssessmentDisabled('Second-layer jobs are not enabled.')
    from .layer2_service import is_final
    if is_final(run):
        raise ValidationError('This run is a second-layer final result; use its provisional run.')
    if not run.events.filter(state='completed', payload__result__isnull=False).exists():
        raise ValidationError('The second layer needs a completed assessment.')
    _expire_stale(run)
    if SecondLayerJob.objects.filter(run=run, status__in=ACTIVE).exists():
        raise AssessmentConflict('A second-layer job is already active for this assessment.')
    if operation not in WRITING_FOR_RESULT:   # writing for a result is allowed after the stage closes
        from .layer2_service import CLOSED, stage_closed
        if stage_closed(run):
            raise ValidationError(CLOSED)
    preflight(run, operation, options)
    budget = ensure_budget(run)
    try:
        with transaction.atomic():
            job = SecondLayerJob.objects.create(run=run, operation=operation, options=options, idempotency_key=key,
                                                request_hash=signature, policy=job_policy(operation, budget),
                                                requested_by=user)
    except IntegrityError:   # the run lock serializes starts; this is a last guard
        raise AssessmentConflict('A second-layer job is already active for this assessment.')
    transaction.on_commit(lambda: dispatch(str(job.pk), str(job.task_id)))
    return job, True


def request_checks(run, user, key):
    """Ask for a checks job after a submission; quietly does nothing when one cannot start now (another job is
    active, jobs are off): the running job's follow-on or the sweep picks the item up."""
    try:
        return start(run=run, operation='checks', user=user, key=key)[0]
    except AssessmentConflict:
        return None   # another job is active: its follow-on or the sweep covers this item
    except (AssessmentDisabled, ValidationError) as exc:
        if enabled():   # with jobs on, a refusal leaves answers unchecked: say so in the logs
            logger.warning('Second-layer checks could not start for run %s: %s', run.pk, getattr(exc, 'detail', exc))
        return None


def dispatch(job_id, task_id):
    try:
        run_second_layer_job.apply_async(args=[job_id, task_id], task_id=task_id, retry=False)
    except Exception:
        finish(job_id, 'failed', 'dispatch_failed')


def _terminal(job, status, error_code, detail=''):
    job.status = status
    job.error_code = error_code
    job.detail = detail[:2000]
    job.finished_at = job.heartbeat_at = timezone.now()
    job.save(update_fields=['status', 'error_code', 'detail', 'finished_at', 'heartbeat_at'])
    SecondLayerEvent.objects.create(job=job, payload={'kind': 'terminal', 'status': status, 'error_code': error_code})


@transaction.atomic
def finish(job_id, status, error_code, detail=''):
    """End an active job (failed or cancelled). False when it had already ended."""
    job = SecondLayerJob.objects.select_for_update().get(pk=job_id)
    if job.status not in ACTIVE:
        return False
    _terminal(job, status, error_code, detail)
    return True


@transaction.atomic
def claim(job_id, task_id):
    job = SecondLayerJob.objects.select_for_update(of=('self',)).select_related('run__sprint').get(pk=job_id)
    if job.status != 'queued' or str(job.task_id) != str(task_id):
        return None
    if not enabled():
        _terminal(job, 'failed', 'inference_disabled')
        return None
    job.status = 'running'
    job.started_at = job.heartbeat_at = timezone.now()
    job.save(update_fields=['status', 'started_at', 'heartbeat_at'])
    return job


def commit_point(job_id, *, lock_run=False):
    """Inside the transaction that saves a job's result: refuse unless the job is still running, and mark it completed
    in the same transaction, so a cancellation either wins before anything is saved or arrives after the job ended.
    lock_run: lock the provisional run first, as start() does, when the transaction goes on to lock it anyway
    (publishing) or to queue another job; the same lock order keeps the two from deadlocking."""
    if lock_run:
        run_id = SecondLayerJob.objects.values_list('run_id', flat=True).get(pk=job_id)
        CapabilityRun.objects.select_for_update().get(pk=run_id)
    job = SecondLayerJob.objects.select_for_update().get(pk=job_id)
    if job.status != 'running' or not enabled():
        raise ExecutionStopped()
    job.status = 'completed'
    job.finished_at = job.heartbeat_at = timezone.now()
    job.save(update_fields=['status', 'finished_at', 'heartbeat_at'])
    SecondLayerEvent.objects.create(job=job, payload={'kind': 'terminal', 'status': 'completed', 'error_code': ''})
    return job


def record_result(job_id, result, final_run=None):
    fields = {'result': result}
    if final_run is not None:
        fields['final_run'] = final_run
    SecondLayerJob.objects.filter(pk=job_id).update(**fields)


class SecondLayerMeter(MeteredService):
    """Reserves each request against the job (its status and deadline) and the run's shared second-layer budget."""
    execution_model = SecondLayerJob
    execution_key = 'pk'
    reuses_answers = False   # stored answers are a Stage 1 stopgap only

    @property
    def settles(self):
        """Finished calls count at their billed cost (MeteredService.settle; SECOND_LAYER_SETTLE_TO_ACTUAL)."""
        return settings.SECOND_LAYER_SETTLE_TO_ACTUAL

    def __init__(self, service, job):
        super().__init__(service, job, execution_policy=job.policy, ledger_id=job.pk)

    def enabled(self):
        return enabled()

    def budget(self, execution):
        return SecondLayerBudget.objects.select_for_update().get(run_id=execution.run_id)

    def limits(self, budget):
        return budget.max_http_calls, budget.max_cost_usd

    def event(self, state, payload):
        return SecondLayerEvent.objects.create(job_id=self.run_id, payload={'ledger_status': state, **payload})

    def events(self):
        return SecondLayerEvent.objects.filter(job_id=self.run_id)


def metered_model(meter):
    """The depth and check code's model interface (system prompt, content, schema, name) over the meter."""
    def call(system_prompt, user_content, response_schema, schema_name):
        return meter.extract_structured_data(system_prompt=system_prompt, user_content=user_content,
                                             response_schema=response_schema, schema_name=schema_name)
    call.model_name = meter.model
    return call


# ------------------------------------------------------------------ operations


def remaining_calls(run_id):
    """Requests left in the run's second-layer budget, or None when it has no request cap."""
    budget = SecondLayerBudget.objects.filter(run_id=run_id).first()
    if budget is None or budget.max_http_calls is None:
        return None
    return max(0, budget.max_http_calls - budget.requests_reserved)


def run_questions(job, meter):
    from .depth_service import create_questions
    from .layer2_service import export_for_run
    # One model call per key indicator: a budget with fewer requests left gives the rest fixed wording instead of
    # failing the whole job at the cap and saving nothing (audit, 21 Nov).
    plan = create_questions(export_for_run(job.run_id), metered_model(meter), commit=True,
                            replace=job.options.get('replace', False), guard=lambda: commit_point(job.pk),
                            concurrency=max(1, int(job.policy.get('indicator_concurrency') or 1)),
                            max_calls=remaining_calls(job.run_id))
    record_result(job.pk, {'questions': len(plan['questions']), 'notes': plan['notes'][:40],
                           'points_at_stake': round(sum(q['points_at_stake'] for q in plan['questions']), 2),
                           'shown_by_evidence': len(plan['shown_by_evidence'])})


def run_checks(job, meter):
    from .layer2_service import check_additional, check_pending
    run_ref = str(job.run_id)
    scan_started = timezone.now()
    counts = check_pending(run_ref, metered_model(meter), skip_error=lambda exc: (
        recoverable_failure(exc) and not isinstance(exc, ProviderQuotaExhausted)))
    rubric = job.run.inputs['rubric']
    additional = 0
    for item in AdditionalEvidence.objects.filter(run_ref=run_ref, status=AdditionalEvidence.Status.PENDING):
        check_additional(item, rubric)
        additional += item.status == AdditionalEvidence.Status.CHECKED
    with transaction.atomic():
        commit_point(job.pk, lock_run=True)
        # Submitted while this job ran (its own request for a check met this active job): check them next.
        late = (DepthResponse.objects.filter(question__run_ref=run_ref, status=DepthResponse.Status.PENDING,
                                             created_at__gte=scan_started).exists()
                or AdditionalEvidence.objects.filter(run_ref=run_ref, status=AdditionalEvidence.Status.PENDING,
                                                     created_at__gte=scan_started).exists())
        follow_on = None
        if late and enabled():
            follow_on = SecondLayerJob.objects.create(
                run=job.run, operation='checks', options={}, idempotency_key=f'follow-on-{job.pk}',
                request_hash=digest({'run': run_ref, 'operation': 'checks', 'options': {}}), policy=job.policy,
                requested_by=job.requested_by)
            transaction.on_commit(lambda: dispatch(str(follow_on.pk), str(follow_on.task_id)))
        record_result(job.pk, {**counts, 'additional_checked': additional,
                               'follow_on_job_id': str(follow_on.pk) if follow_on else None})


def run_depth(job, meter):
    from .depth_service import judge_run
    from .layer2_service import export_for_run
    result = judge_run(export_for_run(job.run_id), metered_model(meter), commit=True,
                       guard=lambda: commit_point(job.pk))
    record_result(job.pk, {'judged': [{k: row[k] for k in ('condition_id', 'level', 'final_level', 'final_credit')}
                                      for row in result['judged']],
                           **{k: result[k] for k in ('kept', 'unanswered', 'answers_without_documents', 'awaiting_check',
                                                     'awaiting_reassessment', 'policy')}})


def run_rejudge(job, meter):
    from .layer2_service import export_for_run, publish_final, rejudge_credit
    read_at = timezone.now()
    result = rejudge_credit(export_for_run(job.run_id), meter, evaluate_options={
        'strict_errors': True, 'recover_provider_errors': True,
        'concurrency': job.policy.get('indicator_concurrency', 1)})
    summary = {k: result.get(k) for k in ('provisional_score', 'final_score', 'targets', 'merge', 'contradictions',
                                          'lowerings', 'depth_changes', 'routes', 'note')}
    changed = bool(result.get('targets') or result.get('depth_changes'))   # new evidence, or depth answers that count
    # Only closing the follow-up stage publishes the final result, and it publishes one even when nothing changed (no
    # model calls then). A re-judge without close is a preview.
    closing = job.options.get('close', False)
    final = None
    with transaction.atomic():
        commit_point(job.pk, lock_run=True)
        if closing and (DepthResponse.objects.filter(question__run_ref=str(job.run_id), created_at__gte=read_at).exists()
                        or AdditionalEvidence.objects.filter(run_ref=str(job.run_id), created_at__gte=read_at).exists()):
            # Submissions lock the provisional run too, so this sees every answer recorded before the stage closes.
            raise Layer2Error('An answer or document arrived while the follow-up stage was closing; it was not '
                              'included, so nothing was published. Close the stage again to include it.')
        explain_next = None
        if closing and job.options.get('publish', True):
            try:
                final = publish_final(result, service=meter, user=job.requested_by)
            except ValueError as exc:   # storage.publish's own refusals (a citation or excerpt that does not match)
                raise Layer2Error(f'The final result could not be published: {exc}')
            summary['note'] = ('Follow-up stage closed: published as the final result.' if changed else
                               'Follow-up stage closed: published as the final result; no answer changed the Stage 1 '
                               'result.')
            if enabled() and settings.SECOND_LAYER_EXPLAIN_AFTER_PUBLISH and not settings.CAPABILITY_AUTO_PUBLISH:
                # With automatic publication on, this job's own completion starts the writing (publication.keep_going).
                options = {'final': True}
                explain_next = SecondLayerJob.objects.create(
                    run=job.run, operation='explain', options=options, idempotency_key=f'explain-final-{job.pk}',
                    request_hash=digest({'run': str(job.run_id), 'operation': 'explain', 'options': options}),
                    policy={**job.policy, 'stage': 'second_layer_explain'}, requested_by=job.requested_by)
                summary['explain_job_id'] = str(explain_next.pk)
                transaction.on_commit(lambda: dispatch(str(explain_next.pk), str(explain_next.task_id)))
        else:
            summary['note'] = ((summary.get('note') or '') + ' Preview only: nothing was published. Closing the '
                               'follow-up stage (close: true) publishes the final AI-READY Score.').strip()
        record_result(job.pk, {**summary, 'final_run_id': str(final.pk) if final else None}, final_run=final)


def run_explain(job, meter):
    from apps.scoring.models import CapabilityExplanation
    from .explanations import build_target, explain
    target_run = explain_target(job.run, job.options)
    try:
        target = build_target(target_run)
    except ValueError as exc:
        raise Layer2Error(str(exc))
    # A failed request leaves its area on the plain fallback text; a spent budget or a cancelled job still stops it.
    written = explain(target, metered_model(meter), concurrency=max(1, int(job.policy.get('indicator_concurrency') or 1)),
                      skip_error=lambda exc: recoverable_failure(exc) and not isinstance(exc, ProviderQuotaExhausted),
                      verifier=verifier_model(job))
    with transaction.atomic():
        commit_point(job.pk, lock_run=True)
        CapabilityExplanation.objects.create(run=target_run, event_id=target['event_id'], version=written['version'],
                                             model=meter.model, payload=written, job=job)
        record_result(job.pk, {'run_id': str(target_run.pk), 'calls': written['calls'],
                               'explained': len(written['requirements']), 'fallbacks': len(written['fallbacks']),
                               'areas_with_problems': {a: len(e) for a, e in written['errors'].items()}})


def verifier_model(job):
    """The model that reads the written text beside its evidence (verify.py), metered against the same job and the
    run's second-layer budget, or None when CAPABILITY_TEXT_VERIFY is off or the model cannot be used here (no
    separate scoring key, no price): the text is then as the writer's checks passed it."""
    from . import verify
    from .model_choice import switched_on
    if verify.mode() == 'off' or not settings.CAPABILITY_TEXT_VERIFY_MODEL or not switched_on():
        return None
    try:
        return metered_model(SecondLayerMeter(get_ai_service(model=settings.CAPABILITY_TEXT_VERIFY_MODEL), job))
    except Exception:
        logger.warning('second_layer.verifier_unavailable job=%s model=%s', job.pk, settings.CAPABILITY_TEXT_VERIFY_MODEL)
        return None


def run_next_steps(job, meter):
    from apps.scoring.models import CapabilityNextSteps
    from .next_steps import build_target, write
    target_run = explain_target(job.run, job.options)
    try:
        target = build_target(target_run)
    except ValueError as exc:
        raise Layer2Error(str(exc))
    # A failed request leaves its action on the plain checklist; a spent budget or a cancelled job still stops it.
    # One step in each of the nine areas, up to two more calls only to fix the first (fail small, 1 Dec 2026).
    written = write(target, metered_model(meter), max_calls=27,   # three attempts a step since 1 Dec 2026
                    skip_error=lambda exc: recoverable_failure(exc) and not isinstance(exc, ProviderQuotaExhausted))
    with transaction.atomic():
        commit_point(job.pk, lock_run=True)
        CapabilityNextSteps.objects.create(run=target_run, event_id=target['event_id'], version=written['version'],
                                           model=meter.model, payload=written, job=job)
        record_result(job.pk, {'run_id': str(target_run.pk), 'calls': written['calls'],
                               'written': len(written['actions']), 'fallbacks': len(written['fallbacks']),
                               'problems': {k: len(v) for k, v in written['errors'].items()}})

        # Only an explicit staff request for this plan authorizes the second job.
        if job.idempotency_key == f'steps-for-plan-{target_run.pk}':
            from .publication import is_staff
            if is_staff(job.requested_by):
                start(run=job.run, operation='plan', user=job.requested_by,
                      key=f'plan-after-steps-{job.pk}', options=job.options)


def run_plan(job, meter):
    """The transformation plan (transformation_plan.py): one request per pillar, up to two more only to fix the first,
    written once for the result and read by every duration on "Choose a pace"."""
    from apps.scoring.models import CapabilityTransformationPlan
    from .transformation_plan import MAX_CALLS, build_target, write
    target_run = explain_target(job.run, job.options)
    try:
        target = build_target(target_run)
    except ValueError as exc:
        raise Layer2Error(str(exc))
    # The plan brings its own allowance (audit, 2 Dec 2026): its calls are added to the run's second-layer budget
    # before it writes, so writing a plan (once for the Stage 1 result, once for the final result) can never spend
    # what the follow-up stage needs to reach its final result.
    from decimal import Decimal
    with transaction.atomic():
        budget = SecondLayerBudget.objects.select_for_update().get(run_id=job.run_id)
        budget.max_http_calls += MAX_CALLS
        budget.max_cost_usd += Decimal(str(settings.CAPABILITY_PLAN_MAX_COST_USD))
        budget.save(update_fields=['max_http_calls', 'max_cost_usd'])
    written = write(target, metered_model(meter), max_calls=MAX_CALLS,
                    concurrency=max(1, int(job.policy.get('indicator_concurrency') or 1)),
                    skip_error=lambda exc: recoverable_failure(exc) and not isinstance(exc, ProviderQuotaExhausted))
    with transaction.atomic():
        commit_point(job.pk, lock_run=True)
        CapabilityTransformationPlan.objects.create(run=target_run, event_id=target['event_id'],
                                                    version=written['version'], model=meter.model, payload=written,
                                                    job=job)
        record_result(job.pk, {'run_id': str(target_run.pk), 'calls': written['calls'],
                               'tasks': sum(len(p['tasks']) for p in written['pillars'].values()),
                               'fallbacks': len(written['fallbacks']),
                               'problems': {k: len(v) for k, v in written['errors'].items()}})


RUNNERS = {'questions': run_questions, 'checks': run_checks, 'depth': run_depth, 'rejudge': run_rejudge,
           'explain': run_explain, 'next_steps': run_next_steps, 'plan': run_plan}


@shared_task(acks_late=True, max_retries=0, reject_on_worker_lost=False)
def run_second_layer_job(job_id, task_id):
    try:
        job = claim(job_id, task_id)
    except SecondLayerJob.DoesNotExist:
        return
    if job is None:
        return
    pool = lease = None
    try:
        pool = get_router_pool()
        if pool is not None:
            lease = pool.acquire()
        with use_lease(lease):
            # The jobs that only write for a reader may use their own model (CAPABILITY_AI_WRITING_MODEL).
            from .model_choice import WRITING_JOBS, separate_writing_model, writing_service
            writing = job.operation in WRITING_JOBS and separate_writing_model()
            meter = SecondLayerMeter(writing_service() if writing else get_ai_service(), job)
            with usage_scope(sprint=job.run.sprint, stage='capability_second_layer', capability_run=job.run):
                RUNNERS[job.operation](job, meter)
        # Done: write what the shown result's reports still need, or publish it (publication.keep_going never raises).
        if SecondLayerJob.objects.filter(pk=job.pk, status='completed').exists():
            from .publication import keep_going
            keep_going(job.run)
    except ExecutionStopped:
        finish(job_id, 'cancelled', 'inference_stopped')
    except ExecutionDeadlineExceeded:
        finish(job_id, 'failed', 'execution_deadline_exceeded')
    except BudgetExceeded:
        finish(job_id, 'failed', 'budget_exhausted', 'The run\'s second-layer budget is spent; a consultant can raise '
                                                     'it with the layer2_budget command.')
    except UnpricedModel:
        finish(job_id, 'failed', 'model_pricing_required')
    except UsageUnavailable:
        finish(job_id, 'failed', 'usage_telemetry_missing')
    except ProviderQuotaExhausted:
        if pool is not None and lease is not None:
            pool.mark_exhausted(lease.router, 'Second-layer provider quota exhausted')
        finish(job_id, 'failed', 'provider_quota_exhausted')
    except (Layer2Error, DepthError) as exc:
        finish(job_id, 'failed', 'not_ready', str(exc))   # our own refusals, safe to show
    except Exception as exc:
        # Never store exception strings: SDK errors can contain document text or keys. The error's class and HTTP
        # status are safe, and say what kind of failure it was (3 Dec 2026, run 4: a job failed on two 400 Bad
        # Request replies, and its detail was empty). The traceback goes to the worker log.
        logger.exception('Second-layer job %s failed', job_id)
        finish(job_id, 'failed', 'job_failed', failure_detail(exc))
    finally:
        if pool is not None and lease is not None:
            pool.release(lease)


def failure_detail(exc):
    """'BadRequestError (HTTP 400)': the class of an unexpected failure and, for a provider's reply, its HTTP status;
    never the message, and nothing from the request. The cause's class too when the error wraps another."""
    def name(e):
        status = getattr(e, 'status_code', None) or getattr(getattr(e, 'response', None), 'status_code', None)
        return f'{type(e).__name__} (HTTP {status})' if isinstance(status, int) else type(e).__name__
    cause = exc.__cause__ or exc.__context__
    return name(exc) + (f', caused by {name(cause)}' if cause is not None and cause is not exc else '')


# ------------------------------------------------------------------ periodic sweep


def _documents_settled(document_ids):
    """(all extracted or given up on, latest change) for a waiting item's documents."""
    from apps.documents.models import Document
    if not document_ids:
        return True, None
    rows = Document.objects.filter(pk__in=document_ids)
    busy = rows.filter(status__in=[Document.Status.PENDING, Document.Status.UPLOADED, Document.Status.PROCESSING])
    return not busy.exists(), rows.aggregate(latest=Max('updated_at'))['latest']


def due_for_checks(run_ref):
    """True when a waiting item became checkable after the run's last checks job was created: it was submitted, or
    its documents finished extraction, since then. An item a checks job already tried (and left waiting) is not
    retried until something about it changes."""
    last = SecondLayerJob.objects.filter(run_id=run_ref, operation='checks').aggregate(latest=Max('created_at'))['latest']
    items = list(DepthResponse.objects.filter(question__run_ref=run_ref, status=DepthResponse.Status.PENDING)
                 .values_list('created_at', 'document_ids'))
    items += list(AdditionalEvidence.objects.filter(run_ref=run_ref, status=AdditionalEvidence.Status.PENDING)
                  .values_list('created_at', 'document_ids'))
    for created, documents in items:
        settled, changed = _documents_settled(documents)
        if not settled:
            continue
        became_ready = max(t for t in (created, changed) if t is not None)
        if last is None or became_ready > last:
            return True
    return False


@shared_task
def sweep_second_layer_checks():
    """Start a checks job for every run with an item that became checkable since its last checks job."""
    if not enabled():
        return 0
    refs = set(DepthResponse.objects.filter(status=DepthResponse.Status.PENDING)
               .values_list('question__run_ref', flat=True))
    refs |= set(AdditionalEvidence.objects.filter(status=AdditionalEvidence.Status.PENDING)
                .values_list('run_ref', flat=True))
    started = 0
    for ref in sorted(refs):
        run = CapabilityRun.objects.filter(pk=ref).first() if _is_uuid(ref) else None
        if run is None or not due_for_checks(run.pk):
            continue
        if request_checks(run, None, f'sweep-{uuid.uuid4().hex}') is not None:
            started += 1
    return started


def _is_uuid(value):
    try:
        uuid.UUID(str(value))
        return True
    except ValueError:
        return False


# ------------------------------------------------------------------ reading


def summary(job):
    return {'id': str(job.pk), 'run_id': str(job.run_id), 'operation': job.operation, 'options': job.options,
            'status': job.status, 'error_code': job.error_code or None, 'detail': job.detail or None,
            'result': job.result or None, 'final_run_id': str(job.final_run_id) if job.final_run_id else None,
            'requests_reserved': job.requests_reserved, 'usd_reserved': str(job.usd_reserved),
            'created_at': job.created_at, 'started_at': job.started_at, 'finished_at': job.finished_at}


def budget_summary(run):
    budget = SecondLayerBudget.objects.filter(run=run).first()
    if budget is None:
        return None
    return {'max_http_calls': budget.max_http_calls, 'max_cost_usd': str(budget.max_cost_usd),
            'requests_reserved': budget.requests_reserved, 'usd_reserved': str(budget.usd_reserved)}
