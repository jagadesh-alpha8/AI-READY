"""Flow audit, Section B (16 Dec 2026): Facts to check -> Insufficient -> a request with an assignee and a due date ->
the assigned IQAC Coordinator is notified -> opens their request -> submits evidence -> staff review it as before."""
from datetime import date, timedelta
from unittest.mock import patch

from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.institutions.models import Institution
from apps.sprints.models import Sprint

from .models import EvidenceAssignmentNotification, EvidenceRequest, ExtractedFact


def _client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


class EvidenceAssignmentFlowTests(APITestCase):
    def setUp(self):
        self.college = Institution.objects.create(name='A college', city='Karur', state='TN')
        self.other_college = Institution.objects.create(name='Another college', city='X', state='Y')
        self.sprint = Sprint.objects.create(institution=self.college, mode=Sprint.SprintMode.VERIFIED_CRI)
        mk = lambda email, role, inst=None: User.objects.create_user(  # noqa: E731
            email=email, username=email.split('@')[0], role=role, institution=inst, first_name=email.split('@')[0])
        self.staff_user = mk('consultant@ingage.test', User.Role.CONSULTANT)
        self.reviewer_user = mk('admin@ingage.test', User.Role.SUPER_ADMIN)
        self.assignee = mk('iqac1@college.test', User.Role.IQAC_COORDINATOR, self.college)
        self.colleague = mk('iqac2@college.test', User.Role.IQAC_COORDINATOR, self.college)
        self.foreign = mk('iqac@other.test', User.Role.IQAC_COORDINATOR, self.other_college)
        self.inactive = mk('gone@college.test', User.Role.IQAC_COORDINATOR, self.college)
        self.inactive.is_active = False
        self.inactive.save()
        self.staff = _client(self.staff_user)
        self.fact = ExtractedFact.objects.create(
            sprint=self.sprint, field_name='Faculty AI certification %', field_key='faculty_ai_pct', value=62.5,
            data_type=ExtractedFact.DataType.PERCENTAGE, pillar='aiqif_c4', owner_role='IQAC', source_page='Page 4',
            source_snippet='120 of 192 faculty.', confidence_score=0.8, extraction_method='ocr_table_extractor')
        self.due = date.today() + timedelta(days=10)

    # -- helpers ---------------------------------------------------------------------------------------------------
    def _create(self, **body):
        payload = {'evidence_needed': 'The signed FDP attendance register.', 'reason': 'The 62.5% needs a source.',
                   'assigned_to': str(self.assignee.pk), 'due_date': str(self.due), 'require_assignment': True}
        payload.update(body)
        return self.staff.post(f'/api/v1/facts/{self.fact.pk}/request-evidence', payload, format='json')

    def _open(self):
        r = self._create()
        self.assertEqual(r.status_code, 200, r.data)
        return EvidenceRequest.objects.get(fact=self.fact)

    def _submit(self, user, req, text='120 of 192 faculty completed the FDP.'):
        with patch('apps.facts.tasks.analyze_text_evidence_submission.delay'):
            return _client(user).post(f'/api/v1/evidence-requests/assigned/{req.pk}/submit',
                                      {'submitted_text': text, 'source_context': 'HR training register 2025-26'},
                                      format='json')

    # -- 1. the request form ---------------------------------------------------------------------------------------
    def test_the_form_must_name_an_assignee_and_a_due_date(self):
        for missing in ('assigned_to', 'due_date'):
            r = self._create(**{missing: None})
            self.assertEqual(r.status_code, 400, missing)
            self.assertIn(missing, r.data)
        self.assertFalse(EvidenceRequest.objects.exists())

    def test_only_an_active_coordinator_of_the_same_college_and_no_past_date(self):
        for who in (self.foreign, self.inactive, self.staff_user):
            self.assertEqual(self._create(assigned_to=str(who.pk)).status_code, 400, who.email)
        self.assertEqual(self._create(due_date=str(date.today() - timedelta(days=1))).status_code, 400)
        self.assertFalse(EvidenceRequest.objects.exists())

    def test_older_callers_may_still_leave_both_out(self):
        r = self._create(assigned_to=None, due_date=None, require_assignment=False)
        self.assertEqual(r.status_code, 200, r.data)
        req = EvidenceRequest.objects.get(fact=self.fact)
        self.assertIsNone(req.assigned_to)
        self.assertFalse(EvidenceAssignmentNotification.objects.exists())

    def test_the_assignees_offered_are_the_colleges_active_coordinators(self):
        r = self.staff.get(f'/api/v1/sprints/{self.sprint.pk}/evidence-requests/assignees')
        self.assertEqual(r.status_code, 200)
        self.assertEqual({a['id'] for a in r.data}, {str(self.assignee.pk), str(self.colleague.pk)})

    # -- 2. the notification ---------------------------------------------------------------------------------------
    def test_the_assignee_gets_one_notification_with_what_when_and_a_link(self):
        req = self._open()
        self.assertEqual(self._create().status_code, 400)  # a retry makes no second request, no second notice
        r = _client(self.assignee).get('/api/v1/evidence-requests/notifications')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['unread'], 1)
        [n] = r.data['results']
        self.assertEqual(n['evidence_needed'], 'The signed FDP attendance register.')
        self.assertEqual(n['due_date'], str(self.due))
        self.assertEqual(n['link'], f'/evidence-requested?request={req.pk}')
        # Nobody else is told.
        for other in (self.colleague, self.foreign):
            self.assertEqual(_client(other).get('/api/v1/evidence-requests/notifications').data['unread'], 0)

    def test_reading_a_notification_once_or_twice(self):
        self._open()
        client = _client(self.assignee)
        nid = client.get('/api/v1/evidence-requests/notifications').data['results'][0]['id']
        first = client.post(f'/api/v1/evidence-requests/notifications/{nid}/read')
        again = client.post(f'/api/v1/evidence-requests/notifications/{nid}/read')
        self.assertEqual((first.status_code, again.status_code), (200, 200))
        self.assertEqual(first.data['read_at'], again.data['read_at'])
        self.assertEqual(client.get('/api/v1/evidence-requests/notifications').data['unread'], 0)
        self.assertEqual(_client(self.colleague).post(f'/api/v1/evidence-requests/notifications/{nid}/read')
                         .status_code, 404)

    def test_reassignment_notifies_the_new_assignee_once_and_moves_access(self):
        req = self._open()
        url = f'/api/v1/evidence-requests/{req.pk}/assign'
        self.assertEqual(self.staff.post(url, {'assigned_to': str(self.colleague.pk)}, format='json').status_code, 200)
        # Retrying the same reassignment is refused and tells nobody again.
        self.assertEqual(self.staff.post(url, {'assigned_to': str(self.colleague.pk)}, format='json').status_code, 400)
        self.assertEqual(EvidenceAssignmentNotification.objects.filter(recipient=self.colleague).count(), 1)
        self.assertEqual(_client(self.colleague).get('/api/v1/evidence-requests/notifications').data['unread'], 1)
        # The old assignee loses the request and its notice; the new one has both.
        old, new = _client(self.assignee), _client(self.colleague)
        self.assertEqual(old.get('/api/v1/evidence-requests/notifications').data['results'], [])
        self.assertEqual(old.get(f'/api/v1/evidence-requests/assigned/{req.pk}').status_code, 404)
        self.assertEqual(self._submit(self.assignee, req).status_code, 404)
        self.assertEqual(new.get(f'/api/v1/evidence-requests/assigned/{req.pk}').status_code, 200)
        self.assertEqual(self._submit(self.colleague, req).status_code, 200)

    # -- 3. the assignee's view ------------------------------------------------------------------------------------
    def test_the_assignee_lists_opens_and_submits(self):
        req = self._open()
        client = _client(self.assignee)
        listed = client.get('/api/v1/evidence-requests/assigned')
        self.assertEqual(listed.status_code, 200)
        self.assertEqual([r['id'] for r in listed.data], [str(req.pk)])
        detail = client.get(f'/api/v1/evidence-requests/assigned/{req.pk}')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual((detail.data['evidence_needed'], detail.data['reason'], detail.data['due_date'],
                          detail.data['can_submit']),
                         ('The signed FDP attendance register.', 'The 62.5% needs a source.', str(self.due), True))
        for hidden in ('fact_value', 'events', 'suggested_facts', 'fact_gaps', 'assigned_to'):
            self.assertNotIn(hidden, detail.data)  # only what the submission needs
        r = self._submit(self.assignee, req)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual((r.data['status'], r.data['can_submit'], len(r.data['submissions'])), ('submitted', False, 1))

    def test_a_file_upload_goes_through_the_usual_document_path(self):
        req = self._open()
        f = SimpleUploadedFile('register.pdf', b'%PDF-1.4 signed register', content_type='application/pdf')
        with patch('apps.extraction.views.dispatch_job', side_effect=lambda job: job):
            r = _client(self.assignee).post(f'/api/v1/evidence-requests/assigned/{req.pk}/submit', {'file': f},
                                            format='multipart')
        self.assertEqual(r.status_code, 200, r.data)
        link = req.evidence.get()
        self.assertEqual((link.document.sprint_id, link.uploaded_for_request), (self.sprint.pk, True))

    def test_a_document_from_another_college_cannot_be_named(self):
        from apps.documents.models import Document
        foreign_sprint = Sprint.objects.create(institution=self.other_college, mode=Sprint.SprintMode.VERIFIED_CRI)
        doc = Document.objects.create(sprint=foreign_sprint, title='Theirs', original_filename='theirs.pdf')
        req = self._open()
        r = _client(self.assignee).post(f'/api/v1/evidence-requests/assigned/{req.pk}/submit',
                                        {'document_id': str(doc.pk)}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertFalse(req.evidence.exists())

    def test_nobody_else_reads_or_submits(self):
        req = self._open()
        for user in (self.colleague, self.foreign):
            client = _client(user)
            self.assertEqual(client.get('/api/v1/evidence-requests/assigned').data, [], user.email)
            self.assertEqual(client.get(f'/api/v1/evidence-requests/assigned/{req.pk}').status_code, 404, user.email)
            self.assertEqual(self._submit(user, req).status_code, 404, user.email)
        # Staff use the staff screens; this view is the coordinator's.
        self.assertEqual(self.staff.get(f'/api/v1/evidence-requests/assigned/{req.pk}').status_code, 403)
        self.assertFalse(req.evidence.exists())

    def test_an_assignee_moved_to_another_college_loses_the_request(self):
        req = self._open()
        self.assignee.institution = self.other_college
        self.assignee.save()
        self.assertEqual(_client(self.assignee).get(f'/api/v1/evidence-requests/assigned/{req.pk}').status_code, 404)

    def test_an_unassigned_request_is_not_in_the_coordinators_view(self):
        self._create(assigned_to=None, due_date=None, require_assignment=False)
        req = EvidenceRequest.objects.get(fact=self.fact)
        for user in (self.assignee, self.colleague):
            self.assertEqual(_client(user).get(f'/api/v1/evidence-requests/assigned/{req.pk}').status_code, 404)

    def test_the_staff_only_endpoints_stay_closed_to_the_assignee(self):
        req = self._open()
        client = _client(self.assignee)
        self.assertEqual(client.get(f'/api/v1/evidence-requests/{req.pk}').status_code, 403)
        self.assertEqual(client.post(f'/api/v1/evidence-requests/{req.pk}/review', {'decision': 'withdraw'},
                                     format='json').status_code, 403)
        self.assertEqual(client.post(f'/api/v1/evidence-requests/{req.pk}/assign',
                                     {'assigned_to': str(self.colleague.pk)}, format='json').status_code, 403)
        self.assertEqual(client.post(f'/api/v1/facts/{self.fact.pk}/request-evidence', {}, format='json')
                         .status_code, 403)

    # -- 4. staff review continues ---------------------------------------------------------------------------------
    def test_staff_review_the_submitted_evidence_as_before(self):
        req = self._open()
        self.assertEqual(self._submit(self.assignee, req).status_code, 200)
        detail = self.staff.get(f'/api/v1/evidence-requests/{req.pk}')
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(len(detail.data['evidence']), 1)
        link = req.evidence.get()
        r = _client(self.reviewer_user).post(f'/api/v1/evidence-requests/{req.pk}/review',
                                             {'decision': 'return', 'evidence_id': str(link.pk),
                                              'reason': 'Signed page missing.'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        req.refresh_from_db()
        self.assertEqual(req.status, EvidenceRequest.Status.RETURNED)
        # Returned for more: the assignee can send again.
        self.assertTrue(_client(self.assignee).get(f'/api/v1/evidence-requests/assigned/{req.pk}').data['can_submit'])
