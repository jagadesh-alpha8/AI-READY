"""A college's working plan from its published AI readiness result: goals, tasks, owners, dates and progress.

Why it exists (2 Dec 2026). Goals & Tasks was fed only by the benchmark assessment (plan.py), a separate staff-run
cycle that no college on live had been through, so the screen was empty while the readiness pathway showed six
foundation goals with no way to act on them. This plan joins the two.

How it is made
- From the sprint's published result (capability/publication.py), never an unpublished run: the college sees the
  same result the plan is built on.
- Its goals are that result's foundation goals (capability/foundation_plan.py), the goals the "Choose a pace" screen
  shows. The transformation plan itself is unchanged (decided 26 Nov).
- Made automatically the first time anyone opens it once a result is published: nothing waits on staff (27 Nov).
- Each goal gets: its foundation steps as tasks, then one task per practice it asks the college to show ("Put on
  file: ...", with the practice's "Complete when" line as the evidence that task should produce).
- The suggested lead is the role the plan proposes; the owner is the person actually responsible and starts empty.
- Dates follow the chosen pace (Progressive unless changed): a goal is due at the end of its phase, counted from the
  day the plan was made. A date set by hand stays when the pace changes.

How progress is measured
- Work progress: goal and task statuses (Planned, Active, Blocked, Complete), set by the college or staff.
- Evidence progress: a practice counts as shown only when the sprint's newest published result credits it in full.
  Completing tasks never changes the score or marks a practice shown; a new assessment that reads the records does.
"""
import math
import re
from datetime import date

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import User

from .models import Initiative, ReadinessPlan, Task

STATUS_LABELS = dict(Initiative.Status.choices)
PACES = [p for p, _ in ReadinessPlan.Pace.choices]


class ReadinessPlanError(Exception):
    pass


def can_edit(user):
    """Staff and the college's coordinator; the same roles that may change a benchmark plan (views_plan)."""
    return user.role in {User.Role.SUPER_ADMIN, User.Role.CONSULTANT, User.Role.IQAC_COORDINATOR}


def is_staff(user):
    return user.role in User.CROSS_INSTITUTION_ROLES


# ------------------------------------------------------------------ the published result and its goals

def _published(sprint_id):
    """(run id, stage, published at) of the sprint's published result, or None."""
    from apps.scoring.capability import publication
    row = publication.current(sprint_id)
    if row is None or row.run_id is None:
        return None
    stage, _ = publication._stage_of(row.run_id)
    return str(row.run_id), stage, row.created_at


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


def _foundation(run_id):
    from apps.scoring.capability.foundation_plan import build_foundation_plan
    found = _assessment(run_id)
    if found is None:
        return None, None
    rubric, records, result = found
    return build_foundation_plan(rubric, records, result), rubric


def _conditions(rubric):
    return {c['id']: c for i in rubric['indicators'] for c in i['conditions']}


def _lower_first(text):
    text = (text or '').strip()
    return text[0].lower() + text[1:] if text and not text[:2].isupper() else text


def _practice(condition):
    """The reader's words for one practice: its short label, the sentence that stands alone, its completion line."""
    from apps.scoring.capability.next_steps import done_when
    from apps.scoring.capability.presentation import practice_label
    label, looked_for = practice_label(condition['id'], condition.get('text', ''))
    return {'label': label, 'looked_for': looked_for, 'done_when': done_when(condition)}


def _role(text):
    return re.sub(r'\s*\(suggested\)$', '', text or '').strip()


# ------------------------------------------------------------------ dates

def _add_months(d, months):
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    days = [31, 29 if year % 4 == 0 and (year % 100 or year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return date(year, month, min(d.day, days[month - 1]))


def _upper_months(pace):
    from apps.scoring.capability.foundation_plan import ORDERS
    duration = next(d for n, d, _ in ORDERS if n == pace)
    return int(re.findall(r'\d+', duration)[-1])


def phase_dates(pace, keys, starts_on):
    """{goal key: (phase number from 1, due date)} for the goals in `keys`: a goal is due at the end of its phase,
    the pace's longest duration shared evenly across its phases (Progressive, five phases over 12 months: months
    3, 5, 8, 10 and 12)."""
    from apps.scoring.capability.foundation_plan import pace_batches
    batches = pace_batches(pace, set(keys))
    upper = _upper_months(pace)
    out = {}
    for i, batch in enumerate(batches):
        due = _add_months(starts_on, math.ceil(upper * (i + 1) / len(batches)))
        for key in batch:
            out[key] = (i + 1, due)
    return out


# ------------------------------------------------------------------ making the plan

def _goal_tasks(goal, conditions):
    """(title, evidence due, practice id) for each task of a foundation goal: its steps, then one per practice."""
    tasks = [(step, '', '') for step in goal.get('improvement_steps') or []]
    for cid in goal['target_condition_ids']:
        words = _practice(conditions[cid])
        tasks.append((f"Put on file: {_lower_first(words['label'])}",
                      f"Complete when {words['done_when']}"[:300], cid))
    return tasks


def _add_goal(plan, goal, conditions, dates):
    phase, due = dates.get(goal['id'], (None, None))
    lines = [_practice(conditions[cid])['done_when'] for cid in goal['target_condition_ids']]
    ini = Initiative.objects.create(
        readiness_plan=plan, goal_key=goal['id'], title=goal['title'][:300],
        expected_evidence='; '.join(lines)[:2000], practice_ids=list(goal['target_condition_ids']),
        suggested_lead=_role(goal.get('suggested_role'))[:200], depends_on=list(goal.get('depends_on') or []),
        phase=phase, target_date=due, dated_by_pace=due is not None)
    for order, (title, evidence, cid) in enumerate(_goal_tasks(goal, conditions)):
        Task.objects.create(initiative=ini, title=title[:300], evidence_due=evidence, practice_id=cid, order=order,
                            due_date=due, dated_by_pace=due is not None)
    return ini


def _audit(user, action, obj, after=None):
    from apps.benchmarks.models import SourceAuditEvent
    SourceAuditEvent.objects.create(actor=user.email if user else 'automatic', action=action,
                                    object_type=type(obj).__name__, object_id=str(obj.pk), after=after)


def ensure_plan(sprint, user=None):
    """The sprint's plan, made from its published result the first time it is asked for. None when nothing is
    published yet (or the published result cannot be read)."""
    existing = ReadinessPlan.objects.filter(sprint=sprint).first()
    if existing is not None:
        return existing
    published = _published(sprint.pk)
    if published is None:
        return None
    run_id = published[0]
    foundation, rubric = _foundation(run_id)
    if foundation is None:
        return None
    conditions = _conditions(rubric)
    starts_on = timezone.localdate()
    try:
        with transaction.atomic():
            plan = ReadinessPlan.objects.create(sprint=sprint, source_run_id=run_id, starts_on=starts_on,
                                                created_by=None)
            dates = phase_dates(plan.pace, [g['id'] for g in foundation['goals']], starts_on)
            for goal in foundation['goals']:
                _add_goal(plan, goal, conditions, dates)
            _audit(user, 'readiness_plan.created', plan,
                   after={'run': run_id, 'goals': len(foundation['goals']), 'pace': plan.pace})
    except IntegrityError:   # two people opened it at once: the other request made it
        return ReadinessPlan.objects.get(sprint=sprint)
    return plan


def set_pace(plan, user, pace):
    """Choose a pace: goals and tasks still dated by the pace move to the new phase dates; hand-set dates stay."""
    if pace not in PACES:
        raise ReadinessPlanError(f'pace must be one of {PACES}.')
    if pace == plan.pace:
        return plan
    with transaction.atomic():
        before = plan.pace
        plan.pace = pace
        plan.save(update_fields=['pace', 'updated_at'])
        goals = list(plan.goals.all())
        dates = phase_dates(pace, [g.goal_key for g in goals if g.goal_key], plan.starts_on)
        for goal in goals:
            if goal.goal_key not in dates:
                continue
            phase, due = dates[goal.goal_key]
            goal.phase = phase
            fields = ['phase']
            if goal.dated_by_pace:
                goal.target_date = due
                fields.append('target_date')
            goal.save(update_fields=fields)
            goal.tasks.filter(dated_by_pace=True).update(due_date=due)
        _audit(user, 'readiness_plan.pace', plan, after={'from': before, 'to': pace})
    return plan


def refresh(plan, user):
    """Staff: add what the newest published result asks for and the plan lacks (a goal, or a practice in a goal),
    without touching anything already in the plan. Returns what was added."""
    published = _published(plan.sprint_id)
    if published is None:
        raise ReadinessPlanError('Nothing is published for this assessment.')
    foundation, rubric = _foundation(published[0])
    if foundation is None:
        raise ReadinessPlanError('The published result cannot be read.')
    conditions = _conditions(rubric)
    added = {'goals': 0, 'practices': 0}
    with transaction.atomic():
        have = {g.goal_key: g for g in plan.goals.all() if g.goal_key}
        keys = list(have) + [g['id'] for g in foundation['goals'] if g['id'] not in have]
        dates = phase_dates(plan.pace, keys, plan.starts_on)
        for goal in foundation['goals']:
            ini = have.get(goal['id'])
            if ini is None:
                _add_goal(plan, goal, conditions, dates)
                added['goals'] += 1
                continue
            new = [cid for cid in goal['target_condition_ids'] if cid not in ini.practice_ids]
            if not new:
                continue
            ini.practice_ids = ini.practice_ids + new
            ini.save(update_fields=['practice_ids'])
            order = ini.tasks.count()
            for cid in new:
                words = _practice(conditions[cid])
                Task.objects.create(initiative=ini, title=f"Put on file: {_lower_first(words['label'])}"[:300],
                                    evidence_due=f"Complete when {words['done_when']}"[:300], practice_id=cid,
                                    order=order, due_date=ini.target_date, dated_by_pace=ini.dated_by_pace)
                order += 1
            added['practices'] += len(new)
        _audit(user, 'readiness_plan.refreshed', plan, after={'run': published[0], **added})
    return added


# ------------------------------------------------------------------ what the screen reads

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


def _task(t, today):
    return {'id': str(t.id), 'title': t.title, 'owner': t.owner, 'due_date': t.due_date, 'status': t.status,
            'status_label': STATUS_LABELS.get(t.status, t.status), 'evidence_due': t.evidence_due,
            'practice_id': t.practice_id or None, 'dated_by_pace': t.dated_by_pace,
            'overdue': t.status != Initiative.Status.COMPLETE and t.due_date is not None and t.due_date < today}


def payload(sprint, user):
    """Everything the Goals and tasks screen shows, or {'has_plan': False, ...} with the reason."""
    from apps.scoring.capability.foundation_plan import ORDERS
    published = _published(sprint.pk)
    plan = ensure_plan(sprint, user)
    base = {'sprint': str(sprint.pk), 'editable': can_edit(user), 'staff': is_staff(user),
            'paces': [{'name': n, 'duration': d} for n, d, _ in ORDERS]}
    if plan is None:
        reason = 'not_published' if published is None else 'unreadable'
        return {**base, 'has_plan': False, 'reason': reason}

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

    goals = list(plan.goals.prefetch_related('tasks').order_by('phase', 'target_date', 'title'))
    titles = {g.goal_key: g.title for g in goals}
    rows = []
    for number, g in enumerate(goals, 1):
        practices = []
        for cid in g.practice_ids:
            words = _practice(conditions[cid]) if cid in conditions else {'label': cid, 'looked_for': '', 'done_when': ''}
            practices.append({'id': cid, **words,
                              'status': _status(credits.get(cid) if credits is not None else None),
                              'status_at_start': _status(start_credits.get(cid))})
        tasks = [_task(t, today) for t in g.tasks.all()]
        rows.append({
            'id': str(g.id), 'number': number, 'goal_key': g.goal_key, 'title': g.title,
            'suggested_lead': g.suggested_lead, 'owner': g.owner, 'status': g.status,
            'status_label': STATUS_LABELS.get(g.status, g.status), 'target_date': g.target_date, 'phase': g.phase,
            'dated_by_pace': g.dated_by_pace, 'depends_on': [titles[k] for k in g.depends_on if k in titles],
            'expected_evidence': g.expected_evidence, 'practices': practices,
            'practices_shown': sum(p['status'] == 'shown' for p in practices),
            'overdue': g.status != Initiative.Status.COMPLETE and g.target_date is not None and g.target_date < today,
            'tasks': tasks})
    all_tasks = [t for r in rows for t in r['tasks']]
    all_practices = [p for r in rows for p in r['practices']]
    return {**base, 'has_plan': True, 'id': str(plan.id), 'pace': plan.pace, 'starts_on': plan.starts_on,
            'made_automatically': plan.created_by_id is None,
            'source': {'run_id': str(plan.source_run_id), 'stage': source_stage},
            'measured_against': ({'run_id': measured, 'stage': published[1], 'published_at': published[2]}
                                 if measured else None),
            'newer_result': bool(measured) and measured != str(plan.source_run_id),
            'goals': rows,
            'summary': {'goals': len(rows), 'goals_open': sum(r['status'] != Initiative.Status.COMPLETE for r in rows),
                        'tasks': len(all_tasks), 'tasks_done': sum(t['status'] == Initiative.Status.COMPLETE for t in all_tasks),
                        'tasks_overdue': sum(t['overdue'] for t in all_tasks),
                        'practices': len(all_practices),
                        'practices_shown': sum(p['status'] == 'shown' for p in all_practices),
                        'practices_partly': sum(p['status'] == 'partly' for p in all_practices)}}
