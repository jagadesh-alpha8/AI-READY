"""Assigned to you (16 Dec 2026): a fact or a gap (a conflict included) assigned to an IQAC Coordinator reaches that
coordinator, and nobody else; reassigning and unassigning move or remove it."""
from datetime import date, timedelta

from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.gaps.models import GapItem
from apps.institutions.models import Institution
from apps.sprints.models import Sprint

from .models import ExtractedFact


def _client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


class AssignedToMeTests(APITestCase):
    def setUp(self):
        self.college = Institution.objects.create(name='A college', city='Karur', state='TN')
        self.other_college = Institution.objects.create(name='Another college', city='X', state='Y')
        self.sprint = Sprint.objects.create(institution=self.college, mode=Sprint.SprintMode.VERIFIED_CRI)
        mk = lambda email, role, inst=None: User.objects.create_user(  # noqa: E731
            email=email, username=email.split('@')[0], role=role, institution=inst, first_name=email.split('@')[0])
        self.admin = mk('admin@ingage.test', User.Role.SUPER_ADMIN)
        self.assignee = mk('iqac1@college.test', User.Role.IQAC_COORDINATOR, self.college)
        self.colleague = mk('iqac2@college.test', User.Role.IQAC_COORDINATOR, self.college)
        self.foreign = mk('iqac@other.test', User.Role.IQAC_COORDINATOR, self.other_college)
        fact = lambda value, page: ExtractedFact.objects.create(  # noqa: E731
            sprint=self.sprint, field_name='Total number of students', field_key='students_total', value=value,
            data_type=ExtractedFact.DataType.NUMBER, pillar='aiqif_c5', owner_role='IQAC', source_page=page,
            source_snippet=f'Students: {value}', confidence_score=0.8, extraction_method='ocr_table_extractor')
        self.fact_a, self.fact_b = fact(1193, '4'), fact(1210, '9')
        self.conflict = GapItem.objects.create(
            sprint=self.sprint, gap_type=GapItem.GapType.CONFLICT, title='Conflicting values for Total students',
            pillar='aiqif_c5', priority=GapItem.Priority.HIGH, source_fact=self.fact_a, conflict_fact_b=self.fact_b,
            conflict_value_a=1193, conflict_value_b=1210)
        self.due = str(date.today() + timedelta(days=7))
        self.staff = _client(self.admin)

    def _assign(self, kind, pk, user):
        url = f'/api/v1/{"facts" if kind == "fact" else "gaps"}/{pk}/assign'
        res = self.staff.post(url, {'assigned_to': str(user.pk) if user else None, 'due_date': self.due,
                                    'note': 'Please check the student count.'}, format='json')
        self.assertEqual(res.status_code, 200, res.data)

    def _list(self, user, **params):
        return _client(user).get('/api/v1/assigned-to-me', params)

    def test_assigned_conflict_and_fact_reach_the_assignee_with_values(self):
        self._assign('gap', self.conflict.pk, self.assignee)
        self._assign('fact', self.fact_a.pk, self.assignee)
        res = self._list(self.assignee)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data['counts'], {'total': 2, 'open': 2, 'open_conflicts': 1, 'open_facts': 1, 'open_other': 0})
        self.assertEqual({(i['kind'], i['id']) for i in res.data['results']},
                         {('gap', str(self.conflict.pk)), ('fact', str(self.fact_a.pk))})
        detail = _client(self.assignee).get(f'/api/v1/assigned-to-me/gap/{self.conflict.pk}')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(sorted(v['value'] for v in detail.data['values']), [1193, 1210])
        self.assertEqual(detail.data['note'], 'Please check the student count.')
        self.assertEqual(detail.data['type_label'], 'Conflict')
        # Filters: conflicts only.
        self.assertEqual([i['kind'] for i in self._list(self.assignee, type='conflict').data['results']], ['gap'])

    def test_it_persists_it_is_read_from_the_database_each_time(self):
        self._assign('gap', self.conflict.pk, self.assignee)
        self.conflict.refresh_from_db()
        self.assertEqual(self.conflict.assigned_to_id, self.assignee.pk)
        self.assertEqual(len(self._list(self.assignee).data['results']), 1)
        self.assertEqual(len(self._list(self.assignee).data['results']), 1)   # a fresh session sees the same

    def test_nobody_else_sees_it(self):
        self._assign('gap', self.conflict.pk, self.assignee)
        self.assertEqual(self._list(self.colleague).data['results'], [])
        self.assertEqual(self._list(self.foreign).data['results'], [])
        for user in (self.colleague, self.foreign):
            self.assertEqual(_client(user).get(f'/api/v1/assigned-to-me/gap/{self.conflict.pk}').status_code, 404)
        # Staff keep their own screens; this list is the coordinator's.
        self.assertEqual(self.staff.get('/api/v1/assigned-to-me').status_code, 403)
        self.assertEqual(APIClient().get('/api/v1/assigned-to-me').status_code, 401)
        # The rest of the sprint stays closed to colleges (Q6).
        self.assertEqual(_client(self.assignee).get(f'/api/v1/gaps/{self.conflict.pk}').status_code, 403)

    def test_reassign_and_unassign(self):
        self._assign('gap', self.conflict.pk, self.assignee)
        self._assign('gap', self.conflict.pk, self.colleague)
        self.assertEqual(self._list(self.assignee).data['results'], [])
        self.assertEqual(len(self._list(self.colleague).data['results']), 1)
        self._assign('gap', self.conflict.pk, None)
        self.assertEqual(self._list(self.colleague).data['results'], [])

    def test_a_settled_item_is_done_not_open(self):
        self._assign('fact', self.fact_a.pk, self.assignee)
        ExtractedFact.objects.filter(pk=self.fact_a.pk).update(status='confirmed')
        data = self._list(self.assignee).data
        self.assertEqual(data['counts']['open'], 0)
        self.assertEqual(len(self._list(self.assignee, state='done').data['results']), 1)
        self.assertEqual(self._list(self.assignee, state='open').data['results'], [])

    def test_a_conflict_takes_no_upload_here(self):
        self._assign('gap', self.conflict.pk, self.assignee)
        res = _client(self.assignee).post(f'/api/v1/assigned-to-me/gap/{self.conflict.pk}/upload-evidence', {})
        self.assertEqual(res.status_code, 400)

    def test_a_missing_document_counts_apart_from_conflicts_and_facts(self):
        doc_gap = GapItem.objects.create(sprint=self.sprint, gap_type=GapItem.GapType.MISSING_DOCUMENT,
                                         title='Missing AQAR', pillar='aiqif_c1', priority=GapItem.Priority.HIGH)
        self._assign('gap', doc_gap.pk, self.assignee)
        self._assign('gap', self.conflict.pk, self.assignee)
        counts = self._list(self.assignee).data['counts']
        self.assertEqual((counts['open'], counts['open_conflicts'], counts['open_facts'], counts['open_other']), (2, 1, 0, 1))
        self.assertEqual([i['id'] for i in self._list(self.assignee, type='other').data['results']], [str(doc_gap.pk)])
        detail = _client(self.assignee).get(f'/api/v1/assigned-to-me/gap/{doc_gap.pk}').data
        self.assertTrue(detail['can_upload_evidence'])
