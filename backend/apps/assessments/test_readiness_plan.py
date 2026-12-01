"""The working plan from a published AI readiness result (readiness_plan.py), on the product's own flow: a real run
with the stand-in model, published by staff, opened by the college's coordinator."""
from datetime import date, timedelta
from unittest.mock import patch

from django.db import IntegrityError, transaction
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from apps.scoring import test_product_flow as flow
from apps.scoring.models import CapabilityExecution
from apps.scoring.tasks import run_capability_assessment

from .models import Initiative, ReadinessPlan, Task
from .readiness_plan import _add_months, phase_dates


@override_settings(**flow.SETTINGS)
class ReadinessPlanTests(APITestCase):
    publication_rules = True   # the real publication rule: a college sees only what is published
    setUp_flow = flow.ProductFlowTests.setUp
    for _name in ('model', 'service', 'post', 'run_queued', 'document'):
        if hasattr(flow.ProductFlowTests, _name):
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
        self.url = f'/api/v1/assessments/sprints/{self.sprint.pk}/readiness-plan'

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

    def plan(self, client=None):
        response = (client or self.client).get(self.url)
        self.assertEqual(response.status_code, 200, getattr(response, 'data', None))
        return response.data

    def foundation(self, run):
        from apps.assessments.readiness_plan import _foundation
        return _foundation(str(run.pk))[0]

    # ------------------------------------------------------------------ tests

    def test_nothing_published_means_no_plan_yet(self):
        self.assess()   # completed, not published
        for client in (self.client, self.staff_client):
            data = self.plan(client)
            self.assertFalse(data['has_plan'])
            self.assertEqual(data['reason'], 'not_published')
        self.assertFalse(ReadinessPlan.objects.exists())

    def test_the_published_results_foundation_goals_become_goals_and_tasks(self):
        run = self.assess()
        self.publish(run)
        foundation = self.foundation(run)
        self.assertTrue(foundation['goals'], 'the stand-in leaves foundation goals open')

        data = self.plan()
        self.assertTrue(data['has_plan'])
        self.assertTrue(data['made_automatically'])
        self.assertEqual(data['pace'], 'Progressive')
        self.assertEqual(data['source']['run_id'], str(run.pk))
        self.assertFalse(data['newer_result'])
        self.assertEqual([g['goal_key'] for g in sorted(data['goals'], key=lambda g: g['goal_key'])],
                         sorted(g['id'] for g in foundation['goals']))
        by_key = {g['id']: g for g in foundation['goals']}
        for goal in data['goals']:
            source = by_key[goal['goal_key']]
            self.assertEqual(goal['title'], source['title'])
            self.assertEqual([p['id'] for p in goal['practices']], source['target_condition_ids'])
            self.assertEqual(goal['owner'], '')   # the owner is a person, recorded separately from the lead
            self.assertTrue(goal['suggested_lead'])
            self.assertNotIn('(suggested)', goal['suggested_lead'])
            # The foundation steps, then one "Put on file" task per practice, each with its completion line.
            steps = source['improvement_steps']
            self.assertEqual([t['title'] for t in goal['tasks'][:len(steps)]], steps)
            files = goal['tasks'][len(steps):]
            self.assertEqual([t['practice_id'] for t in files], source['target_condition_ids'])
            for t in files:
                self.assertTrue(t['title'].startswith('Put on file: '))
                self.assertTrue(t['evidence_due'].startswith('Complete when '))
            for p in goal['practices']:
                self.assertIn(p['status'], ('partly', 'not_shown'))   # foundation goals hold only what is not met
                self.assertTrue(p['label'] and p['done_when'])
            self.assertEqual(goal['target_date'], goal['tasks'][0]['due_date'])
        # Opening it again makes nothing new.
        self.plan()
        self.plan(self.staff_client)
        self.assertEqual(ReadinessPlan.objects.count(), 1)
        self.assertEqual(Initiative.objects.filter(readiness_plan__isnull=False).count(), len(foundation['goals']))
        summary = data['summary']
        self.assertEqual(summary['goals'], len(foundation['goals']))
        self.assertEqual(summary['tasks_done'], 0)
        self.assertEqual(summary['practices_shown'], 0)

    def test_dates_follow_the_pace_and_hand_set_dates_stay(self):
        run = self.assess()
        self.publish(run)
        data = self.plan()
        start = date.fromisoformat(str(data['starts_on']))
        keys = [g['goal_key'] for g in data['goals']]
        expected = phase_dates('Progressive', keys, start)
        for g in data['goals']:
            self.assertEqual(str(g['target_date']), str(expected[g['goal_key']][1]))
        # Set one goal's date by hand, then choose another pace.
        pinned = data['goals'][0]
        when = (start + timedelta(days=45)).isoformat()
        r = self.client.patch(f"/api/v1/assessments/initiatives/{pinned['id']}", {'target_date': when}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        r = self.client.patch(self.url, {'pace': 'Gradual'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        after = {g['id']: g for g in r.data['goals']}
        gradual = phase_dates('Gradual', keys, start)
        self.assertEqual(str(after[pinned['id']]['target_date']), when)
        for g in r.data['goals']:
            if g['id'] != pinned['id']:
                self.assertEqual(str(g['target_date']), str(gradual[g['goal_key']][1]))
                self.assertTrue(all(str(t['due_date']) == str(g['target_date']) for t in g['tasks']))
        self.assertEqual(self.client.patch(self.url, {'pace': 'Fast'}, format='json').status_code, 400)

    def test_the_college_runs_the_work_and_only_a_published_assessment_shows_a_practice(self):
        run = self.assess()
        self.publish(run)
        data = self.plan()
        goal = data['goals'][0]
        # The coordinator names the owner, moves the goal along, adds a task and completes every task.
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
        data = self.plan()
        goal = next(g for g in data['goals'] if g['id'] == goal['id'])
        self.assertEqual(goal['owner'], 'Dr Rao, IQAC')
        self.assertEqual(goal['status'], 'active')
        self.assertIn('Run the faculty session', [t['title'] for t in goal['tasks']])
        self.assertTrue(all(t['status'] == 'complete' for t in goal['tasks']))
        # Every task done changes no practice: only an assessment that reads the records does.
        self.assertEqual(goal['practices_shown'], 0)
        self.assertEqual(data['summary']['tasks_done'], len(goal['tasks']))

        # A new assessment credits the goal's practices and is published: the same plan now shows them.
        self.credited |= {p['id'].rsplit('.', 1)[0] for p in goal['practices']}
        newer = self.assess(key='reassessment')
        self.publish(newer)
        data = self.plan()
        self.assertTrue(data['newer_result'])
        self.assertEqual(data['measured_against']['run_id'], str(newer.pk))
        self.assertEqual(data['source']['run_id'], str(run.pk))   # the plan is not remade
        goal = next(g for g in data['goals'] if g['id'] == goal['id'])
        self.assertGreater(goal['practices_shown'], 0)
        self.assertTrue(all(p['status_at_start'] in ('partly', 'not_shown') for p in goal['practices']))
        self.assertEqual(goal['owner'], 'Dr Rao, IQAC')   # the college's work is kept

    def test_access(self):
        run = self.assess()
        self.publish(run)
        data = self.plan()
        goal, task = data['goals'][0], data['goals'][0]['tasks'][0]
        self.assertEqual(self.outsider.get(self.url).status_code, 403)
        self.assertEqual(self.outsider.patch(f"/api/v1/assessments/initiatives/{goal['id']}", {'owner': 'x'},
                                             format='json').status_code, 403)
        self.assertEqual(self.outsider.patch(f"/api/v1/assessments/tasks/{task['id']}", {'status': 'complete'},
                                             format='json').status_code, 403)
        self.assertEqual(self.outsider.patch(self.url, {'pace': 'Gradual'}, format='json').status_code, 403)
        # Refreshing from a newer result is for staff.
        self.assertEqual(self.client.post(self.url + '/refresh').status_code, 403)
        r = self.staff_client.post(self.url + '/refresh')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['added'], {'goals': 0, 'practices': 0})
        self.assertTrue(data['editable'])
        self.assertFalse(data['staff'])

    def test_refresh_adds_a_goal_the_plan_lacks_without_touching_the_rest(self):
        run = self.assess()
        self.publish(run)
        data = self.plan()
        dropped = data['goals'][-1]
        Initiative.objects.filter(pk=dropped['id']).delete()
        kept = data['goals'][0]
        self.client.patch(f"/api/v1/assessments/initiatives/{kept['id']}", {'owner': 'Ms Iyer'}, format='json')
        r = self.staff_client.post(self.url + '/refresh')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['added']['goals'], 1)
        keys = {g['goal_key'] for g in r.data['goals']}
        self.assertIn(dropped['goal_key'], keys)
        self.assertEqual(next(g for g in r.data['goals'] if g['id'] == kept['id'])['owner'], 'Ms Iyer')

    def test_a_goal_belongs_to_a_plan(self):
        # A benchmark plan's initiative needs its cycle as before; a goal with neither plan is refused.
        # (Both at once is refused by the same constraint; the benchmark tests cover cycle-only rows.)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Initiative.objects.create(title='Neither')


class PhaseDateTests(APITestCase):
    def test_months(self):
        self.assertEqual(_add_months(date(2026, 1, 31), 1), date(2026, 2, 28))
        self.assertEqual(_add_months(date(2027, 11, 30), 3), date(2028, 2, 29))
        self.assertEqual(_add_months(date(2026, 12, 2), 12), date(2027, 12, 2))

    def test_phase_ends(self):
        start = date(2026, 12, 2)
        keys = ['governance', 'resources', 'faculty', 'students', 'operations', 'review']
        progressive = phase_dates('Progressive', keys, start)
        self.assertEqual(progressive['governance'], (1, date(2027, 3, 2)))
        self.assertEqual(progressive['faculty'], progressive['students'])
        self.assertEqual(progressive['review'], (5, date(2027, 12, 2)))
        self.assertEqual(phase_dates('Immediate', keys, start)['review'], (4, date(2027, 6, 2)))
        self.assertEqual(phase_dates('Gradual', keys, start)['review'], (6, date(2028, 6, 2)))
        # Only the goals still open: two phases over twelve months.
        self.assertEqual(phase_dates('Progressive', ['faculty', 'review'], start),
                         {'faculty': (1, date(2027, 6, 2)), 'review': (2, date(2027, 12, 2))})
