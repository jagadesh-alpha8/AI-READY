"""The transformation plan and Goals and tasks on the product's own flow: a real run with the stand-in model, published
by staff, a plan explicitly requested by staff, then Goals and tasks.
(scoring/capability/transformation_plan.py, transformation_views.py; assessments/readiness_plan.py)"""
from copy import deepcopy
from datetime import date, timedelta
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from apps.scoring import test_product_flow as flow
from apps.scoring.models import CapabilityExecution, CapabilityTransformationPlan, SecondLayerJob
from apps.scoring.tasks import run_capability_assessment

from .models import Initiative, ReadinessPlan, Task
from .readiness_plan import _add_months, stage_dates


@override_settings(**flow.SETTINGS)
class TransformationPlanFlowTests(APITestCase):
    publication_rules = True   # the real publication rule: a college sees only what is published
    setUp_flow = flow.ProductFlowTests.setUp
    for _name in ('model', 'service', 'post', 'run_queued', 'document'):
        locals()[_name] = getattr(flow.ProductFlowTests, _name)
    for _name in [n for n in dir(flow.ProductFlowTests) if n.startswith('reply_')]:
        locals()[_name] = getattr(flow.ProductFlowTests, _name)
    del _name

    def setUp(self):
        self.setUp_flow()
        from apps.accounts.models import User
        from apps.institutions.models import Institution
        self.staff = User.objects.create_user(username='consultant', email='consultant@example.com',
                                              role=User.Role.CONSULTANT)
        self.staff_client = APIClient()
        self.staff_client.force_authenticate(self.staff)
        self.operator = self.staff_client   # starting runs and jobs is staff's (workflow audit, finding 2)
        other = Institution.objects.create(name='Another college')
        self.outsider = APIClient()
        self.outsider.force_authenticate(User.objects.create_user(
            username='other', email='other@example.com', role=User.Role.IQAC_COORDINATOR, institution=other))
        self.goals_url = f'/api/v1/assessments/sprints/{self.sprint.pk}/readiness-plan'

    # ------------------------------------------------------------------ helpers

    def assess(self, key='provisional'):
        with patch('apps.scoring.capability.execution.dispatch'):
            with self.captureOnCommitCallbacks(execute=True):
                started = self.staff_client.post(self.base, {'population': 'All faculty and students',
                                                       'reference_period': '2024-25'}, format='json',
                                           HTTP_IDEMPOTENCY_KEY=key)
        self.assertEqual(started.status_code, 202, started.data)
        execution = CapabilityExecution.objects.get(run_id=started.data['id'])
        with patch('apps.scoring.tasks.get_ai_service', return_value=self.service()), patch(
                'apps.scoring.tasks.get_router_pool', return_value=None):
            run_capability_assessment.run(str(execution.run_id), str(execution.task_id))
        execution.refresh_from_db()
        self.assertEqual(execution.status, 'completed')
        return execution.run

    def publish(self, run):
        response = self.staff_client.post(f'{self.base}/publication', {'run_id': str(run.pk)}, format='json')
        self.assertEqual(response.status_code, 200, response.data)

    def plan_url(self, run, pace=None):
        return f'{self.base}/{run.pk}/transformation-plan' + (f'?pace={pace}' if pace else '')

    def open_duration(self, run, pace='Progressive'):
        """College preview, one staff request, then the college reads the completed plan."""
        first = self.client.get(self.plan_url(run, pace))
        self.assertEqual(first.status_code, 200, first.data)
        self.post(self.plan_url(run, pace), {}, expect=202)
        self.run_queued()
        after = self.client.get(self.plan_url(run, pace))
        self.assertEqual(after.status_code, 200, after.data)
        return first.data, after.data

    def goals(self, client=None):
        response = (client or self.client).get(self.goals_url)
        self.assertEqual(response.status_code, 200, getattr(response, 'data', None))
        return response.data

    def ready(self, pace='Progressive', choose=True):
        """A published result whose plan has been written; with `choose`, its time scale chosen ("Use this pace")."""
        run = self.assess()
        self.publish(run)
        self.open_duration(run, pace)
        if choose:
            r = self.client.patch(self.goals_url, {'pace': pace, 'run_id': str(run.pk)}, format='json')
            self.assertEqual(r.status_code, 200, r.data)
        return run

    # ------------------------------------------------------------------ the plan on "Choose a pace"

    def test_a_duration_shows_its_plan_written_once_for_every_duration(self):
        run = self.assess()
        self.publish(run)
        before, after = self.open_duration(run, 'Progressive')
        # Before writing: the outline the code alone gives, and the three durations with their projections.
        self.assertEqual(before['status'], 'not_started')
        self.assertFalse(before['plan']['written'])
        # Q8 (4 Dec 2026): short, medium and long term, each with its length.
        self.assertEqual([d['label'] for d in before['durations']], ['Short term', 'Medium term', 'Long term'])
        self.assertEqual([d['length'] for d in before['durations']], ['about 6 months', 'about 12 months', 'about 18 months'])
        scores = [d['projection']['score'] for d in before['durations'][:2]]
        self.assertEqual(scores, sorted(scores))
        # 12–18 months takes in every practice: 100 for any college, so it is said in words, never as a number.
        self.assertEqual([d['projection']['every_practice'] for d in before['durations']], [False, False, True])
        self.assertIsNone(before['durations'][2]['projection']['score'])
        # After: written, every pillar in order, only this duration's stages, each task with its months.
        self.assertEqual(after['status'], 'written')
        plan = after['plan']
        self.assertTrue(plan['written'])
        self.assertEqual([p['number'] for p in plan['pillars']], list(range(1, 10)))
        self.assertEqual([ph['stage'] for ph in plan['phases']], ['F', 'A'])
        tasks = [t for p in plan['pillars'] for t in p['tasks']]
        self.assertTrue(tasks)
        self.assertEqual({t['stage'] for t in tasks}, {'F', 'A'})
        # Every task carries its suggested implementation, written by the second request of each pillar.
        # The stand-in words steps from a task's first practice name, so where two tasks of a pillar share that name
        # its steps repeat and the check refuses them: those tasks, and only those, show no steps.
        without = [t for t in tasks if not t['steps']]
        self.assertTrue(all(2 <= len(t['steps']) <= 6 for t in tasks if t['steps']))
        self.assertLess(len(without), len(tasks) / 10)
        payload = CapabilityTransformationPlan.objects.get().payload
        for t in without:   # the recorded reason is the repetition check
            pillar = next(p for p in plan['pillars'] if t in p['tasks'])
            self.assertTrue(any('repeats a step' in e for e in payload['errors'].get(pillar['code'], [])))
        self.assertIn('transformation_steps', self.schemas)
        # Harsha, 2 Dec: each step says what to submit; each task says how it starts and what it comes after;
        # each pillar says where its four dimensions stand.
        self.assertTrue(all(isinstance(s, dict) and s['step'] and 'submit' in s for t in tasks for s in t['steps']))
        self.assertTrue(all('kind' in t and 'scope' in t and isinstance(t['after'], list) for t in tasks))
        self.assertTrue(any(t['after'] for t in tasks if t['stage'] == 'A'))
        # A Stage 1 result: practices where nothing was found are checked first (Harsha, 2 Dec).
        self.assertTrue(any(t['kind'] == 'check_first' and t['written'] for t in tasks), [t['kind'] for t in tasks])
        self.assertTrue(all(len(p['dimensions']) == 4 for p in plan['pillars']))
        for t in tasks:
            self.assertEqual(t['months'], [1, 4] if t['stage'] == 'F' else [5, 12])
            self.assertTrue(t['practices'])
            self.assertFalse(any(c in t['action'] for c in '"“”'))
        self.assertTrue(any(t['written'] for t in tasks))
        self.assertTrue(all(p['aims'] for p in plan['pillars'] if p['tasks']))
        # Every open practice of these stages is in exactly one task.
        covered = [pr['id'] for t in tasks for pr in t['practices']]
        self.assertEqual(len(covered), len(set(covered)))
        self.assertEqual(len(covered), next(d for d in before['durations'] if d['pace'] == 'Progressive')['practices'])
        # Another duration and another click read the same written plan: no new job, no model call.
        calls = len(self.schemas)
        for pace in ('Immediate', 'Gradual', 'Progressive'):
            self.post(self.plan_url(run, pace), {}, expect=202)
            self.assertEqual(self.client.get(self.plan_url(run, pace)).data['status'], 'written')
        self.assertEqual(self.queued, [])
        self.assertEqual(len(self.schemas), calls)
        self.assertEqual(SecondLayerJob.objects.filter(operation='plan').count(), 1)
        # The steps were written first, and each area's first task is its recommended next step, word for word.
        self.assertEqual(SecondLayerJob.objects.filter(operation='next_steps').count(), 1)
        from apps.scoring.capability.next_steps import stored as stored_steps
        _, steps = stored_steps(run.pk, CapabilityTransformationPlan.objects.get().event_id)
        written_actions = {t['action'] for t in steps['actions'].values()}
        recommended = [t for p in plan['pillars'] for t in p['tasks'] if t.get('recommended')]
        self.assertTrue(recommended)
        self.assertTrue(all(t['action'] in written_actions for t in recommended))
        self.assertEqual(CapabilityTransformationPlan.objects.count(), 1)
        gradual = self.client.get(self.plan_url(run, 'Gradual')).data['plan']
        self.assertEqual([ph['stage'] for ph in gradual['phases']], ['F', 'A', 'O'])
        immediate = self.client.get(self.plan_url(run, 'Immediate')).data['plan']
        self.assertEqual({t['stage'] for p in immediate['pillars'] for t in p['tasks']}, {'F'})

    def test_with_writing_switched_off_the_plain_plan_is_stored_at_once(self):
        run = self.assess()
        self.publish(run)
        with override_settings(SECOND_LAYER_JOBS_ENABLED=False):
            self.assertEqual(self.client.get(self.plan_url(run)).data['status'], 'unavailable')
            r = self.staff_client.post(self.plan_url(run, 'Gradual'), {}, format='json')
            self.assertEqual(r.status_code, 202, r.data)
            self.assertEqual(r.data['status'], 'written')
            self.assertTrue(r.data['plan']['written'])
            tasks = [t for p in r.data['plan']['pillars'] for t in p['tasks']]
            self.assertTrue(tasks and not any(t['written'] for t in tasks))   # plain: the practices' own words
        self.assertEqual(SecondLayerJob.objects.filter(operation='plan').count(), 0)

    def test_college_previews_but_cannot_generate_the_plan(self):
        run = self.assess()
        self.assertEqual(self.client.get(self.plan_url(run)).status_code, 403)
        self.assertEqual(self.outsider.get(self.plan_url(run)).status_code, 403)
        self.publish(run)
        self.assertEqual(self.client.get(self.plan_url(run)).status_code, 200)
        self.assertEqual(self.client.get(self.plan_url(run, 'Fast')).status_code, 400)
        for pace in ('Immediate', 'Progressive', 'Gradual'):
            self.assertEqual(self.client.get(self.plan_url(run, pace)).status_code, 200)
            self.assertEqual(self.client.post(self.plan_url(run, pace), {}, format='json').status_code, 403)
        self.assertFalse(SecondLayerJob.objects.filter(run=run, operation__in=['plan', 'next_steps']).exists())
        self.assertFalse(CapabilityTransformationPlan.objects.filter(run=run).exists())

    # ------------------------------------------------------------------ Download plan (the plan as a PDF)

    def pdf_url(self, run, pace):
        return f'{self.base}/{run.pk}/transformation-plan/pdf?pace={pace}'

    def assert_plan_file(self, response, written=True):
        self.assertEqual(response.status_code, 200, getattr(response, 'data', None))
        self.assertIn('attachment; filename="', response['Content-Disposition'])
        if response['Content-Type'] == 'application/pdf':
            self.assertTrue(response.content.startswith(b'%PDF'))
        else:   # no WeasyPrint on this machine: the page the PDF is made from
            page = response.content.decode()
            self.assertIn('Transformation Plan', page)
            self.assertIn('Exhibit 1', page)
            self.assertEqual('Outline.' in page, not written)
        self.assertEqual(response.has_header('X-Report-Draft'), not written)

    def test_staff_download_the_plan_any_time_a_college_once_its_time_scale_is_chosen(self):
        run = self.assess()
        self.publish(run)
        # Before the plan is written: staff get the outline, marked so; the college nothing.
        self.assert_plan_file(self.staff_client.get(self.pdf_url(run, 'Progressive')), written=False)
        refused = self.client.get(self.pdf_url(run, 'Progressive'))
        self.assertEqual((refused.status_code, refused.data['detail'].code), (403, 'plan_not_chosen'))
        self.open_duration(run, 'Progressive')
        # Written, not chosen yet: still staff only.
        self.assert_plan_file(self.staff_client.get(self.pdf_url(run, 'Gradual')))
        self.assertEqual(self.client.get(self.pdf_url(run, 'Immediate')).status_code, 403)
        # Chosen and fixed: the college may download any of the three time scales.
        r = self.client.patch(self.goals_url, {'pace': 'Progressive', 'run_id': str(run.pk)}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        for pace in ('Immediate', 'Progressive', 'Gradual'):
            self.assert_plan_file(self.client.get(self.pdf_url(run, pace)))
        self.assertEqual(self.client.get(self.pdf_url(run, 'Fast')).status_code, 400)
        self.assertIn(self.outsider.get(self.pdf_url(run, 'Progressive')).status_code, (403, 404))
        # Reading only: nothing is written or charged.
        self.assertEqual(SecondLayerJob.objects.filter(run=run, operation='plan').count(), 1)

    def test_the_plan_file_carries_the_time_scale_and_every_task(self):
        run = self.ready('Gradual')
        response = self.client.get(self.pdf_url(run, 'Gradual') + '&file=html')
        self.assert_plan_file(response)
        page = response.content.decode()
        plan = self.client.get(self.plan_url(run, 'Gradual')).data['plan']
        self.assertIn('The long-term plan', page)
        self.assertIn('The institution’s chosen time scale', page)
        from django.utils.html import escape
        for task in [t for p in plan['pillars'] for t in p['tasks']][:20]:
            self.assertIn(escape(task['action'].rstrip('.')[1:40]), page)

    # ------------------------------------------------------------------ Goals and tasks

    def test_no_goals_until_the_plan_is_written(self):
        run = self.assess()
        data = self.goals()
        self.assertEqual((data['has_plan'], data['reason']), (False, 'not_published'))
        self.publish(run)
        data = self.goals()
        self.assertEqual((data['has_plan'], data['reason']), (False, 'not_written'))
        self.assertEqual(data['published_run_id'], str(run.pk))
        self.assertEqual(self.client.patch(self.goals_url, {'pace': 'Gradual'}, format='json').status_code, 400)
        # Written, but nobody has chosen a time scale: opening a screen never chooses one for the college.
        self.open_duration(run, 'Gradual')
        self.client.get(self.plan_url(run, 'Progressive'))
        data = self.goals()
        self.assertEqual((data['has_plan'], data['reason']), (False, 'not_chosen'))
        self.assertFalse(ReadinessPlan.objects.exists())

    def test_choosing_a_pace_makes_one_goal_per_pillar_from_the_written_plan(self):
        run = self.ready('Gradual', choose=False)
        r = self.client.patch(self.goals_url, {'pace': 'Gradual', 'run_id': str(run.pk)}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        data = r.data
        self.assertTrue(data['has_plan'])
        self.assertEqual(data['pace'], 'Gradual')
        self.assertEqual(data['source']['run_id'], str(run.pk))
        written = CapabilityTransformationPlan.objects.get().payload
        pillars = [code for code, p in written['pillars'].items() if p['tasks']]
        self.assertEqual([g['goal_key'] for g in data['goals']], pillars)
        for goal in data['goals']:
            self.assertTrue(goal['title'].startswith(f"Area {goal['number']}: "))
            source = written['pillars'][goal['goal_key']]
            self.assertEqual([t['title'] for t in goal['tasks']], [t['action'][:300] for t in source['tasks']])
            self.assertEqual(goal['owner'], '')
            for t, source_task in zip(goal['tasks'], source['tasks']):
                self.assertTrue(t['suggested_lead'])
                self.assertEqual(t['owner'], '')
                self.assertTrue(t['evidence_due'].startswith('Complete when '))
                self.assertEqual([c['id'] for c in t['completes']], source_task['practice_ids'])
                self.assertEqual(t['steps'], source_task['steps'])
                self.assertEqual((t['kind'], t['scope']), (source_task.get('kind', ''), source_task.get('scope', '')))
                self.assertIsInstance(t['after'], list)
                self.assertIn('spending', t)
                self.assertTrue(all(c['label'] and c['done_when'] for c in t['completes']))
                self.assertFalse(t['later'])   # Gradual takes in every stage
            self.assertEqual(len(goal['dimensions']), 4)
            self.assertEqual(sorted(p['id'] for p in goal['practices']),
                             sorted(c for t in source['tasks'] for c in t['practice_ids']))
        # No due dates are set for the college (4 Dec 2026): the time scale says what is in the plan, not when.
        self.assertTrue(all(t['due_date'] is None for g in data['goals'] for t in g['tasks']))
        self.assertTrue(all(g['target_date'] is None for g in data['goals']))
        self.assertEqual(data['summary']['tasks_later'], 0)
        # Opening it again makes nothing new.
        self.goals()
        self.assertEqual(ReadinessPlan.objects.count(), 1)

    def test_a_shorter_pace_leaves_later_stages_undated_and_hand_set_dates_stay(self):
        self.ready('Gradual')
        data = self.goals()
        start = date.fromisoformat(str(data['starts_on']))
        tasks = [t for g in data['goals'] for t in g['tasks']]
        pinned = next(t for t in tasks if t['stage'] == 'O')
        when = (start + timedelta(days=45)).isoformat()
        r = self.client.patch(f"/api/v1/assessments/tasks/{pinned['id']}", {'due_date': when}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        # Fixed once chosen: staff reset it, then the college chooses again.
        self.assertEqual(self.staff_client.post(self.goals_url + '/reset').status_code, 200)
        r = self.client.patch(self.goals_url, {'pace': 'Immediate'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        after = {t['id']: t for g in r.data['goals'] for t in g['tasks']}
        for t in after.values():
            if t['id'] == pinned['id']:
                self.assertEqual(str(t['due_date']), when)   # set by hand: kept
                self.assertFalse(t['later'])
            elif t['stage'] == 'F':
                self.assertIsNone(t['due_date'])
                self.assertFalse(t['later'])
            else:
                self.assertIsNone(t['due_date'])
                self.assertTrue(t['later'])
        self.assertGreater(r.data['summary']['tasks_later'], 0)
        self.assertTrue(all(a['stage'] == 'F' for g in r.data['goals'] for a in g['aims']))
        self.assertEqual(self.client.patch(self.goals_url, {'pace': 'Fast'}, format='json').status_code, 400)

    def test_the_time_scale_is_chosen_once_and_fixed_until_staff_reset_it(self):
        self.ready('Progressive')
        data = self.goals()
        self.assertEqual(data['pace'], 'Progressive')
        self.assertTrue(data['chosen_at'])
        self.assertTrue(data['chosen_by'])
        # Fixed: the college can't change it, nor choose the same one again to move its dates.
        for pace in ('Gradual', 'Progressive'):
            r = self.client.patch(self.goals_url, {'pace': pace}, format='json')
            self.assertEqual((r.status_code, r.data['code']), (409, 'pace_locked'))
            self.assertIn('fixed until the next assessment', r.data['detail'])
        self.assertEqual(self.goals()['pace'], 'Progressive')
        # Only staff reset it; the goals and the college's work stay, and are hidden until it is chosen again.
        goal = data['goals'][0]
        self.client.patch(f"/api/v1/assessments/initiatives/{goal['id']}", {'owner': 'Ms Iyer'}, format='json')
        self.assertEqual(self.client.post(self.goals_url + '/reset').status_code, 403)
        r = self.staff_client.post(self.goals_url + '/reset')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((r.data['has_plan'], r.data['reason']), (False, 'not_chosen'))
        stale = ReadinessPlan.objects.get()
        r = self.client.patch(self.goals_url, {'pace': 'Gradual'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['pace'], 'Gradual')
        from .readiness_plan import PaceLocked, set_pace
        with self.assertRaises(PaceLocked):
            set_pace(stale, self.staff, 'Immediate')
        self.assertEqual(ReadinessPlan.objects.get().pace, 'Gradual')
        self.assertEqual(next(g for g in r.data['goals'] if g['id'] == goal['id'])['owner'], 'Ms Iyer')
        self.assertEqual(ReadinessPlan.objects.count(), 1)
        from apps.benchmarks.models import SourceAuditEvent
        self.assertTrue(SourceAuditEvent.objects.filter(action='readiness_plan.pace_reset').exists())

    def test_a_plan_made_before_the_choice_was_recorded_counts_as_not_chosen(self):
        self.ready('Progressive')
        plan = ReadinessPlan.objects.get()
        ReadinessPlan.objects.filter(pk=plan.pk).update(pace_chosen_at=None, pace_chosen_by=None,
                                                        starts_on=date(2026, 11, 1))
        self.assertEqual(self.goals()['reason'], 'not_chosen')
        r = self.client.patch(self.goals_url, {'pace': 'Immediate'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        from django.utils import timezone
        self.assertEqual(str(r.data['starts_on']), str(timezone.localdate()))   # dates count from the day it is chosen

    def test_the_college_runs_the_work_and_only_a_published_assessment_shows_a_practice(self):
        run = self.ready()
        data = self.goals()
        goal = data['goals'][0]
        r = self.client.patch(f"/api/v1/assessments/initiatives/{goal['id']}",
                              {'owner': 'Dr Rao, IQAC', 'status': 'active'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        r = self.client.post(f"/api/v1/assessments/initiatives/{goal['id']}/tasks",
                             {'title': 'Run the faculty session', 'owner': 'Dr Rao', 'due_date': '2027-02-01'},
                             format='json')
        self.assertEqual(r.status_code, 201, r.data)
        for task in Task.objects.filter(initiative_id=goal['id']):
            r = self.client.patch(f'/api/v1/assessments/tasks/{task.pk}', {'status': 'complete'}, format='json')
            self.assertEqual(r.status_code, 200, r.data)
        data = self.goals()
        goal = next(g for g in data['goals'] if g['id'] == goal['id'])
        self.assertEqual(goal['owner'], 'Dr Rao, IQAC')
        self.assertTrue(all(t['status'] == 'complete' for t in goal['tasks']))
        self.assertEqual(goal['practices_shown'], 0)   # tasks done change nothing: only an assessment does

        # A new assessment credits the area's practices and is published: the same plan now shows them.
        self.credited |= {p['id'].rsplit('.', 1)[0] for p in goal['practices']}
        newer = self.assess(key='reassessment')
        self.publish(newer)
        data = self.goals()
        self.assertTrue(data['newer_result'])
        self.assertEqual(data['source']['run_id'], str(run.pk))   # the plan is not remade
        goal = next(g for g in data['goals'] if g['id'] == goal['id'])
        self.assertGreater(goal['practices_shown'], 0)
        self.assertEqual(goal['owner'], 'Dr Rao, IQAC')   # the college's work is kept

    def test_goals_follow_the_plan_page_when_its_text_is_rewritten(self):
        """Plan-1 (walkthrough audit, 4 Dec): Goals and tasks shows the plan page's tasks word for word, also after the
        plan is rewritten, keeping what a person set."""
        run = self.ready('Gradual')
        first = CapabilityTransformationPlan.objects.get()
        plan = ReadinessPlan.objects.get()
        self.assertEqual(plan.written_plan_id, str(first.pk))
        data = self.goals()
        goal = next(g for g in data['goals'] if len(g['tasks']) >= 3)
        owned, done, renamed = goal['tasks'][:3]
        for task, change in ((owned, {'owner': 'Dr Rao'}), (done, {'status': 'complete'}),
                             (renamed, {'title': 'Our own name for this task'})):
            r = self.client.patch(f"/api/v1/assessments/tasks/{task['id']}", change, format='json')
            self.assertEqual(r.status_code, 200, r.data)
        # The run's plan is rewritten (a newer row of the same version, as a text rewrite stores it): new wording
        # everywhere, and one untouched task of another pillar dropped.
        payload = deepcopy(first.payload)
        for code, pillar in payload['pillars'].items():
            for t in pillar['tasks']:
                t['action'] = 'Rewritten: ' + t['action']
        other = next(code for code, p in payload['pillars'].items() if code != goal['goal_key'] and len(p['tasks']) >= 2)
        dropped = payload['pillars'][other]['tasks'].pop()
        second = CapabilityTransformationPlan.objects.create(run=run, event_id=first.event_id, version=first.version,
                                                             model=first.model, payload=payload)
        after = self.goals()
        self.assertEqual(ReadinessPlan.objects.get().written_plan_id, str(second.pk))
        by_id = {t['id']: t for g in after['goals'] for t in g['tasks']}
        self.assertEqual(by_id[owned['id']]['owner'], 'Dr Rao')
        self.assertTrue(by_id[owned['id']]['title'].startswith('Rewritten: '))
        self.assertEqual(by_id[done['id']]['status'], 'complete')
        self.assertEqual(by_id[renamed['id']]['title'], 'Our own name for this task')   # changed by hand: kept
        for g in after['goals']:
            source = payload['pillars'][g['goal_key']]['tasks']
            titles = [t['title'] for t in g['tasks']]
            expected = [t['action'][:300] for t in source]
            if g['goal_key'] == goal['goal_key']:
                expected[2] = 'Our own name for this task'
            self.assertEqual(titles, expected)
        self.assertNotIn(dropped['practice_ids'][0],
                         [c for g in after['goals'] if g['goal_key'] == other for t in g['tasks'] for c in t['practice_ids']])
        # Reading again changes nothing.
        from apps.benchmarks.models import SourceAuditEvent
        self.goals()
        self.assertEqual(SourceAuditEvent.objects.filter(action='readiness_plan.synced').count(), 1)

    def test_a_plan_made_before_the_text_was_recorded_is_brought_in_line_once(self):
        self.ready('Progressive')
        plan = ReadinessPlan.objects.get()
        # As run 890f2b7e's plan stands on live: an older wording, and every task dated by the pace.
        Task.objects.filter(initiative__readiness_plan=plan).update(title='Old wording', due_date=date(2027, 6, 4))
        plan.goals.update(target_date=date(2027, 6, 4))
        ReadinessPlan.objects.filter(pk=plan.pk).update(written_plan_id='')
        data = self.goals()
        self.assertFalse(any(t['title'] == 'Old wording' for g in data['goals'] for t in g['tasks']))
        self.assertTrue(all(t['due_date'] is None for g in data['goals'] for t in g['tasks']))
        self.assertTrue(all(g['target_date'] is None for g in data['goals']))
        self.assertEqual(ReadinessPlan.objects.get().written_plan_id,
                         str(CapabilityTransformationPlan.objects.get().pk))

    def test_access(self):
        self.ready()
        data = self.goals()
        goal, task = data['goals'][0], data['goals'][0]['tasks'][0]
        self.assertEqual(self.outsider.get(self.goals_url).status_code, 403)
        self.assertEqual(self.outsider.patch(f"/api/v1/assessments/initiatives/{goal['id']}", {'owner': 'x'},
                                             format='json').status_code, 403)
        self.assertEqual(self.outsider.patch(f"/api/v1/assessments/tasks/{task['id']}", {'status': 'complete'},
                                             format='json').status_code, 403)
        self.assertEqual(self.outsider.patch(self.goals_url, {'pace': 'Gradual'}, format='json').status_code, 403)
        self.assertEqual(self.client.post(self.goals_url + '/refresh').status_code, 403)
        r = self.staff_client.post(self.goals_url + '/refresh')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['added'], {'goals': 0, 'tasks': 0})
        self.assertTrue(data['editable'])
        self.assertFalse(data['staff'])

    def test_refresh_adds_a_pillar_the_plan_lacks_without_touching_the_rest(self):
        self.ready()
        data = self.goals()
        dropped, kept = data['goals'][-1], data['goals'][0]
        Initiative.objects.filter(pk=dropped['id']).delete()
        self.client.patch(f"/api/v1/assessments/initiatives/{kept['id']}", {'owner': 'Ms Iyer'}, format='json')
        r = self.staff_client.post(self.goals_url + '/refresh')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['added']['goals'], 1)
        self.assertIn(dropped['goal_key'], {g['goal_key'] for g in r.data['goals']})
        self.assertEqual(next(g for g in r.data['goals'] if g['id'] == kept['id'])['owner'], 'Ms Iyer')

    def test_a_time_scale_is_chosen_only_for_the_published_result(self):
        run = self.ready(choose=False)
        newer = self.assess(key='newer')   # completed, not published: staff may be looking at it
        r = self.staff_client.patch(self.goals_url, {'pace': 'Gradual', 'run_id': str(newer.pk)}, format='json')
        self.assertEqual(r.status_code, 400, r.data)
        self.assertIn('published result', r.data['detail'])
        self.assertFalse(ReadinessPlan.objects.exists())
        r = self.client.patch(self.goals_url, {'pace': 'Gradual', 'run_id': str(run.pk)}, format='json')
        self.assertEqual(r.status_code, 200, r.data)

    def test_the_plan_brings_its_own_allowance(self):
        from apps.scoring.capability.transformation_plan import MAX_CALLS
        from apps.scoring.models import SecondLayerBudget
        run = self.assess()
        self.publish(run)
        from apps.scoring.capability.second_layer_jobs import ensure_budget
        before = ensure_budget(run).max_http_calls
        self.open_duration(run)
        self.assertEqual(SecondLayerBudget.objects.get(run=run).max_http_calls, before + MAX_CALLS)

    def test_a_final_results_plan_is_its_own_and_written_by_a_job_on_the_stage_1_run(self):
        run = self.assess()
        self.publish(run)
        jobs_url = f'{self.base}/{run.pk}/second-layer/jobs'
        self.post(jobs_url, {'operation': 'rejudge', 'options': {'close': True}}, key='close', expect=202)
        closed = self.run_queued()[0]
        self.assertIsNotNone(closed.final_run_id, closed.result)
        from apps.scoring.models import CapabilityRun
        final = CapabilityRun.objects.get(pk=closed.final_run_id)
        self.publish(final)
        self.open_duration(final, 'Progressive')
        job = SecondLayerJob.objects.get(operation='plan', options__final=True)
        self.assertEqual((job.run_id, job.options), (run.pk, {'final': True}))
        row = CapabilityTransformationPlan.objects.get()
        self.assertEqual(row.run_id, final.pk)
        self.assertEqual(self.client.get(self.plan_url(final, 'Progressive')).data['status'], 'written')
        # The Stage 1 result has no plan of its own until someone opens it there (staff can).
        self.assertEqual(self.staff_client.get(self.plan_url(run)).data['status'], 'not_started')

    def test_the_trial_command_shows_each_pillars_packet_without_a_model_call(self):
        import json as _json
        from io import StringIO
        from django.core.management import call_command
        run = self.assess()
        out = StringIO()
        calls = len(self.schemas)
        call_command('capability_transformation_plan', str(run.pk), '--packets', stdout=out)
        given = _json.loads(out.getvalue())
        self.assertTrue(given)
        self.assertEqual(len(self.schemas), calls)
        for pillar in given:
            self.assertTrue(pillar['pillar'].startswith('Area '))
            self.assertTrue(pillar['phases'])
            ids = [r['id'] for ph in pillar['phases'] for r in ph['practices']]
            self.assertEqual(ids, [f'R{n}' for n in range(1, len(ids) + 1)])

    def test_a_goal_belongs_to_a_plan(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Initiative.objects.create(title='Neither')


class StageDateTests(APITestCase):
    def test_months(self):
        self.assertEqual(_add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(_add_months(date(2027, 11, 30), 3), date(2028, 2, 29))
        self.assertEqual(_add_months(date(2026, 12, 2), 12), date(2027, 12, 2))

    def test_stage_ends(self):
        start = date(2026, 12, 2)
        self.assertEqual(stage_dates('Immediate', start), {'F': (1, date(2027, 6, 2))})
        self.assertEqual(stage_dates('Progressive', start), {'F': (1, date(2027, 4, 2)), 'A': (2, date(2027, 12, 2))})
        self.assertEqual(stage_dates('Gradual', start), {'F': (1, date(2027, 4, 2)), 'A': (2, date(2027, 10, 2)),
                                                         'O': (3, date(2028, 6, 2))})
