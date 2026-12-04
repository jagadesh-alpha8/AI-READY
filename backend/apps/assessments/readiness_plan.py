"""A college's working plan from its published AI readiness result: goals, tasks, owners, dates and progress.

Why it exists. Goals & Tasks was fed only by the benchmark assessment (plan.py), a separate staff-run cycle that no
college on live had been through (PR #144, 2 Dec 2026). Since 2 Dec (Siddharth) it is made from the transformation
plan written for the published result (scoring/capability/transformation_plan.py), not from the six foundation-goal
templates: every pillar, every practice not yet evidenced in full.

How it is made
- From the sprint's published result (capability/publication.py), never an unpublished run, once its transformation
  plan has been written (the first click on a duration on "Choose a pace" writes it). Before that there is no plan.
- Made when the college (or staff) chooses a time scale on "Choose a pace", never on opening a screen: the time
  scale is the college's choice (audit, 2 Dec 2026). Nothing waits on staff (27 Nov).
- The choice is made once and stays fixed until the next assessment, which has its own plan (Harsha, 3 Dec 2026):
  due dates are commitments, not something to move when they slip. InGage staff can reset a choice made by mistake
  (reset_pace, written to the audit log); the college then chooses again. A plan made before 3 Dec has no recorded
  choice and is treated as not chosen: Goals and tasks shows it only once a time scale is chosen.
- One goal per pillar with practices not yet evidenced (goal_key = the pillar's code), in the pillars' fixed order.
  Its tasks are the plan's tasks for that pillar, every stage: the recommended next step first, word for word.
- The suggested lead of a task is the office the plan names (or a role marked suggested); the owner is the person
  actually responsible and starts empty.
- Dates follow the chosen pace (transformation_plan.PACES), counted from the day the time scale was chosen: a pillar's
  tasks in each stage are spread across that stage's window in task order, each due at the end of a whole month, so
  the first task comes first and the last is due when the window ends (Plan-2, 4 Dec 2026; until then every task was
  due on the window's last day). A task whose stage lies beyond the pace has no date ("Later"). A date set by hand
  stays when the pace changes.
- One plan text (Plan-1, 4 Dec 2026). The goals and tasks follow the newest written transformation plan of their
  source run, the one the plan page shows: when that plan is rewritten (a new version, a rewrite of the run's text),
  the next read brings the goals and tasks in line (sync). What a person set is kept: owner, status, a date or title
  or evidence line changed by hand, and tasks added by hand. A task the new text no longer has is removed only when
  nobody has touched it. Until 4 Dec the tasks were copied once, so run 890f2b7e's Goals and tasks kept a 2 Dec
  wording while the plan page showed the 3 Dec one.

How progress is measured
- Work progress: goal and task statuses (Planned, Active, Blocked, Complete), set by the college or staff.
- Evidence progress: a practice counts as evidenced only when the sprint's newest published result credits it in
  full. Completing tasks never changes the score; a new assessment that reads the records does.
"""
from datetime import date

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import User

from .models import Initiative, ReadinessPlan, Task

STATUS_LABELS = dict(Initiative.Status.choices)
PACES = [p for p, _ in ReadinessPlan.Pace.choices]


class ReadinessPlanError(Exception):
    pass


class PaceLocked(ReadinessPlanError):
    """The time scale was chosen and is fixed until the next assessment."""


def chosen(plan):
    return plan is not None and plan.pace_chosen_at is not None


def can_edit(user):
    """Staff and the college's coordinator; the same roles that may change a benchmark plan (views_plan)."""
    return user.role in {User.Role.SUPER_ADMIN, User.Role.CONSULTANT, User.Role.IQAC_COORDINATOR}


def is_staff(user):
    return user.role in User.CROSS_INSTITUTION_ROLES


# ------------------------------------------------------------------ the published result and its written plan

def _published(sprint_id):
    """(run id, stage, published at) of the sprint's published result, or None."""
    from apps.scoring.capability import publication
    row = publication.current(sprint_id)
    if row is None or row.run_id is None:
        return None
    stage, _ = publication._stage_of(row.run_id)
    return str(row.run_id), stage, row.created_at


def _written(run_id):
    """The transformation plan written for this result (its payload), or None."""
    from apps.scoring.capability.transformation_plan import stored
    _, payload = stored(run_id)
    return payload


def _assessment(run_id):
    """(rubric, records, result) of a completed run, from its display copy and its frozen rubric."""
    from apps.scoring.capability.run_view import ensure, inputs_part
    view = ensure(run_id)
    if not view.assessment:
        return None
    rubric = (inputs_part(run_id, 'rubric') or {}).get('rubric')
    if not rubric:
        return None
    return rubric, view.assessment['records'], view.assessment['result']


def _conditions(rubric):
    return {c['id']: c for i in rubric['indicators'] for c in i['conditions']}


def _practice(condition):
    """The reader's words for one practice: its short label, the sentence that stands alone, its completion line."""
    from apps.scoring.capability.next_steps import done_when
    from apps.scoring.capability.presentation import practice_label
    label, looked_for = practice_label(condition['id'], condition.get('text', ''))
    return {'label': label, 'looked_for': looked_for, 'done_when': done_when(condition)}


# ------------------------------------------------------------------ dates

def _add_months(d, months):
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    days = [31, 29 if year % 4 == 0 and (year % 100 or year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return date(year, month, min(d.day, days[month - 1]))


def stage_dates(pace, starts_on):
    """{stage: (phase number from 1, due date)} for the pace's stages: a task is due at the end of its stage's window
    (transformation_plan.PACES: Progressive, foundations by month 4, putting them into practice by month 12)."""
    from apps.scoring.capability.transformation_plan import pace as pace_row
    _, _, _, phases = pace_row(pace)
    return {stage: (n, _add_months(starts_on, last)) for n, (stage, _, last) in enumerate(phases, 1)}


def task_dates(pace, starts_on, tasks):
    """{task id: due date or None} for one goal's tasks, given in task order (Plan-2). The tasks of each stage inside the
    pace share that stage's window: task k of n is due at the end of month first - 1 + ceil(span x k / n), so they are
    spread across the window in order and the last is due when it ends. A stage beyond the pace has no date."""
    from apps.scoring.capability.transformation_plan import pace as pace_row
    _, _, _, phases = pace_row(pace)
    windows = {stage: (first, last) for stage, first, last in phases}
    by_stage = {}
    for t in tasks:
        by_stage.setdefault(t.stage, []).append(t)
    out = {}
    for stage, group in by_stage.items():
        window = windows.get(stage)
        for k, t in enumerate(group, 1):
            if window is None:
                out[t.id] = None
                continue
            first, last = window
            span = last - first + 1
            out[t.id] = _add_months(starts_on, first - 1 + -(-span * k // len(group)))
    return out


def _redate(goal, pace, starts_on):
    """Re-date a goal's tasks still dated by the pace (a date set by hand stays), and the goal when it is."""
    tasks = list(goal.tasks.order_by('order', 'id'))
    dates = task_dates(pace, starts_on, [t for t in tasks if t.stage])
    for t in tasks:
        if t.dated_by_pace and t.stage and t.due_date != dates.get(t.id):
            t.due_date = dates.get(t.id)
            t.save(update_fields=['due_date'])
    if goal.dated_by_pace:
        target = _goal_date(tasks)
        if goal.target_date != target:
            goal.target_date = target
            goal.save(update_fields=['target_date'])


def _goal_date(tasks):
    dates = [t.due_date for t in tasks if t.due_date]
    return max(dates) if dates else None


# ------------------------------------------------------------------ making the plan

def _evidence_line(practice_ids, conditions):
    lines = [_practice(conditions[c])['done_when'] for c in practice_ids if c in conditions]
    return ('Complete when ' + '; and '.join(line.rstrip('.') for line in lines) + '.')[:300] if lines else ''


def _task_fields(task, conditions):
    """The fields of a Task that come from the written plan's task (never the person's: owner, status, dates)."""
    owner = task.get('owner') or {}
    steps = list(task.get('steps') or [])
    return {
        # One layer of how-to (2 Dec 2026): a task with suggested steps keeps them as its how-to; the plan's "how" is
        # their brief (a recommended step's first step is their step 1), so it becomes the detail only where there
        # are no steps.
        'title': (task.get('action') or '')[:300], 'detail': '' if steps else task.get('how') or '',
        'builds_on': (task.get('builds_on') or '')[:200], 'suggested_lead': (owner.get('name') or '')[:200],
        'lead_is_suggested': bool(owner.get('suggested')), 'recommended': bool(task.get('recommended')),
        'written': bool(task.get('written')), 'stage': task['stage'], 'practice_ids': list(task['practice_ids']),
        'steps': steps, 'spending': bool(task.get('spending')),
        'kind': (task.get('kind') or '')[:20], 'scope': (task.get('scope') or '')[:300],
        'practice_id': task['practice_ids'][0] if task['practice_ids'] else '',
        'evidence_due': _evidence_line(task['practice_ids'], conditions)}


def _add_task(goal, task, conditions, order):
    """A task from the written plan; dated afterwards with the rest of its goal (_redate)."""
    return Task.objects.create(initiative=goal, order=order, dated_by_pace=True, **_task_fields(task, conditions))


def _add_goal(plan, pillar_code, written, conditions):
    from apps.scoring.capability import glossary
    number, name = glossary.pillar_numbers().get(pillar_code), glossary.pillars().get(pillar_code, pillar_code)
    practice_ids = [c for t in written['tasks'] for c in t['practice_ids']]
    goal = Initiative.objects.create(
        readiness_plan=plan, goal_key=pillar_code, title=f'Pillar {number}: {name}'[:300],
        aims=written.get('aims') or {}, practice_ids=practice_ids, phase=number, dated_by_pace=True)
    for n, t in enumerate(written['tasks']):
        _add_task(goal, t, conditions, n)
    _redate(goal, plan.pace, plan.starts_on)
    return goal


def _audit(user, action, obj, after=None):
    from apps.benchmarks.models import SourceAuditEvent
    SourceAuditEvent.objects.create(actor=user.email if user else 'automatic', action=action,
                                    object_type=type(obj).__name__, object_id=str(obj.pk), after=after)


def ensure_plan(sprint, user=None, pace=None):
    """The sprint's plan, made from its published result's written transformation plan the first time it is asked
    for (with `pace`, else Progressive). None when nothing is published or the plan has not been written yet."""
    existing = ReadinessPlan.objects.filter(sprint=sprint).first()
    if existing is not None:
        return existing
    published = _published(sprint.pk)
    if published is None:
        return None
    run_id = published[0]
    from apps.scoring.capability.transformation_plan import stored
    written_row, written = stored(run_id)
    found = _assessment(run_id) if written else None
    if found is None:
        return None
    conditions = _conditions(found[0])
    starts_on = timezone.localdate()
    pace = pace if pace in PACES else ReadinessPlan.Pace.PROGRESSIVE
    try:
        with transaction.atomic():
            by = user if user and user.is_authenticated else None
            plan = ReadinessPlan.objects.create(sprint=sprint, source_run_id=run_id, starts_on=starts_on, pace=pace,
                                                created_by=by, pace_chosen_at=timezone.now(), pace_chosen_by=by,
                                                written_plan_id=str(written_row.pk))
            goals = 0
            for code, pillar in (written.get('pillars') or {}).items():
                if pillar.get('tasks'):
                    _add_goal(plan, code, pillar, conditions)
                    goals += 1
            _audit(user, 'readiness_plan.created', plan, after={'run': run_id, 'goals': goals, 'pace': pace})
    except IntegrityError:   # two people opened it at once: the other request made it
        return ReadinessPlan.objects.get(sprint=sprint)
    return plan


def set_pace(plan, user, pace):
    """Choose the time scale of a plan not yet chosen (a plan made before 3 Dec 2026, or one staff reset): it is
    fixed from now, and due dates count from today. Tasks still dated by the pace move to their stage's new date (none
    beyond the pace); dates set by hand stay. A goal still dated by the pace is due with its last dated task. A chosen
    plan's time scale is never changed here: PaceLocked."""
    if pace not in PACES:
        raise ReadinessPlanError(f'pace must be one of {PACES}.')
    if chosen(plan):
        when = timezone.localtime(plan.pace_chosen_at).strftime('%d %B %Y').lstrip('0')
        raise PaceLocked(f'The time scale was chosen on {when} and stays fixed until the next assessment. If it was '
                         'chosen by mistake, ask InGage to reset it.')
    with transaction.atomic():
        before = plan.pace
        plan.pace = pace
        plan.starts_on = timezone.localdate()
        plan.pace_chosen_at = timezone.now()
        plan.pace_chosen_by = user if user and user.is_authenticated else None
        plan.save(update_fields=['pace', 'starts_on', 'pace_chosen_at', 'pace_chosen_by', 'updated_at'])
        for goal in plan.goals.all():
            _redate(goal, pace, plan.starts_on)
        _audit(user, 'readiness_plan.pace', plan, after={'from': before, 'to': pace, 'starts_on': str(plan.starts_on)})
    return plan


def reset_pace(plan, user):
    """InGage staff: undo a time scale chosen by mistake, so the college can choose again. Nothing else changes: the
    goals, tasks, owners and statuses stay; the dates move when the time scale is chosen again."""
    if not is_staff(user):
        raise ReadinessPlanError('Only InGage staff can reset the time scale.')
    if not chosen(plan):
        return plan
    with transaction.atomic():
        before = {'pace': plan.pace, 'chosen_at': plan.pace_chosen_at.isoformat(),
                  'chosen_by': str(plan.pace_chosen_by_id or '')}
        plan.pace_chosen_at = None
        plan.pace_chosen_by = None
        plan.save(update_fields=['pace_chosen_at', 'pace_chosen_by', 'updated_at'])
        _audit(user, 'readiness_plan.pace_reset', plan, after=before)
    return plan


def refresh(plan, user):
    """Staff: add what the newest published result's written plan has and this plan lacks (a pillar, or a task for a
    practice no task here covers), without touching anything already in the plan. Returns what was added."""
    published = _published(plan.sprint_id)
    if published is None:
        raise ReadinessPlanError('Nothing is published for this assessment.')
    written = _written(published[0])
    if written is None:
        raise ReadinessPlanError('The plan for the newest result has not been written yet: open a duration on '
                                 '"Choose a pace" first.')
    found = _assessment(published[0])
    if found is None:
        raise ReadinessPlanError('The published result cannot be read.')
    conditions = _conditions(found[0])
    added = {'goals': 0, 'tasks': 0}
    with transaction.atomic():
        have = {g.goal_key: g for g in plan.goals.prefetch_related('tasks') if g.goal_key}
        for code, pillar in (written.get('pillars') or {}).items():
            if not pillar.get('tasks'):
                continue
            goal = have.get(code)
            if goal is None:
                _add_goal(plan, code, pillar, conditions)
                added['goals'] += 1
                continue
            covered = {c for t in goal.tasks.all() for c in (t.practice_ids or [t.practice_id]) if c}
            order = goal.tasks.count()
            new_ids = []
            for task in pillar['tasks']:
                if set(task['practice_ids']) - covered:
                    _add_task(goal, task, conditions, order)
                    order += 1
                    added['tasks'] += 1
                    new_ids += [c for c in task['practice_ids'] if c not in covered and c not in new_ids]
            if new_ids:
                goal.practice_ids = list(goal.practice_ids) + [c for c in new_ids if c not in goal.practice_ids]
                goal.save(update_fields=['practice_ids'])
                _redate(goal, plan.pace, plan.starts_on)
        _audit(user, 'readiness_plan.refreshed', plan, after={'run': published[0], **added})
    return added


def _hand_edits(tasks):
    """{task id: set of fields a person changed} from the audit log (plan.update_task writes one event per change)."""
    from apps.benchmarks.models import SourceAuditEvent
    out = {}
    rows = SourceAuditEvent.objects.filter(action='assessment.task_updated',
                                           object_id__in=[str(t.id) for t in tasks]).values_list('object_id', 'after')
    for object_id, after in rows:
        out.setdefault(object_id, set()).update((after or {}).keys())
    return out


def _untouched(task, edits):
    """A task nobody has worked on: still planned, no owner, its date the pace's, nothing changed by hand."""
    return (task.status == Initiative.Status.PLANNED and not task.owner and task.dated_by_pace
            and not edits.get(str(task.id)))


def _best_match(task, candidates):
    """The unused existing task covering most of this written task's practices (the earliest on a tie), or None."""
    wanted = set(task['practice_ids'])
    scored = [(len(wanted & set(t.practice_ids or [])), -n, t) for n, t in enumerate(candidates)]
    scored = [x for x in scored if x[0] > 0]
    return max(scored, key=lambda x: (x[0], x[1]))[2] if scored else None


#: Fields a person can change on a task (plan.TASK_FIELDS) that a sync keeps when they were changed by hand.
KEPT_WHEN_EDITED = ('title', 'evidence_due')


def sync(plan, user=None):
    """Bring the goals and tasks in line with the newest written plan of their source run (Plan-1). Returns True when
    anything was brought in line. Idempotent; the plan row is locked so two readers cannot both apply it.

    Each written task, in the plan's order, takes the existing task of its pillar that covers most of its practices
    (else a new one) and gets the plan's text, practices, stage and order. Kept: owner, status, a due date set by hand,
    and a title or evidence line a person changed. Existing tasks the new text no longer has are deleted when nobody
    touched them, and otherwise kept after the plan's tasks. Tasks a person added (no practices) are never touched.
    A pillar that no longer has tasks loses its goal only when none of its tasks was touched."""
    from apps.scoring.capability.transformation_plan import stored
    row, written = stored(str(plan.source_run_id))
    if row is None or plan.written_plan_id == str(row.pk):
        return False
    found = _assessment(str(plan.source_run_id))
    if found is None:
        return False
    conditions = _conditions(found[0])
    with transaction.atomic():
        plan = ReadinessPlan.objects.select_for_update().get(pk=plan.pk)
        if plan.written_plan_id == str(row.pk):
            return False
        goals = {g.goal_key: g for g in plan.goals.all() if g.goal_key}
        counts = {'tasks_updated': 0, 'tasks_added': 0, 'tasks_removed': 0, 'goals_added': 0, 'goals_removed': 0}
        for code, pillar in (written.get('pillars') or {}).items():
            if not pillar.get('tasks'):
                continue
            goal = goals.pop(code, None)
            if goal is None:
                _add_goal(plan, code, pillar, conditions)
                counts['goals_added'] += 1
                continue
            goal.aims = pillar.get('aims') or {}
            goal.practice_ids = [c for t in pillar['tasks'] for c in t['practice_ids']]
            goal.save(update_fields=['aims', 'practice_ids'])
            existing = [t for t in goal.tasks.order_by('order', 'id') if t.practice_ids or t.practice_id]
            added_by_hand = [t for t in goal.tasks.order_by('order', 'id') if not (t.practice_ids or t.practice_id)]
            edits = _hand_edits(existing)
            unused = list(existing)
            for n, task in enumerate(pillar['tasks']):
                match = _best_match(task, unused)
                if match is None:
                    _add_task(goal, task, conditions, n)
                    counts['tasks_added'] += 1
                    continue
                unused.remove(match)
                kept = edits.get(str(match.id), set())
                for field, value in _task_fields(task, conditions).items():
                    if field not in kept or field not in KEPT_WHEN_EDITED:
                        setattr(match, field, value)
                match.order = n
                match.save()
                counts['tasks_updated'] += 1
            order = len(pillar['tasks'])
            for t in unused:
                if _untouched(t, edits):
                    t.delete()
                    counts['tasks_removed'] += 1
                else:
                    t.order = order
                    t.save(update_fields=['order'])
                    order += 1
            for t in added_by_hand:
                t.order = order
                t.save(update_fields=['order'])
                order += 1
            _redate(goal, plan.pace, plan.starts_on)
        for goal in goals.values():   # pillars the new text has no tasks for
            tasks = list(goal.tasks.all())
            edits = _hand_edits(tasks)
            if goal.status == Initiative.Status.PLANNED and not goal.owner and all(_untouched(t, edits) for t in tasks):
                goal.delete()
                counts['goals_removed'] += 1
        before = plan.written_plan_id
        plan.written_plan_id = str(row.pk)
        plan.save(update_fields=['written_plan_id', 'updated_at'])
        _audit(user, 'readiness_plan.synced', plan, after={'from': before, 'to': str(row.pk), 'version': row.version,
                                                           **counts})
    return True


# ------------------------------------------------------------------ what the screen reads

def _spell_tasks(aims, tasks):
    """Abbreviations spelled out where first used in a pillar's goal, as on the plan page (spell_out_pillar)."""
    from apps.scoring.capability.transformation_plan import spell_out_pillar
    from apps.scoring.capability.transformation_plan import add_order
    shaped = [{'action': t['title'], 'how': t['detail'], 'builds_on': t['builds_on'], 'scope': t.get('scope') or '',
               'owner': {'name': t['suggested_lead']}, 'steps': t['steps'], 'stage': t.get('stage'),
               'practice_ids': t.get('practice_ids') or []} for t in tasks]
    spell_out_pillar(aims, shaped)
    add_order(shaped)
    for t, out in zip(tasks, shaped):
        t['title'], t['detail'], t['builds_on'] = out['action'], out['how'], out['builds_on']
        t['suggested_lead'], t['steps'], t['scope'] = out['owner']['name'], out['steps'], out['scope']
        t['after'] = out['after']


def _credits(found):
    """{practice id: credit} from an _assessment() tuple, or None when the run could not be read."""
    from apps.scoring.capability.next_steps import credit_of
    if found is None:
        return None
    return {r['condition_id']: credit_of(r) for r in found[1]}


def _status(credit):
    if credit is None:
        return 'unknown'
    return 'shown' if credit >= 1 else 'partly' if credit > 0 else 'not_shown'


def _task(t, today, in_pace):
    from apps.scoring.capability.transformation_plan import PHASE_NAMES
    from apps.scoring.capability.presentation import follows
    return {'id': str(t.id), 'title': t.title, 'detail': t.detail, 'builds_on': follows(t.builds_on),
            'suggested_lead': t.suggested_lead, 'lead_is_suggested': t.lead_is_suggested,
            'recommended': t.recommended, 'written': t.written, 'stage': t.stage or None,
            'steps': list(t.steps or []), 'spending': t.spending, 'kind': t.kind, 'scope': t.scope,
            'phase': PHASE_NAMES.get(t.stage) if t.stage else None,
            'later': bool(t.stage) and t.stage not in in_pace and t.due_date is None,
            'owner': t.owner, 'due_date': t.due_date, 'status': t.status,
            'status_label': STATUS_LABELS.get(t.status, t.status), 'evidence_due': t.evidence_due,
            'practice_ids': list(t.practice_ids or ([t.practice_id] if t.practice_id else [])),
            'dated_by_pace': t.dated_by_pace,
            'overdue': t.status != Initiative.Status.COMPLETE and t.due_date is not None and t.due_date < today}


def payload(sprint, user):
    """Everything the Goals and tasks screen shows, or {'has_plan': False, ...} with the reason. Reading never makes
    the plan: choosing a time scale does (ensure_plan, from PATCH)."""
    from apps.scoring.capability.transformation_plan import PACES as PLAN_PACES, PHASE_NAMES
    published = _published(sprint.pk)
    plan = ReadinessPlan.objects.filter(sprint=sprint).first()
    base = {'sprint': str(sprint.pk), 'editable': can_edit(user), 'staff': is_staff(user),
            'paces': [{'name': n, 'duration': label, 'phases': [{'stage': s, 'name': PHASE_NAMES[s], 'from': a, 'to': b}
                                                                 for s, a, b in phases]}
                      for n, label, _, phases in PLAN_PACES]}
    if plan is not None and not chosen(plan):
        # Made before 3 Dec 2026 without a recorded choice, or reset by staff: shown once a time scale is chosen.
        return {**base, 'has_plan': False, 'reason': 'not_chosen',
                'published_run_id': published[0] if published else None}
    if plan is not None:
        # Plan-1 (4 Dec 2026): the goals and tasks follow the plan page's text when it has been rewritten.
        sync(plan, user)
    if plan is None:
        reason = ('not_published' if published is None else
                  'not_written' if _written(published[0]) is None else
                  'not_chosen' if _assessment(published[0]) is not None else 'unreadable')
        return {**base, 'has_plan': False, 'reason': reason,
                'published_run_id': published[0] if published else None}

    from apps.scoring.capability import publication
    source_stage, _ = publication._stage_of(plan.source_run_id)
    measured = published[0] if published else None
    read = {}   # each run's stored result is read once per request (about 1 MB each)

    def assessment(run_id):
        if run_id not in read:
            read[run_id] = _assessment(run_id)
        return read[run_id]

    source = assessment(str(plan.source_run_id))
    credits = _credits(assessment(measured)) if measured else None
    start_credits = _credits(source) or {}
    conditions = _conditions(source[0]) if source else {}
    today = timezone.localdate()
    in_pace = set(stage_dates(plan.pace, plan.starts_on))

    goals = list(plan.goals.prefetch_related('tasks').order_by('phase', 'goal_key'))
    # Where each dimension stands, measured against the newest published result (the plan's own when none newer).
    from apps.scoring.capability.transformation_plan import standing
    stands = standing(source[0], credits if credits is not None else start_credits) if source else {}
    rows = []
    for g in goals:
        practices = []
        for cid in g.practice_ids:
            words = _practice(conditions[cid]) if cid in conditions else {'label': cid, 'looked_for': '', 'done_when': ''}
            practices.append({'id': cid, **words,
                              'status': _status(credits.get(cid) if credits is not None else None),
                              'status_at_start': _status(start_credits.get(cid))})
        tasks = []
        for t in g.tasks.all():
            row = _task(t, today, in_pace)
            # What completes it, read now from the practices (never the stored line, cut at 300 characters).
            row['completes'] = [{'id': c, 'label': _practice(conditions[c])['label'],
                                 'done_when': _practice(conditions[c])['done_when']}
                                for c in row['practice_ids'] if c in conditions]
            tasks.append(row)
        # The aims of the chosen time scale's stages only, as on the plan page.
        aims = [{'stage': s, 'phase': PHASE_NAMES[s], 'text': (g.aims or {}).get(s)}
                for s in ('F', 'A', 'O') if (g.aims or {}).get(s) and s in in_pace]
        _spell_tasks(aims, tasks)
        rows.append({
            'id': str(g.id), 'number': g.phase, 'goal_key': g.goal_key, 'title': g.title,
            'aims': aims,
            'owner': g.owner, 'status': g.status, 'status_label': STATUS_LABELS.get(g.status, g.status),
            'target_date': g.target_date, 'dated_by_pace': g.dated_by_pace,
            'practices': practices, 'practices_shown': sum(p['status'] == 'shown' for p in practices),
            'dimensions': stands.get(g.goal_key, []),
            'overdue': g.status != Initiative.Status.COMPLETE and g.target_date is not None and g.target_date < today,
            'tasks': tasks})
    now = [t for r in rows for t in r['tasks'] if not t['later']]
    all_practices = [p for r in rows for p in r['practices']]
    who = plan.pace_chosen_by
    return {**base, 'has_plan': True, 'id': str(plan.id), 'pace': plan.pace, 'starts_on': plan.starts_on,
            'chosen_at': plan.pace_chosen_at,
            'chosen_by': (who.get_full_name() or who.email) if who else '',
            'made_automatically': plan.created_by_id is None,
            'source': {'run_id': str(plan.source_run_id), 'stage': source_stage},
            'measured_against': ({'run_id': measured, 'stage': published[1], 'published_at': published[2]}
                                 if measured else None),
            'newer_result': bool(measured) and measured != str(plan.source_run_id),
            'goals': rows,
            'summary': {'goals': len(rows), 'goals_open': sum(r['status'] != Initiative.Status.COMPLETE for r in rows),
                        'tasks': len(now), 'tasks_done': sum(t['status'] == Initiative.Status.COMPLETE for t in now),
                        'tasks_overdue': sum(t['overdue'] for t in now),
                        'tasks_later': sum(1 for r in rows for t in r['tasks'] if t['later']),
                        'practices': len(all_practices),
                        'practices_shown': sum(p['status'] == 'shown' for p in all_practices),
                        'practices_partly': sum(p['status'] == 'partly' for p in all_practices)}}
