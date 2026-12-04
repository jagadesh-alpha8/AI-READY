"""Q6 (walkthrough decision, 4 Dec 2026): Requests, Facts to check, Conflicts and gaps and the evidence review are InGage
staff only until they are rebuilt for colleges, at the permission level, not only hidden on the screens."""
from django.test import override_settings
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import User
from apps.institutions.models import Institution
from apps.sprints.models import Sprint


class CollegeReviewScreensClosedTests(APITestCase):
    def setUp(self):
        self.institution = Institution.objects.create(name='A college', city='Chennai', state='TN')
        self.sprint = Sprint.objects.create(institution=self.institution, mode=Sprint.SprintMode.VERIFIED_CRI)
        self.college = APIClient()
        self.college.force_authenticate(User.objects.create_user(
            email='iqac@example.com', username='iqac', role=User.Role.IQAC_COORDINATOR, institution=self.institution))
        self.staff = APIClient()
        self.staff.force_authenticate(User.objects.create_user(
            email='staff@example.com', username='staff', role=User.Role.CONSULTANT))
        base = f'/api/v1/sprints/{self.sprint.pk}'
        self.urls = [f'{base}/facts', f'{base}/facts/facets', f'{base}/gaps', f'{base}/gaps/facets',
                     f'{base}/evidence-requests', '/api/v1/evidence-requests', f'{base}/review-batch',
                     f'{base}/fact-corrections']

    def test_a_college_is_refused_and_staff_are_not(self):
        for url in self.urls:
            self.assertEqual(self.college.get(url).status_code, 403, url)
            self.assertNotEqual(self.staff.get(url).status_code, 403, url)

    def test_a_college_cannot_act_on_them_either(self):
        self.assertEqual(self.college.post(f'/api/v1/sprints/{self.sprint.pk}/facts/bulk-confirm',
                                           {'fact_ids': []}, format='json').status_code, 403)

    @override_settings(COLLEGE_REVIEW_SCREENS=True)
    def test_the_switch_opens_them_again(self):
        for url in self.urls:
            self.assertNotEqual(self.college.get(url).status_code, 403, url)
