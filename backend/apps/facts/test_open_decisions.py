"""Assessment setup (16 Dec 2026): GET /sprints/<id>/work-summary `decisions` counts each open decision once, from
the stored links, and `by_assignee` gives distinct people. The older record totals are unchanged."""
from datetime import date, timedelta

from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.gaps.models import GapItem
from apps.institutions.models import Institution
from apps.sprints.models import Sprint

from .models import ExtractedFact


class OpenDecisionsTests(APITestCase):
    def setUp(self):
        self.college = Institution.objects.create(name='A college', city='Karur', state='TN')
        self.sprint = Sprint.objects.create(institution=self.college, mode=Sprint.SprintMode.VERIFIED_CRI)
        self.admin = User.objects.create_user(email='a@ingage.test', username='a', role=User.Role.SUPER_ADMIN)
        mk = lambda n: User.objects.create_user(  # noqa: E731
            email=f'{n}@c.test', username=n, role=User.Role.IQAC_COORDINATOR, institution=self.college)
        self.u1, self.u2 = mk('u1'), mk('u2')
        self.client = APIClient()
        self.client.force_authenticate(self.admin)
        self.past = date.today() - timedelta(days=2)

    def fact(self, key, status='extracted', **kw):
        return ExtractedFact.objects.create(sprint=self.sprint, field_name=key, field_key=key, value=1, status=status,
                                            data_type=ExtractedFact.DataType.NUMBER, **kw)

    def gap(self, gap_type, title, **kw):
        return GapItem.objects.create(sprint=self.sprint, gap_type=gap_type, title=title, pillar='aiqif_c1',
                                      priority=GapItem.Priority.HIGH, **kw)

    def summary(self):
        res = self.client.get(f'/api/v1/sprints/{self.sprint.id}/work-summary')
        self.assertEqual(res.status_code, 200)
        return res.data

    def test_linked_records_count_once_and_independent_ones_stay(self):
        a, b = self.fact('students_a'), self.fact('students_b')           # two sides of one conflict
        solo = self.fact('faculty', assigned_to=self.u1)                  # a pending fact on its own ...
        self.gap(GapItem.GapType.UNCONFIRMED_FACT, 'Confirm faculty', source_fact=solo)  # ... and its own gap
        self.gap(GapItem.GapType.CONFLICT, 'Students disagree', source_fact=a, conflict_fact_b=b, assigned_to=self.u1)
        self.gap(GapItem.GapType.MISSING_DOCUMENT, 'Missing AQAR', assigned_to=self.u2)
        confirmed = self.fact('labs', status='confirmed')
        self.gap(GapItem.GapType.LOW_CONFIDENCE, 'Labs value unsure', source_fact=confirmed)  # fact not pending
        self.gap(GapItem.GapType.STALE_DATA, 'Old NIRF data')
        data = self.summary()
        self.assertEqual(data['decisions'], {
            'pending_facts': 1, 'conflicts': 1, 'missing_documents': 1, 'other_gaps': 2,
            'overdue': 0, 'linked_records': 3, 'total': 5})
        # The record totals are what they were: 3 pending facts + 5 open gaps.
        self.assertEqual((data['totals']['pending_facts'], data['totals']['open_gaps']), (3, 5))
        # Distinct people with work: u1 twice (fact and conflict), u2 once; the rest unassigned.
        people = [r for r in data['by_assignee'] if r['user_id']]
        self.assertEqual(sorted(r['user_id'] for r in people), sorted([str(self.u1.id), str(self.u2.id)]))
        unassigned = [r for r in data['by_assignee'] if not r['user_id']]
        self.assertEqual(unassigned[0]['total'], 5)

    def test_overdue_is_a_subset_of_decisions(self):
        a, b = self.fact('x_a', due_date=self.past), self.fact('x_b')
        self.gap(GapItem.GapType.CONFLICT, 'X disagrees', source_fact=a, conflict_fact_b=b)   # late through fact a
        f = self.fact('y')
        self.gap(GapItem.GapType.UNCONFIRMED_FACT, 'Confirm y', source_fact=f, due_date=self.past)  # late via gap
        self.gap(GapItem.GapType.MISSING_DOCUMENT, 'Missing SSR', due_date=self.past)
        self.gap(GapItem.GapType.MISSING_DOCUMENT, 'Missing IQAC minutes')
        d = self.summary()['decisions']
        self.assertEqual((d['total'], d['overdue']), (4, 3))

    def test_settled_records_are_not_decisions(self):
        self.fact('done', status='confirmed')
        self.gap(GapItem.GapType.MISSING_DOCUMENT, 'Closed one', status=GapItem.Status.RESOLVED)
        self.assertEqual(self.summary()['decisions']['total'], 0)
