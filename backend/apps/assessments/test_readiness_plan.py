"""The transformation plan and Goals and tasks on the product's own flow: a real run with the stand-in model, published
by staff, a duration opened on "Choose a pace" (which writes the plan once), then Goals and tasks.
(scoring/capability/transformation_plan.py, transformation_views.py; assessments/readiness_plan.py)"""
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
        other = Institution.objects.create(name='Another college')
        self.outsider = APIClient()
        self.outsider.force_authenticate(User.objects.create_user(
            username='other', email='other@example.com', role=User.Role.IQAC_COORDINATOR, institution=other))
        self.goals_url = f'/api/v1/assessments/sprints/{self.sprint.pk}/readiness-plan'

    # ------------------------------------------------------------------ helpers

    def assess(self, key='provisional'):
        with patch('apps.scoring.capability.execution.dispatch'):
            with self.captureOnCommitCallbacks(execute=True):
                started = self.client.post(self.base, {'population': 'All faculty and students',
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
        """A click on a duration: read it, ask for the plan to be written, run the job, read it again."""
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

    def ready(self, pace='Progressive'):
        run = self.assess()
        self.publish(run)
        self.open_duration(run, pace)
        return run

    # ------------------------------------------------------------------ the plan on "Choose a pace"

    def test_a_duration_shows_its_plan_written_once_for_every_duration(self):
        run = self.assess()
        self.publish(run)
        before, after = self.open_duration(run, 'Progressive')
        # Before writing: the outline the code alone gives, and the three durations with their projections.
        self.assertEqual(before['status'], 'not_started')
        self.assertFalse(before['plan']['written'])
        self.assertEqual([d['label'] for d in before['durations']], ['3–6 months', '6–12 months', '12–18 months'])
        scores = [d['projection']['score'] for d in before['durations']]
        self.assertEqual(scores, sorted(scores))
        # After: written, every pillar in order, only this duration's stages, each task with its months.
        self.assertEqual(after['status'], 'written')
        plan = after['plan']
        self.assertTrue(plan['written'])
        self.assertEqual([p['number'] for p in plan['pillars']], list(range(1, 10)))
        self.assertEqual([ph['stage'] for ph in plan['phases']], ['F', 'A'])
        tasks = [t for p in plan['pillars'] for t in p['tasks']]
        self.assertTrue(tasks)
        self.assertEqual({t['stage'] for t in tasks}, {'F', 'A'})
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
            r = self.client.post(self.plan_url(run, 'Gradual'), {}, format='json')
            self.assertEqual(r.status_code, 202, r.data)
            self.assertEqual(r.data['status'], 'written')
            self.assertTrue(r.data['plan']['written'])
            tasks = [t for p in r.data['plan']['pillars'] for t in p['tasks']]
            self.assertTrue(tasks and not any(t['written'] for t in tasks))   # plain: the practices' own words
        self.assertEqual(SecondLayerJob.objects.filter(operation='plan').count(), 0)

    def test_a_college_reads_and_writes_the_plan_only_for_its_published_result(self):
        run = self.assess()
        self.assertEqual(self.client.get(self.plan_url(run)).status_code, 403)
        self.assertEqual(self.outsider.get(self.plan_url(run)).status_code, 403)
        self.publish(run)
        self.assertEqual(self.client.get(self.plan_url(run)).status_code, 200)
        self.assertEqual(self.client.get(self.plan_url(run, 'Fast')).status_code, 400)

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
        self.assertFalse(ReadinessPlan.objects.exists())

    def test_choosing_a_pace_makes_one_goal_per_pillar_from_the_written_plan(self):
        run = self.ready('Gradual')
        r = self.client.patch(self.goals_url, {'pace': 'Gradual'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        data = r.data
        self.assertTrue(data['has_plan'])
        self.assertEqual(data['pace'], 'Gradual')
        self.assertEqual(data['source']['run_id'], str(run.pk))
        written = CapabilityTransformationPlan.objects.get().payload
        pillars = [code for code, p in written['pillars'].items() if p['tasks']]
        self.assertEqual([g['goal_key'] for g in data['goals']], pillars)
        for goal in data['goals']:
            self.assertTrue(goal['title'].startswith(f"Pillar {goal['number']}: "))
            source = written['pillars'][goal['goal_key']]
            self.assertEqual([t['title'] for t in goal['tasks']], [t['action'][:300] for t in source['tasks']])
            self.assertEqual(goal['owner'], '')
            for t in goal['tasks']:
                self.assertTrue(t['suggested_lead'])
                self.assertEqual(t['owner'], '')
                self.assertTrue(t['evidence_due'].startswith('Complete when '))
                self.assertFalse(t['later'])   # Gradual takes in every stage
            self.assertEqual(sorted(p['id'] for p in goal['practices']),
                             sorted(c for t in source['tasks'] for c in t['practice_ids']))
        start = date.fromisoformat(str(data['starts_on']))
        due = {s: str(d) for s, (_, d) in stage_dates('Gradual', start).items()}
        for t in (t for g in data['goals'] for t in g['tasks']):
            self.assertEqual(str(t['due_date']), due[t['stage']])
        self.assertEqual(data['summary']['tasks_later'], 0)
        # Opening it again makes nothing new.
        self.goals()
        self.assertEqual(ReadinessPlan.objects.count(), 1)

    def test_a_shorter_pace_leaves_later_stages_undated_and_hand_set_dates_stay(self):
        self.ready('Gradual')
        data = self.client.patch(self.goals_url, {'pace': 'Gradual'}, format='json').data
        start = date.fromisoformat(str(data['starts_on']))
        tasks = [t for g in data['goals'] for t in g['tasks']]
        pinned = next(t for t in tasks if t['stage'] == 'O')
        when = (start + timedelta(days=45)).isoformat()
        r = self.client.patch(f"/api/v1/assessments/tasks/{pinned['id']}", {'due_date': when}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        r = self.client.patch(self.goals_url, {'pace': 'Immediate'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        after = {t['id']: t for g in r.data['goals'] for t in g['tasks']}
        six = str(_add_months(start, 6))
        for t in after.values():
            if t['id'] == pinned['id']:
                self.assertEqual(str(t['due_date']), when)
                self.assertFalse(t['later'])
            elif t['stage'] == 'F':
                self.assertEqual(str(t['due_date']), six)
            else:
                self.assertIsNone(t['due_date'])
                self.assertTrue(t['later'])
        self.assertGreater(r.data['summary']['tasks_later'], 0)
        self.assertEqual(self.client.patch(self.goals_url, {'pace': 'Fast'}, format='json').status_code, 400)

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

        # A new assessment credits the pillar's practices and is published: the same plan now shows them.
        self.credited |= {p['id'].rsplit('.', 1)[0] for p in goal['practices']}
        newer = self.assess(key='reassessment')
        self.publish(newer)
        data = self.goals()
        self.assertTrue(data['newer_result'])
        self.assertEqual(data['source']['run_id'], str(run.pk))   # the plan is not remade
        goal = next(g for g in data['goals'] if g['id'] == goal['id'])
        self.assertGreater(goal['practices_shown'], 0)
        self.assertEqual(goal['owner'], 'Dr Rao, IQAC')   # the college's work is kept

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
