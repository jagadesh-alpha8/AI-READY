"""Results › Reports, college view (16 Dec 2026): GET .../report-readiness also says whether the run's report text is
being written now or its last attempt failed (capability/report_preparation.py), as two booleans only."""
from django.test import override_settings
from rest_framework.test import APITestCase

from . import test_product_flow as flow
from . import test_publication as pub
from .models import SecondLayerJob


@override_settings(**flow.SETTINGS)
class ReportPreparationTests(APITestCase):
    publication_rules = True
    for _name in ('setUp', 'setUp_flow', 'publish', 'readiness', 'model', 'service', 'assess', 'post', 'run_queued',
                  'document', *[n for n in dir(pub.PublicationTests) if n.startswith('reply_')]):
        locals()[_name] = getattr(pub.PublicationTests, _name)
    del _name

    def job(self, run, status, final=False, operation='explain', key='k'):
        return SecondLayerJob.objects.create(run_id=run.pk, operation=operation, options={'final': True} if final else {},
                                             idempotency_key=key, request_hash='x', status=status)

    def test_running_and_failed_follow_the_writing_jobs_of_this_stage(self):
        run = self.assess()
        self.publish(run)
        state = self.readiness(run, client=self.client).data          # the college's own call
        self.assertEqual(state['preparation'], {'running': False, 'failed': False})
        # A job for the *final* result's text does not count for the Stage 1 reports.
        self.job(run, 'queued', final=True, key='final')
        self.assertFalse(self.readiness(run, client=self.client).data['preparation']['running'])
        SecondLayerJob.objects.all().delete()
        self.job(run, 'running', key='a')
        self.assertEqual(self.readiness(run, client=self.client).data['preparation'], {'running': True, 'failed': False})
        SecondLayerJob.objects.update(status='failed')
        self.assertEqual(self.readiness(run, client=self.client).data['preparation'], {'running': False, 'failed': True})
        # Nothing about the job itself reaches the college.
        self.assertEqual(set(self.readiness(run, client=self.client).data['preparation']), {'running', 'failed'})

    def test_an_unpublished_run_stays_closed_to_a_college(self):
        run = self.assess()
        self.assertEqual(self.readiness(run, client=self.client).status_code, 403)
